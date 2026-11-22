"""Compare the server query histogram with native request-linked vector timings."""
import argparse
import inspect
import json
from pathlib import Path
from analyze_remote import collect


def measure(arm, observer_hash):
    import re
    from collections import Counter, defaultdict
    from statistics import median

    rows = [json.loads(line) for line in (arm / "requests-audited.jsonl").open()]
    ids = {row["request_id"] for row in rows}
    start = min(row["start_ns"] for row in rows)
    end = max(row["end_ns"] for row in rows)
    snapshots = sorted((f.stat().st_mtime_ns, f) for f in (arm / "prometheus").glob("*-qdrant.prom"))
    before = max((s for s in snapshots if s[0] <= start), default=None)
    after = min((s for s in snapshots if s[0] >= end), default=None)
    if before is None or after is None:
        raise ValueError("Missing Qdrant scrapes bracketing native requests")

    def histogram(path):
        counts = Counter()
        for line in path.read_text().splitlines():
            if ('endpoint="/collections/{name}/points/query"' not in line or
                    'method="POST"' not in line or 'status="200"' not in line):
                continue
            if line.startswith("rest_responses_duration_seconds_bucket{"):
                key = "le_" + re.search(r'le="([^"]+)"', line)[1]
            elif line.startswith("rest_responses_duration_seconds_count{"):
                key = "count"
            elif line.startswith("rest_responses_duration_seconds_sum{"):
                key = "sum_seconds"
            else:
                continue
            counts[key] = float(line.rsplit(" ", 1)[1])
        return counts

    initial, final = histogram(before[1]), histogram(after[1])
    delta = {k: final[k] - initial[k] for k in initial.keys() | final.keys()}
    if not delta.get("count") or delta.get("le_+Inf") != delta["count"] or min(delta.values()) < 0:
        raise ValueError("Incomplete or reset query histogram")
    delta["mean_ms"] = 1000 * delta["sum_seconds"] / delta["count"]
    instrumented = json.loads((arm / "manifest.json").read_bytes())["gateway_sha256"] == observer_hash
    calls = defaultdict(lambda: defaultdict(list))
    for line in (arm / "gateway.log").open():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("request_id") not in ids or row.get("msg") != "request":
            continue
        v = (row.get("semantic_observation") or {}).get("vector") or {}
        if type(v.get("caller_ns")) is not int:
            continue
        group = ("retried" if v.get("refresh_retries", 0) else
                 "first_attempt_ge40ms" if v["caller_ns"] >= 40_000_000 else "first_attempt_lt40ms"
                 ) if instrumented else "retry_attribution_unavailable"
        for key in ("caller_ns", "gate_wait_ns", "shared_wait_ns", "work_ns"):
            if type(v.get(key)) is int:
                calls[group][key].append(v[key] / 1e6)
    return {"native_requests": len(rows), "before_ms": (before[0] - start) / 1e6,
            "after_ms": (after[0] - end) / 1e6, "qdrant_successful_query_histogram_delta": delta,
            "vector_observer_verified": instrumented,
            "native_vector_duration_ms": {group: {key: {"n": len(v), "median": median(v)}
                                             for key, v in fs.items()} for group, fs in calls.items()},
            "scope": "Qdrant successful HTTP query histogram and gateway observations have independent "
                     "denominators. These clocks do not identify individual server/client exchanges."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    receipt = json.loads((root / "candidate/steady-vector-observer/receipt.json").read_bytes())
    src = ("import json,sys\nfrom pathlib import Path\n" + inspect.getsource(measure)
           + "\nprint(json.dumps(measure(Path(sys.argv[1])," + repr(receipt["candidate_sha256"]) + ")))")
    data = collect(args.arm, src.encode())
    args.output.write_text(json.dumps(data, indent=2), encoding="utf-8")
    server = data["qdrant_successful_query_histogram_delta"]
    print(server["count"], server.get("le_0.005"), server["mean_ms"])
