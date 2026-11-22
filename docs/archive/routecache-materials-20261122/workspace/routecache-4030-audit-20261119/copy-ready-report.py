"""Summarize bounded copy-ready observations joined to first accepts by native step."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

from copy_ready_probe import EVENT, PHASES
from replay import distribution, sha256


def classify(row):
    serialized = []
    for phase in PHASES:
        fields = tuple(row.get(f"{phase}_{name}") for name in ("begin", "end", "ready"))
        if fields == (None, None, None):
            continue
        begin, end, value = fields
        if (not all(type(x) is int for x in fields) or not 0 < begin <= end <= row["at"]
                or value not in (-1, 0, 1) or serialized and serialized[-1][2] > begin):
            return "invalid_clock_or_state", {}
        serialized.append((phase, begin, end, value))
    measurements = {f"{phase}_query_wall_ms": (end - begin) / 1e6 for phase, begin, end, _ in serialized}
    states = {phase: value for phase, _, _, value in serialized}
    if states.get("entry") is None:
        return "invalid_clock_or_state", measurements
    if [v for v in states.values() if v >= 0] != sorted(v for v in states.values() if v >= 0):
        return "invalid_clock_or_state", measurements
    call, returned = (row.get(key) for key in ("result_call_at", "result_return_at"))
    if call is None or returned is None or row.get("result_succeeded") != 1:
        return "result_unobserved_or_failed", measurements
    if (type(call) is not int or type(returned) is not int or not 0 < call <= returned <= row["at"]
            or serialized[-1][0] != "result_in" or serialized[-1][2] > call):
        return "invalid_clock_or_state", measurements
    measurements["native_result_wall_ms"] = (returned - call) / 1e6
    ready_at = next((end for _, _, end, v in serialized if v == 1), None)
    if ready_at is not None:
        measurements["ready_observed_to_result_call_ms"] = (call - ready_at) / 1e6
    if row.get("next_tokens", 0) <= 0:
        label = "no_positive_refill"
    elif states.get("entry") == 1:
        label = "ready_before_scheduler_refill"
    elif states.get("entry") == 0 and states.get("execute_in") == 1:
        label = "became_ready_before_new_execute"
    elif states.get("execute_in") == 0 and states.get("execute_out") == 1:
        label = "became_ready_during_new_execute"
    elif states.get("sample_in") == 0 and states.get("sample_out") == 1:
        label = "became_ready_during_new_sampling"
    elif states.get("result_in") == 0:
        label = "copy_pending_at_result_call"
    elif ready_at is not None:
        label = "ready_with_transition_unbounded"
    else:
        label = "unknown_readiness"
    return label, measurements


def load(path):
    match = re.fullmatch(r"([DG])-engine-(1901[1-4])-(\d+)\.jsonl", path.name)
    if not match:
        raise ValueError(f"Unexpected native trace name: {path.name}")
    role, port, pid = match[1], int(match[2]), int(match[3])
    events, accepted = {}, defaultdict(set)
    anchored = False
    with path.open(encoding="utf-8") as stream:
        for ln in stream:
            record = json.loads(ln)
            if record["pid"] != pid or record["port"] != port:
                raise ValueError(f"Trace contains another process: {path.name}")
            if record["event"] == "anchor":
                if anchored:
                    raise ValueError(f"Duplicate clock anchor: {path.name}")
                anchored = True
            elif record["event"] == "step_first_accept":
                accepted[record["step"]].add(record["internal"])
            elif record["event"] == EVENT:
                if record["step"] in events:
                    raise ValueError(f"Duplicate copy observation for one native step: {path.name}")
                events[record["step"]] = record
    if not anchored:
        raise ValueError(f"Trace lacks a process clock anchor: {path.name}")
    # One scheduler step can produce a first token for several requests.
    classes, requests = Counter(), Counter()
    measurements = defaultdict(list)
    for step, row in events.items():
        label, values = classify(row)
        count = len(accepted[step])
        classes[label] += 1
        requests[label] += count
        for key, value in values.items():
            measurements[(label, key)].append(value)
    accepted_keys = sum(len(keys) for keys in accepted.values())
    covered_keys = sum(requests.values())
    budgets = {row["probe_budget"] for row in events.values()}
    if len(budgets) > 1 or any(type(b) is not int or b < len(events) for b in budgets):
        raise ValueError(f"Inconsistent sample budget: {path.name}")
    budget = next(iter(budgets), None)
    return dict(role=role, port=port, pid=pid, sha256=sha256(path), episodes=len(events),
                declared_budget=budget, reached_budget=budget == len(events),
                all_native_first_accepts=accepted_keys, joined_first_accepts=covered_keys,
                steps_by_class=dict(classes), joined_requests_by_class=dict(requests),
                timing_by_class_ms={label: {key: distribution(values) for (kind, key), values in measurements.items()
                                            if kind == label} for label in classes})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("logs", nargs="+", type=Path)
    args = cli.parse_args()
    window = [load(path) for path in args.logs]
    streams = {(w["role"], w["port"], w["pid"]) for w in window}
    if len(streams) != len(window):
        raise ValueError("Duplicate native process logs")
    absent = [(role, port) for role in "DG" for port in range(19011, 19015)
              if not any(w["role"] == role and w["port"] == port and w["episodes"] for w in window)]
    result = dict(scope="Nonblocking boundary observations. Ready-to-result is observed host slack; result wall includes more than CUDA wait.",
                  processes=window, arms_without_copy_observations=absent)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
