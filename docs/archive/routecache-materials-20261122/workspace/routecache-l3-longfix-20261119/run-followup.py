"""Measure the vector-warm guard and screen the two short-window routing limits."""
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import traceback

import run_index_tuning as index_trial

suite = index_trial.suite
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PATCH_BINARY_SHA = "ab2459250dc9bfb95dfc3194a108d120f876e77c43b89bcb22c3166b8d889c38"
OLD_BINARY_SHA = suite.BINARY_SHA
RUNS = {
    128: (
        ("control", {}),
        ("inflight20-pending12", {"max_concurrency_per_instance": 20, "max_waiting_requests": 12}),
        ("inflight24-pending12", {"max_concurrency_per_instance": 24, "max_waiting_requests": 12}),
    ),
    32: (
        ("control", {}),
        ("spread-pending", {"queue_normalize": 16}),
        ("pending4", {"max_waiting_requests": 4}),
    ),
}


def trial_dir(name):
    path = HERE / name
    path.mkdir(mode=0o700)
    for stem in ("workload", "labels"):
        (path / f"{stem}.jsonl").symlink_to(HERE / f"{stem}.jsonl")
    return path


def configured(path, original, changes, binary):
    config = suite.read(original)
    route = config["routing"]
    if "max_waiting_requests" in changes:
        route["admission"]["default"]["max_waiting_requests"] = changes["max_waiting_requests"]
    for key in ("max_concurrency_per_instance", "queue_normalize"):
        if key in changes:
            route[key] = changes[key]
    if changes:
        suite.save(path, config)
    else:
        path.symlink_to(original)
    assert subprocess.run([binary, "-config", path, "-check-config"], capture_output=True, timeout=25).returncode == 0
    return config["routing"]


def run():
    previous = suite.read(HERE / "execution.safe.json")
    assert previous["status"] == "finished" and previous["engine_identity_preserved"] and previous["loopback_ports_clean"]
    manifest = index_trial.freeze()
    config = HERE / "stage1-headroom.json"
    binary = HERE / "gateway-vector-warm-linux-amd64"
    assert suite.digest(config) == previous["config_sha256"]
    assert suite.digest(binary) == PATCH_BINARY_SHA
    os.environ["AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD"] = index_trial.HEARTBEAT_MISSED
    suite.BINARY_SHA = PATCH_BINARY_SHA
    sys.path.insert(0, str(suite.SOURCE))
    import run_gateway_ab as helpers
    balanced = helpers.load(suite.SOURCE.parent / "balanced.py", "post_index_route_fixture")
    warm = helpers.load(suite.SOURCE / "run_blend_confirm_blend0_3.py", "post_index_route_warm").warm_semantic_dependencies
    base = balanced.base
    restore = suite.SOURCE / "gpu0-sync-rollback-receipt.safe.json"
    assert suite.digest(restore) == suite.RESTORE_SHA
    expected = suite.read(suite.SOURCE.parent / "engines-after.json")
    expected[0] = suite.read(restore)["after"]
    order = [(64, 600, "guard", {})]
    for cap in (128, 32):
        order.append((cap, 60, "direct", {}))
        order.extend((cap, 60, name, changes) for name, changes in RUNS[cap])
    state_file = HERE / "followup-execution.safe.json"
    assert not state_file.exists()
    state = {"status": "running", "arms": [], "workload": manifest,
             "same_code_binary_sha256": PATCH_BINARY_SHA, "formal_acceptance": False}
    with base.job_lock():
        base.asset_check()
        try:
            for cap, duration, name, changes in order:
                base.guard()
                assert base.snapshots(2048) == expected
                arm = "D" if name == "direct" else "G"
                status = {"concurrency": cap, "seconds": duration, "arm": arm, "name": name, "start": time.time()}
                state["arms"].append(status)
                suite.save(state_file, state)
                base.stamp(f"FOLLOWUP C{cap} {name} {arm} {duration}s prepare")
                try:
                    folder = trial_dir(f"routecache-postindex-c{cap}-{name}-20261119")
                    suite.HERE = folder
                    if arm == "D":
                        window, runner = suite.setup_direct(helpers.load, balanced, cap, duration, manifest)
                    else:
                        path = folder / "config.json"
                        status["routing"] = configured(path, config, changes, binary)
                        suite.CONFIG_SHA = status["config_sha256"] = suite.digest(path)
                        window, runner = suite.setup_gateway(balanced, helpers, warm, cap, duration, path, binary)
                    out = window / arm
                    status["folder"] = str(out.relative_to(ROOT))
                    suite.save(state_file, state)
                    balanced.prime(runner)
                    stop = threading.Event()
                    sampler = threading.Thread(target=index_trial.index_sampler,
                                               args=(stop, HERE / "guard-index-timeline.safe.jsonl"))
                    if name == "guard":
                        sampler.start()
                    try:
                        runner.run_arm(arm)
                    finally:
                        stop.set()
                        if name == "guard":
                            sampler.join(4)
                    receipt = suite.read(out / "receipt.json")
                    suite.validate_argv(receipt["command"], runner.urls if arm == "D" else [runner.gateway],
                                        cap, duration, manifest)
                    status["exit_code"] = receipt["exit_code"]
                except Exception as error:
                    status["runner_error"] = type(error).__name__
                    traceback.print_exc()
                finally:
                    status["end"] = time.time()
                    suite.save(state_file, state)
        finally:
            base.guard()
            state["engine_identity_preserved"] = base.snapshots(2048) == expected
            state["loopback_ports_clean"] = True
            state["status"] = "finished" if len(state["arms"]) == len(order) and all("exit_code" in t for t in state["arms"]) else "incomplete"
            suite.save(state_file, state)
    base.stamp("FOLLOWUP_WINDOWS_FINISHED")


