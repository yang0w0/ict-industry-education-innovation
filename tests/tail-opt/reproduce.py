#!/usr/bin/env python3
"""Frozen four-node mock comparison for the tail-latency switches.

The default run replays one finite trace. It does not start the 600 second mode.
Raw CSV stays in the evidence directory and is not part of the git commit.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import socket
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KEY = "sk-tail-opt-local"
MODEL = "mock"
UNITS = 512
FAST_BASE_MS = 438
SLOW_BASE_MS = 876
TPOT_NS = 9_500_000
TRACE_COUNT = 20000
WARM_COUNT = 256


def evidence_root() -> Path:
    raw = os.environ.get("MAAS_GATEWAY_ARTIFACTS_ROOT", "").strip()
    if raw:
        path = Path(raw)
        if not path.is_absolute():
            raise SystemExit("MAAS_GATEWAY_ARTIFACTS_ROOT must be absolute")
        return path / "tail-opt-closed-60s"
    return ROOT.parent / "tail-opt-closed-60s"


def run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None, log: Path | None = None) -> None:
    merged = os.environ.copy()
    merged.update(env or {})
    proc = subprocess.run(cmd, cwd=cwd, env=merged, capture_output=True)
    text = proc.stdout.decode("utf-8", "replace") + "\n" + proc.stderr.decode("utf-8", "replace")
    if log:
        log.write_text(text, encoding="utf-8")
    if proc.returncode != 0:
        raise SystemExit(f"command failed ({proc.returncode}): {' '.join(cmd)}\n{text[-2000:]}")


def spawn(cmd: list[str], log_path: Path, env: dict[str, str]) -> subprocess.Popen:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = log_path.open("w", encoding="utf-8")
    merged = os.environ.copy()
    merged.update(env)
    return subprocess.Popen(cmd, cwd=ROOT, env=merged, stdout=handle, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)


def stop(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_http(url: str, proc: subprocess.Popen, timeout: float) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit(f"process exited before {url}")
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status < 500:
                    return
        except Exception:
            time.sleep(0.2)
    raise SystemExit(f"timed out waiting for {url}")


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(ordered) - 1) * p
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    frac = rank - lo
    return ordered[lo] * (1 - frac) + ordered[hi] * frac


def mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def write_config(path: Path, arm: dict, ports: list[int], listen: str) -> None:
    members = arm.get("members", ["node-1", "node-3"])
    text = f"""server:
  listen: "{listen}"
auth:
  api_keys: ["{KEY}"]
upstream:
  max_conns_per_host: 512
  max_idle_conns_per_host: 512
metrics:
  enabled: true
  miss_tail:
    enabled: {str(arm.get("miss_tail", False)).lower()}
    capacity: 4096
    window_ms: 10000
    slow_fraction: 0.01
routing:
  strategy: {arm["strategy"]}
  max_concurrency_per_instance: 512
  ttft_normalize_ms: 3000
  tie_epsilon: 0.002
  queue:
    enabled: true
    short_capacity: 2048
    long_capacity: 2048
    max_wait_ms: 2000
    retry_interval_ms: 1
  admission:
    enabled: {str(arm.get("admission", False)).lower()}
    fallback: "off"
    default:
      max_inflight_requests: 512
      max_conns: 512
  input_isolation:
    enabled: {str(arm.get("isolation", False)).lower()}
    input_token_threshold: 1024
    members: [{", ".join(json.dumps(item) for item in members)}]
    reserved_slots: 64
    overflow: supplemental
models:
  - name: {MODEL}
    backend_model: {MODEL}
    endpoints:
      - {{id: node-1, url: "http://127.0.0.1:{ports[0]}", weight: 1}}
      - {{id: node-2, url: "http://127.0.0.1:{ports[1]}", weight: 1}}
      - {{id: node-3, url: "http://127.0.0.1:{ports[2]}", weight: 1}}
      - {{id: node-4, url: "http://127.0.0.1:{ports[3]}", weight: 1}}
cache:
  enabled: true
  l1: {{max_entries: 10000, ttl_seconds: 600}}
  l2: {{driver: memory, ttl_seconds: 600}}
  miss_conversion:
    enabled: false
