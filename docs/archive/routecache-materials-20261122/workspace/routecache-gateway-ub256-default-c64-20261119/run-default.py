"""One gateway-only C64 window with the installed ub256 BGE entry."""
import argparse
from collections import Counter
from contextlib import ExitStack, contextmanager
import json
from pathlib import Path
import sys
import tarfile
import time

import analyze_requests as req
import compare as timing
from rerank_probe import stage


BUDGET = 256
LABELS_SHA256 = "f5a09cfa5285ba985f403346dd634516cb66d5464da0a93f4f6fb18cc6b4514e"
LAUNCHER_SHA256 = "b4cdff4e57c6c293e3e5d9a81bac15d13e8d23544d542cf990db6aea34559adb"
AUTH_HEADERS = {"authorization", "proxy-authorization", "x-api-key", "cookie", "set-cookie"}


@contextmanager
def lease(base):
    deadline = time.monotonic() + 600
    with ExitStack() as accepted:
        announced = False
        while True:
            try:
                accepted.enter_context(base.job_lock())
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("shared benchmark lease still occupied")
                if not announced:
                    base.stamp("Waiting for the shared benchmark lease")
                    announced = True
                time.sleep(3)
        yield


def read_frozen(base, reference):
    labels_file = reference / "data/labels.jsonl"
    assert base.digest(labels_file) == LABELS_SHA256
    labels = list(req.rows(labels_file))
    assert len(labels) == 20000
    for i, label in enumerate(labels):
        assert label["sequence"] == i and label["cohort"] == ("NEW" if i % 2 == 0 else "REPEAT")
    payloads = list(req.rows(reference / "data/workload.jsonl"))
    assert [row["session_id"] for row in payloads] == [row["session_id"] for row in labels]
    return ({row["session_id"]: row for row in labels},
            {row["session_id"]: row["payload"] for row in payloads})


def observe_raw(path):
    times = []
    for name in ("profile_export_raw.jsonl", "profile_export.jsonl"):
        for row in req.rows(path / name):
            trace = row.get("trace_data") or {}
            for headers in (row.get("request_headers"), row.get("response_headers"),
                            trace.get("request_headers"), trace.get("response_headers")):
                if headers and any(key.lower() in AUTH_HEADERS and value for key, value in headers.items()):
                    raise RuntimeError("raw export contains an authentication header")
            if name.endswith("_raw.jsonl") and row["metadata"].get("benchmark_phase") == "profiling":
                times.append(row["start_perf_ns"])
    assert times
    return len(times), (max(times) - min(times)) / 1e9


def analyze(base, window, labels, inputs):
    folder = window / "G"
    req.root = window
    records, full = req.analyze("G", labels, inputs)
    native = full["native"]
    assert native["is_complete"] and native["request_count"]["avg"] == len(records)
    assert not any(full["audit"].values()) and full["gateway_phases"]["ALL"]["n"] == len(records)
    started, issue_span = observe_raw(folder / "aiperf")
    assert started == len(records)
    assert sorted(row["sequence"] for row in records) == list(range(len(records)))
    assert len({row["session_id"] for row in records}) == len(records) < len(labels)
    assert full["peak"] == 64 and 59 <= issue_span <= 60.2
    stages = timing.gateway_timing(folder, records)
    rpc = stages["rpc"]["lookup"]
    attempts = list(req.rows(folder / "rpc-lookup.jsonl"))
    assert len(attempts) == rpc["rpc_attempts"]
    nodes = {}
    for n in range(4):
        gpu = f"gpu{n}"
        expected = sum(row["origin"] and row["backend"] == gpu for row in records)
        successful = sum(row["success"] and row["origin"] and row["backend"] == gpu for row in records)
        engine = full["nodes"][gpu]
        prefill = int(req.total(full["counter_deltas"][gpu], "vllm:request_prefill_time_seconds_count"))
        nodes[gpu] = {"gateway_origin_requests": expected, "gateway_successful_origins": successful,
                      "vllm_finished": int(engine["success"]), "vllm_prefill_samples": prefill,
                      "counts_match": expected == successful == engine["success"] == prefill}
    assert sum(node["gateway_origin_requests"] for node in nodes.values()) == sum(row["origin"] for row in records)
    origin = [row for row in records if row["origin"] and row["success"]]
    good = [row for row in records if row["success"] and row["exact_integer"]]
    repeats = [row for row in records if row["cohort"] == "REPEAT"]
    l3 = [row for row in repeats if row["path"] == "L3"]
    seeds = req.load(folder / "seeds.json")
    assert len(seeds) == 4
    fields = ("session_id", "sequence", "cohort", "path", "origin", "backend", "success", "exact_integer",
              "cached", "start", "end", "ttft_ms", "tpot_ms", "output_tokens", "semantic_timing")
    with (folder / "requests-analysis.jsonl").open("x", encoding="utf-8") as output:
        for row in sorted(records, key=lambda item: item["sequence"]):
            output.write(json.dumps({key: row[key] for key in fields}, separators=(",", ":")) + "\n")
    return {"scope": "one gateway-only AIPerf C64 60-second window with the installed ub256 entry",
            "concurrency": 64, "configured_issue_seconds": 60,
            "monotonic_first_to_last_issue_s": issue_span, "native_duration_with_drain_s": native["benchmark_duration"]["avg"],
            "native_throughput_with_drain": native["request_throughput"]["avg"], "peak_in_flight": full["peak"],
            "seed_warmup": len(seeds), "first_pass_count": len(records),
            "cohorts": dict(Counter(row["cohort"] for row in records)),
            "exact_correct": len(good), "success": len(records) - full["groups"]["ALL"]["error"],
            "request_failures": full["groups"]["ALL"]["error"], "request_cancels": full["cancelled"],
            "repeat_l3_hits": len(l3), "repeat_l3_correct_hits": sum(row["exact_integer"] and row["success"] for row in l3),
            "new_false_reuse": sum(row["cached"] and row["cohort"] == "NEW" for row in records),
            "l3_timeouts": stages["timeouts"], "l3_lookup_ms": stages["l3_lookup_ms_integer_log"],
            "ttft_ms": full["groups"]["ALL"]["ttft_ms"],
            "origin_tpot_ms": req.stats(row["tpot_ms"] for row in origin),
            "rerank_completed_rpc_ms": rpc["completed_elapsed_ms"],
            "rerank_all_terminal_rpc_ms": req.stats(row["elapsed_ns"] / 1e6 for row in attempts),
            "rerank_status": rpc["statuses"], "origin_nodes": nodes,
            "rerank_context": req.load(folder / "reranker-slot-proof.json")["running_context"],
            "cuda": req.load(folder / "reranker-cuda.json"),
            "default_launcher": req.load(folder / "default-bge-entry.json"),
            "assets": base.asset_check() | {"labels": LABELS_SHA256}}


