"""Aggregate step-level CPU evidence on validated native request chains."""

from collections import Counter, defaultdict
import hashlib
import json
import math

from cpu_chain_report import PORTS, STAGES, describe, is_hash, is_time, summarize


STEP_TIMES = ("step_submit", "step_worker_enter", "step_worker_return", "step_return")
REQUIRED_TIMES = ("step_submit", "step_worker_enter", "step_return")
STEP_EVENTS = {"step_schedule", "step_first_accept", "step_mismatch", *STEP_TIMES}
HTTP_EVENTS = {"http_body", "engine_handoff"}
BATCH_COUNTERS = ("step_prefill_rows", "step_decode_rows")


def nonnegative(value):
    return type(value) is int and value >= 0


def indexes(events, expected):
    by_process = defaultdict(list)
    counts = Counter()
    for row in events:
        if row.get("event") == "anchor":
            by_process[row.get("port"), row.get("pid")].append(row)
    anchors = {
        process for process, rows in by_process.items()
        if bool(expected.get("boot")) and bool(expected.get("time_ns_id")) and all(
            r.get("process") == "engine" and is_time(r.get("at"))
            and r.get("boot") == expected["boot"] and r.get("time_ns_id") == expected["time_ns_id"]
            and nonnegative(r.get("perf_bracket_ns")) for r in rows)
    }
    schedules, accepts, batches, http = (defaultdict(list) for _ in range(4))
    invalid_steps, batch_facts = set(), {}
    for row in events:
        event = row.get("event")
        if event not in STEP_EVENTS | HTTP_EVENTS:
            continue
        counts[event] += 1
        port, pid, at = (row.get(key) for key in ("port", "pid", "at"))
        if (type(port) is not int or port not in PORTS or not is_time(pid)
                or not is_time(at) or (port, pid) not in anchors):
            counts["invalid_or_unanchored_event"] += 1
            continue
        internal, external = row.get("internal"), row.get("external")
        if event in HTTP_EVENTS:
            if is_hash(external) and (event == "http_body" or is_hash(internal)):
                http[port, external].append(row)
            else:
                counts["invalid_http_key"] += 1
            continue
        step = row.get("step")
        if not nonnegative(step):
            counts["unscoped_step_event"] += 1
            continue
        batch = (port, pid, step)
        if event == "step_mismatch":
            invalid_steps.add(batch)
        elif event in STEP_TIMES:
            batches[batch].append(row)
        elif not is_hash(internal):
            counts["invalid_step_request_key"] += 1
        elif event == "step_schedule":
            facts = {key: row[key] for key in BATCH_COUNTERS if nonnegative(row.get(key))}
            previous = batch_facts.setdefault(batch, {})
            if any(key in previous and previous[key] != value for key, value in facts.items()):
                invalid_steps.add(batch)
                counts["conflicting_batch_facts"] += 1
            previous.update(facts)
            schedules[port, internal].append(row)
        else:
            accepts[port, internal].append(row)
    return schedules, accepts, batches, invalid_steps, http, counts


def interval_union(spans):
    total, end = 0, 0
    for left, right in sorted(spans):
        if right > end:
            total += right - max(left, end)
            end = right
    return total


