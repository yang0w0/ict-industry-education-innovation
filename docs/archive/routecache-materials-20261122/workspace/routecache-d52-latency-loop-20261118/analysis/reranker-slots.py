"""Aggregate native reranker logs over a measured G window using stat observations."""
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
from statistics import median


SLOTS = 16
CADENCE_NS = 500_000_000
SLOT_LINE = re.compile(rb"^\s*slot\s+(\w+):\s*id\s+(-?\d+)\s*\|\s*task\s+(-?\d+)\s*\|\s*(.*)")
TOKENS = re.compile(rb"\bn_tokens\s*=\s*(\d+)\b")
BATCH_TOKENS = re.compile(rb"\bbatch\.n_tokens\s*=\s*(\d+)\b")
HTTP = re.compile(rb"^\s*(?:srv\s+log_server_r:\s*(?:(?:done )?request:\s*)?)?POST /rerank(?=\s|\?|$)")


class Invalid(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise Invalid(reason)


def observations(rows, result):
    samples, batches = [], []
    empty_batches = 0
    for batch_id, row in enumerate(rows):
        batch = row["observations"]
        require(isinstance(batch, list), "invalid_observation_batch")
        empty_batches += not batch
        for sample in batch:
            require(isinstance(sample, list) and len(sample) == 4
                    and all(type(value) is int for value in sample), "invalid_observation")
        samples.extend(batch)
        batches.extend([batch_id] * len(batch))
    result["observation_count"] = len(samples)
    result["empty_observation_batches"] = empty_batches
    if not samples:
        return samples, batches
    result["inode_consistent"] = len({sample[2] for sample in samples}) == 1
    result["offsets_nondecreasing"] = all(a[3] <= b[3] for a, b in zip(samples, samples[1:]))
    result["sample_times_ordered"] = (
        all(0 < before <= after and inode > 0 and offset >= 0
            for before, after, inode, offset in samples)
        and all(a[1] <= b[0] for a, b in zip(samples, samples[1:])))
    require(result["inode_consistent"], "sample_inode_changed")
    require(result["offsets_nondecreasing"], "sample_offset_regressed")
    require(result["sample_times_ordered"], "invalid_sample_clock_or_stat")
    return samples, batches


def native_window(path):
    count, start, drain = 0, None, None
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            first, last = row["start_ns"], row.get("end_ns")
            require(type(first) is int and type(last) is int and 0 < first <= last,
                    "native_window_has_unclosed_request")
            start = first if start is None else min(start, first)
            drain = last if drain is None else max(drain, last)
            count += 1
    return count, start, drain


def distribution(values, scale=1):
    if not values:
        return {"n": 0}
    return {"n": len(values), "min": min(values) / scale,
            "median": median(values) / scale, "max": max(values) / scale}


@dataclass
class Task:
    task: int
    launch: int | None
    tokens: int | None = None
    prompt_done: bool = False


def slot_event(line):
    match = SLOT_LINE.match(line)
    if not match:
        return None
    method, slot, task, message = match.groups()
    if method in (b"launch_slot_", b"launch_slot") and message.startswith(b"processing task"):
        return int(slot), int(task), "launch", None
    for prefix, kind in ((b"new prompt", "prompt"), (b"prompt done", "done"),
                         (b"stop processing", "release")):
        if message.startswith(prefix):
            tokens = TOKENS.search(message)
            require(tokens is not None, "missing_event_token_count")
            return int(slot), int(task), kind, int(tokens[1])
    return None


def reduce_log(stream, samples):
    offsets = [sample[3] for sample in samples]
    left, right = offsets[0], offsets[-1]
    active, initial, transitions = {}, None, []
    launches_by_slot, release_tokens, complete_tokens = Counter(), [], []
    prompt_done_batch_tokens = []
    lower, upper = [], []
    same_bracket = http = left_partial = right_partial = 0
    position = complete_bytes = 0
    while position < right:
        line = stream.readline(right - position)
        end = position + len(line)
        require(end > position, "log_short_read")
        if not line.endswith(b"\n"):
            right_partial = end - max(position, left)
            if position < left < end:
                left_partial, right_partial = right_partial, 0
            break
        inside = position >= left
        if position < left < end:
            left_partial = end - left
        position = end
        if inside and initial is None:
            initial = tuple(active.values())
        if inside:
            complete_bytes += len(line)
        if inside and HTTP.match(line):
            http += 1
        event = slot_event(line)
        if event is None:
            continue
        slot, task_id, kind, tokens = event
        require(0 <= slot < SLOTS, "slot_outside_16")
        if kind == "launch":
            require(slot not in active, "launch_on_active_slot")
            task = active[slot] = Task(task_id, bisect_left(offsets, end) if inside else None)
            if inside:
                launches_by_slot[slot] += 1
                transitions.append((1, task))
            continue
        task = active.get(slot)
        require(task is not None and task.task == task_id, "unpaired_slot_task_event")
        if kind == "prompt":
            require(task.tokens is None, "duplicate_new_prompt")
            task.tokens = tokens
        else:
            require(task.tokens == tokens, "missing_or_inconsistent_prompt_tokens")
            if kind == "done":
                require(not task.prompt_done, "duplicate_prompt_done")
                task.prompt_done = True
                batch = BATCH_TOKENS.search(line) if inside else None
                if batch is not None:
                    prompt_done_batch_tokens.append(int(batch[1]))
                continue
            require(task.prompt_done, "release_without_prompt_done")
            del active[slot]
            if inside:
                release_tokens.append(tokens)
                transitions.append((-1, task))
                if task.launch is not None:
                    finish = bisect_left(offsets, end)
                    same_bracket += finish == task.launch
                    complete_tokens.append(tokens)
                    lower.append(max(0, samples[finish - 1][0] - samples[task.launch][1]))
                    upper.append(samples[finish][1] - samples[task.launch - 1][0])

    if initial is None:
        initial = tuple(active.values())
    occupancy = peak = len(initial)
    token_sum = peak_tokens = sum(task.tokens or 0 for task in initial)
    unknown = peak_unknown = sum(task.tokens is None for task in initial)
    offered_load = {limit: 0 for limit in (512, 1024, 1536, 2048)}
    for change, task in transitions:
        occupancy += change
        token_sum += change * (task.tokens or 0)
        unknown += change * (task.tokens is None)
        peak = max(peak, occupancy)
        peak_tokens = max(peak_tokens, token_sum)
        peak_unknown = max(peak_unknown, unknown)
        if change == 1:
            for limit in offered_load:
                offered_load[limit] += token_sum > limit
    complete = len(complete_tokens)
    launched, released = sum(launches_by_slot.values()), len(release_tokens)
    carry_out = sum(task.launch is None for task in active.values())
    require(len(initial) - (released - complete) == carry_out
            and launched - complete == len(active) - carry_out, "task_count_not_conserved")
    return {
        "selected_bytes": right - left,
        "complete_line_bytes": complete_bytes,
        "left_partial_line_bytes_skipped": left_partial,
        "right_partial_line_bytes_skipped": right_partial,
        "peak_active_slots": peak,
        "prompt_done_logged_batch_n_tokens": distribution(prompt_done_batch_tokens),
        "prompt_done_at_512_tokens": sum(n == 512 for n in prompt_done_batch_tokens),
        "prompt_done_at_least_400_logged_batch_tokens": sum(n >= 400 for n in prompt_done_batch_tokens),
        "task_launches_with_known_active_prompt_tokens_above": offered_load,
        "peak_active_prompt_tokens_known": peak_tokens,
        "peak_active_tasks_with_unknown_tokens": peak_unknown,
        "http_rerank_completions": http,
        "tasks": {"active_at_left": len(initial), "launched": launched, "released": released,
                  "complete": complete, "active_at_right": len(active),
                  "left_boundary_released": released - complete,
                  "right_boundary_launched": launched - complete, "spanning_both": carry_out},
        "task_launches_per_slot_histogram": dict(sorted(Counter(
            launches_by_slot[slot] for slot in range(SLOTS)).items())),
        "released_task_n_tokens_histogram": dict(sorted(Counter(release_tokens).items())),
        "complete_task_n_tokens_histogram": dict(sorted(Counter(complete_tokens).items())),
        "complete_task_file_visibility_duration_ms": {
            "lower": distribution(lower, 1e6), "upper": distribution(upper, 1e6),
            "same_observation_bracket": same_bracket},
    }


def aggregate(window, rows):
    result = {"status": "NO_COVERAGE", "observation_count": 0, "inode_consistent": None,
              "log_inode_matches": None, "offsets_nondecreasing": None, "sample_times_ordered": None,
              "covered_seconds": 0, "slot_capacity": SLOTS, "n_batch_reference": 512,
              "n_ubatch_reference": 512, "counts": None,
              "scope": "File-visible native events in byte order. Prompt tokens sum full task prompts "
                       "across active slots and are a lower bound when tokens are unknown. "
                       "Log buffering separates file visibility from execution time. Batch settings "
                       "are scale references. HTTP and task counts are independent of gateway timing."}
    try:
        samples, batches = observations(rows, result)
        count, start, drain = native_window(window / "requests-audited.jsonl")
        result["native_requests"] = count
        if not count:
            return dict(result, reason="empty_native_window")
        result["native_window_seconds"] = (drain - start) / 1e9
        inside = [i for i, sample in enumerate(samples) if start <= sample[0] and sample[1] <= drain]
        result["in_window_observations"] = len(inside)
        if len(inside) < 2:
            return dict(result, reason="insufficient_in_window_observations",
                        boundary_loss_upper_seconds=(drain - start) / 1e9)
        first, last = inside[0], inside[-1]
        selected = samples[first:last + 1]
        gaps = [b[1] - a[0] for a, b in zip(selected, selected[1:])]
        reconnect = [gap for i, gap in enumerate(gaps, first) if batches[i] != batches[i + 1]]
        unsampled = [b[0] - a[1] for a, b in zip(selected, selected[1:])]
        left_loss = selected[0][1] - start
        right_loss = drain - selected[-1][0]
        pre = next((sample for sample in reversed(samples[:first + 1]) if sample[1] <= start), None)
        post = next((sample for sample in samples[last:] if sample[0] >= drain), None)
        result.update(covered_seconds=(selected[-1][0] - selected[0][1]) / 1e9,
                      left_loss_upper_seconds=left_loss / 1e9, right_loss_upper_seconds=right_loss / 1e9,
                      boundary_loss_upper_seconds=(left_loss + right_loss) / 1e9,
                      left_unsliced_bytes_upper=selected[0][3] - pre[3] if pre else None,
                      right_unsliced_bytes_upper=post[3] - selected[-1][3] if post else None,
                      file_visibility_error_upper_seconds=max(gaps) / 1e9,
                      largest_unsampled_gap_seconds=max(unsampled) / 1e9,
                      unsampled_gaps_over_nominal_cadence=sum(gap > CADENCE_NS for gap in unsampled),
                      inter_batch_intervals_seconds=distribution(reconnect, 1e9))
        logs = (folder / "reranker.log" for folder in (window, *window.parents))
        log = next((path for path in logs if path.is_file()), None)
        require(log is not None, "reranker_log_missing")
        with log.open("rb") as stream:
            def check_log():
                current = os.fstat(stream.fileno())
                result["log_inode_matches"] = current.st_ino == log.stat().st_ino == selected[0][2]
                require(result["log_inode_matches"], "opened_or_current_log_inode_mismatch")
                require(current.st_size >= samples[-1][3], "log_truncated_after_sampling")

            check_log()
            counts = reduce_log(stream, selected)
            check_log()
        return dict(result, status="PASS", counts=counts)
    except Invalid as error:
        return dict(result, status="FAIL", reason=str(error))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return dict(result, status="FAIL", reason="unreadable_or_invalid_input")


# Local collection entry point
def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("window", help="REMOTE_G_WINDOW on D52")
    parser.add_argument("offsets", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    from analyze_remote import collect

    rows = [json.loads(line) for line in args.offsets.read_bytes().splitlines()]
    data = collect(args.window, remote_source(rows))
    args.output.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": data["status"]}))
    return int(data["status"] == "FAIL")


def remote_source(rows):
    code = Path(__file__).read_text(encoding="utf-8").split("# Local collection entry point", 1)[0]
    samples = [row["observations"] for row in rows]
    return (code + "\nimport sys\n"
            + "rows = [{'stage': 'WINDOW', 'observations': batch} for batch in json.loads("
            + repr(json.dumps(samples, allow_nan=False, separators=(",", ":"))) + ")]\n"
            + "print(json.dumps(aggregate(Path(sys.argv[1]), rows), allow_nan=False))\n").encode()


if __name__ == "__main__":
    raise SystemExit(main())
