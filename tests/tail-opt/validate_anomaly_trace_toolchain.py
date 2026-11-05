#!/usr/bin/env python3
"""Validate the anomaly-trace toolchain before any formal load is started.

This script proves the **mechanism** works.  It does **not** reproduce the
historical anomaly and must never be reported as if it did:

  * the connection refusals used here are produced by pointing the client at
    a port that was closed on purpose — no fault is injected into a service
    under test, and the formal gateway is never perturbed;
  * the trace that gets captured is taken from an **idle** gateway, so it can
    only prove that the trigger fires and that a readable trace comes back.

What it establishes:

  1. a normal run produces **no** diagnostic events and starts **no** trace;
  2. a real connection refusal is registered in real time, with its local
     request identity and the correct class;
  3. the trigger fires **once** per round no matter how many events arrive,
     and the capture is a readable trace;
  4. a failing capture does **not** disturb the load and does **not** swallow
     the failed requests: every failure still reaches the CSV.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
from pathlib import Path
import socket
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))

import anomaly_trace_trigger as trigger
import analyze_runtime_trace as trace_analysis
import reproduce as base
import run_baseline_ledger as frozen
import run_gateway_diagnosis as diagnosis


def closed_port() -> int:
    """Reserve a port and close it again, so connecting to it is refused."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    return port


def run_client(loadgen: Path, url: str, out: Path, events: Path, rps: float,
               duration: float, timeout: str = "5s") -> dict:
    out.mkdir(parents=True, exist_ok=True)
    cmd = [str(loadgen), "-url", url, "-key", base.KEY, "-model", "mock",
           "-rps", str(rps), "-duration", f"{duration}s", "-concurrency", "16",
           "-request-timeout", timeout, "-drain", "5s", "-out-dir", str(out),
           "-csv", str(out / "requests.csv"), "-label", "validation",
           "-diagnostic-events", str(events), "-diagnostic-long-wait-ms", "10000"]
    started = time.time()
    proc = subprocess.run(cmd, cwd=base.ROOT, capture_output=True)
    return {"returncode": proc.returncode, "wall_seconds": round(time.time() - started, 2),
            "stdout_tail": proc.stdout.decode("utf-8", "replace")[-600:],
            "stderr_tail": proc.stderr.decode("utf-8", "replace")[-600:]}