def step_sample(chain, schedules, accepts, batches, invalid_steps):
    port, internal = chain["port"], chain["internal"]
    scheduled, first_accept = schedules[port, internal], accepts[port, internal]
    if len(first_accept) != 1:
        return ("missing_first_accept" if not first_accept else "ambiguous_first_accept"), None
    accepted = first_accept[0]
    pid, end_step, accepted_at = (accepted[key] for key in ("pid", "step", "at"))
    if not is_time(accepted.get("accepted_tokens")) or not chain["schedule"] <= accepted_at <= chain["core_first"]:
        return "invalid_first_accept", None
    # Only scheduling up to the first positive output contributes to this envelope.
    through_accept = [row for row in scheduled if row["at"] <= accepted_at]
    if any(row["pid"] != pid for row in through_accept):
        return "ambiguous_step_process_or_sequence", None
    prior = sorted((row for row in through_accept if row["step"] <= end_step), key=lambda row: row["step"])
    if not prior:
        return "missing_schedule_steps", None
    if prior[-1]["step"] != end_step or prior[0].get("first_positive") != 1:
        return "missing_first_or_accepted_schedule", None
    if len({row["step"] for row in through_accept}) != len(through_accept) or sum(
            row.get("first_positive") == 1 for row in prior) != 1:
        return "ambiguous_schedule_steps", None

    timeline = []
    for row in prior:
        batch = (port, pid, row["step"])
        stages = defaultdict(list)
        for event in batches[batch]:
            stages[event["event"]].append(event)
        if batch in invalid_steps or any(len(stages[event]) > 1 for event in STEP_TIMES):
            return "ambiguous_batch_step", None
        if any(not stages[event] for event in REQUIRED_TIMES):
            return "missing_batch_step", None
        submit, enter, consumed = (stages[event][0] for event in REQUIRED_TIMES)
        returned = stages["step_worker_return"][0] if stages["step_worker_return"] else None
        if not chain["enqueue"] <= row["at"] <= submit["at"] <= enter["at"] <= consumed["at"] <= chain["core_first"]:
            return "nonmonotonic_batch_step", None
        if returned is not None and not enter["at"] <= returned["at"] <= consumed["at"]:
            return "nonmonotonic_batch_step", None
        if row["step"] == end_step and (accepted_at < consumed["at"]
                or consumed.get("update_done_at", accepted_at) != accepted_at):
            return "nonmonotonic_batch_step", None
        if not is_time(row.get("request_tokens")):
            return "missing_request_token_count", None
        prefill, decode = row.get("prefill_rows"), row.get("decode_rows")
        if nonnegative(prefill) and nonnegative(decode) and prefill + decode != row["request_tokens"]:
            return "invalid_planned_rows", None
        timeline.append((submit, enter, returned, consumed))

    begin, first_worker = (row["at"] for row in timeline[0][:2])
    last_submit, last_enter, last_returned, last_consumed = timeline[-1]
    last_step_return = last_consumed["at"]
    if not chain["schedule"] <= begin <= first_worker <= last_step_return <= accepted_at <= chain["core_first"]:
        return "nonmonotonic_request_step_chain", None
    if any(left[0]["at"] > right[0]["at"] or left[3]["at"] > right[3]["at"]
           for left, right in zip(timeline, timeline[1:])):
        return "out_of_order_batch_sequence", None
    waits = [(submit["at"], enter["at"]) for submit, enter, _, _ in timeline]
    step_spans = [(submit["at"], consumed["at"]) for submit, _, _, consumed in timeline]
    spans = dict(S_to_first_submit_ns=begin-chain["schedule"],
                 first_submit_to_first_worker_enter_ns=first_worker-begin,
                 first_worker_enter_to_accepted_step_return_ns=last_step_return-first_worker,
                 accepted_step_return_to_E_ns=chain["core_first"]-last_step_return)
    sample = {**spans, "step_sum_minus_S_to_E_ns": sum(spans.values())-(chain["core_first"]-chain["schedule"]),
              "submit_to_entry_union_ns": interval_union(waits),
              "prior_submit_to_entry_union_ns": interval_union(waits[:-1]),
              "accepted_submit_to_entry_ns": last_enter["at"]-last_submit["at"],
              "accepted_step_consume_to_first_accept_ns": accepted_at-last_step_return,
              "first_accept_to_E_ns": chain["core_first"]-accepted_at,
              "between_observed_step_envelopes_ns": last_step_return-begin-interval_union(step_spans),
              "scheduled_steps": len(prior), "prior_scheduled_steps": len(prior)-1,
              "later_step_schedules_before_first_accept": len(through_accept)-len(prior),
              "planned_request_tokens": sum(row["request_tokens"] for row in prior),
              "accepted_tokens": accepted["accepted_tokens"]}
    if last_returned is not None:
        sample["accepted_worker_enter_to_return_ns"] = last_returned["at"]-last_enter["at"]
        sample["accepted_worker_return_to_step_return_ns"] = last_step_return-last_returned["at"]
    for source, output in (("prefill_rows", "planned_request_prefill_rows"),
                           ("decode_rows", "planned_request_decode_rows"),
                           ("draft_tokens", "planned_request_draft_tokens")):
        if all(nonnegative(row.get(source)) for row in prior):
            sample[output] = sum(row[source] for row in prior)
            if source == "prefill_rows":
                sample["prior_prompt_chunks"] = sum(row[source] > 0 for row in prior[:-1])
    for key in BATCH_COUNTERS:
        if all(nonnegative(row.get(key)) for row in prior):
            sample["accepted_" + key] = prior[-1][key]
            sample["prior_" + key] = sum(row[key] for row in prior[:-1])
    for parent, key, indices in ((0, "inflight_before", (0, -1)), (3, "inflight_after", (-1,))):
        for i in indices:
            value = timeline[i][parent].get(key)
            if nonnegative(value):
                sample[("first_" if i == 0 else "accepted_") + key] = value
    return "complete", sample


