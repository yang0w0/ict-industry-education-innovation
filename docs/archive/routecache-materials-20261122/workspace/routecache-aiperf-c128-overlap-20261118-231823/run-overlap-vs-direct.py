
import collections
import importlib.metadata
import json
import math
import os
import shutil
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parent
workspace = root.parent
reference = workspace / "routecache-aiperf-semantic-c64-20261118-220037"
previous = workspace / "routecache-direct-vs-256-c128-20261118-224608"
candidate = workspace / "routecache-opening-overlap-20261118-231104"
native_profile = workspace / "routecache-rerank-128-20261118-222150/selected-profile.json"
sys.path.insert(0, str(reference))
import run as driver

driver.R = root
base = driver.read(previous / "manifest.json")
opening = driver.read(candidate / "manifest.json")
settings = driver.read(native_profile)
assert importlib.metadata.version("aiperf") == base["aiperf_version"] == "0.13.0"

def copy_verified(source, target, expected):
    assert driver.sha(source) == expected, source
    shutil.copyfile(source, root / target)
    assert driver.sha(root / target) == expected, target

names = ("direct-c128", "overlap-c128")
gateway = root / "bin/gateway.exe"
gateway_config = candidate / "configs/overlap.json"
arms = [
    dict(name=name, mode=mode, semantic=mode != "direct", full=mode != "direct",
         concurrency=128, window_seconds=60, limit=16384, diagnostic_phases=True,
         gateway_binary=str(gateway) if mode != "direct" else None)
    for name, mode in zip(names, ("direct", "dynamic"))
]

def prepare():
    for dirname in ("configs", "bin", "runs", "temp", "mmap"):
        (root / dirname).mkdir()
    copy_verified(candidate / "bin/overlap-gateway.exe", "bin/gateway.exe", opening["gateway_sha256"])
    copy_verified(candidate / "bin/mock-backend.exe", "bin/mock-backend.exe", base["mock_sha256"])
    copy_verified(previous / "effective-runner.py", "effective-runner.py", base["runner_sha256"])
    copy_verified(previous / "effective-analyzer.py", "effective-analyzer.py", base["analyzer_sha256"])
    copy_verified(previous / f"configs/{names[0]}.json", f"configs/{names[0]}.json",
                  base["config_sha256"][names[0]])
    copy_verified(gateway_config, f"configs/{names[1]}.json", opening["config_sha256"]["overlap"])
    assert driver.read(candidate / "reranker-runtime.json") == settings["reranker"]
    driver.save("reranker-runtime.json", settings["reranker"])
    for key, path in base["paths"].items():
        key = "inputs_prefix" if key == "inputs" else key
        assert driver.sha(path) == base["fixture_sha256"][key], path
    cfg = driver.read(gateway_config)["cache"]["l3"]
    assert cfg["complete_lookup"] and cfg["overlap_upstream"] and cfg["execution_core"] == "staged"
    manifest = dict(base, arms=arms, concurrency=128, window_seconds=60,
                    gateway_candidate="complete-lookup-staged-overlap",
                    gateway_sha256=opening["gateway_sha256"],
                    gateway_overlay_sha256=driver.sha(candidate / "overlay.json"),
                    gateway_env=settings["gateway_env"],
                    config_sha256={name: driver.sha(root / f"configs/{name}.json") for name in names},
                    runtime_sha256=driver.sha(root / "reranker-runtime.json"),
                    seed_count=4, synthetic_reranker_prewarm=False)
    driver.save("manifest.json", manifest)
    return manifest

def run_pair(manifest, runner):
    initialize = runner.Arm.__init__
    def init_arm(self, arm):
        initialize(self, arm)
        if arm["semantic"]:
            self.env.update(manifest["gateway_env"])
    runner.Arm.__init__ = init_arm

    dependencies = runner.Arm.dependencies
    def validate_native_slots(self):
        dependencies(self)
        slots = runner.request(19482, "/slots")["body"]
        assert len(slots) == len({slot["id"] for slot in slots}) == 256
        self.write("native-slot-count.json", {"count": len(slots)})
    runner.Arm.dependencies = validate_native_slots

    owner = {"pid": os.getpid(), "root": str(root), "started_unix": time.time()}
    with driver.LEASE.open("x", encoding="utf-8") as lease:
        json.dump(owner, lease)
    try:
        assert runner.free_ports() == runner.PORTS
        for arm in manifest["arms"]:
            if not runner.Arm(arm).execute():
                raise RuntimeError(f'{arm["name"]} did not complete. See receipt.json.')
    finally:
        if driver.LEASE.exists() and driver.read(driver.LEASE) == owner:
            driver.LEASE.unlink()
        driver.save("closed.json", dict(ports_free=runner.free_ports(), lease_released=not driver.LEASE.exists()))

def percent(new, old):
    return 100 * (new / old - 1)