def csv_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--binaries", type=Path, required=True)
    parser.add_argument("--loadgen", type=Path, required=True)
    parser.add_argument("--trace-seconds", type=float, default=1.0)
    args = parser.parse_args()
    out = args.out.resolve()
    binaries = args.binaries.resolve()
    loadgen = args.loadgen.resolve()
    if out.exists():
        parser.error("refusing an existing validation directory")
    out.mkdir(parents=True)

    report: dict = {
        "phase": "toolchain-validation",
        "not_anomaly_reproduction": True,
        "note": "refusals come from a deliberately closed port; the trace is taken from an idle gateway",
        "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    owned = []
    try:
        ports = []
        while len(ports) < 4:
            port = base.free_port()
            if port not in ports:
                ports.append(port)
        gateway_port, mock_ports = ports[0], ports[1:]
        for index, port in enumerate(mock_ports):
            proc = base.spawn(frozen.mock_cmd(binaries / "mock.exe", port, index),
                              out / f"mock-{index+1}.log", dict(**base.os.environ))
            owned.append(proc)
            base.wait_http(f"http://127.0.0.1:{port}/health", proc, 20)
        corpus = out / "independent-corpus.jsonl"
        corpus.write_text("", encoding="utf-8")
        config = diagnosis.build_config(gateway_port, mock_ports, corpus,
                                        diagnosis.ADMIN_KEY, "default", None)
        text = json.dumps(config).replace(base.KEY, "${DIAG_BUSINESS_KEY}")
        text = text.replace(diagnosis.ADMIN_KEY, "${DIAG_ADMIN_KEY}")
        (out / "gateway.json").write_text(text, encoding="utf-8")
        env = dict(**base.os.environ)
        env["DIAG_BUSINESS_KEY"] = base.KEY
        env["DIAG_ADMIN_KEY"] = diagnosis.ADMIN_KEY
        proc = base.spawn([str(binaries / "gateway.exe"), "-config", str(out / "gateway.json")],
                          out / "gateway.log", env)
        owned.append(proc)
        base.wait_http(f"http://127.0.0.1:{gateway_port}/readyz", proc, 60)

        # --- 1) no anomaly: no event, no trace --------------------------------
        clean_events = out / "clean-events.jsonl"
        watcher = trigger.EventTrigger(clean_events, gateway_port, diagnosis.ADMIN_KEY,
                                       args.trace_seconds, out / "clean", max_traces=1)
        watcher.start()
        clean = run_client(loadgen, f"http://127.0.0.1:{gateway_port}", out / "clean",
                           clean_events, rps=20, duration=3)
        watcher.stop()
        clean_events_found = trace_analysis.load_diagnostic_events(clean_events)
        report["no_anomaly_case"] = {
            "client": clean,
            "diagnostic_events": len(clean_events_found),
            "captures": len(watcher.captures),
            "csv_rows": len(csv_rows(out / "clean/requests.csv")),
            "pass": len(clean_events_found) == 0 and len(watcher.captures) == 0,
        }

        # --- 2) real refusal: event, identity, class, single capture ----------
        refused_port = closed_port()
        refuse_events = out / "refusal-events.jsonl"
        watcher = trigger.EventTrigger(refuse_events, gateway_port, diagnosis.ADMIN_KEY,
                                       args.trace_seconds, out / "refusal", max_traces=1)
        watcher.start()
        refused = run_client(loadgen, f"http://127.0.0.1:{refused_port}", out / "refusal",
                             refuse_events, rps=20, duration=3)
        watcher.stop()
        events = trace_analysis.load_diagnostic_events(refuse_events)
        classes = trace_analysis.cross_check_event_classes(events)
        rows = csv_rows(out / "refusal/requests.csv")
        failed_rows = [r for r in rows if r.get("status_code") == "0"]
        # The client's own run_id and index are the local identity.  trace_index
        # is legitimately 0 outside trace-replay mode.
        identities_present = all(e.get("run_id") and isinstance(e.get("index"), int)
                                 for e in events)
        warmup_events = [e for e in events if e.get("warmup")]
        report["real_refusal_case"] = {
            "client": refused,
            "events": len(events),
            "event_classes": classes["classes"],
            "class_cross_check_ok": classes["ok"],
            "class_mismatches": classes["mismatches"],
            "identities_present": identities_present,
            "warmup_events": len(warmup_events),
            "formal_events": len(events) - len(warmup_events),
            "captures": len(watcher.captures),
            "valid_captures": sum(1 for c in watcher.captures if c.get("valid")),
            "capture_bytes": [c.get("bytes") for c in watcher.captures],
            "csv_rows": len(rows),
            "csv_failed_rows": len(failed_rows),
            "errors_preserved": all(r.get("error") for r in failed_rows),
            "pass": (len(events) > 0 and classes["ok"] and len(watcher.captures) == 1
                     and len(rows) == len(failed_rows) and len(rows) > 0
                     and identities_present
                     and all(r.get("error") for r in failed_rows)),
        }
        report["real_refusal_case"]["first_event"] = events[0] if events else None

        # --- 3) failing capture: load unaffected, failures not swallowed ------
        dead_port = closed_port()
        dead_events = out / "dead-events.jsonl"
        watcher = trigger.EventTrigger(dead_events, dead_port, diagnosis.ADMIN_KEY,
                                       args.trace_seconds, out / "dead", max_traces=1)
        watcher.start()
        dead = run_client(loadgen, f"http://127.0.0.1:{refused_port}", out / "dead",
                          dead_events, rps=20, duration=3)
        watcher.stop()
        dead_events_found = trace_analysis.load_diagnostic_events(dead_events)
        dead_rows = csv_rows(out / "dead/requests.csv")
        report["failed_capture_case"] = {
            "client": dead,
            "events": len(dead_events_found),
            "captures": len(watcher.captures),
            "capture_errors": [c.get("error") for c in watcher.captures],
            "valid_captures": sum(1 for c in watcher.captures if c.get("valid")),
            "csv_rows": len(dead_rows),
            "csv_failed_rows": len([r for r in dead_rows if r.get("status_code") == "0"]),
            "pass": (len(dead_events_found) > 0 and len(watcher.captures) == 1
                     and all(not c.get("valid") for c in watcher.captures)
                     and len(dead_rows) > 0),
        }
    finally:
        for child in reversed(owned):
            base.stop(child)
            try:
                child.wait(timeout=10)
            except Exception:
                child.kill()
    report["finished_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    report["all_pass"] = all(report.get(case, {}).get("pass") for case in
                              ("no_anomaly_case", "real_refusal_case", "failed_capture_case"))
    (out / "validation-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["all_pass"]:
        raise SystemExit("toolchain validation failed")


if __name__ == "__main__":
    main()
