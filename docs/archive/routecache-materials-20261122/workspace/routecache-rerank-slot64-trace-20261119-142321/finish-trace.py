import hashlib
import html
import json
from pathlib import Path
import tarfile


ROOT = Path(__file__).resolve().parent
OLD = ROOT.parent / "routecache-rerank-slot64-20261119-140248"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def save(name, value):
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2) + "\n", encoding="ascii")


def analyze_gateway():
    import compare_gateway as compare

    req = compare.req
    labels = {row["session_id"]: row for row in req.rows(ROOT / "data/labels.jsonl")}
    inputs = {row["session_id"]: row["payload"] for row in req.rows(ROOT / "data/workload.jsonl")}
    current, records = compare.analyze_arm("s64", labels, inputs)
    original_gateway = current["gateway"]
    rpc = current["gateway_timing"]["rpc"]["lookup"]["completed_elapsed_ms"]
    return {
        "requests": original_gateway["requests"], "exact_answers": original_gateway["exact_integer"],
        "errors": original_gateway["error"], "new_reuse": current["new_reuse"],
        "requests_per_s": current["aiperf_native"]["request_throughput"]["avg"],
        "ttft_native_p99_ms": current["aiperf_native"]["time_to_first_token"]["p99"],
        "bge_lookup_rpc_p99_ms": rpc["p99"], "bge_lookup_rpc_count": rpc["n"],
        "slot_log_residency_p99_ms": current["llama_slots"]["resident_ms"]["p99"],
        "slot_log_residency_n": current["llama_slots"]["resident_ms"]["n"],
        "peak_slots": current["llama_slots"]["peak_slots"],
        "approx_dispatch_to_last_response_s": (max(row["end"] for row in records) - min(row["start"] for row in records)) / 1e9,
    }


def write_small_receipt():
    coverage = load("coverage.json")
    gateway = analyze_gateway()
    save("gateway-brief.json", gateway)
    engines = load("engines-after.json")
    if len(engines) != 4 or any(engine["health"] != "ok" for engine in engines):
        raise RuntimeError("post-run health receipt is incomplete")
    summary = {
        "gateway": gateway,
        "measurement": {key: load("measurement.json")[key] for key in ("concurrency", "seconds", "arm_order", "llama_fixed", "instrumentation")},
        "qwen_post_run": {"healthy": len(engines), "budget": 2048},
        "prelaunch": {key: value for key, value in load("prelaunch-gate.json").items() if key != "gpu2_owner_pids"},
        "original_64": {"slot_residency_p99_ms": 586.071, "slots_peak": 34, "candidates": 7407},
        "coverage": coverage,
    }
    save("trace-receipt.json", summary)

    columns = ("task", "slot", "decode_ids", "enqueue_to_slot_ns", "slot_to_first_decode_ns",
               "inter_decode_gap_ns", "last_sync_to_release_ns", "batch_non_kernel_ns",
               "participating_kernel_union_ns", "pre_decode_other_kernel_union_ns",
               "residence_ns", "closure_ns", "missing")
    with (ROOT / "slow-candidates.jsonl").open(encoding="ascii") as source, \
         (ROOT / "slow-candidate-table.txt").open("w", encoding="ascii") as target:
        target.write("\t".join(columns) + "\n")
        for line in source:
            candidate = json.loads(line)
            target.write("\t".join(json.dumps(candidate.get(col), separators=(",", ":")) for col in columns) + "\n")


def prepare_seal():
    seal = (OLD / "seal.py").read_text(encoding="utf-8")
    seal = seal.replace('arms = ("s16", "s64")', 'arms = ("s64",)')
    seal = seal.replace('    "final.exit", "driver.log",', '''    "final.exit", "driver.log", "build.log", "trace.cpp", "prepare_trace.py", "analyze_trace.py",
    "finish_trace.py", "prelaunch-gate.json", "expected-pins.json", "analyze_requests.py", "compare_gateway.py",
    "trace-analysis.exit", "trace-analysis.log", "coverage.json", "slow-candidates.jsonl", "all-candidates.jsonl",
    "trace-receipt.json", "gateway-brief.json", "slow-candidate-table.txt",''')
    seal = seal.replace('".yaml", ".yml",', '".cpp", ".yaml", ".yml",')
    seal = seal.replace('"gateway-evidence.tar.gz"', '"slot64-trace-raw.tar.gz"').replace('gateway-evidence.tar.gz.sha256', 'slot64-trace-raw.tar.gz.sha256')
    seal = seal.replace('  gateway-evidence.tar.gz\\n', '  slot64-trace-raw.tar.gz\\n')
    if 'arms = ("s64",)' not in seal or '"trace-receipt.json"' not in seal:
        raise RuntimeError("raw archive allowlist was not applied")
    (ROOT / "seal.py").write_text(seal, encoding="utf-8")


def export_small_receipt():
    scan = load("credential-scan.json")
    if scan["status"] != "passed" or scan["matches"]:
        raise RuntimeError("credential scan failed")
    allowed = ("trace-receipt.json", "slow-candidate-table.txt", "slow-candidates.jsonl", "coverage.json",
               "slot64-trace-raw.tar.gz.sha256", "credential-scan.json")
    checksums = "".join(f"{sha(ROOT / name)}  {name}\n" for name in allowed)
    (ROOT / "small-SHA256SUMS.txt").write_text(checksums, encoding="ascii")
    bundle = ROOT / "routecache-slot64-trace-small-394.tar.gz"
    with tarfile.open(bundle, "w:gz") as archive:
        for name in (*allowed, "small-SHA256SUMS.txt"):
            archive.add(ROOT / name, arcname=name, recursive=False)
    (ROOT / "small-archive-sha256.txt").write_text(f"{sha(bundle)}  {bundle.name}\n", encoding="ascii")
    # Render the numeric receipt and the same table as ordinary user-visible text.
    raw = load("trace-receipt.json")
    raw["artifact_sha256"] = checksums
    raw["archive_sha256"] = (ROOT / "slot64-trace-raw.tar.gz.sha256").read_text(encoding="ascii").strip()
    table = (ROOT / "slow-candidate-table.txt").read_text(encoding="ascii")
    receipt = html.escape(json.dumps(raw, sort_keys=True, separators=(",", ":")))
    (ROOT / "receipt-view.html").write_text(
        f'<!doctype html><meta charset="utf-8"><title>64-slot trace evidence</title>'
        f'<h1>64-slot trace evidence</h1><pre id="receipt">{receipt}</pre>'
        f'<h2>Slow candidates (ns)</h2><pre id="candidates">{html.escape(table)}</pre>', encoding="ascii")
    print((ROOT / "small-archive-sha256.txt").read_text(encoding="ascii").strip())
    print((ROOT / "slot64-trace-raw.tar.gz.sha256").read_text(encoding="ascii").strip())


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["export"]:
        export_small_receipt()
    else:
        write_small_receipt()
        prepare_seal()
