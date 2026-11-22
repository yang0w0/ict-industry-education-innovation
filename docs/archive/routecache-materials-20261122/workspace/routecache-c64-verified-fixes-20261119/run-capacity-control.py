"""Test raising the verified hard in-flight limit for three Qwen endpoints at C64."""
from collections import Counter
import argparse
import gzip
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import run_verified_fixes as earlier

PILOT = Path(__file__).resolve().parent
ROOT = PILOT.parent
OUT = ROOT / f"{PILOT.name}-capacity"
TIMEOUT = 25
suite = earlier.suite
prior = earlier.prior


def hard_rejections(folder):
    values = []
    for snapshot in ("before", "after"):
        counts = Counter()
        for line in (folder / snapshot / "gateway.prom").read_text().splitlines():
            if line.startswith("routecache_backend_rejected_total{"):
                reason = re.search(r'reason="([^"]+)"', line).group(1)
                counts[reason] += int(float(line.rsplit(" ", 1)[1]))
        values.append(counts)
    return dict(values[1] - values[0])


def source_job(receipt, variant):
    return next(job for job in receipt["arms"] if job.get("name", job["arm"]) == variant)


def apply_limit(parent_name, control, binary):
    cfg_path = PILOT / f"{parent_name}.json"
    job = source_job(control, parent_name)
    assert suite.digest(cfg_path) == job["config_sha256"]
    limit = math.ceil(earlier.CAP / len(prior.ORIGIN_GPUS))
    cfg = suite.read(cfg_path)
    assert cfg["routing"]["max_concurrency_per_instance"] == 16 < limit
    assert cfg["routing"]["admission"]["default"]["max_waiting_requests"] == 16
    assert [e["id"] for e in cfg["models"][0]["endpoints"]] == prior.ORIGIN_IDS
    assert cfg["cache"]["l3"]["complete_lookup"]
    cfg["routing"]["max_concurrency_per_instance"] = limit
    out = OUT / "capacity.json"
    suite.save(out, cfg)
    assert subprocess.run([binary, "-config", out, "-check-config"], capture_output=True,
                          timeout=TIMEOUT).returncode == 0
    return out, limit


