"""Prepare a cold, isolated arm and record native AIPerf evidence on the same host."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time

import native
from preflight_checks import launch, observe, reset_prefix, reset_redis, wait_stores
from bootstrap import gpu_snapshot
import generate_workload as data

ROOT = native.ROOT
ARCHIVED = ROOT / "dataset"


def read(path):
    return native.read(path)


def origin_counters(port):
    raw = native.http(port, "metrics", timeout=3)[1].decode()
    wanted = ("num_requests_running", "num_requests_waiting", "kv_cache_usage_perc",
              "prefix_cache_queries_total", "prefix_cache_hits_total", "num_preemptions_total",
              "request_queue_time_seconds", "gpu_cache_usage_perc")
    return [line for line in raw.splitlines() if not line.startswith("#") and any(x in line for x in wanted)]


def cache_state(stack, gateway):
    result = {"origins": {str(port): origin_counters(port) for port in stack["origins"]}}
    if gateway:
        state = json.loads(native.http(stack["gateway"], "debug/cache", timeout=4)[1])
        result.update(state)
    return result


def observe_telemetry(folder, stack, gateway, stopped):
    keys = ("semantic", "phase", "queue", "inflight", "l3", "request_duration")
    with (folder / "telemetry.jsonl").open("w", encoding="utf8") as stream:
        while not stopped.is_set():
            started = time.monotonic()
            row = {"unix_ns": time.time_ns()}
            for name, func in (
                ("cache", lambda: cache_state(stack, gateway)),
                ("gpus", gpu_snapshot),
                ("gateway_metrics", lambda: [line for line in native.http(stack["gateway"], "metrics", timeout=4)[1].decode().splitlines()
                                             if not line.startswith("#") and any(k in line for k in keys)] if gateway else []),
            ):
                try:
                    row[name] = func()
                except (TimeoutError, OSError, ValueError, subprocess.SubprocessError) as err:
                    row[name+"_error"] = str(err)
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            stopped.wait(max(0, 5.0 - (time.monotonic() - started)))


def workload(name, duration, rate, namespace):
    if rate is None:
        return ARCHIVED
    folder = ROOT / "workloads" / name
    folder.mkdir(parents=True)
    manifest = data.trace(folder, duration * rate, namespace, duration, rate, False)
    native.progress("trajectory_ready", name=name, target_rps=rate, trace_rps=manifest["trace_rps"], requests=manifest["count"])
    return folder


def warmup(folder, stack, gateway, seeds):
    port = stack["gateway"]
    origins = stack["origins"]
    def one(item):
        i, seed = item
        result = observe(port if gateway else origins[i % len(origins)], seed["payload"], seed["answer"])
        return {"anchor": seed["session_id"], **result}
    warmed, retries = [], []
    offset = 0
    # Keep long-context priming separate from the formal C64 load. Use the
    # same archive order and the same cap in both arms.
    with ThreadPoolExecutor(max_workers=4) as pool:
        while offset < len(seeds):
            cap = 2 if any(seed["input_tokens"] > 2200 for seed in seeds[offset:offset+4]) else 4
            batch = seeds[offset:offset+cap]
            group = list(pool.map(one, enumerate(batch, start=offset)))
            for idx, initial in enumerate(group):
                if initial["status"] not in (502,503,504):
                    continue
                # A failed request has no usable cache entry. Reattempt only
                # after the rest of this warmup wave has drained.
                time.sleep(.25)
                repeated = one((offset+idx,batch[idx]))
                retries.append({"original":initial,"retry":repeated})
                group[idx] = repeated
                native.save(folder / "warmup-retries.json", retries)
            warmed.extend(group)
            offset += len(batch)
            native.save(folder / "warmup-results.json", warmed)
            if not all(row["correct"] and row.get("cache_layer") is None for row in group):
                raise RuntimeError(f"{folder.name} anchor trial failed: {[r['anchor'] for r in group if not r['correct'] or r.get('cache_layer')]}")
            if gateway:
                wait_stores(port, len(warmed), 45)
    return len(warmed)


def arm(owned, stack, name, inputs, duration, gateway, workers=None, namespace=None):
    folder = ROOT / name
    folder.mkdir()
    manifest = read(inputs / "workload-manifest.json")
    if manifest["tool_supported"] or manifest["warmup_anchors"] != 72:
        raise RuntimeError("Unexpected changes to the archived benchmark workload")
    for filename, sha in manifest["sha256"].items():
        if data.file_hash(inputs / filename) != sha:
            raise RuntimeError(f"Invalid workload hash: {filename}")
    fixed = manifest["target_rps"] is not None
    seeds = list(data.jsonl(inputs / "warmup.jsonl"))
    if data.file_hash(inputs / "warmup.jsonl") != read(ROOT / "workload-manifest.json")["sha256"]["warmup.jsonl"]:
        raise RuntimeError("Warmup is not the archived 72-anchor set")
    native.save(folder / "arm-plan.json", {"name": name, "gateway": gateway, "trace_directory": str(inputs),
                 "fixed": fixed, "duration_s": duration, "grace_s": 120,
                 "workload": manifest, "workers": workers or (12 if fixed else 4)})
    native.save(folder / "prefix-reset.json", reset_prefix(stack["origins"]))
    empty = reset_redis(stack["redis"])
    native.progress("warmup_started", arm=name, anchors=len(seeds), redis_keys=empty)
    gproc = None
    try:
        if gateway:
            gproc = launch(owned, folder, stack, time.time_ns() // 1000)
        count = warmup(folder, stack, gateway, seeds)
        before = cache_state(stack, gateway)
        native.save(folder / "cache-before.json", before)
        if gateway and before["semantic_l3"]["stores"] != len(seeds):
            raise RuntimeError(f"{name}: warmup writes did not reconcile")
        ports = [stack["gateway"]] if gateway else stack["origins"]
        argv = [native.AIPERF, "profile", "--model", stack["alias"], "--endpoint-type", "chat", "--streaming",
                "--input-file", inputs / "requests.jsonl", "--custom-dataset-type", "mooncake_trace",
                "--dataset-sampling-strategy", "sequential", "--tokenizer", "builtin", "--use-server-token-count",
                "--use-legacy-max-tokens", "--benchmark-duration", str(duration), "--benchmark-grace-period", "120",
                "--request-timeout-seconds", "45", "--wait-for-model-timeout", "0", "--ui", "none", "--no-gpu-telemetry",
                "--no-server-metrics", "--export-level", "raw", "--export-http-trace", "--url-strategy", "round_robin",
                "--random-seed", str(data.SEED), "--workers-max", str(workers or (12 if fixed else 4)),
                "--record-processors", str(6 if fixed else 2), "--artifact-dir", folder / "aiperf"]
        argv += ["--fixed-schedule"] if fixed else ["--no-fixed-schedule", "--concurrency", "64", "--request-count", str(manifest["count"])]
        for port in ports:
            argv += ["--url", f"http://127.0.0.1:{port}"]
        stopped = threading.Event()
        telemetry = threading.Thread(target=observe_telemetry, args=(folder, stack, gateway, stopped), daemon=True)
        telemetry.start()
        start = time.monotonic()
        code = None
        try:
            with tempfile.TemporaryDirectory(prefix="rc-aip-", dir="/tmp") as ipc:
                env = {"TMPDIR": ipc, "AIPERF_DATASET_MMAP_CACHE_ENABLED": "false",
                       "AIPERF_HTTP_CONNECTION_LIMIT": "1024" if fixed else "256",
                       "AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD": "24",
                       "AIPERF_SERVICE_REGISTRATION_TIMEOUT": "180",
                       "TIKTOKEN_CACHE_DIR": str(ROOT / "tiktoken-cache")}
                proc = owned.spawn(folder, "aiperf", argv, env)
                native.progress("aiperf_started", arm=name, seconds=duration, mode="fixed" if fixed else "c64",
                                target_rps=manifest["target_rps"], anchors=count)
                try:
                    code = proc.wait(duration + 480)
                finally:
                    owned.stop(proc)
        finally:
            stopped.set()
            telemetry.join(25)
            native.save(folder / "native-receipt.json", {"aiperf_exit_code": code, "wall_s": time.monotonic() - start})
        native.save(folder / "cache-after.json", cache_state(stack, gateway))
        native.progress("aiperf_finished", arm=name, exit_code=code)
    finally:
        if gproc is not None:
            owned.stop(gproc)
    return folder


def archive(folder):
    members = ["aiperf", "telemetry.jsonl", "arm-plan.json", "native-receipt.json",
               "cache-before.json", "cache-after.json", "warmup-results.json", "prefix-reset.json", "warmup-retries.json",
               "aiperf.log", "aiperf-command.json", "requests-verified.csv", "result.json"]
    if (folder / "gateway.log").exists():
        members.extend(("gateway.log", "gateway.yaml", "gateway-command.json"))
    members = [name for name in members if (folder / name).exists()]
    cmd = ["tar", "-I", "gzip -1", "-cf", "raw-aiperf.tar.gz.new", *members]
    subprocess.run(cmd, cwd=folder, check=True, timeout=300)
    (folder / "raw-aiperf.tar.gz.new").replace(folder / "raw-aiperf.tar.gz")
    native.save(folder / "archive-sha256.json", {"raw-aiperf.tar.gz": data.file_hash(folder / "raw-aiperf.tar.gz")})
