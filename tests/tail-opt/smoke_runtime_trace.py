#!/usr/bin/env python3
"""Preparation-phase smoke test for the gateway runtime-trace endpoint.

This is **not** an experiment arm.  It answers four questions before any
formal load is started:

  1. What is the real path, auth requirement and permitted duration of the
     runtime-trace endpoint?
  2. Can it be reached over a **dedicated** HTTP connection?
  3. Is another trace already running (Go allows only one at a time)?
  4. Can the trace's own recorded interval be read back, and how large is a
     short capture?

Everything it writes is labelled ``preparation`` and must be excluded from
formal results.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))

import anomaly_trace_trigger as trigger
import reproduce as base
import run_baseline_ledger as frozen
import run_gateway_diagnosis as diagnosis


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--binaries", type=Path, required=True)
    parser.add_argument("--seconds", type=float, default=1.0)
    parser.add_argument("--bytes-limit", type=int, default=32 << 20)
    args = parser.parse_args()
    out = args.out.resolve()
    binaries = args.binaries.resolve()
    if out.exists():
        parser.error("refusing an existing preparation directory")
    out.mkdir(parents=True)

    ports = []
    while len(ports) < 4:
        port = base.free_port()
        if port not in ports:
            ports.append(port)
    gateway_port, mock_ports = ports[0], ports[1:]
    owned = []
    report: dict = {"phase": "preparation", "excluded_from_formal_results": True,
                    "gateway_port": gateway_port, "mock_ports": mock_ports}
    try:
        for index, port in enumerate(mock_ports):
            proc = base.spawn(frozen.mock_cmd(binaries / "mock.exe", port, index),
                              out / f"mock-{index+1}.log", dict(os_environ()))
            owned.append(proc)
            base.wait_http(f"http://127.0.0.1:{port}/health", proc, 20)
        corpus = out / "independent-corpus.jsonl"
        corpus.write_text("", encoding="utf-8")
        config = diagnosis.build_config(gateway_port, mock_ports, corpus,
                                        diagnosis.ADMIN_KEY, "default", None)
        text = json.dumps(config).replace(base.KEY, "${DIAG_BUSINESS_KEY}")
        text = text.replace(diagnosis.ADMIN_KEY, "${DIAG_ADMIN_KEY}")
        (out / "gateway.json").write_text(text, encoding="utf-8")
        env = {**os_environ(), "DIAG_BUSINESS_KEY": base.KEY,
               "DIAG_ADMIN_KEY": diagnosis.ADMIN_KEY}
        proc = base.spawn([str(binaries / "gateway.exe"), "-config", str(out / "gateway.json")],
                          out / "gateway.log", env)
        owned.append(proc)
        base.wait_http(f"http://127.0.0.1:{gateway_port}/readyz", proc, 60)

        # 1) Auth must be enforced: no key and a wrong key must both be refused.
        report["auth_without_key"] = probe_status(gateway_port, None)
        report["auth_wrong_key"] = probe_status(gateway_port, "sk-not-the-admin-key")
        # 2) Business key alone must not grant access to the pprof surface.
        report["auth_business_key"] = probe_status(gateway_port, base.KEY)

        # 3) A dedicated connection fetch of the shortest usable trace.
        capture = trigger.capture_trace_streaming(
            gateway_port, diagnosis.ADMIN_KEY, args.seconds,
            out / "smoke-trace.bin", args.bytes_limit)
        report["capture"] = capture
        if capture.get("valid"):
            report["recorded_interval"] = trigger.trace_recorded_interval(
                out / "smoke-trace.bin")
            report["header_bytes"] = (out / "smoke-trace.bin").read_bytes()[:64].hex()
    finally:
        for child in reversed(owned):
            base.stop(child)
            try:
                child.wait(timeout=10)
            except Exception:
                child.kill()
    (out / "smoke-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


def os_environ() -> dict:
    import os
    return dict(os.environ)


def probe_status(port: int, key: str | None) -> dict:
    import http.client
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        headers = {"Authorization": "Bearer " + key} if key else {}
        connection.request("GET", "/debug/pprof/trace?seconds=1", headers=headers)
        response = connection.getresponse()
        body = response.read(256)
        return {"status": response.status, "body": body.decode("utf-8", "replace")}
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
    finally:
        try:
            connection.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
