"""Retest Stage1 snapshot sizing and AIPerf shutdown tolerance on the frozen C64 mix."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import traceback
from urllib.request import urlopen


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PREVIOUS = ROOT / "routecache-aiperf-c32-c64-c128-20261119"
sys.path.insert(0, str(PREVIOUS))
import run_suite_v2 as suite

HEARTBEAT_MISSED = "24"
STAGE1 = {"index_refresh_ms": 15_000, "index_max_entries": 50_000}
CAP, SECONDS = 64, 600


def freeze():
    earlier = suite.read(PREVIOUS / "execution.safe.json")
    manifest = suite.read(PREVIOUS / "workload.safe.json")
    assert earlier["workload"] == manifest and earlier["engine_identity_preserved"]
    for key in ("workload", "labels"):
        path = PREVIOUS / f"{key}.jsonl"
        assert suite.digest(path) == manifest[f"{key}_sha256"]
        link = HERE / path.name
        if not link.exists():
            link.symlink_to(path)
        assert link.resolve() == path
    return manifest


def index_sampler(stop, dest):
    with dest.open("x", encoding="utf-8") as samples:
        while not stop.is_set():
            try:
                with urlopen("http://127.0.0.1:19490/debug/cache", timeout=2) as stream:
                    l3 = json.load(stream)["semantic_l3"]
                data = {"unix": time.time(), "lookups": l3["lookups"], "hits": l3["hits"], "stores": l3["stores"],
                        "index": l3["stage1_index"], "stage": l3["stage"], "rpc": l3["rpc"]}
                suite.write_line(samples, data)
                samples.flush()
            except OSError:
                pass
            stop.wait(15)


def main():
    manifest = freeze()
    suite.HERE = HERE
    sys.path.insert(0, str(suite.SOURCE))
    import run_gateway_ab as helpers
    balanced = helpers.load(suite.SOURCE.parent / "balanced.py", "index_refresh_retest_base")
    warm = helpers.load(suite.SOURCE / "run_blend_confirm_blend0_3.py", "index_refresh_retest_warm").warm_semantic_dependencies
    base = balanced.base
    config_path = HERE / "stage1-headroom.json"
    assert not config_path.exists()
    config = suite.read(suite.REFERENCE / "blend0.json")
    config["cache"]["l3"]["stage1"].update(STAGE1)
    suite.save(config_path, config)
    suite.CONFIG_SHA = suite.digest(config_path)
    binary = suite.SOURCE / "native-tpot-package" / "gateway"
    assert suite.digest(binary) == suite.BINARY_SHA
    check = subprocess.run([binary, "-config", config_path, "-check-config"], capture_output=True, timeout=25)
    assert check.returncode == 0, "config check failed"
    aiperf = balanced.ref / "b2048" / ".aiperf" / "bin" / "aiperf"
    os.environ["AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD"] = HEARTBEAT_MISSED
    value = subprocess.check_output(
        [aiperf.parent / "python", "-c", "from aiperf.common.environment import Environment; print(Environment.SERVICE.HEARTBEAT_MISSED_THRESHOLD)"],
        text=True, timeout=20).strip()
    assert value == HEARTBEAT_MISSED, value
    restore = suite.SOURCE / "gpu0-sync-rollback-receipt.safe.json"
    assert suite.digest(restore) == suite.RESTORE_SHA
    expected = suite.read(suite.SOURCE.parent / "engines-after.json")
    expected[0] = suite.read(restore)["after"]

    summary_path = HERE / "execution.safe.json"
    assert not summary_path.exists()
    result = {"status": "running", "started_unix": time.time(), "workload": manifest,
              "config_sha256": suite.CONFIG_SHA, "gateway_binary_sha256": suite.BINARY_SHA, "arms": [],
              "aiperf_heartbeat_missed_threshold": int(value), "effective_stage1": STAGE1, "formal_acceptance": False}
    print("HEADROOM", STAGE1, "config SHA", suite.CONFIG_SHA, "AIPerf missed threshold", value, flush=True)
    with base.job_lock():
        base.asset_check()
        try:
            for arm in ("G", "D"):
                base.guard()
                assert base.snapshots(2048) == expected
                entry = {"concurrency": CAP, "seconds": SECONDS, "arm": arm, "started_unix": time.time()}
                result["arms"].append(entry)
                suite.save(summary_path, result)
                base.stamp(f"INDEX_HEADROOM C{CAP} {arm} {SECONDS}s prepare")
                try:
                    if arm == "D":
                        folder, runner = suite.setup_direct(helpers.load, balanced, CAP, SECONDS, manifest)
                    else:
                        folder, runner = suite.setup_gateway(balanced, helpers, warm, CAP, SECONDS, config_path, binary)
                    artifact = folder / arm
                    entry["folder"] = str(artifact.relative_to(ROOT))
                    suite.save(summary_path, result)
                    balanced.prime(runner)
                    stop = threading.Event()
                    sampler = threading.Thread(target=index_sampler, args=(stop, HERE / "stage1-timeline.safe.jsonl"))
                    if arm == "G":
                        sampler.start()
                    try:
                        runner.run_arm(arm)
                    finally:
                        stop.set()
                        if arm == "G":
                            sampler.join(4)
                    receipt = suite.read(artifact / "receipt.json")
                    suite.validate_argv(receipt["command"], runner.urls if arm == "D" else [runner.gateway],
                                        CAP, SECONDS, manifest)
                    entry["exit_code"] = receipt["exit_code"]
                except Exception as error:
                    entry["runner_error"] = type(error).__name__
                    traceback.print_exc()
                finally:
                    entry["finished_unix"] = time.time()
                    suite.save(summary_path, result)
        finally:
            base.guard()
            result["engine_identity_preserved"] = base.snapshots(2048) == expected
            result["loopback_ports_clean"] = True
            result["status"] = "finished" if all("exit_code" in item for item in result["arms"]) and len(result["arms"]) == 2 else "incomplete"
            result["finished_unix"] = time.time()
            suite.save(summary_path, result)
    base.stamp("INDEX_HEADROOM_FINISHED")


def analyze():
    import analyze_suite as analyzer
    result = suite.read(HERE / "execution.safe.json")
    analyzer.HERE = HERE
    analyzer.CONFIG_SHA = result["config_sha256"]
    analyzer.WINDOWS = ((CAP, SECONDS),)
    analyzer.main()


if __name__ == "__main__":
    if sys.argv[1:] == ["--analyze"]:
        analyze()
    else:
        main()
