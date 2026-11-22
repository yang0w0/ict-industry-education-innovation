"""Re-test the measured wait-gate and rerank deadlines, one change per arm."""
from collections import Counter
import gzip
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REFERENCE = ROOT / "routecache-c64-gpu2-exclusive-20261119"
sys.path.insert(0, str(REFERENCE))
import run_gpu2_exclusive as prior

suite = prior.suite
CAP, SECONDS = prior.CAP, prior.SECONDS
VARIANTS = ("wait", "wait-rerank")
WAIT_REASON = "实例等待队列已达上限"
CONCURRENCY_REASON = "已达并发上限"
NATIVE_EXPORTS = ("profile_export_raw.jsonl", "profile_export.jsonl")


def prepare(binary, reference):
    cfg = suite.read(REFERENCE / "c64-gpu2-exclusive.json")
    assert suite.digest(REFERENCE / "c64-gpu2-exclusive.json") == reference["config_sha256"]
    diagnosis = suite.read(REFERENCE / "raw-tail-diagnosis.safe.json")
    distribution = suite.read(REFERENCE / "rerank-success-distribution.safe.json")
    rejections = diagnosis["reserve_rejection_delta"]
    assert rejections[WAIT_REASON] == 6338 and rejections[CONCURRENCY_REASON] == 212
    assert diagnosis["full_slowest_origin"]["dependency_duration_ms"]["rerank"]["status"]["deadline"] == 518
    timeout = math.ceil(distribution["duration_ms"]["p99"] / 10) * 10
    assert timeout == distribution["empirical_p99_rounded_up_ms"]
    assert [e["id"] for e in cfg["models"][0]["endpoints"]] == prior.ORIGIN_IDS
    assert cfg["cache"]["l3"]["complete_lookup"]
    assert cfg["cache"]["l3"]["reranker"]["timeout_ms"] == 1000 and 0 < timeout < 1000
    routing = cfg["routing"]
    assert routing["admission"]["default"]["max_waiting_requests"] == 9
    assert routing["max_concurrency_per_instance"] == 16
    routing["admission"]["default"]["max_waiting_requests"] = routing["max_concurrency_per_instance"]
    configs = {}
    for variant in VARIANTS:
        if variant == "wait-rerank":
            cfg["cache"]["l3"]["reranker"]["timeout_ms"] = timeout
        path = HERE / f"{variant}.json"
        assert not path.exists()
        suite.save(path, cfg)
        check = subprocess.run([binary, "-config", path, "-check-config"], capture_output=True, timeout=25)
        assert check.returncode == 0, f"{variant}: gateway rejected config"
        configs[variant] = path
    return configs, timeout


def reserve_counts(file):
    result = Counter()
    for line in file.read_text().splitlines():
        if line.startswith("routecache_admission_reserve_rejected_total{"):
            reason = re.search(r'reason="([^"]+)"', line).group(1)
            result[reason] += int(float(line.rsplit(" ", 1)[1]))
    return result


def prepare_runner(variant, fixture, helpers, warm, config, binary):
    work = HERE / f"{HERE.name}-{variant}"
    work.mkdir(mode=0o700)
    for data in ("workload.jsonl", "labels.jsonl"):
        (work / data).symlink_to((HERE / data).resolve(strict=True))
    suite.HERE = work
    suite.BINARY_SHA, suite.CONFIG_SHA = prior.BINARY_SHA, suite.digest(config)
    return suite.setup_gateway(fixture, helpers, warm, CAP, SECONDS, config, binary)


def archive_native(window):
    # Preserve current trial exports losslessly before making space for the next arm.
    for name in NATIVE_EXPORTS:
        source = window / "aiperf" / name
        subprocess.run(["gzip", "-1", "--", source], check=True, timeout=90)


