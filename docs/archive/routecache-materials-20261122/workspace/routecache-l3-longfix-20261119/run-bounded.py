"""Test a bounded synchronous L3 policy after restoring Stage1 and bounding prewarm."""
import os
from pathlib import Path
import subprocess
import sys
import time

import run_followup as prior
import run_index_tuning as index_trial

suite = prior.suite
HERE, ROOT = prior.HERE, prior.ROOT
CONFIG_CHANGES = {"complete_lookup": False, "execution_core": "legacy", "overlap_upstream": False,
                  "sync_budget_ms": 240, "acquire_timeout_ms": 25}
RUNS = ((64, 600, "G"), (32, 60, "D"), (32, 60, "G"))


def run():
    manifest = index_trial.freeze()
    config = suite.read(HERE / "stage1-headroom.json")
    config["cache"]["l3"].update(CONFIG_CHANGES)
    path = HERE / "stage1-bounded.json"
    assert not path.exists()
    suite.save(path, config)
    cfg_sha = suite.digest(path)
    binary = HERE / "gateway-vector-warm-linux-amd64"
    assert suite.digest(binary) == prior.PATCH_BINARY_SHA
    assert subprocess.run([binary, "-config", path, "-check-config"], capture_output=True, timeout=25).returncode == 0
    os.environ["AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD"] = index_trial.HEARTBEAT_MISSED
    suite.BINARY_SHA, suite.CONFIG_SHA = prior.PATCH_BINARY_SHA, cfg_sha
    sys.path.insert(0, str(suite.SOURCE))
    import run_gateway_ab as helpers
    balanced = helpers.load(suite.SOURCE.parent / "balanced.py", "bounded_l3_retest_base")
    warm = helpers.load(suite.SOURCE / "run_blend_confirm_blend0_3.py", "bounded_l3_retest_warm").warm_semantic_dependencies
    base = balanced.base
    receipt = suite.SOURCE / "gpu0-sync-rollback-receipt.safe.json"
    assert suite.digest(receipt) == suite.RESTORE_SHA
    expected = suite.read(suite.SOURCE.parent / "engines-after.json")
    expected[0] = suite.read(receipt)["after"]
    execution_path = HERE / "bounded-execution.safe.json"
    state = {"status": "running", "arms": [], "workload": manifest, "config_sha256": cfg_sha,
             "binary_sha256": suite.BINARY_SHA, "effective_changes": CONFIG_CHANGES}
    with base.job_lock():
        base.asset_check()
        try:
            for cap, duration, arm in RUNS:
                base.guard()
                assert base.snapshots(2048) == expected
                state["arms"].append({"concurrency": cap, "seconds": duration, "arm": arm, "started_unix": time.time()})
                row = state["arms"][-1]
                suite.save(execution_path, state)
                base.stamp(f"BOUNDED C{cap} {arm} {duration}s prepare")
                suite.HERE = prior.trial_dir(f"routecache-bounded-c{cap}-{arm.lower()}-20261119")
                if arm == "G":
                    window, runner = suite.setup_gateway(balanced, helpers, warm, cap, duration, path, binary)
                else:
                    window, runner = suite.setup_direct(helpers.load, balanced, cap, duration, manifest)
                row["folder"] = str((window / arm).relative_to(ROOT))
                balanced.prime(runner)
                runner.run_arm(arm)
                observed = suite.read(window / arm / "receipt.json")
                suite.validate_argv(observed["command"], runner.urls if arm == "D" else [runner.gateway],
                                    cap, duration, manifest)
                row["exit_code"] = observed["exit_code"]
                row["finished_unix"] = time.time()
                suite.save(execution_path, state)
        finally:
            base.guard()
            state["engine_identity_preserved"] = base.snapshots(2048) == expected
            state["loopback_ports_clean"] = True
            state["status"] = "finished" if len(state["arms"]) == len(RUNS) and all("exit_code" in r for r in state["arms"]) else "incomplete"
            suite.save(execution_path, state)
    base.stamp("BOUNDED_MEASUREMENTS_FINISHED")


def analyze():
    import analyze_suite as analyzer
    state = suite.read(HERE / "bounded-execution.safe.json")
    manifest = state["workload"]
    for name in ("workload", "labels"):
        assert suite.digest(HERE / f"{name}.jsonl") == manifest[f"{name}_sha256"]
    frozen = analyzer.reconcile_data(list(suite.jsonl(HERE / "workload.jsonl")), list(suite.jsonl(HERE / "labels.jsonl")))
    current = suite.read(HERE / "execution.safe.json")
    d64 = next(x for x in current["arms"] if x["arm"] == "D")
    result = {}
    for cap in (64, 32):
        rows = [x for x in state["arms"] if x["concurrency"] == cap]
        if cap == 64:
            rows.insert(0, d64)
        analyzer.CONFIG_SHA, analyzer.BINARY_SHA = state["config_sha256"], state["binary_sha256"]
        recorded = {job["arm"]: analyzer.arm_receipt(job, frozen, manifest["workload_sha256"]) for job in rows}
        g = next(ROOT / job["folder"] for job in rows if job["arm"] == "G")
        cache = suite.read(g / "after" / "cache.json")["semantic_l3"]
        result[f"C{cap}"] = {"comparison": analyzer.compare(recorded["D"],recorded["G"]),
                            "arms": {k:v[1] for k,v in recorded.items()},
                            "g_cache": {k:cache[k] for k in ("stage1_index","stage","rejections","rpc")},
                            "fresh_direct": cap == 32}
        suite.save(HERE / "bounded-comparison.safe.json", result)
        print("BOUNDED",cap,result[f"C{cap}"]["comparison"], flush=True)


if __name__ == "__main__":
    run()
    analyze()