def http_sample(chain, rows):
    body = [r for r in rows if r["event"] == "http_body"]
    handoff = [r for r in rows if r["event"] == "engine_handoff"]
    if not body or not handoff:
        return "missing_http_or_handoff", None
    if len(body) != 1 or len(handoff) != 1 or handoff[0]["internal"] != chain["internal"]:
        return "ambiguous_http_or_handoff", None
    issue, first, sent, queued = chain["issue"], body[0]["at"], handoff[0]["at"], chain["enqueue"]
    if not issue <= first <= sent <= queued:
        return "nonmonotonic_http_chain", None
    return "complete", dict(I_to_http_body_ns=first-issue, body_to_engine_handoff_ns=sent-first,
                             engine_handoff_to_Q_ns=queued-sent)


STEP_FIELDS = (
    "S_to_first_submit_ns", "first_submit_to_first_worker_enter_ns",
    "first_worker_enter_to_accepted_step_return_ns", "accepted_step_return_to_E_ns",
    "step_sum_minus_S_to_E_ns", "prior_submit_to_entry_union_ns", "submit_to_entry_union_ns",
    "accepted_submit_to_entry_ns", "accepted_worker_enter_to_return_ns",
    "accepted_worker_return_to_step_return_ns", "accepted_step_consume_to_first_accept_ns",
    "first_accept_to_E_ns", "between_observed_step_envelopes_ns", "later_step_schedules_before_first_accept",
    "scheduled_steps", "prior_scheduled_steps", "planned_request_tokens", "accepted_tokens",
    "planned_request_prefill_rows", "planned_request_decode_rows", "planned_request_draft_tokens",
    "prior_prompt_chunks", "accepted_step_prefill_rows", "accepted_step_decode_rows",
    "prior_step_prefill_rows", "prior_step_decode_rows", "first_inflight_before",
    "accepted_inflight_before", "accepted_inflight_after",
)
HTTP_FIELDS = ("I_to_http_body_ns", "body_to_engine_handoff_ns", "engine_handoff_to_Q_ns")


def aggregate(rows, fields):
    reasons = Counter(reason for reason, _ in rows)
    observed = [row for _, row in rows if row is not None]
    return dict(chains=len(rows), observations=len(observed), missing=len(rows)-len(observed),
                outcomes=dict(reasons),
                values={key: describe([row[key] for row in observed if key in row], len(rows))
                        for key in fields})


def summarize_steps(root, folder, role, events, *, secret, expected_clock):
    events = list(events)
    chains = []
    result = summarize(root, folder, role,
                       (row for row in events if row.get("event") in (*STAGES, "anchor")),
                       secret=secret, expected_clock=expected_clock, observe_complete=chains.append)
    schedules, accepts, batches, invalid, http, counts = indexes(events, expected_clock)
    samples = []
    for chain in sorted(chains, key=lambda row: row["issue"]):
        step = step_sample(chain, schedules, accepts, batches, invalid)
        inbound = http_sample(chain, http[chain["port"], chain["external"]])
        samples.append((chain, step, inbound))
    slow = sorted(samples, key=lambda x: x[0]["client_first"]-x[0]["issue"], reverse=True)
    groups = {"all": samples, "first64": [x for x in samples if x[0]["first64"]],
              "later": [x for x in samples if not x[0]["first64"]],
              "slowest1pct": slow[:math.ceil(len(samples)/100)]}
    event_hash = hashlib.sha256()
    for row in events:
        if row.get("event") in STEP_EVENTS | HTTP_EVENTS | {"anchor"}:
            event_hash.update(json.dumps(row, sort_keys=True, separators=(",", ":")).encode() + b"\n")
    result["step_breakdown"] = {
        "cohorts": {name: {"step": aggregate([x[1] for x in rows], STEP_FIELDS),
                           "http": aggregate([x[2] for x in rows], HTTP_FIELDS)}
                    for name, rows in groups.items()},
        "event_counts": dict(counts),
        "events_sha256": event_hash.hexdigest(),
        "scope": "CPU host markers for steps on complete request chains. Batch rows are planned counts per request exposure. Worker intervals include host execution and IPC boundaries; GPU time requires a separate trace.",
        "slowest_scope": "Ceiling of 1 percent by measured C minus I among complete opening chains, ties retain issue order.",
    }
    return result
