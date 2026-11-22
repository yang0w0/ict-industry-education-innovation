"""Run the GPU2 BGE isolation check at C64 for 600 seconds per arm."""
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LONG = ROOT / "routecache-l3-longfix-20261119"
ORIGINAL = ROOT / "routecache-aiperf-c32-c64-c128-20261119"
sys.path.insert(0, str(ORIGINAL))
import run_suite_v2 as suite

CAP, SECONDS = 64, 600
RERANK_GPU = 2
ORIGIN_GPUS = (0, 1, 3)
ORIGIN_IDS = [f"gpu{i}" for i in ORIGIN_GPUS]
CONTROL_CONFIG_SHA = "27a3ae74349ad2c75982e05b34706696cee1f566d43329006a17ea4745caa161"
BINARY_SHA = "ab2459250dc9bfb95dfc3194a108d120f876e77c43b89bcb22c3166b8d889c38"
HEARTBEAT = "24"
COUNTERS = ("vllm:prompt_tokens_total", "vllm:generation_tokens_total",
            "vllm:request_prefill_time_seconds_count", "vllm:request_success_total")
GAUGES = ("vllm:num_requests_running", "vllm:num_requests_waiting")


def frozen_manifest():
    manifest = suite.read(ORIGINAL / "workload.safe.json")
    previous = suite.read(LONG / "followup-execution.safe.json")
    assert previous["workload"] == manifest and manifest["rows"] == suite.SIZE
    for key in ("labels", "workload"):
        source = (ORIGINAL / f"{key}.jsonl").resolve(strict=True)
        assert suite.digest(source) == manifest[f"{key}_sha256"]
        target = HERE / source.name
        if not target.exists():
            target.symlink_to(source)
        assert target.resolve() == source
    return manifest


def prepare_config(binary):
    source = LONG / "stage1-headroom.json"
    assert suite.digest(source) == CONTROL_CONFIG_SHA
    cfg = suite.read(source)
    assert len(cfg["models"]) == 1 and cfg["cache"]["l3"]["complete_lookup"]
    endpts = cfg["models"][0]["endpoints"]
    assert [e["id"] for e in endpts] == [f"gpu{i}" for i in range(4)]
    cfg["models"][0]["endpoints"] = [e for e in endpts if e["id"] in ORIGIN_IDS]
    output = HERE / "c64-gpu2-exclusive.json"
    assert not output.exists()
    suite.save(output, cfg)
    check = subprocess.run([binary, "-config", output, "-check-config"], capture_output=True, timeout=25)
    assert check.returncode == 0, "3-origin gateway configuration failed its check"
    return output


def configure_direct(fixture, helpers, manifest):
    folder, runner = suite.setup_direct(helpers.load, fixture, CAP, SECONDS, manifest)
    entry = folder / "run.py"
    source = suite.replace_once(entry.read_text(encoding="utf-8"),
                               "        targets=urls if direct else [gateway]",
                               f"        targets=[urls[i] for i in {ORIGIN_GPUS!r}] if direct else [gateway]")
    entry.write_text(source, encoding="utf-8")
    exec(compile(source, str(entry), "exec"), runner.__dict__)
    runner.validate_direct_command = lambda argv: suite.validate_argv(
        argv, [runner.urls[i] for i in ORIGIN_GPUS], CAP, SECONDS, manifest)
    return folder, runner


def prewarm_origins(runner):
    runner.await_idle()
    for index, seed in enumerate(runner.seeds):
        gpu = ORIGIN_GPUS[index % len(ORIGIN_GPUS)]
        assert runner.warm(runner.urls[gpu], seed)["answer"] == seed["expected"]
    runner.await_idle()


def read_metrics(lines, metrics):
    result = Counter()
    for line in lines:
        field, _, value = line.partition(" ")
        key = field.split("{", 1)[0]
        if key in metrics:
            result[key] += float(value)
    return result


def snapshot_deltas(folder, metrics):
    results = {}
    for gpu in range(4):
        key = f"gpu{gpu}.prom"
        before = read_metrics((folder / "before" / key).read_text().splitlines(), metrics)
        after = read_metrics((folder / "after" / key).read_text().splitlines(), metrics)
        assert all(name in before and name in after for name in metrics), (gpu, list(before), list(after))
        results[str(gpu)] = {name: after[name] - before[name] for name in metrics}
    return results


