#!/usr/bin/env python3
"""Process-level queue contract checks and a separate instrumented Mock run."""
import argparse
import datetime
import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import reproduce as base
import run_baseline_ledger as frozen
import run_attribution as campaign


def request(url, units, timeout=5):
    body = dict(model="mock", messages=[dict(role="user", content=f"boundary-check-{units}")],
                max_tokens=units, stream=True)
    req = urllib.request.Request(url + "/v1/chat/completions", data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + base.KEY, "Content-Type": "application/json"})
    try:
        response = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as response:
        return response.code, response.read()
    with response:
        return response.status, response.read()


def budget_check(out, binaries, name, explicit, env):
    folder = out / ("budget-" + name)
    folder.mkdir()
    port, gp = base.free_port(), base.free_port()
    while gp == port:
        gp = base.free_port()
    url = f"http://127.0.0.1:{gp}"
    owned, pressure = [], None
    try:
        mock = base.spawn(frozen.mock_cmd(binaries / "mock.exe", port, 0), folder / "mock-1.log", env)
        owned.append(mock)
        base.wait_http(f"http://127.0.0.1:{port}/health", mock, 20)
        corpus = folder / "corpus.jsonl"
        corpus.write_text("", encoding="utf-8")
        cfg = frozen.gateway_config(gp, [port], corpus)
        cfg["routing"].pop("input_isolation")
        cfg["routing"]["max_concurrency_per_instance"] = 1
        cfg["routing"]["queue"].update(max_wait_ms=200, retry_interval_ms=1)
        if explicit is not None:
            cfg["routing"]["queue"]["max_redispatch_attempts"] = explicit
        campaign.save(folder / "gateway.json", cfg)
        gateway = base.spawn([str(binaries / "gateway.exe"), "-config", str(folder / "gateway.json")], folder / "gateway.log", env)
        owned.append(gateway)
        base.wait_http(url + "/readyz", gateway, 20)

        def hold_capacity():
            try:
                request(url, 512)
            except Exception:
                pass  # This pressure request is deliberately stopped by fixture cleanup.

        pressure = threading.Thread(target=hold_capacity, daemon=True)
        pressure.start()
        deadline = time.monotonic() + 3
        while frozen.http_json(f"http://127.0.0.1:{port}/admin/status")["inflight"] < 1:
            if time.monotonic() >= deadline:
                raise RuntimeError("pressure request did not reach the backend")
            time.sleep(.01)
        started = time.monotonic()
        status, _ = request(url, 16)
        elapsed = (time.monotonic() - started) * 1000
        if status != 503:
            raise AssertionError(f"expected capacity rejection, got {status}")
    finally:
        for proc in reversed(owned):
            base.stop(proc)
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
                proc.wait(timeout=5)
        if pressure:
            pressure.join(timeout=1)
    records = []
    for line in (folder / "gateway.log").read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if record.get("msg") == "request" and record.get("status") == 503:
            records.append(record)
    if len(records) != 1:
        raise AssertionError("expected one audited queue rejection")
    record = records[0]
    waited = record["phase_segments"]["queue_wait_ms"]
    if explicit == 3:
        assert record["queue_redispatch_attempts"] == 3 and waited < 150, record
    else:
        assert waited >= 150, record
    assert "gateway_active_to_handler_ns" in record and "gateway_accept_to_active_ns" in record
    result = dict(case=name, explicit=explicit, status=status, elapsed_ms=elapsed,
        queue_wait_ms=waited, attempts=record["queue_redispatch_attempts"],
        pressure_request_cancelled_by_fixture=True, passed=True)
    campaign.save(folder / "audit.json", result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--rate", type=float, default=160)
    parser.add_argument("--queue-attempts", type=int, default=None)
    parser.add_argument("--skip-budget-checks", action="store_true")
    args = parser.parse_args()
    if args.count < 1 or args.rate <= 0 or (args.queue_attempts is not None and args.queue_attempts < 0):
        parser.error("count and rate must be positive")
    source = args.source.resolve()
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = (args.out or base.ROOT.parent / f"tail-boundary-{stamp}").resolve()
    out.mkdir(parents=True, exist_ok=False)
    env = dict(GOMAXPROCS="1", MAAS_GATEWAY_PROJECT_ROOT=str(base.ROOT))
    try:
        budgets = [] if args.skip_budget_checks else [budget_check(out, source / "bin", name, value, env)
            for name, value in [("omitted", None), ("explicit-3", 3), ("explicit-201", 201)]]
        campaign.save(out / "budget-checks.json", budgets)
        trace = out / f"trace-{args.rate:g}.jsonl"
        campaign.make_trace(source / "measured.jsonl", trace, args.count, args.rate)
        protocol = dict(stage="gradient", count=args.count, rates=[args.rate], rounds=1,
            concurrency=4096, purpose="instrumented diagnosis; no performance acceptance claim",
            explicit_queue_attempts=args.queue_attempts, budget_checks_run=not args.skip_budget_checks,
            binaries={name: base.sha256(source / "bin" / f"{name}.exe") for name in ["gateway", "mock", "loadgen"]},
            trace_sha256=base.sha256(trace), warm_sha256=base.sha256(source / "warm.jsonl"))
        campaign.save(out / "protocol.json", protocol)
        campaign.save(out / "status.json", dict(state="running", budget_checks=budgets))
        print(json.dumps(dict(out=str(out), budget_checks=budgets)), flush=True)
        arm = "gateway_first" if args.queue_attempts is None else f"gateway_explicit_{args.queue_attempts}"
        run = campaign.run_arm(out, source / "bin", trace, source / "warm.jsonl", arm, 1,
            args.count, args.rate, 4096, env, queue_attempts=args.queue_attempts)
        campaign.report(out, protocol, [run])
        campaign.save(out / "status.json", dict(state="complete", budget_checks=budgets))
    except BaseException as exc:
        campaign.save(out / "status.json", dict(state="failed", error=str(exc)))
        raise


if __name__ == "__main__":
    main()
