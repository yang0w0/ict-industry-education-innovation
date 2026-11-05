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
    # Historical summary helpers remain importable; new runs use audited windows.
    from verify_fixes import main as verified_main
    verified_main()


if __name__ == "__main__":
    main()