def run():
    prior.HERE = HERE
    manifest = prior.frozen_manifest()
    reference = suite.read(REFERENCE / "exclusive-execution.safe.json")
    assert reference["status"] == "finished" and reference["workload"] == manifest
    binary = prior.LONG / "gateway-vector-warm-linux-amd64"
    assert suite.digest(binary) == prior.BINARY_SHA == reference["binary_sha256"]
    configs, timeout = prepare(binary, reference)
    sys.path.insert(0, str(suite.SOURCE))
    import run_gateway_ab as helpers
    fixture = helpers.load(suite.SOURCE.parent / "balanced.py", "verified_c64_fixture")
    warm = helpers.load(suite.SOURCE / "run_blend_confirm_blend0_3.py", "verified_c64_warm").warm_semantic_dependencies
    base = fixture.base
    os.environ["AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD"] = str(reference["aiperf_heartbeat_missed_threshold"])
    aip = fixture.ref / "b2048" / ".aiperf" / "bin" / "aiperf"
    assert subprocess.check_output([aip, "--version"], text=True, timeout=20).strip() == reference["aiperf_version"]
    frozen_engines = suite.read(suite.SOURCE.parent / "engines-after.json")
    restore = suite.SOURCE / "gpu0-sync-rollback-receipt.safe.json"
    assert suite.digest(restore) == suite.RESTORE_SHA
    frozen_engines[0] = suite.read(restore)["after"]

    import analyze_suite as a
    a.gateway_phases = gateway_phases
    data = a.reconcile_data(list(suite.jsonl(HERE / "workload.jsonl")), list(suite.jsonl(HERE / "labels.jsonl")))
    previous = suite.read(REFERENCE / "exclusive-comparison.safe.json")
    comparison = {
        "reference_previous_windows": True,
        "reference": previous["comparison"],
        "arms": {},
        "comparisons": {},
    }
    anchor_rows = {arm: read_ledger(REFERENCE / f"exclusive-{arm.lower()}-requests.safe.jsonl.gz",
                                   previous["arms"][arm]) for arm in ("D", "G")}
    state = {
        "status": "running", "started_unix": time.time(), "workload": manifest,
        "binary_sha256": prior.BINARY_SHA, "aiperf_version": reference["aiperf_version"],
        "timeout_ms": timeout, "origin_gpus": prior.ORIGIN_GPUS, "rerank_gpu": prior.RERANK_GPU,
        "reference_config_sha256": reference["config_sha256"],
        "reference_receipt_sha256": suite.digest(REFERENCE / "exclusive-execution.safe.json"),
        "arms": [],
    }
    receipt = HERE / "tuning-execution.safe.json"
    result_path = HERE / "tuning-comparison.safe.json"
    assert not receipt.exists()
    with base.job_lock():
        base.asset_check()
        base.guard()
        engines = base.snapshots(2048)
        assert base.stable_config(engines) == base.stable_config(frozen_engines)
        device = dict(base.nvidia("index,uuid"))[str(prior.RERANK_GPU)]
        for variant in VARIANTS:
            assert shutil.disk_usage(ROOT).free > 1.6 * (1024 ** 3), "insufficient disk space for a full window"
            assert base.snapshots(2048) == engines
            base.guard()
            job = {"name": variant, "arm": "G", "concurrency": CAP, "seconds": SECONDS,
                   "started_unix": time.time(), "config_sha256": suite.digest(configs[variant])}
            state["arms"].append(job)
            suite.save(receipt, state)
            base.stamp(f"C64 verified fixes {variant} {SECONDS}s prepare")
            try:
                folder, runner = prepare_runner(variant, fixture, helpers, warm, configs[variant], binary)
                window = folder / "G"
                job["folder"] = str(window.relative_to(ROOT))
                suite.save(receipt, state)
                prior.prewarm_origins(runner)
                runner.run_arm("G")
                native = suite.read(window / "receipt.json")
                suite.validate_argv(native["command"], [runner.gateway], CAP, SECONDS, manifest)
                job["exit_code"] = native["exit_code"]
                assert job["exit_code"] == 0
                job["gpu2_compute_check"] = prior.verify_gpu2_idle(window)
                proof = suite.read(window / "reranker-cuda.json")
                assert proof["selected_gpu"] == device and proof["offloaded_layers"] == proof["layers"] == 13
                job["bge_gpu_verified"] = prior.RERANK_GPU
                job["reserve_rejection_delta"] = dict(reserve_counts(window / "after" / "gateway.prom")
                                                     - reserve_counts(window / "before" / "gateway.prom"))
            finally:
                job["finished_unix"] = time.time()
                base.guard()
                state["loopback_ports_clean"] = True
                state["engine_identity_preserved"] = base.snapshots(2048) == engines
                suite.save(receipt, state)
                assert state["engine_identity_preserved"]

            a.CONFIG_SHA, a.BINARY_SHA = job["config_sha256"], prior.BINARY_SHA
            rows, metrics = a.arm_receipt(job, data, manifest["workload_sha256"])
            assert metrics["evidence_complete"]
            counted = sum(x["vllm:request_prefill_time_seconds_count"]
                          for x in job["gpu2_compute_check"]["token_and_request_deltas"].values())
            assert counted == sum(r["origin"] for r in rows.values())
            metrics["measured_origin_count"] = int(counted)
            metrics["diagnosis"] = diagnose(rows, metrics["ttft_ms"]["p99"], a)
            ledger = HERE / f"{variant}-requests.safe.jsonl.gz"
            with gzip.open(ledger, "wt", encoding="utf-8", compresslevel=4) as stream:
                for row in sorted(rows.values(), key=lambda x: x["seq"]):
                    suite.write_line(stream, row)
            metrics["compact_ledger_sha256"] = suite.digest(ledger)
            comparison["arms"][variant] = metrics
            comparison["comparisons"][variant] = {
                "vs_previous_direct": a.compare((anchor_rows["D"], previous["arms"]["D"]), (rows, metrics)),
                "vs_previous_gateway": a.compare((anchor_rows["G"], previous["arms"]["G"]), (rows, metrics)),
            }
            if variant == "wait":
                wait = (rows, metrics)
            else:
                comparison["wait_vs_wait_rerank"] = a.compare(wait, (rows, metrics))
            suite.save(result_path, comparison)
            print(variant, "valid measurement", metrics["started"], "requests", flush=True)
            archive_native(window)
    state["status"] = "finished"
    state["finished_unix"] = time.time()
    suite.save(receipt, state)
    comparison["execution_sha256"] = suite.digest(receipt)
    suite.save(result_path, comparison)
    print("VERIFIED_FIXES_COMPLETE", flush=True)


