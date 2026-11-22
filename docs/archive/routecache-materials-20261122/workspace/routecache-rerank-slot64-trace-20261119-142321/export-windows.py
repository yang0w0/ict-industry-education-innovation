import hashlib
import json
from pathlib import Path
import sys
import tarfile


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main(full, lite):
    lv5, lv3 = (load(lite / f"lv{level}-summary.json") for level in (5, 3))
    a, b = (load(root / "measurement.json") for root in (full, lite))
    keys = ("gateway_assets_sha256", "engine_config_sha256", "original_gateway_config_sha256",
            "llama_fixed", "qwen_max_num_batched_tokens", "go_l3_max_concurrent_queries",
            "embedding", "host_model", "gpu2_reranker", "concurrency", "seconds", "arm_order")
    if any(a[key] != b[key] for key in keys) or sha(full / "trace.so") != sha(lite / "trace.so"):
        raise RuntimeError("the two diagnostic windows have different pins")
    if [lv5["instrumentation"]["logger_verbosity"], lv3["instrumentation"]["logger_verbosity"]] != [5, 3]:
        raise RuntimeError("logger levels do not agree with the trial arms")
    if lv3["queue_events_in_cut"] is not None or lv3["coverage"]["candidates_with_closed_enqueue"]:
        raise RuntimeError("low-overhead queue events were unexpectedly enabled")
    result = {
        "lv5_debug_trace": lv5, "lv3_slot_trace": lv3,
        "verified_matching_pins": {key: a[key] for key in keys},
        "probe_sha256": sha(lite / "trace.so"),
        "full_archive": {
            "bytes": (full / "slot64-trace-raw.tar.gz").stat().st_size,
            "sha256": (full / "slot64-trace-raw.tar.gz.sha256").read_text(encoding="ascii").split()[0],
            "credential_scan": load(full / "credential-scan.json")["status"],
        },
        "raw_trace_sha256": {"lv5": lv5["coverage"]["raw_trace_sha256"], "lv3": lv3["coverage"]["raw_trace_sha256"]},
    }
    path = lite / "comparison-64-traces.json"
    path.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="ascii")

    sources = {path.name: path, "slow-candidates-lv3.jsonl": lite / "slow-candidates.jsonl",
               "slow-candidate-table-lv3.txt": lite / "slow-candidate-table.txt",
               "coverage-lv3.json": lite / "coverage.json"}
    checks = lite / "paired-SHA256SUMS.txt"
    checks.write_text("".join(f"{sha(value)}  {key}\n" for key, value in sources.items()), encoding="ascii")
    bundle = lite / "routecache-slot64-two-traces-394.tar.gz"
    with tarfile.open(bundle, "w:gz") as archive:
        for name, source in (*sources.items(), (checks.name, checks)):
            archive.add(source, arcname=name, recursive=False)
    (lite / "paired-archive-sha256.txt").write_text(f"{sha(bundle)}  {bundle.name}\n", encoding="ascii")
    print((lite / "paired-archive-sha256.txt").read_text(encoding="ascii").strip())


if __name__ == "__main__":
    main(*(Path(arg).resolve() for arg in sys.argv[1:]))
