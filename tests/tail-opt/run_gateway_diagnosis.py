#!/usr/bin/env python3
"""Reproduce and diagnose the gateway's second-scale pre-handler wait.

Same protocol as `run_stability_matrix.py` (frozen trace, fresh Mock set and a
fresh gateway per round, identical client flags), with three additions that the
diagnosis needs and the matrix did not have:

  * the frozen measured/warm traces are **reused in place** instead of being
    regenerated, so a diagnosis round costs no extra trace disk;
  * the gateway config may carry an admin key, which is what the project's
    already-authenticated `/debug/pprof/*` endpoints require;
  * a CPU profile, a runtime trace or a goroutine dump can be captured **while
    the measured phase is running**, and never during the formal measurement.

Nothing here changes gateway, Mock or loadgen behaviour.  The only knobs are
the ones the protocol already exposes: the gateway process' `GOMAXPROCS`, the
`routing.log_decisions` switch, and the pprof endpoints.
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import secrets
import shutil
import signal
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
import compact_for_report
import runtime_evidence as evidence
from run_stability_matrix import binary_info, git_state

ADMIN_KEY = "sk-gateway-diagnosis-admin"


def save(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def fetch(url: str, key: str, timeout: float = 30.0) -> bytes:
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + key})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def build_config(gp: int, ports: list[int], corpus: Path, admin_key: str | None,
                 log_decisions: str, accept_timing: dict | None = None) -> dict:
    cfg = frozen.gateway_config(gp, ports, corpus)
    if admin_key:
        cfg["auth"]["admin_api_keys"] = [admin_key]
    if log_decisions != "default":
        cfg["routing"]["log_decisions"] = (log_decisions == "on")
    if accept_timing:
        # Accept 前观测层是**显式实验变量**：不写这个键时网关配置与冻结配置逐位一致。
        cfg.setdefault("metrics", {})["accept_timing"] = dict(accept_timing)
    return cfg


def capture_pprof(kind: str, url: str, key: str, out: Path, seconds: int,
                  repeats: int = 1) -> dict:
    """Capture one pprof artifact.  CPU profile and trace are never concurrent."""
    if kind == "cpu":
        target = f"{url}/debug/pprof/profile?seconds={seconds}"
    elif kind == "trace":
        target = f"{url}/debug/pprof/trace?seconds={seconds}"
    elif kind == "goroutine":
        target = f"{url}/debug/pprof/goroutine?debug=2"
    else:
        return {"kind": kind, "skipped": "unknown kind"}
    out.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    try:
        request = urllib.request.Request(target, headers={"Authorization": "Bearer " + key})
        with urllib.request.urlopen(request, timeout=seconds + 60) as response:
            data = response.read((16 << 20) + 1)
        if len(data) > 16 << 20:
            return {"kind": kind, "error": "capture exceeded 16 MiB; not retained"}
    except Exception as exc:
        return {"kind": kind, "error": str(exc), "seconds": seconds}
    out.write_bytes(data)
    return {"kind": kind, "path": out.name, "bytes": len(data), "sha256": base.sha256(out),
            "started_unix": started, "finished_unix": time.time(),
            "wall_seconds": round(time.time() - started, 2), "seconds": seconds}


def run_group(out: Path, binaries: Path, trace: Path, warm: Path, number: int,
              count: int, rate: float, concurrency: int, env: dict, gateway_env: dict,
              admin_key: str | None, log_decisions: str, profile: str, profile_seconds: int,
              label: str, profile_delay: int = 0, profile_repeats: int = 1,
              profile_gap: int = 2, trim_log: bool = False,
              accept_timing: dict | None = None, plan: dict | None = None,
              compact_stream: bool = False, record_host: bool = False,
              capture_on_anomaly: bool = False, disk_budget_mib: int = 128,
              gateway_output: str | None = None, temporary_peak_mib: int | None = None,
              loadgen_binary: Path | None = None, diag_events: Path | None = None,
              diag_long_wait_ms: int = 0) -> dict:
    if gateway_output not in (None, "pipe", "direct"):
        raise ValueError("gateway_output must be pipe or direct")
    if gateway_output is not None and not compact_stream:
        raise ValueError("explicit gateway output requires unchanged compact Mock sinks")
    contract = evidence.trace_contract(trace, count, rate)
    folder = out / f"{label}-r{number}-{rate:g}rps"
    folder.mkdir(parents=True)
    (folder / "warm").mkdir()
    (folder / "measured").mkdir()
    plan = plan or make_plan(out, binaries, warm, trace, number, rate, count,
                             concurrency, label, admin_key, log_decisions, accept_timing,
                             loadgen_binary=loadgen_binary, diag_events=diag_events,
                             diag_long_wait_ms=diag_long_wait_ms)
    gp, ports = plan["gateway_port"], plan["ports"]
    owned, scraper, stop = [], None, threading.Event()
    mock_cmds, gateway_cmd = [], None
    meta: dict = {}
    sinks, observer = [], None
    gateway_proc = None
    shutdown_done = False
    shutdown_audit = {}
    peak_bytes = [evidence.directory_bytes(out)]
    budget_aborted = []
    def record_peak():
        size = evidence.directory_bytes(out)
        peak_bytes[0] = max(peak_bytes[0], size)
        if temporary_peak_mib and size >= (temporary_peak_mib << 20):
            budget_aborted.append("temporary disk budget reached")
        return size
    measuring = threading.Event()
    pending = threading.Event()
    candidates = []
    def on_gateway(record):
        # A wall-clock ingress signal triggers collection, never establishes causality.
        if (measuring.is_set() and record.get("gateway_accept_return_unix_ns") is not None
                and (record.get("ingress_ms") or 0) >= 1000):
            candidates.append({"request_id": record.get("request_id"),
                               "ingress_ms": record.get("ingress_ms"),
                               "observed_unix": time.time()})
            pending.set()

    def spawn(cmd, path, process_env, kind):
        if not compact_stream:
            return base.spawn(cmd, path, process_env)
        if kind == "gateway" and gateway_output == "direct":
            sink = evidence.DirectProcess(cmd, path, process_env, base.ROOT, kind, record_peak)
        else:
            sink = evidence.CompactProcess(cmd, path, process_env, base.ROOT, kind, on_gateway)
        sinks.append(sink)
        return sink.proc

    def close_outputs():
        nonlocal shutdown_done
        if shutdown_done:
            return
        shutdown_done = True
        stop.set()
        if scraper:
            scraper.join(timeout=5)
        # Both controlled arms use exactly the same graceful gateway shutdown.
        if gateway_output is not None and gateway_proc and gateway_proc.poll() is None:
            try:
                gateway_proc.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
                gateway_proc.wait(timeout=15)
                shutdown_audit["gateway_graceful"] = gateway_proc.returncode == 0
                shutdown_audit["gateway_returncode"] = gateway_proc.returncode
            except Exception as exc:
                shutdown_audit["gateway_graceful"] = False
                shutdown_audit["gateway_signal_error"] = type(exc).__name__
        for child in reversed(owned):
            base.stop(child)
            try:
                child.wait(timeout=10)
            except Exception:
                child.kill()
                child.wait(timeout=10)
        errors = []
        audits = {}
        for sink in sinks:
            try:
                audits[sink.path.name] = sink.finish()
            except Exception as exc:
                audits[sink.path.name] = {"error": str(exc), "drained": False}
                errors.append(str(exc))
        save(folder / "compact-stream-audit.json", audits)
        record_peak()
        shutdown_audit.update(outputs=audits, peak_logical_bytes=peak_bytes[0],
                              retained_bytes=evidence.directory_bytes(out), budget_aborted=budget_aborted)
        save(folder / "output-finalization.json", shutdown_audit)
        if budget_aborted:
            raise RuntimeError("budget_aborted: partial output retained; " + "; ".join(errors))
        if errors:
            raise RuntimeError("output_receiver_failure: " + "; ".join(errors))
        if gateway_output is not None and not shutdown_audit.get("gateway_graceful"):
            raise RuntimeError("gateway graceful shutdown not confirmed; output validity not established")
        if budget_aborted or evidence.directory_bytes(out) > disk_budget_mib << 20:
            raise RuntimeError("evidence disk budget aborted; partial data retained")

    host_before = evidence.host_environment() if record_host else None
    try:
        for index, port in enumerate(ports):
            cmd = frozen.mock_cmd(binaries / "mock.exe", port, index)
            mock_cmds.append(cmd)
            proc = spawn(cmd, folder / f"mock-{index+1}.log", env, "mock")
            owned.append(proc)
            base.wait_http(f"http://127.0.0.1:{port}/health", proc, 20)
        url = f"http://127.0.0.1:{gp}"
        corpus = folder / "independent-corpus.jsonl"
        corpus.write_text("", encoding="utf-8")
        cfg = build_config(gp, ports, corpus, admin_key, log_decisions, accept_timing)
        # Config files use placeholders; credentials are passed only in process environment.
        config_text = json.dumps(cfg).replace(base.KEY, "${DIAG_BUSINESS_KEY}")
        if admin_key:
            config_text = config_text.replace(admin_key, "${DIAG_ADMIN_KEY}")
        (folder / "gateway.json").write_text(config_text, encoding="utf-8")
        save(folder / "config-hash.json", {"semantic_sha256": frozen.config_hash(cfg),
                                           "log_decisions": log_decisions,
                                           "admin_key_configured": bool(admin_key)})
        gateway_cmd = [str(binaries / "gateway.exe"), "-config", str(folder / "gateway.json")]
        process_env = {**gateway_env, "DIAG_BUSINESS_KEY": base.KEY}
        if admin_key:
            process_env["DIAG_ADMIN_KEY"] = admin_key
        proc = spawn(gateway_cmd, folder / "gateway.log", process_env, "gateway")
        gateway_proc = proc
        owned.append(proc)
        base.wait_http(url + "/readyz", proc, 60)
        common = [str(loadgen_binary or (binaries / "loadgen.exe")), "-url", url, "-key", base.KEY,
                  "-model", "mock", "-request-timeout", "30s"]
        base.run([*common, "-trace", str(warm), "-concurrency", "64", "-out-dir", str(folder / "warm"),
                  "-label", "warm"], base.ROOT, env, folder / "warm.log")
        scraper = threading.Thread(target=frozen.scrape_loop,
            args=(folder, ports, url, stop, lambda **_: None), daemon=True)
        scraper.start()

        profile_result = {}
        profile_thread = None
        if profile and profile != "none" and admin_key:
            def capture():
                if profile_delay:
                    time.sleep(profile_delay)
                if profile == "goroutine":
                    for index in range(profile_repeats):
                        profile_result.setdefault("captures", []).append(
                            capture_pprof(profile, url, admin_key,
                                          folder / f"pprof-{profile}-{index}.txt", 0))
                        if index + 1 < profile_repeats:
                            time.sleep(profile_gap)
                else:
                    profile_result.update(capture_pprof(profile, url, admin_key,
                                                        folder / f"pprof-{profile}.bin", profile_seconds))
            profile_thread = threading.Thread(target=capture, daemon=True)

        runtime_samples = folder / "runtime-samples.jsonl"
        observer_error = []
        def observe():
            next_tcp = 0.0
            try:
                with runtime_samples.open("w", encoding="utf-8") as handle:
                    while not stop.is_set():
                        sample = {"unix": time.time(), "owned_pids": [p.pid for p in owned]}
                        sample["runner_process_cpu_seconds"] = time.process_time()
                        sample["gateway_receiver_cpu_seconds"] = sum(
                            sink.cpu_seconds for sink in sinks if sink.kind == "gateway")
                        if any(sink.error for sink in sinks):
                            raise RuntimeError("output receiver failed")
                        sample["evidence_bytes"] = record_peak()
                        limit = temporary_peak_mib or disk_budget_mib
                        reserve_mib = 32 if gateway_output is not None else 8
                        if sample["evidence_bytes"] >= (limit << 20) - (reserve_mib << 20):
                            budget_aborted.append("disk safety reserve reached")
                            raise RuntimeError("evidence disk budget exceeded")
                        try:
                            text = fetch(url + "/metrics", base.KEY, timeout=2).decode("utf-8")
                            sample["process_cpu_seconds_total"] = next((float(line.split()[-1])
                                for line in text.splitlines() if line.startswith("process_cpu_seconds_total ")), None)
                        except Exception as exc:
                            sample["metrics_error"] = type(exc).__name__
                        if time.monotonic() >= next_tcp:
                            sample["tcp"] = evidence.tcp_snapshot(gp)
                            next_tcp = time.monotonic() + 5
                        handle.write(json.dumps(sample, separators=(",", ":")) + "\n")
                        handle.flush()
                        if capture_on_anomaly and pending.is_set() and "triggered_trace" not in profile_result:
                            profile_result["triggered_trace"] = capture_pprof(
                                "trace", url, admin_key, folder / "pprof-triggered-trace.bin", 2)
                            profile_result["triggered_goroutine"] = capture_pprof(
                                "goroutine", url, admin_key, folder / "pprof-triggered-goroutine.txt", 0)
                        stop.wait(1)
            except Exception as exc:
                observer_error.append(str(exc))
                for child in reversed(owned):
                    base.stop(child)

        started = time.time()
        runner_cpu_start = time.process_time()
        receiver_cpu_start = sum(s.cpu_seconds for s in sinks if s.kind == "gateway")
        measuring.set()
        if record_host or capture_on_anomaly:
            observer = threading.Thread(target=observe, daemon=True)
            observer.start()
        if profile_thread:
            profile_thread.start()
        # 诊断事件通道只挂在**正式计量段**：预热段不进入正式账，
        # 也不应该触发取证。缺省不传任何诊断参数，行为与历史一致。
        measured_cmd = [*common, "-trace", str(trace), "-concurrency", str(concurrency),
                  "-connection-warm", "0", "-dial-concurrency", "128",
                  "-trace-timeout", f"{int(count/rate)+90}s", "-drain", "30s",
                  "-out-dir", str(folder / "measured"), "-csv", str(folder / "measured/requests.csv"),
                  "-label", f"{label}-r{number}"]
        if diag_events:
            measured_cmd += ["-diagnostic-events", str(diag_events),
                             "-diagnostic-long-wait-ms", str(diag_long_wait_ms)]
        base.run(measured_cmd, base.ROOT, env, folder / "measured.log")
        wall = time.time() - started
        runner_cpu_measured = time.process_time()-runner_cpu_start
        receiver_cpu_measured = sum(s.cpu_seconds for s in sinks if s.kind == "gateway")-receiver_cpu_start
        if profile_thread:
            profile_thread.join(timeout=profile_seconds + 120)
        metrics_scraped = False
        try:
            (folder / "metrics.prom").write_bytes(fetch(url + "/metrics", base.KEY, timeout=10))
            metrics_scraped = True
        except Exception as exc:
            save(folder / "metrics-error.json", {"error": str(exc)})
        # Accept 前观测层的聚合视图（只读端点，与其它 /debug/* 同一套鉴权）。
        try:
            (folder / "accept-timing.json").write_bytes(
                fetch(url + "/debug/accept-timing", base.KEY, timeout=10))
        except Exception as exc:
            save(folder / "accept-timing-error.json", {"error": str(exc)})
        stop.set()
        measuring.clear()
        scraper.join(timeout=5)
        if observer:
            observer.join(timeout=65)
        # The direct file is not read until the gateway exits and all handles close.
        close_outputs()
        if observer_error:
            raise RuntimeError(observer_error[0])
        audit = evidence.request_audit(folder / "measured/requests.csv", contract["indices"], require_manifest=True)
        save(folder / "request-audit.json", audit)
        meta = dict(label=label, round=number, rate=rate, count=count, folder=folder.name,
                    trace_sha256=base.sha256(trace), wall_seconds=wall, ports=ports,
                    gateway_port=gp, metrics_scraped=metrics_scraped,
                    gateway_gomaxprocs=gateway_env.get("GOMAXPROCS"),
                    client_gomaxprocs=env.get("GOMAXPROCS"),
                    log_decisions=log_decisions, admin_key_configured=bool(admin_key),
                    accept_timing=accept_timing,
                    planned_requests=count, actual_dispatched=audit["actual_dispatched"],
                    terminal_requests=audit["terminal_requests"], audit=audit,
                    startup=plan,
                    gateway_output=gateway_output or ("pipe" if compact_stream else "direct"),
                    output_finalization=shutdown_audit,
                    runner_cpu_measurement_seconds=runner_cpu_measured,
                    gateway_receiver_cpu_measurement_seconds=receiver_cpu_measured,
                    anomaly_signals=candidates, host_before=host_before,
                    host_after=evidence.host_environment() if record_host else None,
                    profile=profile_result)
        save(folder / "run.json", meta)
        if not compact_stream:
            meta["compaction"] = compact_evidence.compact_folder(folder)
            if trim_log:
                meta["trim"] = compact_for_report.trim(folder / "gateway.log")
        save(folder / "run.json", meta)
        if not audit["local"]["ok"] or not audit["response_ids"]["ok"]:
            raise RuntimeError("local identity or response-ID contract audit failed; evidence retained")
    finally:
        stop.set()
        if scraper:
            scraper.join(timeout=5)
        close_outputs()
        if observer:
            observer.join(timeout=65)
    return meta


def make_plan(out, binaries, warm, trace, number, rate, count, concurrency,
              label, admin_key, log_decisions, accept_timing,
              loadgen_binary=None, diag_events=None, diag_long_wait_ms=0):
    ports = []
    while len(ports) < 5:
        port = base.free_port()
        if port not in ports:
            ports.append(port)
    gp, ports = ports[0], ports[1:]
    folder = out / f"{label}-r{number}-{rate:g}rps"
    common = [str(loadgen_binary or (binaries / "loadgen.exe")), "-url", f"http://127.0.0.1:{gp}",
              "-key", "<business-key-from-fixture>", "-model", "mock", "-request-timeout", "30s"]
    cfg = build_config(gp, ports, folder / "independent-corpus.jsonl", admin_key,
                       log_decisions, accept_timing)
    sanitized = json.dumps(cfg).replace(base.KEY, "${DIAG_BUSINESS_KEY}")
    if admin_key:
        sanitized = sanitized.replace(admin_key, "${DIAG_ADMIN_KEY}")
    measured = [*common, "-trace", str(trace), "-concurrency", str(concurrency),
            "-connection-warm", "0", "-dial-concurrency", "128", "-trace-timeout", f"{int(count/rate)+90}s",
            "-drain", "30s", "-out-dir", str(folder / "measured"), "-csv", str(folder / "measured/requests.csv"),
            "-label", f"{label}-r{number}"]
    if diag_events:
        measured += ["-diagnostic-events", str(diag_events),
                     "-diagnostic-long-wait-ms", str(diag_long_wait_ms)]
    return dict(round=number, gateway_port=gp, ports=ports,
        mock=[frozen.mock_cmd(binaries / "mock.exe", p, i) for i, p in enumerate(ports)],
        gateway=[str(binaries / "gateway.exe"), "-config", str(folder / "gateway.json")],
        config=json.loads(sanitized), config_semantic_sha256=frozen.config_hash(cfg),
        warm=[*common, "-trace", str(warm), "-concurrency", "64", "-out-dir", str(folder / "warm"), "-label", "warm"],
        measured=measured)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True, help="new evidence directory; must not exist")
    parser.add_argument("--binaries", type=Path, required=True)
    parser.add_argument("--trace", type=Path, required=True, help="frozen measured trace, reused in place")
    parser.add_argument("--warm", type=Path, required=True, help="frozen warmup trace, reused in place")
    parser.add_argument("--rate", type=float, default=120)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--count", type=int, default=10000,
                        help="expected complete trace request count; mismatch aborts before any service starts; does not truncate")
    parser.add_argument("--concurrency", type=int, default=4096)
    parser.add_argument("--gateway-gomaxprocs", type=int, default=1)
    parser.add_argument("--log-decisions", default="default", choices=["default", "on", "off"])
    parser.add_argument("--profile", default="none", choices=["none", "cpu", "trace", "goroutine"])
    parser.add_argument("--profile-seconds", type=int, default=10)
    parser.add_argument("--profile-delay", type=int, default=0,
                        help="seconds to wait after the measured phase starts before capturing")
    parser.add_argument("--profile-repeats", type=int, default=1)
    parser.add_argument("--profile-gap", type=int, default=2)
    parser.add_argument("--trim-log", action="store_true",
                        help="rewrite gateway.log to the per-request fields the report reads")
    parser.add_argument("--label", default="diag")
    parser.add_argument("--admin-key", default="",
                        help="value of auth.admin_api_keys; empty keeps the frozen config byte-identical. "
                             "The project's /debug/pprof/* endpoints require an admin key.")
    parser.add_argument("--admin-key-env", default="",
                        help="environment variable holding an admin key; avoids a credential on the CLI")
    parser.add_argument("--compact-stream", action="store_true",
                        help="explicit diagnostic IO variable: drain unchanged stdout through a compact pipe sink")
    parser.add_argument("--gateway-output", choices=("pipe", "direct"), default=None,
                        help="change only gateway stdout/stderr sink; requires --compact-stream for identical Mock sinks; direct compacts after shutdown")
    parser.add_argument("--temporary-peak-mib", type=int, default=None,
                        help="temporary logical file peak budget; retained budget still applies after compaction")
    parser.add_argument("--record-host", action="store_true", help="read-only host/TCP/CPU evidence")
    parser.add_argument("--capture-on-anomaly", action="store_true",
                        help="capture one 2s trace then one goroutine snapshot on a >=1000ms fresh-connection ingress signal")
    parser.add_argument("--disk-budget-mib", type=int, default=128)
    parser.add_argument("--purpose", default="gateway runtime diagnosis")
    parser.add_argument("--enable-accept-timing", action="store_true",
                        help="turn on the gateway Accept-side observation layer (explicit experiment variable)")
    parser.add_argument("--accept-timing-capacity", type=int, default=4096)
    parser.add_argument("--accept-timing-backlog-ms", type=int, default=100,
                        help="kernel accept queue sampling interval; 0 disables the /proc probe")
    args = parser.parse_args()
    if (not math.isfinite(args.rate) or args.rate <= 0 or args.count <= 0
            or not 1 <= args.rounds <= 3 or args.concurrency <= 0 or args.gateway_gomaxprocs <= 0
            or args.profile_seconds <= 0 or args.profile_repeats <= 0 or args.profile_delay < 0
            or args.profile_gap < 0 or args.accept_timing_capacity <= 0
            or args.accept_timing_backlog_ms < 0 or args.disk_budget_mib <= 0):
        parser.error("positive finite rate/count/concurrency/procs/budgets and rounds in 1..3 required; intervals must be nonnegative")
    if args.capture_on_anomaly and (args.profile != "none" or not args.compact_stream):
        parser.error("--capture-on-anomaly requires --compact-stream and --profile none")
    if args.gateway_output is not None and not args.compact_stream:
        parser.error("--gateway-output requires --compact-stream to keep Mock sinks fixed")
    if args.gateway_output == "direct" and args.capture_on_anomaly:
        parser.error("direct output cannot be parsed online for anomaly-triggered capture")
    if args.temporary_peak_mib is not None and args.temporary_peak_mib < args.disk_budget_mib:
        parser.error("temporary peak budget must be at least the retained budget")
    try:
        contract = evidence.trace_contract(args.trace.resolve(), args.count, args.rate)
        # Warm traces are also validated before any process starts, without rewriting them.
        with args.warm.open(encoding="utf-8-sig") as handle:
            warm_count = sum(bool(line.strip()) for line in handle)
        if not warm_count:
            raise ValueError("warm trace is empty")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite an existing evidence directory: {args.out}")
    args.out = args.out.resolve()
    binaries = args.binaries.resolve()
    for name in ("gateway", "mock", "loadgen"):
        if not (binaries / f"{name}.exe").is_file():
            parser.error(f"missing binary: {name}.exe")
    if shutil.disk_usage(args.out.parent).free < args.disk_budget_mib << 20:
        parser.error("insufficient free space for the evidence budget")
    env = dict(GOMAXPROCS="1", MAAS_GATEWAY_PROJECT_ROOT=str(base.ROOT))
    gateway_env = dict(env)
    gateway_env["GOMAXPROCS"] = str(args.gateway_gomaxprocs)
    admin_key = (os.environ.get(args.admin_key_env) if args.admin_key_env else args.admin_key) or None
    if args.admin_key_env and not admin_key:
        parser.error("admin-key environment variable is empty")
    if args.capture_on_anomaly and not admin_key:
        admin_key = secrets.token_urlsafe(24)
    if args.profile != "none" and not admin_key:
        parser.error("profiling requires an admin key")
    args.out.mkdir(parents=True)
    accept_timing = None
    if args.enable_accept_timing:
        accept_timing = dict(enabled=True, capacity=args.accept_timing_capacity,
                             backlog_sample_interval_ms=args.accept_timing_backlog_ms)

    plans = [make_plan(args.out, binaries, args.warm.resolve(), args.trace.resolve(), number,
        args.rate, args.count, args.concurrency, args.label, admin_key, args.log_decisions, accept_timing)
        for number in range(1, args.rounds + 1)]
    scripts = ["run_gateway_diagnosis.py", "runtime_evidence.py", "reproduce.py", "run_baseline_ledger.py",
               "compact_evidence.py", "compact_for_report.py", "diagnose_gateway_runtime.py", "pair_accept_window.py"]
    protocol = dict(
        purpose=args.purpose,
        label=args.label,
        rate=args.rate,
        rounds=args.rounds,
        count=args.count,
        planned_requests=args.count,
        count_contract="assert complete trace count before starting; never truncates",
        trace_contract={key: value for key, value in contract.items() if key != "indices"},
        concurrency=args.concurrency,
        arrival="fixed schedule replay from the frozen trace; open loop",
        client_connection_warm=0,
        client_dial_concurrency=128,
        client_request_timeout="30s",
        client_drain="30s",
        client_gomaxprocs=1,
        gateway_gomaxprocs=args.gateway_gomaxprocs,
        log_decisions=args.log_decisions,
        accept_timing=accept_timing,
        profile=dict(kind=args.profile, seconds=args.profile_seconds,
                       delay=args.profile_delay, repeats=args.profile_repeats, gap=args.profile_gap),
        trace=dict(path=str(args.trace), sha256=base.sha256(args.trace)),
        warm=dict(path=str(args.warm), sha256=base.sha256(args.warm)),
        binaries={name: binary_info(binaries / f"{name}.exe") for name in ["gateway", "mock", "loadgen"]},
        scripts={name: base.sha256(Path(__file__).parent / name) for name in scripts},
        git=git_state(), go_version=evidence.read_command(["go", "version"]),
        inherited_runtime_env={key: os.environ.get(key) for key in
            ("GOGC", "GOMEMLIMIT", "GODEBUG", "GOMAXPROCS", "GOTRACEBACK")},
        process_env={"GOMAXPROCS": "1", "gateway_GOMAXPROCS": str(args.gateway_gomaxprocs),
                     "DIAG_BUSINESS_KEY": "<redacted>", "DIAG_ADMIN_KEY": "<redacted>" if admin_key else None},
        warmup=dict(trace_records=warm_count, concurrency=64, fully_drained=True),
        plans=plans, group_order=list(range(1, args.rounds+1)),
        host=evidence.host_environment() if args.record_host else {"not_collected": True},
        observability=dict(compact_stream=args.compact_stream, record_host=args.record_host,
            gateway_output=args.gateway_output,
            stdout_sink="PIPE + compact JSON writer" if args.compact_stream else "direct file",
            note="pipe sink and CPU/TCP sampling differ from historical matrix IO; not byte-identical conditions",
            gateway_log_switch=args.log_decisions, cpu_sample_seconds=1, tcp_sample_seconds=5),
        stop_conditions=dict(max_rounds=args.rounds, disk_budget_mib=args.disk_budget_mib,
            temporary_peak_mib=args.temporary_peak_mib,
            failure="stop on request-identity mismatch, process or evidence-sink error; retain evidence",
            non_reproduction="stop after the planned rounds; do not enlarge the matrix"),
        anomaly_criteria=dict(online_signal="first-connection ingress_ms>=1000 (wall-clock proxy only)",
            offline_confirmation="same-request client written->first-byte >=10000ms and client/gateway TTFT difference>=1000ms; local unique events required",
            transport="classify concrete status=0 errors; discovery after run may lack contemporaneous trace",
            capture_on_anomaly=args.capture_on_anomaly, trace_seconds=2, maximum_capture_mib=16,
            sampling="diagnostic only; wall-clock signal is not proof of kernel backlog or scheduling cause"),
        started_at=datetime.datetime.now().isoformat(timespec="seconds"),
    )
    save(args.out / "protocol.json", protocol)
    runs = []
    save(args.out / "status.json", dict(state="running", completed=0))
    try:
        for number in range(1, args.rounds + 1):
            if evidence.directory_bytes(args.out) >= args.disk_budget_mib << 20:
                raise RuntimeError("evidence budget exhausted before next round")
            print(json.dumps(dict(round=number, phase="starting", planned_requests=args.count)), flush=True)
            meta = run_group(args.out, binaries, args.trace.resolve(), args.warm.resolve(), number,
                             args.count, args.rate, args.concurrency, env, gateway_env, admin_key,
                             args.log_decisions, args.profile, args.profile_seconds, args.label,
                             args.profile_delay, args.profile_repeats, args.profile_gap, args.trim_log,
                             accept_timing, plan=plans[number-1], compact_stream=args.compact_stream,
                             record_host=args.record_host, capture_on_anomaly=args.capture_on_anomaly,
                             disk_budget_mib=args.disk_budget_mib, gateway_output=args.gateway_output,
                             temporary_peak_mib=args.temporary_peak_mib)
            runs.append(meta)
            save(args.out / "status.json", dict(state="running", completed=len(runs),
                 last_audit=meta["audit"], retained_bytes=evidence.directory_bytes(args.out)))
            print(json.dumps(dict(round=number, completed=len(runs)), ensure_ascii=False), flush=True)
    except BaseException as exc:
        safe = str(exc).replace(base.KEY, "<redacted-business-key>")
        if admin_key:
            safe = safe.replace(admin_key, "<redacted-admin-key>")
        save(args.out / "status.json", dict(state="failed", completed=len(runs),
             error=type(exc).__name__, detail=safe))
        raise SystemExit(safe) from None
    save(args.out / "runs.json", dict(runs=runs, protocol=protocol))
    save(args.out / "status.json", dict(state="complete", completed=len(runs),
         retained_bytes=evidence.directory_bytes(args.out)))
    print(str(args.out), flush=True)


if __name__ == "__main__":
    main()
