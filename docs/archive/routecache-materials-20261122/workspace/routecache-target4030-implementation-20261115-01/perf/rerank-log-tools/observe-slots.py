"""Offline llama.cpp slot residence observer; no network or service calls."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

EVENT = re.compile(r"^\s*(\S+)\s+[A-Z]\s+slot\s+(launch_slot_|release)\s*:\s*id\s+(-?\d+)\s*\|\s*task\s+(-?\d+)\s*\|\s*(.*)$")
CLOCK = re.compile(r"^(\d+)\.(\d{2})\.(\d{3})\.(\d{3})$")
REFERENCE = dict(commit="4de092659", url="https://raw.githubusercontent.com/ggml-org/llama.cpp/4de092659/common/log.cpp",
                 time_source_lines="47-49", format_lines="129-136", relative_assignment_lines="275",
                 format="M.s.ms.us", clock="system_clock_relative_not_monotonic",
                 coordinator_verified_build="0.5.0-dev build11175 commit4de092659")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def stamp_ns(raw):
    match = CLOCK.fullmatch(raw)
    if not match:
        return None
    minute, second, milli, micro = map(int, match.groups())
    if second >= 60 or milli >= 1000 or micro >= 1000:
        return None
    return (minute * 60 + second) * 1_000_000_000 + milli * 1_000_000 + micro * 1_000


def nr(values, numerator):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[(len(ordered) * numerator + 99) // 100 - 1] / 1_000_000


def observe(text, clock_known=False):
    groups, cancels, malformed = {}, [], []
    backwards, invalid_clocks, previous = [], [], None
    all_lines = text.splitlines()
    for line_no, line in enumerate(all_lines, 1):
        prefix = line.split(maxsplit=1)[0] if line.strip() else ""
        if clock_known and prefix:
            at = stamp_ns(prefix)
            if at is not None:
                if previous is not None and at < previous:
                    backwards.append(line_no)
                previous = at
        if re.search(r"cancel|abort|discard", line, re.IGNORECASE):
            cancels.append(dict(line=line_no, raw=line, meaning="cancellation_mention_only_not_remote_stop_ack"))
        match = EVENT.fullmatch(line)
        if not match:
            if re.search(r"slot\s+(launch_slot_|release)\s*:", line):
                malformed.append(dict(line=line_no, raw=line))
            continue
        raw_time, action, slot, task, message = match.groups()
        key = int(slot), int(task)
        event = dict(line=line_no, raw_time=raw_time, raw=line, action=action,
                     timestamp_ns=stamp_ns(raw_time) if clock_known else None)
        if clock_known and event["timestamp_ns"] is None:
            invalid_clocks.append(line_no)
        group = groups.setdefault(key, dict(slot=key[0], task=key[1], launches=[], releases=[]))
        group["launches" if action == "launch_slot_" else "releases"].append(event)
    spans, durations = [], []
    for group in groups.values():
        launches, releases = group["launches"], group["releases"]
        row = dict(group, slot_residency_ms=None, linked_cancellation_mentions=[], physical_remote_terminal="UNKNOWN")
        if len(launches) > 1 or len(releases) > 1:
            state = "AMBIGUOUS_DUPLICATE"
        elif not launches:
            state = "UNMATCHED_RELEASE"
        elif not releases:
            state = "UNMATCHED_LAUNCH"
        elif releases[0]["line"] <= launches[0]["line"]:
            state = "RELEASE_BEFORE_LAUNCH"
        else:
            start, end = launches[0], releases[0]
            row["linked_cancellation_mentions"] = [item["line"] for item in cancels
                if start["line"] <= item["line"] <= end["line"] and
                re.search(rf"\bid\s+{group['slot']}\s*\|\s*task\s+{group['task']}\b", item["raw"])]
            if not clock_known:
                state = "PAIRED_CLOCK_UNKNOWN"
            elif start["timestamp_ns"] is None or end["timestamp_ns"] is None:
                state = "INVALID_TIMESTAMP"
            elif any(start["line"] < line <= end["line"] for line in backwards) or end["timestamp_ns"] < start["timestamp_ns"]:
                state = "CLOCK_BACKWARDS_INVALID"
            else:
                state = "PAIRED_VALID_CLOCK"
                duration = end["timestamp_ns"] - start["timestamp_ns"]
                row["slot_residency_ms"] = duration / 1_000_000
                durations.append(duration)
        row["state"] = state
        spans.append(row)
    counts = Counter(row["state"] for row in spans)
    summary = dict(lines=len(all_lines), task_keys=len(spans),
                   launch_events=sum(len(row["launches"]) for row in spans),
                   release_events=sum(len(row["releases"]) for row in spans), states=dict(counts),
                   duplicate_launch_events_excess=sum(max(0, len(row["launches"]) - 1) for row in spans),
                   duplicate_release_events_excess=sum(max(0, len(row["releases"]) - 1) for row in spans),
                   malformed_task_event_lines=len(malformed), cancellation_mentions=len(cancels),
                   cancellation_mentions_linked_by_explicit_slot_task=sum(len(row["linked_cancellation_mentions"]) for row in spans),
                   spans_with_explicit_slot_task_cancellation_mentions=sum(bool(row["linked_cancellation_mentions"]) for row in spans),
                   confirmed_cancellations="UNKNOWN", clock_backwards_lines=backwards if clock_known else None,
                   invalid_task_clock_lines=invalid_clocks if clock_known else None,
                   duration_denominator=len(durations), slot_residency_ms_nearest_rank={
                       "p55": nr(durations, 55), "p95": nr(durations, 95), "p99": nr(durations, 99)},
                   clock="system_clock_relative_not_monotonic" if clock_known else "UNKNOWN",
                   http_task_association="UNKNOWN", http_queue_ms="UNKNOWN", pure_compute_ms="UNKNOWN", network_return_ms="UNKNOWN",
                   semantics="launch-to-release slot residence, including batching/scheduling; not pure compute or HTTP queue",
                   percentile_population="all uniquely paired, ordered, clock-valid spans; no warmup/cancellation filtering",
                   records_scope="whole supplied log, not an isolated AIPerf measurement window")
    return summary, spans, cancels, malformed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--clock-evidence", type=Path)
    parser.add_argument("--producer-binary", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("output exists; retain old attempt")
    raw = args.log.read_bytes()
    evidence, evidence_sha, binary_sha = None, None, None
    if args.clock_evidence:
        evidence_raw = args.clock_evidence.read_bytes()
        evidence = json.loads(evidence_raw)
        if not args.producer_binary:
            raise ValueError("clock evidence requires actual producer binary hash check")
        binary_sha = sha(args.producer_binary.read_bytes())
        expected = dict(format="M.s.ms.us", clock="system_clock_relative_not_monotonic", source_commit=REFERENCE["commit"],
                        log_sha256=sha(raw), producer_binary_sha256=binary_sha)
        if any(evidence.get(key) != value for key, value in expected.items()) or not evidence.get("producer_binding_basis"):
            raise ValueError("clock evidence does not bind this log, producer binary and documented source format")
        evidence_sha = sha(evidence_raw)
    summary, spans, cancels, malformed = observe(raw.decode("utf-8", errors="strict"), evidence is not None)
    summary.update(schema="reranker_slot_residence_v1", log_sha256=sha(raw), observer_sha256=sha(Path(__file__).read_bytes()),
                   clock_evidence_sha256=evidence_sha, producer_binary_sha256=binary_sha, clock_source_reference=REFERENCE,
                   producer_binding_basis=evidence.get("producer_binding_basis") if evidence else None,
                   clock_enablement="explicit_owner_provenance_binding" if evidence else "disabled_missing_producer_version_binding")
    args.output.mkdir(parents=True)
    for name, rows in (("task-spans.jsonl", spans), ("cancellation-mentions.jsonl", cancels), ("malformed-task-events.jsonl", malformed)):
        with (args.output / name).open("x", encoding="utf-8") as stream:
            stream.writelines(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows)
    with (args.output / "summary.json").open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2)
    print(json.dumps({key: summary[key] for key in ("task_keys", "launch_events", "release_events", "states", "duration_denominator", "clock", "slot_residency_ms_nearest_rank")}))


if __name__ == "__main__":
    main()