def seal(out, window):
    folder = window / "G"
    names = ["comparison.json", "engines-before.json", "engines-after.json"]
    runs = ["requests-analysis.jsonl", "rpc-lookup.jsonl", "default-bge-entry.json", "receipt.json",
            "reranker-slot-proof.json", "reranker-cuda.json", "seeds.json", "seed-points.json",
            "gateway-smoke.json"]
    names += [str((folder / name).relative_to(out)) for name in runs]
    for directory in ("before", "after"):
        names += [str((folder / directory / f"gpu{i}.prom").relative_to(out)) for i in range(4)]
    names += [str(p.relative_to(out)) for p in sorted((folder/"aiperf").rglob("*"))
              if p.is_file() and not p.is_symlink()]
    with tarfile.open(out/"AIPerf-evidence.tar.gz", "x:gz") as bundle:
        for name in names:
            bundle.add(out/name, arcname=name, recursive=False)


def execute(reference, out):
    if out.parent != reference.parent:
        raise ValueError("measurement directory must be a sibling of the reference")
    sys.path.insert(0, str(reference))
    import common as base

    with lease(base):
        base.guard()
        base.asset_check()
        launcher = reference.parent/"routecache-gpu-rerank"/"start_bge.py"
        assert base.digest(launcher) == LAUNCHER_SHA256
        baseline = base.snapshots(2048)
        out.mkdir(mode=0o700)
        base.save(out/"engines-before.json", baseline)
        config = base.read(reference/"data/gateway.json")
        l3 = config["cache"]["l3"]
        assert l3["rerank_candidates"] == 2 and l3["max_concurrent_queries"] == 16
        assert (l3["score"]["threshold"], l3["score"]["margin"]) == (0.92, 0.08)
        config["metrics"].setdefault("latency_phases", {})["enabled"] = True
        base.save(out/"gateway.json", config)
        labels, inputs = read_frozen(base, reference)
        window, runner = stage(out, reference, base, BUDGET)
        base.stamp("START one gateway-only C64 60-second window")
        try:
            runner.run_arm("G")
        finally:
            base.guard()
            after = base.snapshots(2048)
            assert baseline == after
            base.save(out/"engines-after.json", after)
            base.stamp("Trial sidecars exited and all four original 2048 origins are healthy and idle")
        results = analyze(base, window, labels, inputs)
        for n, engine in enumerate(after):
            results["origin_nodes"][f"gpu{n}"].update(
                api_pid=engine["api_pid"], engine_pid=engine["engine_pid"], health=engine["health"])
        results["same_vllm_processes"] = True
        results["sidecars_cleaned_up"] = True
        base.save(out/"comparison.json", results)
        seal(out, window)
        base.stamp("SHORT_TEST_FINISHED")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("reference", type=Path)
    args.add_argument("out", type=Path)
    parsed = args.parse_args()
    execute(parsed.reference.resolve(strict=True), parsed.out.resolve())
