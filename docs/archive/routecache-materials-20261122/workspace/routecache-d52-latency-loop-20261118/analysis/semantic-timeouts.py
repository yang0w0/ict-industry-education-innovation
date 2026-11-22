"""Locate the longest recorded L3 caller interval on each timed-out native request."""
import argparse
import inspect
import json
from pathlib import Path
from analyze_remote import collect


def audit(root):
    from collections import Counter, defaultdict
    from statistics import median

    reports = {}
    for path in sorted(root.glob("C*-r*-result.json")):
        arm = root / (path.name.removesuffix("-result.json") + "-G")
        rows = [json.loads(line) for line in (arm / "requests-audited.jsonl").open()]
        ids = {r["request_id"] for r in rows if r["ok"]}
        matched = set()
        longest, near_total = Counter(), Counter()
        durations = defaultdict(list)
        timed = 0
        with (arm / "gateway.log").open() as source:
            for line in source:
                try:
                    evt = json.loads(line)
                except ValueError:
                    continue
                rid = evt.get("request_id")
                if evt.get("msg") != "request" or rid not in ids:
                    continue
                if rid in matched:
                    raise ValueError("Duplicate native gateway request")
                matched.add(rid)
                if evt.get("semantic_reason") != "timeout":
                    continue
                timed += 1
                obs = evt.get("semantic_observation") or {}
                total = (evt.get("phase_segments") or {}).get("cache_semantic_ms")
                if total is not None:
                    durations["cache_semantic_ms"].append(total)
                calls = {}
                for name, field in (("admission", "wait_ns"), ("embedding", "caller_ns"),
                                    ("vector", "caller_ns"), ("rerank", "caller_ns")):
                    interval = (obs.get(name) or {}).get(field)
                    if type(interval) not in (int, float):
                        continue
                    if interval < 0:
                        raise ValueError("Negative L3 callback interval")
                    calls[name] = interval / 1e6
                    durations[name].append(calls[name])
                    if total is not None and total > 0 and calls[name] >= .9 * total:
                        near_total[name] += 1
                if not calls:
                    longest["unmeasured"] += 1
                else:
                    winners = [k for k, v in calls.items() if v == max(calls.values())]
                    longest[winners[0] if len(winners) == 1 else "tie"] += 1
        if matched != ids or sum(longest.values()) != timed:
            raise ValueError("Incomplete timeout accounting")
        reports[arm.name] = {"successful_requests": len(ids), "timed_out_lookups": timed,
            "longest_recorded_call": dict(longest), "at_least_90pct_of_semantic_time": dict(near_total),
            "durations_ms": {k: {"n": len(v), "median": median(v), "max": max(v)} for k,v in durations.items()}}
    return reports


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("remote_job")
    p.add_argument("output", type=Path)
    args = p.parse_args()
    code = "import json,sys\nfrom pathlib import Path\n" + inspect.getsource(audit)
    windows = collect(args.remote_job, (code + "\nprint(json.dumps(audit(Path(sys.argv[1]))))").encode())
    result = {"windows": windows, "scope": "Every successful native G request is joined. Measures caller "
              "intervals only. A long callback may include shared waiting or service. Unrecorded stages remain unknown."}
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    for key, v in windows.items():
        print(key, v["timed_out_lookups"], v["longest_recorded_call"], v["at_least_90pct_of_semantic_time"])