def verify_gpu2_idle(folder):
    delta = snapshot_deltas(folder, COUNTERS)
    samples = 0
    missing = 0
    gpu2_peak = Counter()
    for row in suite.jsonl(folder / "timeline.jsonl"):
        lines = row["metrics"].get("gpu2")
        if not isinstance(lines, list):
            missing += 1
            continue
        obs = read_metrics(lines, GAUGES)
        if not all(key in obs for key in GAUGES):
            missing += 1
            continue
        samples += 1
        for key, value in obs.items():
            gpu2_peak[key] = max(gpu2_peak[key], value)
    assert samples > 0 and all(value == 0 for value in gpu2_peak.values())
    assert all(value == 0 for value in delta[str(RERANK_GPU)].values()), delta[str(RERANK_GPU)]
    assert all(delta[str(i)]["vllm:request_prefill_time_seconds_count"] > 0 for i in ORIGIN_GPUS)
    return {"token_and_request_deltas": delta, "gpu2_request_gauge_peak": dict(gpu2_peak),
            "gpu2_gauge_samples": samples, "missing_gauge_samples": missing,
            "gpu2_model_resident_but_idle": True}


def run():
    manifest = frozen_manifest()
    suite.HERE = HERE
    sys.path.insert(0, str(suite.SOURCE))
    import run_gateway_ab as helpers
    fixture = helpers.load(suite.SOURCE.parent / "balanced.py", "three_origin_fixture")
    warm = helpers.load(suite.SOURCE / "run_blend_confirm_blend0_3.py", "three_origin_warm").warm_semantic_dependencies
    base = fixture.base
    binary = LONG / "gateway-vector-warm-linux-amd64"
    assert suite.digest(binary) == BINARY_SHA
    config = prepare_config(binary)
    suite.BINARY_SHA, suite.CONFIG_SHA = BINARY_SHA, suite.digest(config)
    os.environ["AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD"] = HEARTBEAT
    aip = fixture.ref / "b2048" / ".aiperf" / "bin" / "aiperf"
    version = subprocess.check_output([aip, "--version"], text=True, timeout=20).strip()
    effective_hb = subprocess.check_output(
        [aip.parent/"python", "-c", "from aiperf.common.environment import Environment; print(Environment.SERVICE.HEARTBEAT_MISSED_THRESHOLD)"],
        text=True, timeout=20).strip()
    assert version == "0.13.0" and effective_hb == HEARTBEAT
    prior = suite.read(suite.SOURCE.parent / "engines-after.json")
    restore = suite.SOURCE / "gpu0-sync-rollback-receipt.safe.json"
    assert suite.digest(restore) == suite.RESTORE_SHA
    prior[0] = suite.read(restore)["after"]
    receipt = HERE / "exclusive-execution.safe.json"
    assert not receipt.exists()
    state = {"status": "running", "started_unix": time.time(),
             "workload": manifest, "config_sha256": suite.CONFIG_SHA, "binary_sha256": BINARY_SHA,
             "origin_gpus": ORIGIN_GPUS, "rerank_gpu": RERANK_GPU, "aiperf_version": version,
             "aiperf_heartbeat_missed_threshold": int(effective_hb), "arms": [], "formal_acceptance": False}
    with base.job_lock():
        base.asset_check()
        base.guard()
        engines = base.snapshots(2048)
        assert base.stable_config(engines) == base.stable_config(prior)
        gpu2_uuid = dict(base.nvidia("index,uuid"))[str(RERANK_GPU)]
        for arm in ("D", "G"):
            assert base.snapshots(2048) == engines
            base.guard()
            job = {"concurrency": CAP, "seconds": SECONDS, "arm": arm, "started_unix": time.time()}
            state["arms"].append(job)
            suite.save(receipt, state)
            base.stamp(f"GPU2_BGE C{CAP} {arm} {SECONDS}s prepare")
            try:
                if arm == "D":
                    window, runner = configure_direct(fixture, helpers, manifest)
                    targets = [runner.urls[i] for i in ORIGIN_GPUS]
                else:
                    window, runner = suite.setup_gateway(fixture, helpers, warm, CAP, SECONDS, config, binary)
                    targets = [runner.gateway]
                folder = window / arm
                job["folder"] = str(folder.relative_to(ROOT))
                suite.save(receipt, state)
                prewarm_origins(runner)
                runner.run_arm(arm)
                data = suite.read(folder / "receipt.json")
                suite.validate_argv(data["command"], targets, CAP, SECONDS, manifest)
                assert data["exit_code"] == 0, f"{arm} AIPerf exit {data['exit_code']}"
                job["exit_code"] = data["exit_code"]
                job["gpu2_compute_check"] = verify_gpu2_idle(folder)
                if arm == "G":
                    bge = suite.read(folder / "reranker-cuda.json")
                    assert bge["selected_gpu"] == gpu2_uuid and bge["offloaded_layers"] == bge["layers"] == 13
                    job["bge_gpu_verified"] = RERANK_GPU
                    job["bge_cuda_memory_mib"] = bge["benchmark_cuda_memory_mib"]
                    job["bge_proof_sha256"] = suite.digest(folder / "reranker-cuda.json")
                print(arm, "GPU2 zero Qwen requests and tokens; measured targets", len(targets), flush=True)
            finally:
                job["finished_unix"] = time.time()
                base.guard()
                state["loopback_ports_clean"] = True
                state["engine_identity_preserved"] = base.snapshots(2048) == engines
                state["status"] = "finished" if len(state["arms"]) == 2 and all("gpu2_compute_check" in w for w in state["arms"]) else "running"
                state["updated_unix"] = time.time()
                suite.save(receipt, state)
                assert state["engine_identity_preserved"]
    base.stamp("EXCLUSIVE_DG_WINDOWS_FINISHED")


