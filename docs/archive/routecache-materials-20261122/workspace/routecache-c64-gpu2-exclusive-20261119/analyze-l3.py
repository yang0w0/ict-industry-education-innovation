"""Compare request-matched L3 dependency timings from two completed C64 arms."""
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "routecache-aiperf-c32-c64-c128-20261119"))
import analyze_suite as audit

DEPENDENCIES = ("embedding", "vector", "rerank")
TIMINGS = ("caller_ns", "gate_wait_ns", "work_ns", "shared_wait_ns")


def l3_requests(folder):
    result = {}
    for row in audit.profiles(folder / "aiperf" / "profile_export.jsonl"):
        headers = {key.lower(): value for key, value in
                   (row.get("trace_data", {}).get("response_headers") or {}).items()}
        if headers.get("x-cache-layer") == "L3":
            assert headers["x-request-id"] and row["metadata"]["conversation_id"]
            result[row["metadata"]["conversation_id"]] = headers["x-request-id"]
    return result


def dependency_timings(folder, ids):
    observed = {}
    with (folder / "gateway.log").open(encoding="utf-8") as stream:
        for line in stream:
            if not line.startswith("{"):
                continue
            event = json.loads(line)
            request = event.get("request_id")
            if event.get("msg") == "request" and request in ids:
                assert request not in observed
                observed[request] = event.get("semantic_observation") or {}
    result = {"matched_log_rows": len(observed)}
    for layer in DEPENDENCIES:
        values = [row.get(layer) or {} for row in observed.values()]
        result[layer] = {
            key.replace("_ns", "_ms"): audit.stats(
                value[key] / 1_000_000 for value in values
                if type(value.get(key)) is int and value[key] >= 0
            )
            for key in TIMINGS
        }
    return result


def gpu2_samples(folder):
    rows = []
    for sample in audit.jsonl(folder / "timeline.jsonl"):
        for entry in sample.get("gpu", ()):
            fields = [value.strip() for value in entry.split(",")]
            if len(fields) > 10 and fields[0] == "2":
                rows.append(fields)
    return {
        key: audit.stats(int(row[column]) for row in rows if row[column].isdigit())
        for key, column in (("temperature_c", 3), ("sm_mhz", 4), ("util_gpu_pct", 6),
                            ("memory_free_mib", 10))
    }


def main():
    comparison = audit.read(HERE / "exclusive-comparison.safe.json")
    current = audit.read(HERE / "exclusive-execution.safe.json")
    historical = audit.read(ROOT / "routecache-l3-longfix-20261119" / "followup-execution.safe.json")
    directory = [
        ROOT / next(arm["folder"] for arm in historical["arms"] if arm["name"] == "guard"),
        ROOT / next(arm["folder"] for arm in current["arms"] if arm["arm"] == "G"),
    ]
    matched = [l3_requests(folder) for folder in directory]
    common = matched[0].keys() & matched[1].keys()
    assert comparison["comparison"]["quality_pass"]
    assert len(common) == comparison["historical_shared_gpu2"]["common_correct_l3_count"]
    with gzip.open(HERE / "exclusive-g-requests.safe.jsonl.gz", "rt", encoding="utf-8") as stream:
        known_correct = {row["session"] for row in map(json.loads, stream)
                         if row["correct"] and row["cohort"] == "REPEAT" and row["path"] == "L3"}
    assert common <= known_correct
    results = {"common_correct_l3": len(common), "arms": {}}
    for label, folder, requests in zip(("G4_shared", "G3_bge"), directory, matched):
        phases = dependency_timings(folder, {requests[session] for session in common})
        assert phases["matched_log_rows"] == len(common)
        results["arms"][label] = {"dependency_ms": phases, "gpu2": gpu2_samples(folder)}
    audit.save(HERE / "l3-phase-comparison.safe.json", results)
    print(f"L3 dependency phases matched for {len(common)} requests", flush=True)


if __name__ == "__main__":
    main()
