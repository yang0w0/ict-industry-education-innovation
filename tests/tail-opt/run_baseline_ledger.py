#!/usr/bin/env python3
"""Replay one frozen trace three times and record a read-only baseline.

This does not change gateway, mock, or loadgen behavior. It rebuilds the
current binaries, copies the already frozen trace, and repeats the first_off
configuration from tests/tail-opt/verify_fixes.py. The only difference from
the documented 60s run is a longer send window, so each round can clear
10,000 completed samples. Mock delays, routing, cache, and the trace bytes
stay fixed.

Rounds that fail stop the process. A shortfall below 10,000 measured rows
is a failure, not a reason to drop samples.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import threading
import time
import urllib.request
from pathlib import Path

import reproduce as base

ARTIFACTS_ROOT = Path(os.environ.get("MAAS_GATEWAY_ARTIFACTS_ROOT", base.ROOT.parent)).resolve()
FROZEN = ARTIFACTS_ROOT / "tail-fixed-20261029-173418"
EXPECTED_TRACE = "07b74070a56f81ee7b138c6a607fd32e4b1d7c2d90e252f035edfda18a9877d8"
EXPECTED_WARM = "b2968ebfb01d8b58cacdc933414d914343a6c16063e8d0256b564fb3a411b922"
EXPECTED_TRAIN = "f7cd7e60ab8936b3152151c2e9f5764f6d28ba93f17d3a5b720de3ecfdb40cc1"
SEND_SECONDS = 150
ROUNDS = 3
ACTIVE = ARTIFACTS_ROOT / "baseline-ledger-active.path"


def save(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".writing")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def semantic_config(cfg: dict) -> dict:
    cloned = json.loads(json.dumps(cfg))
    cloned["server"]["listen"] = "127.0.0.1:0"
    for endpoint in cloned["models"][0]["endpoints"]:
        endpoint["url"] = "http://mock/" + endpoint["id"]
    corpus = cloned["cache"]["miss_conversion"].get("corpus")
    if corpus:
        cloned["cache"]["miss_conversion"]["corpus"] = "independent-corpus.jsonl"
    return cloned


def config_hash(cfg: dict) -> str:
    raw = json.dumps(semantic_config(cfg), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def http_json(url: str, payload=None, timeout=2.0):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Authorization": "Bearer " + base.KEY, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


def copy_checked(src: Path, dst: Path, expected: str) -> str:
    shutil.copy2(src, dst)
    digest = base.sha256(dst)
    if digest != expected:
        raise SystemExit(f"trace hash mismatch for {src.name}: {digest} != {expected}")
    return digest


def build(binaries: Path, out: Path, env: dict) -> None:
    binaries.mkdir(parents=True)
    for name, target in [("gateway", "./cmd/gateway"), ("mock", "./services/mock-backend"), ("loadgen", "./tools/loadgen")]:
        base.run(["go", "build", "-o", str(binaries / (name + ".exe")), target], base.ROOT, env, out / (name + "-build.log"))


def gateway_config(gp: int, ports: list[int], corpus: Path) -> dict:
    return dict(
        server=dict(listen=f"127.0.0.1:{gp}"),
        auth=dict(api_keys=[base.KEY], key_tenants={base.KEY: "tail-test"}),
        upstream=dict(max_idle_conns=2048, max_idle_conns_per_host=512, max_conns_per_host=512, max_concurrent_dials=16),
        metrics=dict(
            enabled=True,
            miss_tail=dict(enabled=False, capacity=8192),
            latency_phases=dict(enabled=True, capacity=8192, slow_fraction=0.01),
        ),
        routing=dict(
            strategy="first_token",
            max_concurrency_per_instance=512,
            ttft_normalize_ms=3000,
            tie_epsilon=0.002,
            queue=dict(enabled=True, short_capacity=2048, long_capacity=2048, max_wait_ms=2000, retry_interval_ms=1),
            input_isolation=dict(enabled=False, input_token_threshold=4000, members=["node-1", "node-3"], reserved_slots=64, overflow="supplemental"),
            admission=dict(enabled=False, fallback="off", default=dict(max_inflight_requests=512, max_conns=512)),
        ),
        models=[dict(
            name="mock",
            backend_model="mock",
            endpoints=[dict(id=f"node-{i+1}", url=f"http://127.0.0.1:{port}", weight=1) for i, port in enumerate(ports)],
        )],
        cache=dict(
            enabled=True,
            l1=dict(max_entries=10000, ttl_seconds=600),
            l2=dict(driver="memory", ttl_seconds=600),
            miss_conversion=dict(enabled=False, corpus=str(corpus), min_repeats=3, max_preheat=128, tail_only=True),
        ),
    )


def mock_cmd(binary: Path, port: int, index: int) -> list[str]:
    return [
        str(binary), "-addr", f"127.0.0.1:{port}", "-node-id", f"node-{index+1}", "-model-name", "mock",
        "-base-latency-ms", str(438 if index % 2 == 0 else 876),
        "-tpot-duration", "9500000ns", "-tokens-min", "512", "-tokens-max", "512",
        "-max-inflight", "512", "-queue-threshold", "16", "-queue-slope-ms", "4",
        "-max-queue-delay-ms", "400", "-tpot-batch-profile", "weak",
        "-prefix-cache-capacity", "0", "-diagnostic-timings", "-stage-timing-header",
    ]


def scrape_loop(folder: Path, ports: list[int], gateway: str, stop: threading.Event, status) -> None:
    path = folder / "load-samples.jsonl"
    with path.open("w", encoding="utf-8") as handle:
        while not stop.is_set():
            record = {"t": time.time(), "nodes": []}
            for index, port in enumerate(ports):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/admin/status", timeout=0.8) as response:
                        body = json.load(response)
                    body["node"] = f"node-{index+1}"
                    record["nodes"].append(body)
                except Exception as exc:
                    record["nodes"].append({"node": f"node-{index+1}", "error": str(exc)})
            try:
                record["pressure"] = http_json(gateway + "/debug/pressure", timeout=0.8)
            except Exception as exc:
                record["pressure_error"] = str(exc)
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            handle.flush()
            status(phase="measuring", samples_scraped=path.stat().st_size, heartbeat=record["t"])
            stop.wait(1.0)


def run_round(out: Path, binaries: Path, trace: Path, warm: Path, number: int, env: dict, status) -> dict:
    folder = out / f"round-{number}"
    folder.mkdir()
    (folder / "warm").mkdir()
    (folder / "measured").mkdir()
    ports = [base.free_port() for _ in range(4)]
    gp = base.free_port()
    url = f"http://127.0.0.1:{gp}"
    owned = []
    stop = threading.Event()
    scraper = None
    try:
        status(phase="starting", round=number)
        for index, port in enumerate(ports):
            proc = base.spawn(mock_cmd(binaries / "mock.exe", port, index), folder / f"mock-{index+1}.log", env)
            owned.append(proc)
            base.wait_http(f"http://127.0.0.1:{port}/health", proc, 20)
        corpus = folder / "independent-corpus.jsonl"
        corpus.write_text("", encoding="utf-8")
        cfg = gateway_config(gp, ports, corpus)
        save(folder / "gateway.json", cfg)
        digest = config_hash(cfg)
        if number > 1:
            previous = (out / "round-1" / "config-hash.txt").read_text(encoding="utf-8").strip()
            if digest != previous:
                raise SystemExit("semantic config hash drifted between rounds")
        (folder / "config-hash.txt").write_text(digest, encoding="utf-8")
        gateway = base.spawn([str(binaries / "gateway.exe"), "-config", str(folder / "gateway.json")], folder / "gateway.log", env)
        owned.append(gateway)
        base.wait_http(url + "/readyz", gateway, 60)
        status(phase="warming", round=number)
        base.run(
            [str(binaries / "loadgen.exe"), "-trace", str(warm), "-url", url, "-key", base.KEY, "-model", "mock",
             "-concurrency", "64", "-label", "warm", "-out-dir", str(folder / "warm")],
            base.ROOT, env, folder / "warm.log",
        )
        before = http_json(url + "/debug/pressure", timeout=5)
        save(folder / "pressure-before.json", before)
        status(phase="measuring", round=number, directory=str(folder))
        scraper = threading.Thread(
            target=scrape_loop,
            args=(folder, ports, url, stop, lambda **fields: status(round=number, **fields)),
            daemon=True,
        )
        scraper.start()
        started = time.time()
        base.run(
            [str(binaries / "loadgen.exe"), "-trace", str(trace), "-url", url, "-key", base.KEY, "-model", "mock",
             "-concurrency", "1000", "-connection-warm", "1000", "-dial-concurrency", "128",
             "-trace-send-for", f"{SEND_SECONDS}s", "-drain", "30s", "-request-timeout", "30s",
             "-label", f"baseline-r{number}", "-out-dir", str(folder / "measured"),
             "-csv", str(folder / "measured" / "requests.csv")],
            base.ROOT, env, folder / "measured.log",
        )
        ended = time.time()
        stop.set()
        scraper.join(timeout=5)
        after = http_json(url + "/debug/pressure", timeout=5)
        save(folder / "pressure-after.json", after)
        save(folder / "cache-after.json", http_json(url + "/debug/cache", timeout=5))
        save(folder / "latency-phases.json", http_json(url + "/debug/latency-phases", timeout=10))
        meta = {
            "round": number,
            "directory": str(folder),
            "config_sha256": digest,
            "send_seconds": SEND_SECONDS,
            "wall_seconds": ended - started,
            "gateway": url,
            "ports": ports,
            "pressure_before": before,
            "pressure_after": after,
        }
        save(folder / "round-meta.json", meta)
        status(phase="round-complete", round=number, wall_seconds=round(ended - started, 1))
        return meta
    finally:
        stop.set()
        for proc in reversed(owned):
            base.stop(proc)
            try:
                proc.wait(timeout=10)
            except Exception:
                proc.kill()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="")
    parser.add_argument("--from-round", type=int, default=1)
    args = parser.parse_args()
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path(args.out) if args.out else ARTIFACTS_ROOT / f"baseline-ledger-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    ACTIVE.write_text(str(out), encoding="utf-8")
    env = {"GOMAXPROCS": "1", "MAAS_GATEWAY_PROJECT_ROOT": str(base.ROOT)}
    state = {"phase": "init", "directory": str(out)}
    lock = threading.Lock()

    def status(**fields):
        with lock:
            state.update(fields)
            save(out / "status.json", state)
            print(json.dumps({k: v for k, v in state.items() if k != "pressure_before"}, ensure_ascii=False), flush=True)

    try:
        binaries = out / "bin"
        if args.from_round <= 1 or not (out / "protocol.json").exists():
            status(phase="copying-trace")
            trace = copy_checked(FROZEN / "measured.jsonl", out / "measured.jsonl", EXPECTED_TRACE)
            warm = copy_checked(FROZEN / "warm.jsonl", out / "warm.jsonl", EXPECTED_WARM)
            training = copy_checked(FROZEN / "training.jsonl", out / "training.jsonl", EXPECTED_TRAIN)
            status(phase="building")
            build(binaries, out, {})
        else:
            trace = base.sha256(out / "measured.jsonl")
            warm = base.sha256(out / "warm.jsonl")
            training = base.sha256(out / "training.jsonl")
            if trace != EXPECTED_TRACE or warm != EXPECTED_WARM or training != EXPECTED_TRAIN:
                raise SystemExit("refusing to resume: frozen trace hash changed")
            for name in ("gateway.exe", "mock.exe", "loadgen.exe"):
                if not (binaries / name).exists():
                    raise SystemExit(f"refusing to resume: missing {name}")
        protocol = {
            "arm": "first_off",
            "rounds": ROUNDS,
            "send_seconds": SEND_SECONDS,
            "drain_seconds": 30,
            "request_timeout_seconds": 30,
            "concurrency": 1000,
            "connection_warm": 1000,
            "seed": 20261029,
            "training_seed": 20261030,
            "dataset_size": 64,
            "output_units": 512,
            "nodes": ["fast", "slow", "fast", "slow"],
            "mock": {
                "base_latency_ms": [438, 876, 438, 876],
                "tpot_duration_ns": 9500000,
                "tokens": [512, 512],
                "max_inflight": 512,
                "queue_threshold": 16,
                "queue_slope_ms": 4,
                "max_queue_delay_ms": 400,
                "batch_profile": "weak",
                "prefix_cache_capacity": 0,
            },
            "routing_strategy": "first_token",
            "pools": "off",
            "l3": "off",
            "admission": "off",
            "input_isolation": "off",
            "latency_phases_capacity": 8192,
            "gomaxprocs": 1,
            "trace_sha256": trace,
            "warm_sha256": warm,
            "training_sha256": training,
            "frozen_from": str(FROZEN),
            "binaries": {path.name: base.sha256(path) for path in binaries.glob("*.exe")},
            "note": "Send window is 150s so each round can exceed 10000 completions. Trace bytes, mock flags, and gateway config match the frozen first_off arm. Pools stay off.",
        }
        if args.from_round <= 1 or not (out / "protocol.json").exists():
            save(out / "protocol.json", protocol)
        for number in range(args.from_round, ROUNDS + 1):
            run_round(out, binaries, out / "measured.jsonl", out / "warm.jsonl", number, env, status)
        status(phase="analyzing")
        import analyze_baseline_ledger
        analyze_baseline_ledger.analyze(out)
        status(phase="complete")
    except BaseException as exc:
        status(phase="failed", error=f"{type(exc).__name__}: {exc}")
        raise


if __name__ == "__main__":
    main()
