"""Prepare a cold, isolated arm and record native AIPerf evidence on the same host."""
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import shutil
import signal
import subprocess
import tempfile
import threading
import time

import native
from preflight_checks import launch, observe, reset_prefix, reset_redis, wait_stores
from bootstrap import gpu_snapshot
import generate_workload as data
from answer_audit import committed_anchors
from replay_audit import PublicationAudit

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


def frozen_trace(folder, duration, rate, namespace):
    source = read(ARCHIVED / "workload-manifest.json")
    count = 20 * round(duration * rate / 20)
    if not 20 <= count <= source["count"]:
        raise ValueError("Trace size is outside the frozen corpus")
    block = source["mix_block"]
    block_size = sum(block.values())
    quotas = Counter({kind: count * weight // block_size for kind, weight in block.items()})
    for categories in (data.HARD, data.BYPASS):
        missing = count // 10 - sum(quotas[kind] for kind in categories)
        order = sorted(categories, key=lambda kind: count * block[kind] % block_size, reverse=True)
        for kind in order[:missing]:
            quotas[kind] += 1
    assert sum(quotas.values()) == count

    rng = random.Random(source["seed"] + namespace - source["dataset_id"] + 1_000_003)
    # Poisson arrivals conditioned on the offered count, shared by both arms.
    times = sorted(rng.uniform(0, duration * 1000) for _ in range(count))
    counts = Counter()
    written = 0
    with (
        (folder / "requests.jsonl").open("x", encoding="utf-8") as requests,
        (folder / "labels.jsonl").open("x", encoding="utf-8") as labels,
    ):
        rows = zip(data.jsonl(ARCHIVED / "requests.jsonl"), data.jsonl(ARCHIVED / "labels.jsonl"), strict=True)
        for request, label in rows:
            if request["session_id"] != label["id"]:
                raise ValueError("Frozen request and label do not match")
            kind = label["kind"]
            if counts[kind] >= quotas[kind]:
                continue
            timestamp = min(round(times[written], 3), duration * 1000 - .001)
            data.append_row(requests, request | {"timestamp": timestamp})
            data.append_row(labels, label | {"scheduled_ms": timestamp})
            counts[kind] += 1
            written += 1
            if written == count:
                break
    if counts != quotas:
        raise ValueError("Frozen corpus cannot supply the requested traffic mix")

    shutil.copyfile(ARCHIVED / "warmup.jsonl", folder / "warmup.jsonl")
    manifest = {key: source[key] for key in ("warmup_anchors", "mix_block", "tool_supported", "token_basis")}
    manifest.update(
        seed=source["seed"] + namespace - source["dataset_id"],
        dataset_id=namespace, count=count, counts=dict(counts),
        unique_payloads_including_warmup=count + source["warmup_anchors"],
        rates_pct={kind: n * 100 / count for kind, n in counts.items()},
        duration_s=duration, target_rps=rate, trace_rps=count / duration,
        arrival_distribution="Poisson conditioned on count", source_frozen_sha256=source["sha256"],
        sha256={name: data.file_hash(folder / name) for name in source["sha256"]},
    )
    native.save(folder / "workload-manifest.json", manifest)


def workload(name, duration, rate, namespace):
    if rate is None:
        return ARCHIVED
    folder = ROOT / "workloads" / name
    folder.mkdir(parents=True)
    frozen_trace(folder, duration, rate, namespace)
    audit_log = folder / "tokenizer-audit.log"
    with audit_log.open("wb") as log:
        subprocess.run([str(native.INFER.with_name("python")), "-B", str(ROOT/"audit_workload.py"),
                        str(folder), str(native.MODEL), str(folder)], env=native.BASE | {
                            "CUDA_VISIBLE_DEVICES":"", "RAYON_NUM_THREADS":"8"},
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=240)
    manifest = read(folder/"workload-manifest.json")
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
    if gateway:
        origin_answers = {row["anchor"]: row["answer"] for row in warmed}
        written = committed_anchors(stack["redis"], {
            seed["session_id"]: (seed["payload"], origin_answers[seed["session_id"]]) for seed in seeds
        })
        native.save(folder / "cache-anchor-texts.json", written)
    return len(warmed)


class C64Monitor:
    def __init__(self, folder):
        self.path = folder / "gateway.log"
        self.position = self.path.stat().st_size
        self.recent = deque()
        self.recent_bad = 0
        self.statuses = Counter()
        self.failure_scopes = Counter()
        self.errors = Counter()
        self.rejections = Counter()
        self.transitions = []
        self.stop_reason = None

    def scan(self):
        with self.path.open("rb") as log:
            log.seek(self.position)
            while line := log.readline():
                if not line.endswith(b"\n"):
                    break
                self.position = log.tell()
                if not line.startswith(b"{"):
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get("msg") == "breaker_transition":
                    fields = ("ts", "instance", "previous", "breaker", "healthy", "reason",
                              "probe_error", "live_instances", "serving_instances")
                    self.transitions.append({key: event[key] for key in fields if key in event})
                    if event.get("breaker") == "open" and event.get("previous") != "open" and event.get("healthy"):
                        self.stop_reason = self.stop_reason or "healthy_replica_ejected"
                if not (event.get("request_id") and isinstance(event.get("status"), int)):
                    continue
                status = event["status"]
                self.statuses[status] += 1
                if status >= 500:
                    self.failure_scopes[event.get("upstream_failure_scope") or "other"] += 1
                    if event.get("error"):
                        self.errors[str(event["error"])[:240]] += 1
                    if event.get("queue_capacity_admission_reason"):
                        self.rejections[event["queue_capacity_admission_reason"]] += 1
                now = time.monotonic()
                bad = status in (502, 503)
                self.recent.append((now, bad))
                self.recent_bad += bad
                while self.recent and now-self.recent[0][0] > 30:
                    self.recent_bad -= self.recent.popleft()[1]
                if self.recent_bad >= 32 and self.recent_bad >= .1 * len(self.recent):
                    self.stop_reason = self.stop_reason or "sustained_502_503_burst"

    def save(self, folder):
        native.save(folder / "c64-live-evidence.json", {
            "stop_reason": self.stop_reason, "gateway_http_statuses": dict(self.statuses),
            "upstream_failure_scopes": dict(self.failure_scopes), "common_errors": self.errors.most_common(12),
            "admission_rejections": dict(self.rejections), "breaker_transitions": self.transitions,
            "burst_definition": ">=32 HTTP 502/503 and >=10% of completions over up to 30 seconds",
        })


def arm(owned, stack, name, inputs, duration, gateway, workers=None, namespace=None, concurrency=64):
    folder = ROOT / name
    folder.mkdir()
    manifest = read(inputs / "workload-manifest.json")
    audited = read(ROOT/"workload-manifest.json") if inputs == ARCHIVED else manifest
    if (manifest["tool_supported"] or manifest["warmup_anchors"] != 72
        or audited["sha256"] != manifest["sha256"] or not audited["tokenizer_validation"]["passed"]):
        raise RuntimeError("Unexpected changes to the archived benchmark workload or tokenizer audit")
    for filename, sha in manifest["sha256"].items():
        if data.file_hash(inputs / filename) != sha:
            raise RuntimeError(f"Invalid workload hash: {filename}")
    fixed = manifest["target_rps"] is not None
    seeds = list(data.jsonl(inputs / "warmup.jsonl"))
    if data.file_hash(inputs / "warmup.jsonl") != read(ROOT / "workload-manifest.json")["sha256"]["warmup.jsonl"]:
        raise RuntimeError("Warmup is not the archived 72-anchor set")
    native.save(folder / "arm-plan.json", {"name": name, "gateway": gateway, "trace_directory": str(inputs),
                 "fixed": fixed, "duration_s": duration, "grace_s": 120, "concurrency": None if fixed else concurrency,
                 "workload": manifest, "workers": workers or (12 if fixed else 4)})
    native.save(folder / "prefix-reset.json", reset_prefix(stack["origins"]))
    empty = reset_redis(stack["redis"])
    native.progress("warmup_started", arm=name, anchors=len(seeds), redis_keys=empty)
    gproc = None
    audit = PublicationAudit(stack["redis"], folder) if gateway else None
    try:
        if gateway:
            audit.start()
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
        argv += ["--fixed-schedule"] if fixed else ["--no-fixed-schedule", "--concurrency", str(concurrency), "--request-count", str(manifest["count"])]
        for port in ports:
            argv += ["--url", f"http://127.0.0.1:{port}"]
        stopped = threading.Event()
        telemetry = threading.Thread(target=observe_telemetry, args=(folder, stack, gateway, stopped), daemon=True)
        telemetry.start()
        start = time.monotonic()
        monitor = C64Monitor(folder) if gateway and not fixed else None
        code = None
        try:
            with tempfile.TemporaryDirectory(prefix="rc-aip-", dir="/tmp") as ipc:
                env = {"TMPDIR": ipc, "AIPERF_DATASET_MMAP_CACHE_ENABLED": "false",
                       "AIPERF_HTTP_CONNECTION_LIMIT": "1024" if fixed else str(max(256, concurrency)),
                       "AIPERF_SERVICE_HEARTBEAT_MISSED_THRESHOLD": "24",
                       "AIPERF_SERVICE_REGISTRATION_TIMEOUT": "180",
                       "TIKTOKEN_CACHE_DIR": str(ROOT / "tiktoken-cache")}
                proc = owned.spawn(folder, "aiperf", argv, env)
                native.progress("aiperf_started", arm=name, seconds=duration, mode="fixed" if fixed else "c64",
                                target_rps=manifest["target_rps"], anchors=count, concurrency=None if fixed else concurrency)
                try:
                    if not monitor:
                        code = proc.wait(duration + 480)
                    else:
                        while proc.poll() is None and time.monotonic() - start < duration + 480:
                            monitor.scan()
                            if monitor.stop_reason:
                                monitor.save(folder)
                                native.progress("c64_stopping_early", arm=name, reason=monitor.stop_reason)
                                proc.send_signal(signal.SIGINT)
                                break
                            time.sleep(.4)
                        try:
                            code = proc.wait(20)
                        except subprocess.TimeoutExpired:
                            if not monitor.stop_reason:
                                raise
                        monitor.scan()
                        monitor.save(folder)
                finally:
                    owned.stop(proc)
        finally:
            stopped.set()
            telemetry.join(25)
            native.save(folder / "native-receipt.json", {"aiperf_exit_code": code, "wall_s": time.monotonic() - start})
        native.save(folder / "cache-after.json", cache_state(stack, gateway))
        if audit is not None:
            audit.snapshot()
        native.progress("aiperf_finished", arm=name, exit_code=code)
    finally:
        try:
            if audit is not None:
                audit.close()
        finally:
            if gproc is not None:
                owned.stop(gproc)
    return folder


def archive(folder):
    members = ["aiperf", "telemetry.jsonl", "arm-plan.json", "native-receipt.json",
               "cache-before.json", "cache-after.json", "cache-anchor-texts.json", "warmup-results.json", "prefix-reset.json", "warmup-retries.json",
               "l3-publications.jsonl","l3-persisted.jsonl","l3-audit.json",
               "aiperf.log", "aiperf-command.json", "requests-verified.csv", "result.json", "c64-live-evidence.json"]
    if (folder / "gateway.log").exists():
        members.extend(("gateway.log", "gateway.yaml", "gateway-command.json"))
    members = [name for name in members if (folder / name).exists()]
    cmd = ["tar", "-I", "gzip -1", "-cf", "raw-aiperf.tar.gz.new", *members]
    subprocess.run(cmd, cwd=folder, check=True, timeout=300)
    (folder / "raw-aiperf.tar.gz.new").replace(folder / "raw-aiperf.tar.gz")
    native.save(folder / "archive-sha256.json", {"raw-aiperf.tar.gz": data.file_hash(folder / "raw-aiperf.tar.gz")})
