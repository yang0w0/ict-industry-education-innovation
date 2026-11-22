"""Measure time when in-progress output on a GPU could fit one 32-slot replica."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys


def profile(rows, physical):
    first_start = min(row["start_ns"] for row in rows)
    end = first_start + 60_000_000_000
    events = defaultdict(Counter)
    usable = 0
    for row in rows:
        if not (row["ok"] and row["origin"] and row["ttft_ms"] is not None):
            continue
        node = row["backend"]
        if node not in physical:
            raise ValueError("unmapped origin endpoint")
        start = row["start_ns"] + round(row["ttft_ms"] * 1e6)
        stop = min(end, row["end_ns"])
        if stop > start:
            events[start][node] += 1
            events[stop][node] -= 1
            usable += 1
    events[end]
    nodes = defaultdict(list)
    for node, gpu in physical.items():
        nodes[gpu].append(node)
    by_gpu = {gpu: Counter() for gpu in nodes}
    active = Counter()
    previous = first_start
    for tick, delta in sorted(events.items()):
        elapsed = tick - previous
        for gpu, pair in nodes.items():
            a, b = (active[node] for node in pair)
            total = a + b
            group = ("idle" if not total else "over_32" if total > 32 else
                     "both_active_fit_32" if a and b else "one_active_fit_32")
            by_gpu[gpu][group] += elapsed
            by_gpu[gpu]["active_decode_request_ns"] += total * elapsed
        active.update(delta)
        if any(x < 0 for x in active.values()):
            raise ValueError("negative active decode count")
        previous = tick
    if any(active.values()):
        raise ValueError("undrained clipped intervals")
    window = end - first_start
    result = {}
    for gpu, counts in by_gpu.items():
        fields = ("idle", "one_active_fit_32", "both_active_fit_32", "over_32")
        assert sum(counts[field] for field in fields) == window
        result[gpu] = {field + "_pct": round(100 * counts[field] / window, 3) for field in fields}
        result[gpu]["mean_client_visible_decodes"] = round(counts["active_decode_request_ns"] / window, 3)
    return {"input_requests": len(rows), "intervals_intersecting_issue_period": usable,
            "first_issue_seconds": 60, "physical_gpus": result,
            "scope": "Client-visible output intervals only. Prefill, admission, GPU kernel activity and hypothetical routing outcomes are unobserved."}


def main():
    from analyze_remote import collect
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("window")
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    here = Path(__file__).resolve().parent
    receipt = here.parents[1] / "routecache-d52-tpot-sampling-20261118/services-ready.json"
    groups = json.loads(receipt.read_bytes())["groups"]
    reader = (here / "stage_breakdown.py").read_text(encoding="utf-8").split('if __name__ == "__main__":')[0]
    own = Path(__file__).read_text(encoding="utf-8").split("def main():")[0]
    expr = "rows, missing = clients(Path(sys.argv[1]))\nassert not missing\n"
    expr += "print(json.dumps(profile(rows, " + repr(groups) + ")))"
    result = collect(a.window, ("\n".join([reader, own, expr])).encode())
    a.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["physical_gpus"]))


if __name__ == "__main__":
    main()
