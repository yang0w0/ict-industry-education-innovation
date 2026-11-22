"""Measure how many opening origins must meet their own first-token budget."""
import argparse
import inspect
import json
from pathlib import Path
from analyze_remote import collect


def measure(root):
    def read(path):
        return json.loads(path.read_bytes())

    results = {}
    for pair_file in sorted(root.glob("C*-r*-result.json")):
        pair = read(pair_file)
        arm = root / (pair_file.name.removesuffix("-result.json") + "-G")
        with (arm / "requests-audited.jsonl").open() as stream:
            attempts = [json.loads(line) for line in stream]
        rows = [row for row in attempts if row["ok"]]
        if len(rows) != len(attempts):
            raise ValueError("Opening accounting requires complete successful gateway evidence")
        first_end = min(row["end_ns"] for row in rows)
        opening = [row for row in rows if row["start_ns"] < first_end]
        if len(opening) != pair["concurrency"]:
            raise ValueError("Opening does not equal native concurrency")
        origin = {row["request_id"]: row for row in opening
                  if row["cache_status"] not in ("HIT", "MERGED")}
        if len(origin) != len(opening):
            raise ValueError("Opening contains reuse or duplicate origins")

        budget = .60 * pair["D"]["ttft_p99_ms"]
        n = len(rows)
        allowed = n - 1 - ((n - 1) * 99 // 100)
        dispatch = {}
        with (arm / "gateway.log").open() as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                rid = event.get("request_id")
                if rid not in origin or event.get("msg") != "request":
                    continue
                if rid in dispatch:
                    raise ValueError("Duplicate opening gateway record")
                stamp = event["handler_enter_unix_ns"] + event["upstream_attempt_dispatch_elapsed_ns"]
                row = origin[rid]
                if not row["start_ns"] <= stamp <= row["end_ns"]:
                    raise ValueError("Gateway dispatch is outside the measured request")
                dispatch[rid] = (stamp - row["start_ns"]) / 1e6
        if dispatch.keys() != origin.keys():
            raise ValueError("Missing opening gateway dispatch")
        ready = sum(value <= budget for value in dispatch.values())
        visible = sum(row["ttft_ms"] <= budget for row in opening)
        if any(row["ttft_ms"] <= budget < dispatch[rid] for rid, row in origin.items()):
            raise ValueError("On-time client content precedes late upstream dispatch")
        minimum = max(0, len(opening) - allowed)
        latest_deadline = max(row["start_ns"] for row in opening) + budget * 1e6
        results[arm.name] = {
            "successful": n, "opening_origins": len(opening), "budget_ms": budget,
            "whole_window_max_possible_over_budget": allowed,
            "opening_minimum_on_time_if_later_all_pass": minimum,
            "dispatched_by_own_deadline": ready, "visible_by_own_deadline": visible,
            "on_time_dispatch_late_visible": ready - visible,
            "minimum_additional_on_time_dispatches": max(0, minimum - ready),
            "minimum_additional_on_time_first_tokens": max(0, minimum - visible),
            "opening_terminals_by_latest_opening_deadline": sum(row["end_ns"] <= latest_deadline for row in opening),
            "earliest_client_terminal_ms": (first_end - min(row["start_ns"] for row in opening)) / 1e6,
        }
    if not results:
        raise ValueError("No completed paired windows")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("remote_job")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    script = "import sys,json\nfrom pathlib import Path\n" + inspect.getsource(measure)
    evidence = collect(args.remote_job, (script + "\nprint(json.dumps(measure(Path(sys.argv[1]))))").encode())
    result = {"windows": evidence, "scope": "Same-trace native opening, budget per request. The P99 count bound is necessary but interpolated P99 can require more. Client terminal timestamps do not mark exact scheduler slot release."}
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    for name, observed in evidence.items():
        print(name, observed["dispatched_by_own_deadline"], observed["visible_by_own_deadline"], observed["opening_minimum_on_time_if_later_all_pass"])