"""
    path.write_text(text, encoding="utf-8")


def renumber_trace(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for number, row in enumerate(rows, start=1):
        row["i"] = number
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def load_trace_classes(path: Path) -> dict[int, str]:
    classes = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            classes[int(row["i"])] = row.get("input_class") or "unspecified"
    return classes


def summarize(csv_path: Path, classes: dict[int, str]) -> dict:
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8", newline="")))
    sent = [row for row in rows if row.get("request_state") != "outside_send_window"]
    measured = [row for row in sent if row.get("warmup") != "true"]
    success = [row for row in measured if row.get("request_state") == "completed" and row.get("status_code") == "200"]
    failed = [row for row in measured if row not in success]

    def ttft(row: dict) -> float | None:
        raw = row.get("first_content_elapsed_ns") or ""
        if raw:
            return int(raw) / 1e6
        visible = row.get("first_visible_content_ttft_ms") or ""
        return float(visible) if visible else None

    def tpot(row: dict) -> float | None:
        first = row.get("first_content_elapsed_ns") or ""
        last = row.get("last_content_elapsed_ns") or ""
        try:
            completion = int(row.get("completion_tokens") or "0")
        except ValueError:
            return None
        if not first or not last or completion <= 1:
            return None
        return (int(last) - int(first)) / 1e6 / (completion - 1)

    def pack(subset: list[dict]) -> dict:
        ttfts = [value for value in (ttft(row) for row in subset) if value is not None]
        tpots = [value for value in (tpot(row) for row in subset) if value is not None]
        zero_gap = 0
        for row in subset:
            first = row.get("first_content_elapsed_ns") or ""
            last = row.get("last_content_elapsed_ns") or ""
            if first and last and int(last) == int(first):
                zero_gap += 1
        return {
            "count": len(subset),
            "ttft_observed": len(ttfts),
            "ttft_mean_ms": mean(ttfts),
            "ttft_p99_ms": percentile(ttfts, 0.99),
            "tpot_observed": len(tpots),
            "tpot_mean_ms": mean(tpots),
            "tpot_p99_ms": percentile(tpots, 0.99),
            "zero_content_gap": zero_gap,
        }

    kinds = {}
    for row in measured:
        kinds[row.get("kind") or ""] = kinds.get(row.get("kind") or "", 0) + 1
    new_hits = [
        row for row in success
        if row.get("kind") == "new" and row.get("cache_status") in {"HIT", "MERGED"}
    ]
    buckets = {}
    for label in ("short", "long", "unspecified"):
        chosen = []
        for row in success:
            try:
                index = int(row.get("trace_index") or row.get("index") or "-1")
            except ValueError:
                index = -1
            if classes.get(index, "unspecified") == label:
                chosen.append(row)
        buckets[label] = pack(chosen)
    nodes = {}
    for row in success:
        nodes[row.get("backend_id") or ""] = nodes.get(row.get("backend_id") or "", 0) + 1
    codes = {}
    for row in measured:
        code = row.get("status_code") or row.get("request_state") or ""
        codes[code] = codes.get(code, 0) + 1
    started = [row.get("started_at") or "" for row in measured if row.get("started_at")]
    return {
        "rows": len(rows),
        "outside_send_window": len(rows) - len(sent),
        "measured": len(measured),
        "success": len(success),
        "failed": len(failed),
        "kinds": kinds,
        "new_false_hits": len(new_hits),
        "status": codes,
        "nodes": nodes,
        "all": pack(success),
        "miss": pack([row for row in success if row.get("cache_status") == "MISS"]),
        "hit": pack([row for row in success if row.get("cache_status") in {"HIT", "MERGED"}]),
        "new": pack([row for row in success if row.get("kind") == "new"]),
        "repeat": pack([row for row in success if row.get("kind") != "new"]),
        "input_buckets": buckets,
        "first_started": min(started) if started else "",
        "last_started": max(started) if started else "",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--allow-long", action="store_true")
    args = parser.parse_args()
    if args.seconds != 60 and not args.allow_long:
        raise SystemExit("600 second mode is available only with --allow-long; it was not started")
    if args.seconds <= 0:
        raise SystemExit("seconds must be positive")

    out = evidence_root()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    env = {"MAAS_GATEWAY_PROJECT_ROOT": str(ROOT), "MAAS_GATEWAY_API_KEY": KEY, "GOMAXPROCS": "1"}
    bindir = out / "bin"
    bindir.mkdir()
    run(["go", "build", "-o", str(bindir / "gateway.exe"), "./cmd/gateway"], ROOT, env)
    run(["go", "build", "-o", str(bindir / "mock.exe"), "./services/mock-backend"], ROOT, env)
    run(["go", "build", "-o", str(bindir / "loadgen.exe"), "./tools/loadgen"], ROOT, env)

    measured_count = TRACE_COUNT if args.seconds == 60 else max(1, int(TRACE_COUNT * args.seconds / 60))
    warm_path = out / "warm.jsonl"
    measured_path = out / "measured.jsonl"
    common = [str(bindir / "loadgen.exe"), "-model", MODEL, "-repeat-mode", "semantic", "-repeat-ratio", "0.5",
              "-dataset-size", "64", "-max-tokens", str(UNITS), "-input-length-mix", "alternating",
              "-rps", "0", "-warmup", "0", "-duration", f"{args.seconds}s"]
    run(common + ["-trace-seed", "20261030", "-trace-count", str(WARM_COUNT), "-trace-out", str(warm_path)], ROOT, env, out / "warm-generate.log")
    run(common + ["-trace-seed", "20261029", "-trace-count", str(measured_count), "-trace-out", str(measured_path)], ROOT, env, out / "measured-generate.log")
    renumber_trace(warm_path)
    renumber_trace(measured_path)
    warm_rows = [json.loads(line) for line in warm_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    warm_rows = [row for row in warm_rows if row.get("kind") == "repeat"]
    for number, row in enumerate(warm_rows, start=1):
        row["i"] = number
    warm_path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in warm_rows), encoding="utf-8")
    warm_keys = {(row.get("prompt"), row.get("system")) for row in warm_rows}
    leaked = 0
    for line in measured_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("kind") == "new" and (row.get("prompt"), row.get("system")) in warm_keys:
            leaked += 1
    if leaked:
        raise SystemExit(f"measured new prompts were warmed as identical text: {leaked}")
    classes = load_trace_classes(measured_path)

    arms = [
        {"name": "weighted_l3_off", "strategy": "weighted_cost"},
        {"name": "first_token_l3_off", "strategy": "first_token"},
        {"name": "miss_tail_only", "strategy": "first_token", "miss_tail": True},
        {"name": "input_isolation", "strategy": "first_token", "isolation": True},
        {"name": "admission", "strategy": "first_token", "admission": True},
    ]
    protocol = {
        "seconds_requested": args.seconds,
        "long_mode_started": args.seconds != 60,
        "mode": "closed_loop_send_window",
        "send_seconds": args.seconds,
        "drain_seconds": 30,
        "concurrency": 1000,
        "nodes": ["fast", "slow", "fast", "slow"],
        "base_latency_ms": [FAST_BASE_MS, SLOW_BASE_MS, FAST_BASE_MS, SLOW_BASE_MS],
        "tpot_duration_ns": TPOT_NS,
        "output_units": UNITS,
        "semantic_ratio": 0.5,
        "trace_count": measured_count,
        "warm_count": WARM_COUNT,
        "trace_sha256": sha256(measured_path),
        "warm_sha256": sha256(warm_path),
        "input_length_mix": "alternating",
        "isolation_members": ["node-1", "node-3"],
        "reserved_slots": 64,
        "admission_inflight": 512,
        "admission_conns": 512,
        "l3": "not_started",
        "note": "Mock work units are not tokenizer counts. One minute is not an official 10-minute score.",
    }
    (out / "protocol.json").write_text(json.dumps(protocol, indent=2), encoding="utf-8")
    results = []
    try:
        for arm in arms:
            arm_dir = out / arm["name"]
            arm_dir.mkdir()
            (arm_dir / "warm").mkdir()
            (arm_dir / "measured").mkdir()
            ports = [free_port() for _ in range(4)]
            gateway_port = free_port()
            listen = f"127.0.0.1:{gateway_port}"
            mocks = []
            for index, port in enumerate(ports):
                cmd = [str(bindir / "mock.exe"), "-addr", f"127.0.0.1:{port}", "-node-id", f"node-{index + 1}",
                       "-model-name", MODEL, "-base-latency-ms", str(FAST_BASE_MS if index % 2 == 0 else SLOW_BASE_MS),
                       "-tpot-duration", f"{TPOT_NS}ns", "-tokens-min", str(UNITS), "-tokens-max", str(UNITS),
                       "-max-inflight", "512", "-queue-threshold", "16", "-queue-slope-ms", "4",
                       "-max-queue-delay-ms", "400", "-tpot-batch-profile", "weak", "-prefix-cache-capacity", "0",
                       "-diagnostic-timings", "-stage-timing-header"]
                mocks.append(spawn(cmd, arm_dir / f"mock-{index + 1}.log", env))
            for proc, port in zip(mocks, ports):
                wait_http(f"http://127.0.0.1:{port}/health", proc, 20)
            config_path = arm_dir / "gateway.yaml"
            write_config(config_path, arm, ports, listen)
            run([str(bindir / "gateway.exe"), "-config", str(config_path), "-check-config"], ROOT, env, arm_dir / "check.log")
            gateway = spawn([str(bindir / "gateway.exe"), "-config", str(config_path), "-routing", "dynamic"], arm_dir / "gateway.log", env)
            try:
                wait_http(f"http://{listen}/readyz", gateway, 30)
                run([str(bindir / "loadgen.exe"), "-trace", str(warm_path), "-url", f"http://{listen}", "-key", KEY,
                     "-model", MODEL, "-concurrency", "64", "-label", arm["name"] + "-warm", "-out-dir", str(arm_dir / "warm")],
                    ROOT, env, arm_dir / "warm.log")
                started = time.time()
                measured_csv = arm_dir / "measured" / "requests.csv"
                run([str(bindir / "loadgen.exe"), "-trace", str(measured_path), "-url", f"http://{listen}", "-key", KEY,
                     "-model", MODEL, "-concurrency", "1000", "-connection-warm", "1000", "-dial-concurrency", "128",
                     "-trace-send-for", f"{args.seconds}s", "-drain", "30s", "-request-timeout", "60s",
                     "-label", arm["name"], "-out-dir", str(arm_dir / "measured"), "-csv", str(measured_csv)],
                    ROOT, env, arm_dir / "measured.log")
                elapsed = time.time() - started
                csv_path = measured_csv
                summary = summarize(csv_path, classes)
                summary["wall_seconds"] = elapsed
                summary["arm"] = arm
                if arm.get("miss_tail"):
                    request = urllib.request.Request(f"http://{listen}/debug/miss-tail", headers={"Authorization": f"Bearer {KEY}"})
                    try:
                        with urllib.request.urlopen(request, timeout=5) as response:
                            (arm_dir / "miss-tail.json").write_text(response.read().decode("utf-8"), encoding="utf-8")
                    except Exception as exc:
                        (arm_dir / "miss-tail.json").write_text(json.dumps({"error": str(exc)}), encoding="utf-8")
                request = urllib.request.Request(f"http://{listen}/debug/pressure", headers={"Authorization": f"Bearer {KEY}"})
                try:
                    with urllib.request.urlopen(request, timeout=5) as response:
                        (arm_dir / "pressure.json").write_text(response.read().decode("utf-8"), encoding="utf-8")
                except Exception as exc:
                    (arm_dir / "pressure.json").write_text(json.dumps({"error": str(exc)}), encoding="utf-8")
                (arm_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
                results.append(summary)
            finally:
                stop(gateway)
                for proc in mocks:
                    stop(proc)
    finally:
        (out / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps({"evidence": str(out), "arms": [item["arm"]["name"] for item in results]}, indent=2))


if __name__ == "__main__":
    main()