def summarize():
    import analyze_suite as a
    execution = suite.read(HERE / "followup-execution.safe.json")
    assert execution["status"] != "running"
    manifest = execution["workload"]
    for stem in ("workload", "labels"):
        assert suite.digest(HERE / f"{stem}.jsonl") == manifest[f"{stem}_sha256"]
    frozen = a.reconcile_data(list(suite.jsonl(HERE / "workload.jsonl")), list(suite.jsonl(HERE / "labels.jsonl")))
    assert len(frozen) == suite.SIZE
    groups = {64: {}, 128: {}, 32: {}}
    pre = suite.read(HERE / "execution.safe.json")
    # The direct C64 run is from the same set of four engine identities and
    # fixed input, and falls between the two long gateway windows.
    groups[64]["direct"] = next(x for x in pre["arms"] if x["arm"] == "D")
    groups[64]["headroom"] = next(x for x in pre["arms"] if x["arm"] == "G") | {"config_sha256": pre["config_sha256"]}
    groups[64]["headroom"]["binary_sha256"] = OLD_BINARY_SHA
    for item in execution["arms"]:
        groups[item["concurrency"]][item["name"]] = item
    result = {"execution_sha256": suite.digest(HERE / "followup-execution.safe.json"), "pairs": {}, "formal_acceptance": False}
    for cap, jobs in groups.items():
        evidence = {}
        direct = None
        for tag, job in jobs.items():
            folder = ROOT / job.get("folder", "")
            if not all((folder / "aiperf" / name).is_file() for name in a.EXPORTS):
                evidence[tag] = {"unavailable": True, "runner_error": job.get("runner_error")}
                continue
            if job["arm"] == "G":
                a.CONFIG_SHA = job["config_sha256"]
                a.BINARY_SHA = job.get("binary_sha256", PATCH_BINARY_SHA)
            rows, summary = a.arm_receipt(job, frozen, manifest["workload_sha256"])
            if job["arm"] == "D":
                direct = (rows, summary)
            before = folder / "before" / "cache.json"
            after = folder / "after" / "cache.json"
            if before.is_file() and after.is_file():
                for side, path in (("before",before), ("after",after)):
                    stats = suite.read(path)["semantic_l3"]
                    chosen = {k:v for k,v in stats.items() if "snapshot" in k or k in ("stage","stage1_index","rpc","stores","dropped_profiles")}
                    summary[side+"_cache"] = chosen
            evidence[tag] = {"arm": summary, "config_sha256": job.get("config_sha256"),
                             "routing": job.get("routing")}
            if job["arm"] == "G" and direct is not None:
                evidence[tag]["against_direct"] = a.compare(direct, (rows, summary))
            print(cap, tag, summary["correct"], summary["started"], summary["native_exit_code"], flush=True)
        result["pairs"][f"C{cap}"] = evidence
        suite.save(HERE / "followup-comparison.safe.json", result)
    print("FOLLOWUP_EVIDENCE_FINISHED", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--analyze"]:
        summarize()
    else:
        run()