def audit_pair(manifest, paths, runner):
    assert driver.read(root / "closed.json") == dict(ports_free=runner.PORTS, lease_released=True)
    summaries = {arm["name"]: driver.analyze(arm, paths, manifest) for arm in manifest["arms"]}
    driver.save("results.json", summaries)
    results = {}
    matched = {}
    for name in names:
        direct = name == names[0]
        folder = root / "runs" / name
        s = summaries[name]
        receipt = driver.read(folder / "receipt.json")
        export = driver.read(folder / "aiperf/profile_export_aiperf.json")
        rows = driver.read(folder / "requests-audited.json")
        matched[name] = {row["sequence"]: row for row in rows}
        aiperf = receipt["aiperf_command"]
        assert aiperf[aiperf.index("--concurrency") + 1] == "128"
        assert aiperf[aiperf.index("--benchmark-duration") + 1] == "60"
        assert "--streaming" in aiperf
        urls = [aiperf[i+1] for i, token in enumerate(aiperf) if token == "--url"]
        assert urls == [f"http://127.0.0.1:{port}" for port in (runner.PORTS[:4] if direct else [19490])]
        processes = driver.read(folder / "processes.json")
        assert [p["name"] for p in processes if p["name"].startswith("mock-")] == [f"mock-{i+1}" for i in range(4)]
        assert {p["name"] for p in processes if not p["name"].startswith("mock-")} == (
            {"aiperf"} if direct else {"qdrant", "embedding", "reranker", "gateway", "aiperf"}
        )
        assert export["is_complete"] and export["request_count"]["avg"] == s["requests"] == len(rows)
        assert s["requests"] < receipt["limit"]
        assert s["audit"]["complete_input_prefix"] == 1 and s["audit"]["cohort_count_difference"] <= 1
        assert s["timings"]["receive_span_seconds"] >= 60
        assert s["audit"]["peak_client_inflight"] == 128
        correct = sum(row["success"] and row["truth_correct"] for row in rows)
        l3 = [row for row in rows if row["success"] and row["cache_layer"] == "L3"]
        r = {
            "requests": len(rows), "successes": s["successes"], "errors": s["errors"], "answers_correct": correct,
            "answer_accuracy": correct / len(rows), "l3_hits": len(l3), "l3_correct": s["correct_l3_hits"],
            "l3_hit_rate": s["l3_hit_rate_all"], "l3_rewrite_hit_rate": s["l3_hit_among_repeat"],
            "new_reuse": s["audit"].get("new_reused", 0), "cohorts": s["cohort_counts"], "audit_status": s["status"],
            "dispatch_span_seconds": s["timings"]["request_dispatch_span_seconds"],
            "native_benchmark_seconds": export["benchmark_duration"]["avg"],
            "receive_span_seconds": s["timings"]["receive_span_seconds"],
            "request_per_second": export["request_throughput"]["avg"],
            "successful_request_per_second": s["success_rps"],
            "output_units_per_second": s["output_work_units_per_second"],
            "ttft_ms": export["time_to_first_token"], "tpot_ms_per_unit": export["inter_token_latency"],
            "origin_tpot_ms_per_unit": s["origin"]["tpot_ms"],
            "origin_count": s["origin"]["n"], "nodes": s["nodes"],
        }
        if not direct:
            assert driver.read(folder / "native-slot-count.json")["count"] == 256
            before = driver.read(folder / "cache-before.json")["body"]["semantic_l3"]
            after = driver.read(folder / "cache-after.json")["body"]["semantic_l3"]
            assert after["stage"]["speculation_started"] == 0
            assert len(driver.read(folder / "primes.json")) == manifest["seed_count"]
            assert before["stage1_index"]["ready"] and before["stage1_index"]["entries"] == manifest["seed_count"]
            calls = [row for row in l3 if row["do_calls"] == 1]
            mark = "semantic_overlap_cancel_requested_elapsed_ns"
            canceled = [row for row in calls if (row["gateway_observation"] or {}).get(mark) is not None]
            statuses = dict(collections.Counter(row["mock_terminal_status"] or "no_matching_record" for row in calls))
            r.update(l3_hit_ttft_ms=s["cache_group"].get("HIT/L3", {}).get("ttft_ms"),
                     l3_hit_with_origin_do=len(calls), l3_hit_with_cancel_requested=len(canceled),
                     l3_origin_mock_terminal_statuses=statuses,
                     l3_miss_reused_origin=sum(row["success"] and row["origin"] and row["do_calls"] == 1 for row in rows))
        results[name] = r

    direct, overlap = (matched[name] for name in names)
    common = sorted(direct.keys() & overlap.keys())
    assert common == list(range(len(common)))
    assert all(direct[i]["oracle_request_sha256"] == overlap[i]["oracle_request_sha256"] for i in common)
    def nearest_p99(rows):
        data = sorted(row["raw_ttft_ms"] for row in rows if row["success"])
        return data[math.ceil(.99 * len(data)) - 1]
    base, fast = (results[name] for name in names)
    comparison = dict(concurrency=128, dispatch_seconds_per_arm=60, seed_count=4,
                      gateway_sha256=manifest["gateway_sha256"], arms=results,
                      common_prefix=dict(requests=len(common),
                                         direct_ttft_p99_ms=nearest_p99(direct[i] for i in common),
                                         overlap_ttft_p99_ms=nearest_p99(overlap[i] for i in common)),
                      change_percent=dict(
                          ttft_p99=percent(fast["ttft_ms"]["p99"], base["ttft_ms"]["p99"]),
                          tpot_mean=percent(fast["tpot_ms_per_unit"]["avg"], base["tpot_ms_per_unit"]["avg"]),
                          origin_tpot_mean=percent(fast["origin_tpot_ms_per_unit"]["mean"], base["origin_tpot_ms_per_unit"]["mean"]),
                          throughput=percent(fast["successful_request_per_second"], base["successful_request_per_second"])))
    driver.save("comparison.json", comparison)
    print(json.dumps(comparison, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    if sys.argv[1:] == ["--analyze-only"]:
        manifest = driver.read(root / "manifest.json")
    else:
        assert len(sys.argv) == 1
        manifest = prepare()
    runner, paths = driver.initialize(manifest)
    if len(sys.argv) == 1:
        run_pair(manifest, runner)
    audit_pair(manifest, paths, runner)