def run(parent_name):
    # The check reads the hard-filter counter, which is separate from atomic reserve failures.
    before = suite.read(PILOT / "tuning-execution.safe.json")
    assert before["status"] == "finished" and before["engine_identity_preserved"]
    phase = suite.read(PILOT / "tuning-comparison.safe.json")
    assert suite.digest(PILOT / "tuning-execution.safe.json") == phase["execution_sha256"]
    assert phase["arms"][parent_name]["evidence_complete"]
    original = suite.read(earlier.REFERENCE / "exclusive-execution.safe.json")
    hard = {
        "original": hard_rejections(ROOT / source_job(original, "G")["folder"]),
        **{name:hard_rejections(ROOT / source_job(before, name)["folder"]) for name in earlier.VARIANTS}
    }
    limit_reason = earlier.CONCURRENCY_REASON
    assert hard["original"][limit_reason] == 103127 and hard["wait"][limit_reason] == 106952
    assert hard[parent_name][limit_reason] > sum(hard[parent_name].values()) / 2
    assert shutil.disk_usage(ROOT).free > 1.6 * (1024 ** 3), "insufficient space for a full window"

    OUT.mkdir(mode=0o700)
    earlier.HERE = OUT
    prior.HERE = OUT
    manifest = prior.frozen_manifest()
    assert manifest == before["workload"] == original["workload"]
    binary = prior.LONG / "gateway-vector-warm-linux-amd64"
    assert suite.digest(binary) == prior.BINARY_SHA == before["binary_sha256"]
    config, limit = apply_limit(parent_name, before, binary)
    sys.path.insert(0, str(suite.SOURCE))
    import run_gateway_ab as helpers
    fixture = helpers.load(suite.SOURCE.parent / "balanced.py", "verified_capacity_fixture")
    warm = helpers.load(suite.SOURCE / "run_blend_confirm_blend0_3.py", "verified_capacity_warm").warm_semantic_dependencies
    base = fixture.base
    os.environ["AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD"] = str(original["aiperf_heartbeat_missed_threshold"])
    aip = fixture.ref / "b2048" / ".aiperf" / "bin" / "aiperf"
    assert subprocess.check_output([aip, "--version"], text=True, timeout=20).strip() == original["aiperf_version"]
    frozen_engines = suite.read(suite.SOURCE.parent / "engines-after.json")
    restore = suite.SOURCE / "gpu0-sync-rollback-receipt.safe.json"
    assert suite.digest(restore) == suite.RESTORE_SHA
    frozen_engines[0] = suite.read(restore)["after"]

    import analyze_suite as a
    a.gateway_phases = earlier.gateway_phases
    data = a.reconcile_data(list(suite.jsonl(OUT / "workload.jsonl")), list(suite.jsonl(OUT / "labels.jsonl")))
    parent_metrics = phase["arms"][parent_name]
    parent_rows = earlier.read_ledger(PILOT / f"{parent_name}-requests.safe.jsonl.gz", parent_metrics)
    old = suite.read(earlier.REFERENCE / "exclusive-comparison.safe.json")
    baseline = {arm: earlier.read_ledger(earlier.REFERENCE / f"exclusive-{arm.lower()}-requests.safe.jsonl.gz",
                                         old["arms"][arm]) for arm in ("D", "G")}
    job = {
        "name":"capacity", "arm":"G", "concurrency":earlier.CAP, "seconds":earlier.SECONDS,
        "config_sha256":suite.digest(config), "parent":parent_name, "max_concurrency_per_instance":limit,
        "started_unix":time.time(),
    }
    state = {"status":"running", "job":job, "hard_filter_delta":hard}
    receipt = OUT / "capacity-execution.safe.json"
    with base.job_lock():
        base.asset_check()
        base.guard()
        engines = base.snapshots(2048)
        assert base.stable_config(engines) == base.stable_config(frozen_engines)
        selected = dict(base.nvidia("index,uuid"))[str(prior.RERANK_GPU)]
        folder, runner = earlier.prepare_runner("capacity", fixture, helpers, warm, config, binary)
        window = folder / "G"
        job["folder"] = str(window.relative_to(ROOT))
        suite.save(receipt, state)
        base.stamp(f"VERIFIED CAPACITY {limit} parent {parent_name} C64 600s prepare")
        try:
            prior.prewarm_origins(runner)
            runner.run_arm("G")
            native = suite.read(window / "receipt.json")
            suite.validate_argv(native["command"], [runner.gateway], earlier.CAP, earlier.SECONDS, manifest)
            job["exit_code"] = native["exit_code"]
            assert job["exit_code"] == 0
            job["gpu2_compute_check"] = prior.verify_gpu2_idle(window)
            bge = suite.read(window / "reranker-cuda.json")
            assert bge["selected_gpu"] == selected and bge["offloaded_layers"] == bge["layers"] == 13
            job["bge_gpu_verified"] = prior.RERANK_GPU
            job["reserve_rejection_delta"] = dict(earlier.reserve_counts(window / "after" / "gateway.prom")
                                                  - earlier.reserve_counts(window / "before" / "gateway.prom"))
            hard["capacity"] = hard_rejections(window)
        finally:
            job["finished_unix"] = time.time()
            base.guard()
            state["loopback_ports_clean"] = True
            state["engine_identity_preserved"] = base.snapshots(2048) == engines
            suite.save(receipt, state)
            assert state["engine_identity_preserved"]

        a.CONFIG_SHA, a.BINARY_SHA = job["config_sha256"], prior.BINARY_SHA
        rows, stats = a.arm_receipt(job, data, manifest["workload_sha256"])
        assert stats["evidence_complete"]
        counters = job["gpu2_compute_check"]["token_and_request_deltas"]
        counted = sum(x["vllm:request_prefill_time_seconds_count"] for x in counters.values())
        assert counted == sum(r["origin"] for r in rows.values())
        stats["measured_origin_count"] = int(counted)
        stats["diagnosis"] = earlier.diagnose(rows, stats["ttft_ms"]["p99"], a)
        ledger = OUT / "capacity-requests.safe.jsonl.gz"
        with gzip.open(ledger, "wt", encoding="utf-8", compresslevel=4) as stream:
            for row in sorted(rows.values(), key=lambda r:r["seq"]):
                suite.write_line(stream, row)
        stats["compact_ledger_sha256"] = suite.digest(ledger)
        comparison = {
            "parent":parent_name,
            "arm":stats,
            "vs_parent":a.compare((parent_rows, parent_metrics), (rows, stats)),
            "vs_previous_direct":a.compare((baseline["D"], old["arms"]["D"]), (rows, stats)),
            "vs_previous_gateway":a.compare((baseline["G"], old["arms"]["G"]), (rows, stats)),
        }
        suite.save(OUT / "capacity-comparison.safe.json", comparison)
        earlier.archive_native(window)
    state["status"] = "finished"
    suite.save(receipt, state)
    comparison["execution_sha256"] = suite.digest(receipt)
    suite.save(OUT / "capacity-comparison.safe.json", comparison)
    print("VERIFIED_CAPACITY_COMPLETE", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--parent", required=True, choices=earlier.VARIANTS)
    run(parser.parse_args().parent)
