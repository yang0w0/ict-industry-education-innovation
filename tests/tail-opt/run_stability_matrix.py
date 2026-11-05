#!/usr/bin/env python3
"""Fresh-process open-loop stability matrix under a frozen, pre-registered protocol.

Every group starts its own Mock set and its own gateway, replays the same
frozen warm trace, then replays a fixed-arrival open-loop trace.  The script
never changes gateway, Mock or loadgen behaviour: the only difference between
arms is one routing configuration key, and the only difference between groups
of one arm is the offered rate and the wall-clock slot it runs in.

Nothing is written into a pre-existing evidence directory: the output folder
must not exist.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reproduce as base
import run_baseline_ledger as frozen
import compact_evidence

# The only per-arm difference is the routing strategy.  `round_robin` is the
# P0 ablation baseline and is selected by the gateway CLI flag, because
# `routing.strategy` in the config file does not accept it.
ARMS = {
    "first_token": {"strategy": "first_token", "cli": []},
    "weighted_cost": {"strategy": "weighted_cost", "cli": []},
    "capacity_aware": {"strategy": "capacity_aware", "cli": []},
    "round_robin": {"strategy": "first_token", "cli": ["-routing=round_robin"]},
}

CRITERIA = {
    "stable_tier_gate": [
        "zero failed requests (transport failure, HTTP 429/503, client deadline timeout)",
        "no missing, duplicated or undisclosed short output",
        "request identity and measurement coverage audit passes",
    ],
    "queue_diagnostic_threshold": 0.20,
    "queue_diagnostic_semantics": (
        "per request: gateway queue_wait / that request's own client TTFT; "
        "then the mean over the slowest ceil(N*1%) successful requests. "
        "Not tail queue_wait mean divided by the population P99."
    ),
    "ablation_entry_conditions": [
        "the rate passes the stable tier gate in every repetition",
        "the tail queue fraction reaches the 20% diagnostic threshold at that rate",
        "the scheduling key has discrimination in the trace (per-node TTFT spread and input class mix)",
    ],
}


def save(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def git_state() -> dict:
    def run(*args: str) -> str:
        proc = subprocess.run(["git", *args], cwd=base.ROOT, capture_output=True, text=True)
        return proc.stdout.strip()

    head = run("rev-parse", "HEAD")
    status = run("status", "--porcelain")
    diff = subprocess.run(["git", "diff", "HEAD"], cwd=base.ROOT, capture_output=True)
    untracked = [line[3:] for line in status.splitlines() if line.startswith("??")]
    tracked_diff = subprocess.run(["git", "diff", "HEAD"], cwd=base.ROOT, capture_output=True).stdout
    return {
        "commit": head,
        "branch": run("rev-parse", "--abbrev-ref", "HEAD"),
        "dirty": bool(status),
        "status_porcelain": status.splitlines(),
        "untracked_files": untracked,
        "worktree_patch_sha256": hashlib.sha256(tracked_diff).hexdigest(),
        "worktree_patch_bytes": len(diff.stdout),
        "note": "commit alone does not describe the measured binary; the patch hash and binary hashes do",
    }


def binary_info(path: Path) -> dict:
    info = {"path": str(path), "sha256": base.sha256(path), "bytes": path.stat().st_size}
    proc = subprocess.run(["go", "version", "-m", str(path)], capture_output=True, text=True)
    if proc.returncode == 0:
        info["build_info"] = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    return info


def make_trace(source: Path, target: Path, count: int, rate: float) -> None:
    """Preserve the frozen request bodies; only the arrival schedule changes."""
    with source.open(encoding="utf-8") as src, target.open("w", encoding="utf-8") as dst:
        for index in range(count):
            try:
                row = json.loads(next(src))
            except StopIteration:
                raise ValueError(f"source contains fewer than {count} records") from None
            row.update(i=index + 1, at_ms=round(index * 1000 / rate), warmup=False)
            dst.write(json.dumps(row, ensure_ascii=False) + "\n")


def build_config(gp: int, ports: list[int], corpus: Path, arm: str) -> dict:
    cfg = frozen.gateway_config(gp, ports, corpus)
    cfg["routing"]["strategy"] = ARMS[arm]["strategy"]
    return cfg


def capture_mock_params(folder: Path, ports: list[int]) -> dict:
    """Read the effective Mock parameters back from the running processes."""
    found = {}
    for index, port in enumerate(ports):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/admin/status", timeout=2) as response:
                found[f"node-{index+1}"] = json.load(response)
        except Exception as exc:
            found[f"node-{index+1}"] = {"error": str(exc)}
    save(folder / "mock-effective-params.json", found)
    return found


def run_group(out: Path, binaries: Path, trace: Path, warm: Path, arm: str, number: int,
              count: int, rate: float, concurrency: int, env: dict, gateway_env: dict) -> dict:
    folder = out / f"r{number}-{arm}-{rate:g}rps"
    folder.mkdir()
    (folder / "warm").mkdir()
    (folder / "measured").mkdir()
    ports = []
    while len(ports) < 5:
        port = base.free_port()
        if port not in ports:
            ports.append(port)
    gp, ports = ports[0], ports[1:]
    owned, scraper, stop = [], None, threading.Event()
    mock_cmds, gateway_cmd = [], None
    try:
        for index, port in enumerate(ports):
            cmd = frozen.mock_cmd(binaries / "mock.exe", port, index)
            mock_cmds.append(cmd)
            proc = base.spawn(cmd, folder / f"mock-{index+1}.log", env)
            owned.append(proc)
            base.wait_http(f"http://127.0.0.1:{port}/health", proc, 20)
        url = f"http://127.0.0.1:{gp}"
        corpus = folder / "independent-corpus.jsonl"
        corpus.write_text("", encoding="utf-8")
        cfg = build_config(gp, ports, corpus, arm)
        save(folder / "gateway.json", cfg)
        save(folder / "config-hash.json", {"semantic_sha256": frozen.config_hash(cfg), "arm": arm})
        gateway_cmd = [str(binaries / "gateway.exe"), "-config", str(folder / "gateway.json"), *ARMS[arm]["cli"]]
        # The gateway may run with its own GOMAXPROCS so that a single-variable
        # control can change only the gateway's CPU parallelism. The Mock and
        # the client always keep the frozen value.
        proc = base.spawn(gateway_cmd, folder / "gateway.log", gateway_env)
        owned.append(proc)
        base.wait_http(url + "/readyz", proc, 60)
        mock_params = capture_mock_params(folder, ports)
        common = [str(binaries / "loadgen.exe"), "-url", url, "-key", base.KEY, "-model", "mock",
                  "-request-timeout", "30s"]
        base.run([*common, "-trace", str(warm), "-concurrency", "64", "-out-dir", str(folder / "warm"),
                  "-label", "warm"], base.ROOT, env, folder / "warm.log")
        # The warmup is fully drained before the measured arrival clock opens.
        scraper = threading.Thread(target=frozen.scrape_loop,
            args=(folder, ports, url, stop, lambda **_: None), daemon=True)
        scraper.start()
        started = time.time()
        base.run([*common, "-trace", str(trace), "-concurrency", str(concurrency),
                  "-connection-warm", "0", "-dial-concurrency", "128",
                  "-trace-timeout", f"{int(count/rate)+90}s", "-drain", "30s",
                  "-out-dir", str(folder / "measured"), "-csv", str(folder / "measured/requests.csv"),
                  "-label", f"{arm}-r{number}"], base.ROOT, env, folder / "measured.log")
        wall = time.time() - started
        metrics_scraped = False
        request = urllib.request.Request(url + "/metrics", headers={"Authorization": "Bearer " + base.KEY})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                (folder / "metrics.prom").write_bytes(response.read())
            metrics_scraped = True
        except Exception as exc:
            save(folder / "metrics-error.json", {"error": str(exc)})
        stop.set()
        scraper.join(timeout=5)
        meta = dict(arm=arm, round=number, rate=rate, count=count, folder=folder.name,
                    trace_sha256=base.sha256(trace), wall_seconds=wall, ports=ports, gateway_port=gp,
                    metrics_scraped=metrics_scraped, mock_effective_params=mock_params,
                    startup=dict(mock=mock_cmds, gateway=gateway_cmd))
        save(folder / "run.json", meta)
        # The round is finished: fold the bulky derived dumps in place so the
        # evidence stays at the size needed to recompute the metrics.
        meta["compaction"] = compact_evidence.compact_folder(folder)
        save(folder / "run.json", meta)
    finally:
        stop.set()
        if scraper:
            scraper.join(timeout=5)
        for proc in reversed(owned):
            base.stop(proc)
            try:
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
                proc.wait(timeout=10)
    return meta


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True,
                        help="frozen directory holding measured.jsonl and warm.jsonl")
    parser.add_argument("--binaries", type=Path, required=True, help="directory holding gateway/mock/loadgen")
    parser.add_argument("--out", type=Path, required=True, help="new evidence directory; must not exist")
    parser.add_argument("--rates", default="120,140,150,160")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--concurrency", type=int, default=4096)
    parser.add_argument("--arm", default="first_token", choices=sorted(ARMS))
    parser.add_argument("--purpose", default="stability verification")
    parser.add_argument("--exploratory", action="store_true",
                        help="mark the run as exploratory: small samples cannot carry a P99 acceptance claim")
    parser.add_argument("--gateway-gomaxprocs", type=int, default=0,
                        help="single-variable control: GOMAXPROCS for the gateway process only; "
                             "the Mock and the client keep the frozen value")
    args = parser.parse_args()
    if args.count < 1 or args.rounds < 1 or args.concurrency < 1:
        parser.error("count, rounds and concurrency must be positive")
    rates = [float(value) for value in args.rates.split(",")]
    if not rates or any(rate <= 0 for rate in rates):
        parser.error("rates must be positive")
    source = args.source.resolve()
    binaries = args.binaries.resolve()
    out = args.out.resolve()
    if out.exists():
        raise SystemExit(f"refusing to overwrite an existing evidence directory: {out}")
    out.mkdir(parents=True)
    env = dict(GOMAXPROCS="1", MAAS_GATEWAY_PROJECT_ROOT=str(base.ROOT))
    gateway_env = dict(env)
    if args.gateway_gomaxprocs > 0:
        gateway_env["GOMAXPROCS"] = str(args.gateway_gomaxprocs)

    # --- freeze everything the run depends on, before the first group starts ---
    scripts = ["run_stability_matrix.py", "analyze_stability.py", "compact_evidence.py",
               "run_attribution.py", "analyze_baseline_ledger.py", "run_baseline_ledger.py",
               "reproduce.py"]
    traces = {}
    for rate in rates:
        trace = out / f"trace-{rate:g}.jsonl"
        make_trace(source / "measured.jsonl", trace, args.count, rate)
        traces[rate] = {"path": trace.name, "sha256": base.sha256(trace)}
    protocol = dict(
        purpose=args.purpose,
        arm=args.arm,
        arm_difference=ARMS[args.arm],
        exploratory=args.exploratory,
        count=args.count,
        rates=rates,
        rounds=args.rounds,
        concurrency=args.concurrency,
        arrival="fixed schedule replay from the frozen trace; open loop; no -trace-send-for window",
        client_connection_warm=0,
        client_dial_concurrency=128,
        client_request_timeout="30s",
        client_drain="30s",
        warmup_trace="complete frozen warm.jsonl, concurrency 64, fully drained before the measured clock",
        output_budget="512 work units per request (frozen request bodies, unchanged)",
        gomaxprocs=1,
        gateway_gomaxprocs=args.gateway_gomaxprocs or 1,
        env={"GOMAXPROCS": "1", "MAAS_GATEWAY_PROJECT_ROOT": "resolved at runtime from the script location",
             "note": "gateway_gomaxprocs overrides GOMAXPROCS for the gateway process only; 1 = frozen protocol"},
        binaries={name: binary_info(binaries / f"{name}.exe") for name in ["gateway", "mock", "loadgen"]},
        scripts={name: base.sha256(Path(__file__).resolve().parent / name) for name in scripts
                 if (Path(__file__).resolve().parent / name).exists()},
        source_trace_sha256=base.sha256(source / "measured.jsonl"),
        warm_sha256=base.sha256(source / "warm.jsonl"),
        generated_traces=traces,
        git=git_state(),
        mock=dict(
            base_latency_ms=[438, 876, 438, 876],
            tpot_duration_ns=9500000,
            tokens=[512, 512],
            max_inflight=512,
            queue_threshold=16,
            queue_slope_ms=4,
            max_queue_delay_ms=400,
            batch_profile="weak",
            batch_threshold=6,
            batch_slope=0.02,
            batch_max_multiple=2.0,
            prefix_cache_capacity=0,
            note="weak curve: inflight <= 6 -> base TPOT; above 6 -> 1 + 0.02*(inflight-6); capped at 2x (inflight 56)",
        ),
        gateway=dict(
            max_concurrency_per_instance=512,
            queue=dict(enabled=True, short_capacity=2048, long_capacity=2048,
                       max_wait_ms=2000, retry_interval_ms=1,
                       max_redispatch_attempts="not configured -> derived ceil(2000/1)+1 = 2001"),
            admission=dict(enabled=False),
            input_isolation=dict(enabled=False),
            pools="not configured -> disabled",
            cache=dict(l1_enabled=True, miss_conversion_enabled=False),
            strategy=ARMS[args.arm]["strategy"],
            cli_override=ARMS[args.arm]["cli"],
        ),
        group_order=[{"round": number, "order": [f"{args.arm}@{rate:g}rps" for rate in rates[number-1:] + rates[:number-1]]}
                     for number in range(1, args.rounds + 1)],
        rotation="the rate order is rotated by one position per repetition to reduce wall-clock order bias",
        criteria=CRITERIA,
        disk_budget=dict(
            note="each round is compacted in place as soon as it finishes; the bulky per-candidate routing dump and the Mock stage detail are folded down to the fields the reports read",
            compaction="tests/tail-opt/compact_evidence.py",
            keep="one client CSV per round (the raw client record), one gateway access log per round (compacted in place), one Mock stage log per node (compacted in place)",
            drop="no failed request, no request row and no metric is dropped",
        ),
        started_at=datetime.datetime.now().isoformat(timespec="seconds"),
    )
    save(out / "protocol.json", protocol)
    save(out / "status.json", dict(state="running", completed=0))

    runs = []
    try:
        for number in range(1, args.rounds + 1):
            order = rates[number-1:] + rates[:number-1]
            for rate in order:
                print(json.dumps(dict(round=number, arm=args.arm, rate=rate, completed=len(runs)), ensure_ascii=False), flush=True)
                meta = run_group(out, binaries, out / f"trace-{rate:g}.jsonl", source / "warm.jsonl",
                                 args.arm, number, args.count, rate, args.concurrency, env, gateway_env)
                runs.append(meta)
                save(out / "status.json", dict(state="running", completed=len(runs),
                                               last=dict(round=number, rate=rate, folder=meta["folder"])))
        save(out / "status.json", dict(state="complete", completed=len(runs)))
        save(out / "runs.json", dict(runs=runs, protocol=protocol))
    except BaseException as exc:
        save(out / "status.json", dict(state="failed", completed=len(runs),
                                       error=f"{type(exc).__name__}: {exc}"))
        raise
    print(str(out), flush=True)


if __name__ == "__main__":
    main()