def summarize():
    import analyze_suite as a
    state = suite.read(HERE / "exclusive-execution.safe.json")
    assert state["status"] == "finished" and state["loopback_ports_clean"] and state["engine_identity_preserved"]
    manifest = state["workload"]
    assert manifest == frozen_manifest()
    frozen = a.reconcile_data(list(suite.jsonl(HERE / "workload.jsonl")), list(suite.jsonl(HERE / "labels.jsonl")))
    a.CONFIG_SHA, a.BINARY_SHA = state["config_sha256"], state["binary_sha256"]
    loaded = {job["arm"]: a.arm_receipt(job, frozen, manifest["workload_sha256"]) for job in state["arms"]}
    result = {"comparison": a.compare(loaded["D"], loaded["G"]),
              "arms": {arm: data for arm, (_, data) in loaded.items()},
              "execution_sha256": suite.digest(HERE / "exclusive-execution.safe.json"),
              "formal_acceptance": False}
    for arm, (rows, data) in loaded.items():
        counts = next(w for w in state["arms"] if w["arm"] == arm)["gpu2_compute_check"]["token_and_request_deltas"]
        assert sum(d["vllm:request_prefill_time_seconds_count"] for d in counts.values()) == sum(r["origin"] for r in rows.values())
        data["correct_l3_ttft_ms"] = a.stats(r["ttft_ms"] for r in rows.values() if r["correct"] and r["path"] == "L3")
        ledger = HERE / f"exclusive-{arm.lower()}-requests.safe.jsonl.gz"
        with gzip.open(ledger, "wt", encoding="utf-8", compresslevel=4) as stream:
            for r in sorted(rows.values(),key=lambda v:v["seq"]):
                suite.write_line(stream, r)
        data["compact_ledger_sha256"] = suite.digest(ledger)
    suite.save(HERE / "exclusive-comparison.safe.json", result)
    previous = next(w for w in suite.read(LONG / "followup-execution.safe.json")["arms"] if w["name"] == "guard")
    a.CONFIG_SHA = previous["config_sha256"]
    assert a.CONFIG_SHA == CONTROL_CONFIG_SHA
    ref, stats = a.arm_receipt(previous, frozen, manifest["workload_sha256"])
    new = loaded["G"][0]
    shared = sorted(new.keys() & ref.keys(), key=lambda sid:new[sid]["seq"])
    rewrite = [k for k in shared if new[k]["cohort"] == "REPEAT"]
    common = [k for k in rewrite if all(rows[k]["correct"] and rows[k]["path"] == "L3" for rows in (ref,new))]
    result["historical_shared_gpu2"] = {"shared_first_pass": len(shared), "shared_semantic": len(rewrite),
             "shared_correct_l3_counts": [sum(rows[k]["path"] == "L3" and rows[k]["correct"] for k in rewrite) for rows in (ref,new)],
             "common_correct_l3_count": len(common),
             "common_correct_l3_ttft_ms": [a.stats(rows[k]["ttft_ms"] for k in common) for rows in (ref,new)],
             "common_correct_l3_query_ms": [a.stats(rows[k].get("semantic_query_ms") for k in common) for rows in (ref,new)],
             "gateway_rps": [stats["native_rps"], result["arms"]["G"]["native_rps"]],
             "historical_gpu2_shared_gateway_vs_current_exclusive": True,
             "matched_l3_from_nonconcurrent_windows": True}
    suite.save(HERE / "exclusive-comparison.safe.json", result)
    print("EXCLUSIVE_DG_ANALYZED", result["comparison"], flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--analyze"]:
        summarize()
    else:
        run()