def read_ledger(path, stats):
    assert suite.digest(path) == stats["compact_ledger_sha256"]
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return {row["session"]: row for row in map(json.loads, stream)}


def gateway_phases(path):
    output = {}
    fields = ("semantic_query_ms", "queue_wait_ms", "gateway_dispatch_started_elapsed_ms",
              "upstream_first_visible_ttft_ms", "semantic_reason", "semantic_timeout")
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.startswith("{"):
                continue
            log = json.loads(line)
            if log.get("msg") != "request" or not log.get("request_id"):
                continue
            phases = {k:log.get(k) for k in fields}
            stage = (log.get("semantic_observation") or {}).get("rerank") or {}
            phases["rerank_status"] = stage.get("status")
            work = stage.get("work_ns")
            phases["rerank_rpc_ms"] = work / 1e6 if type(work) is int else None
            output[log["request_id"]] = phases
    return output


def diagnose(rows, cutoff, a):
    missed = [r for r in rows.values() if r["origin"]]
    slow = [r for r in missed if r["ttft_ms"] >= cutoff]
    first_38k = [r for r in missed if r["seq"] < 38111]
    hits = [r for r in rows.values() if r["path"] == "L3" and r["correct"]]
    assert all(r.get("semantic_query_ms") is not None for r in missed + hits)
    return {
        "origin_with_queue": sum((r.get("queue_wait_ms") or 0) > 0 for r in missed),
        "first_38111_origin": len(first_38k),
        "first_38111_origin_with_queue": sum((r.get("queue_wait_ms") or 0) > 0 for r in first_38k),
        "positive_queue_ms": a.stats(r["queue_wait_ms"] for r in missed if (r.get("queue_wait_ms") or 0) > 0),
        "total_rerank_deadline": sum(r.get("rerank_status") == "deadline" for r in missed),
        "slow_origin_n": len(slow),
        "slow_origin_rerank_deadline": sum(r.get("rerank_status") == "deadline" for r in slow),
        "slow_origin_rerank_rpc_ms": a.stats(r.get("rerank_rpc_ms") for r in slow),
        "slow_origin_semantic_query_ms": a.stats(r.get("semantic_query_ms") for r in slow),
        "correct_l3_ttft_ms": a.stats(r["ttft_ms"] for r in hits),
        "correct_l3_rerank_rpc_ms": a.stats(r.get("rerank_rpc_ms") for r in hits),
    }


if __name__ == "__main__":
    run()
