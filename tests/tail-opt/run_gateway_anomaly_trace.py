#!/usr/bin/env python3
"""Fixed A-condition contemporaneous runtime-trace forensics.

One goal only: keep the A condition frozen and, **while an anomaly is
happening**, obtain a short gateway runtime trace whose own recorded
interval can be shown to overlap the anomaly interval.

This is not a performance campaign.  There is no ablation, no scheduling
change and no 50/30 acceptance.  A negative result (three rounds without a
covering trace) is a legitimate outcome and is kept as such.

Inherited, item by item, from the last valid A1 arm of
`gateway-log-output-control-v2-20261030`: 120 RPS, 10000 formal requests,
the same frozen trace and warm-up, the same Mock parameters, the same
GOMAXPROCS, concurrency, dial, deadline and drain, the same gateway
stdout/stderr sink (live compact pipe).

Two declared deltas, both recorded before any service starts:

  1. the gateway config carries an **admin key**, because `/debug/pprof/trace`
     is admin-authenticated and the alternative (letting the business key in)
     would *widen* the authorisation surface — the opposite of what forensics
     is allowed to do;
  2. the load client is **rebuilt** with a default-off diagnostic event
     channel, because the formal CSV is only written when the run ends and
     therefore cannot drive a real-time trigger.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import analyze_runtime_reproduction as analysis
import analyze_runtime_trace as trace_analysis
import anomaly_trace_trigger as trigger
import diagnose_gateway_runtime as diag
import reproduce as base
import run_gateway_diagnosis as runner
import run_gateway_output_control as control
import runtime_evidence as evidence


def save(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def version_check(source: Path, protocol: dict) -> dict:
    """Compare the frozen inputs against what is on disk right now."""
    def digest(path):
        try:
            return runner.base.sha256(path)
        except OSError:
            return None
    actual = {name: digest(source / name) for name in protocol["scripts"]}
    drift = {name: {"frozen": expected, "current": actual[name]}
             for name, expected in protocol["scripts"].items() if actual[name] != expected}
    other = {}
    for name, info in protocol.get("binaries", {}).items():
        value = digest(Path(info["path"]))
        if value != info["sha256"]:
            other["binary:" + name] = {"frozen": info["sha256"], "current": value}
    for name in ("trace", "warm"):
        if name in protocol:
            value = digest(Path(protocol[name]["path"]))
            if value != protocol[name]["sha256"]:
                other[name] = {"frozen": protocol[name]["sha256"], "current": value}
    return dict(checked_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                ok=not drift and not other, input_binary_drift=other, script_drift=drift,
                note="disk comparison; it does not prove that a running process hot-reloaded changed source")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--binaries", type=Path, required=True,
                        help="frozen gateway and mock binaries")
    parser.add_argument("--loadgen-binary", type=Path, required=True,
                        help="rebuilt load client carrying the diagnostic event channel")
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--warm", type=Path, required=True)
    parser.add_argument("--label", default="A")
    parser.add_argument("--max-rounds", type=int, default=3)
    parser.add_argument("--rate", type=float, default=120)
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--concurrency", type=int, default=4096)
    parser.add_argument("--trace-seconds", type=float, default=3.0)
    parser.add_argument("--trace-bytes-limit", type=int, default=32 << 20)
    parser.add_argument("--long-wait-ms", type=int, default=10000)
    parser.add_argument("--episode-gap-ms", type=float, default=10000)
    parser.add_argument("--retained-mib", type=int, default=128)
    parser.add_argument("--temporary-peak-mib", type=int, default=512)
    args = parser.parse_args()

    out = args.out.resolve()
    binaries = args.binaries.resolve()
    loadgen_binary = args.loadgen_binary.resolve()
    trace = args.trace.resolve()
    warm = args.warm.resolve()
    if out.exists():
        parser.error("refusing an existing evidence directory")
    for name, path in (("gateway", binaries / "gateway.exe"), ("mock", binaries / "mock.exe"),
                       ("loadgen", loadgen_binary)):
        if not path.is_file():
            parser.error(f"missing binary: {path}")
    contract = evidence.trace_contract(trace, args.count, args.rate)
    free = shutil.disk_usage(out.parent).free
    if free < (args.temporary_peak_mib << 20):
        parser.error("insufficient free space for the temporary peak budget")

    env = dict(GOMAXPROCS="1", MAAS_GATEWAY_PROJECT_ROOT=str(runner.base.ROOT))
    accept = dict(enabled=True, capacity=4096, backlog_sample_interval_ms=100)
    admin_key = runner.ADMIN_KEY

    plans = []
    for number in range(1, args.max_rounds + 1):
        plan = runner.make_plan(out, binaries, warm, trace, number, args.rate, args.count,
                                args.concurrency, args.label, admin_key, "default", accept,
                                loadgen_binary=loadgen_binary)
        # The diagnostic channel belongs to the formal measured phase only.
        folder = out / f"{args.label}-r{number}-{args.rate:g}rps"
        plan["measured"] += ["-diagnostic-events", str(folder / "diagnostic-events.jsonl"),
                             "-diagnostic-long-wait-ms", str(args.long_wait_ms)]
        plans.append(plan)
    if len({plan["config_semantic_sha256"] for plan in plans}) != 1:
        parser.error("arm configs differ beyond ephemeral endpoint/corpus paths")

    out.mkdir(parents=True)
    source = Path(__file__).resolve().parent
    scripts = ["run_gateway_anomaly_trace.py", "run_gateway_diagnosis.py",
               "run_gateway_output_control.py", "anomaly_trace_trigger.py",
               "analyze_runtime_trace.py", "analyze_runtime_reproduction.py",
               "analyze_baseline_ledger.py", "diagnose_gateway_runtime.py",
               "runtime_evidence.py", "reproduce.py",
               "run_baseline_ledger.py", "run_stability_matrix.py",
               "compact_for_report.py", "compact_evidence.py"]
    protocol = dict(
        started_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        purpose="contemporaneous gateway runtime trace under the frozen A condition; not a performance repair",
        only_variable="the presence of a triggered short runtime trace; the A condition itself is unchanged",
        binaries={name: runner.binary_info(path) for name, path in
                  (("gateway", binaries / "gateway.exe"), ("mock", binaries / "mock.exe"),
                   ("loadgen", loadgen_binary))},
        scripts={name: runner.base.sha256(source / name) for name in scripts},
        git=runner.git_state(),
        trace=dict(path=str(trace), sha256=runner.base.sha256(trace)),
        warm=dict(path=str(warm), sha256=runner.base.sha256(warm)),
        trace_contract={k: v for k, v in contract.items() if k != "indices"},
        plans=plans,
        inherited_from=dict(campaign="gateway-log-output-control-v2-20261030", arm="A1",
                            rate=120, count=10000, concurrency=4096, dial_concurrency=128,
                            connection_warm=0, request_timeout="30s", drain="30s",
                            warm_concurrency=64, accept_timing=accept,
                            gateway_output="pipe (live compact)", mock_stdout="compact pipe",
                            loadgen_stdout="direct file", logging="default, unchanged"),
        declared_deltas=[
            dict(what="gateway config carries an admin key",
                 why="/debug/pprof/trace is admin-authenticated; allowing the business key would widen "
                     "the authorisation surface, which forensics must not do",
                 effect="authorisation only; routing, Mock, timeouts, pools and GOMAXPROCS unchanged"),
            dict(what="load client rebuilt with a default-off diagnostic event channel",
                 why="the formal CSV is written only when the run ends, so it cannot drive a real-time trigger",
                 effect="an extra, separate JSONL file; the CSV contract, request scheduling, retry, "
                        "connection and result statistics are unchanged"),
        ],
        trigger_protocol=dict(
            source="client diagnostic event channel (-diagnostic-events)",
            events=["transport_error (classified by error text)", "long_wait_candidate"],
            classes=dict(refused="connection_refused only; connectex alone is not a refusal",
                         other_transport="registered separately, never folded into a refusal",
                         long_wait=f"request written, no first byte for {args.long_wait_ms}ms"),
            long_wait_threshold_ms=args.long_wait_ms,
            trace_seconds=args.trace_seconds,
            trace_bytes_limit=args.trace_bytes_limit,
            max_traces_per_round=1,
            dedup="one capture per round; later events still define the anomaly episode",
            connection="a dedicated HTTP connection, separate from the measured load",
            limits="no authentication is disabled and no listener is widened",
            coverage_rule="only a trace whose own recorded interval overlaps the anomaly interval "
                          "is called contemporaneous; a trace that starts afterwards is aftermath evidence",
            clock_note="client events and the trace use wall clock across processes; the same-process "
                       "durations use the monotonic clock; wall-clock comparisons carry a precision caveat"),
        stop_rules=dict(
            maximum_rounds=args.max_rounds,
            stop_after="a round that produced a valid trace with an explicit anomaly-time overlap; "
                       "that round is completed and drained first",
            negative="three rounds without a covering trace stop the campaign and the negative result is kept",
            no_shortcut="a running formal request is never cancelled to shorten the experiment",
            no_extra_load="the reproduction failure never justifies extra load, extra rounds or a changed threshold"),
        budget=dict(retained_mib=args.retained_mib, temporary_peak_mib=args.temporary_peak_mib,
                    free_bytes=free,
                    note="one short trace per round; the trace body is streamed to disk with a hard cap"),
        host=evidence.host_environment(),
        runtime_env={k: os.environ.get(k) for k in ("GOGC", "GOMEMLIMIT", "GODEBUG", "GOTRACEBACK")},
        process_env=env,
        anomaly_criteria=dict(
            transport="concrete status=0 transport errors, classified by error text",
            http="503 or deadline or HTTP200 incomplete reported independently",
            long_wait="same request unique ordered write/first-byte events; written->first-byte >=10000ms "
                      "and client TTFT minus handler TTFT >=1000ms",
            consistency="identical to every earlier campaign; the real-time candidate does not relax it"),
        audit_contract=dict(version=evidence.AUDIT_VERSION,
            local="manifest-generated run_id x frozen trace indices, one Client.Do and terminal row per identity",
            response="X-Request-Id is a response ID; transport failures without HTTP may lack it",
            logs="response-ID joins; isolated measured trace fallback; status0 server receipt neither required nor forbidden",
            performance="zero-failure criterion separate from local/response/log integrity"),
    )
    save(out / "protocol.json", protocol)

    results = []
    reason = "stop_maximum_rounds"
    try:
        for index, plan in enumerate(plans):
            number = index + 1
            folder = out / f"{args.label}-r{number}-{args.rate:g}rps"
            events_path = folder / "diagnostic-events.jsonl"
            before = version_check(source, protocol)
            save(out / f"versions-{args.label}{number}-before.json", before)
            if not before["ok"]:
                raise RuntimeError(f"version_drift before {args.label}{number}; no service started")
            save(out / "status.json", dict(state="running", arm=args.label, round=number,
                                           completed=len(results)))
            print(json.dumps(dict(phase="starting", arm=args.label, round=number)), flush=True)

            watcher = trigger.EventTrigger(
                events_path=events_path, port=plan["gateway_port"], admin_key=admin_key,
                seconds=args.trace_seconds, out_dir=folder, max_traces=1,
                bytes_limit=args.trace_bytes_limit)
            watcher.start()
            try:
                meta = runner.run_group(
                    out, binaries, trace, warm, number, args.count, args.rate, args.concurrency,
                    env, env, admin_key, "default", "none", 10, args.label,
                    accept_timing=accept, plan=plan, compact_stream=True, record_host=True,
                    capture_on_anomaly=False, gateway_output="pipe",
                    disk_budget_mib=args.retained_mib, temporary_peak_mib=args.temporary_peak_mib,
                    loadgen_binary=loadgen_binary, diag_events=events_path,
                    diag_long_wait_ms=args.long_wait_ms)
            finally:
                watcher.stop()
                after = version_check(source, protocol)
                save(out / f"versions-{args.label}{number}-after.json", after)
            if not after["ok"]:
                raise RuntimeError(f"version_drift after {args.label}{number}; outputs retained")

            integrity = control.output_integrity(folder, contract["indices"])
            save(folder / "output-integrity.json", integrity)
            stats = analysis.analyze(folder, contract["indices"])
            save(folder / "arm-analysis.json", stats)

            # The frozen C audit counts a complete success without a Mock record
            # as a gap.  A HIT or MERGED response is produced by the gateway and
            # creates no second Mock generation, so those gaps have to be
            # explained instead of being either ignored or silently accepted.
            mock_ids = trace_analysis.collect_mock_request_ids(folder)
            missing_explanation = trace_analysis.explain_missing_mock_records(
                folder / "measured/requests.csv", mock_ids)
            save(folder / "mock-pairing-explanation.json", missing_explanation)
            c_audit = dict(valid=bool(integrity["valid"]),
                           log_pairing=integrity["log_pairing"],
                           missing_mock_explanation=missing_explanation)
            if not c_audit["valid"] and missing_explanation["unexplained"]:
                raise RuntimeError(
                    "facility_error: the C audit found Mock records missing for reasons the cache "
                    "cannot explain; outputs retained")

            # --- real-time trigger evidence -------------------------------------
            events = trace_analysis.load_diagnostic_events(events_path)
            classes = trace_analysis.cross_check_event_classes(events)
            gateway_records = diag.load_gateway_records(folder)
            stalls = trace_analysis.stall_intervals(folder / "measured/requests.csv",
                                                    gateway_records)
            traces = []
            for capture in watcher.captures:
                interval = {}
                path = Path(capture["path"]) if capture.get("path") else None
                if capture.get("valid") and path is not None and path.exists():
                    interval = trigger.trace_recorded_interval(path)
                traces.append({"capture": capture, "interval": interval,
                               "trigger_event": capture.get("trigger_event")})
            coverage = trace_analysis.assess_coverage(traces, events, stalls, args.episode_gap_ms)
            save(folder / "trace-forensics.json", dict(
                trigger=watcher.report(), events=events, class_cross_check=classes,
                coverage=coverage, channel_summary=trace_analysis.read_summaries(events_path),
                note="the real-time long-wait candidate is only a candidate; the final criterion is "
                     "confirmed after the run from the same-request evidence above"))

            led = stats["ledger"]
            anomaly = bool(led["transport_error_counts"] or stats["confirmed_long_waits"]
                           or led["http_error_counts"].get("503") or led["client_timeout_rows"]
                           or led["http_200_but_incomplete"])
            result = dict(arm=args.label, round=number, anomaly=anomaly, folder=folder.name,
                          audit=meta["audit"], ledger=led, ttft_ms=stats["ttft_ms"],
                          confirmed_long_waits=stats["confirmed_long_waits"],
                          anomaly_candidates=stats["anomaly_candidates"],
                          log_pairing=integrity["log_pairing"],
                          c_audit=c_audit,
                          coverage_class=coverage["coverage_class"],
                          trigger_events=len(events),
                          transport_class_cross_check=classes["ok"],
                          trace_captures=len(traces),
                          valid_trace_captures=sum(1 for t in traces if t["capture"].get("valid")),
                          output_finalization=meta["output_finalization"],
                          runner_cpu_measurement_seconds=meta["runner_cpu_measurement_seconds"],
                          gateway_receiver_cpu_measurement_seconds=meta["gateway_receiver_cpu_measurement_seconds"])
            results.append(result)
            save(out / "results.json", dict(results=results))
            print(json.dumps(dict(phase="finished", round=number, anomaly=anomaly,
                                  coverage=coverage["coverage_class"],
                                  transport_errors=led["transport_error_counts"],
                                  confirmed_long_waits=len(stats["confirmed_long_waits"]),
                                  trace_captures=len(traces))), flush=True)

            if coverage["coverage_class"] == "contemporaneous":
                reason = "stop_covering_trace_captured"
                break
            if number >= args.max_rounds:
                reason = "stop_maximum_rounds_without_covering_trace"
                break
            if evidence.directory_bytes(out) + (24 << 20) > (args.retained_mib << 20):
                reason = "stop_budget_reservation"
                break
        save(out / "status.json", dict(state="complete", completed=len(results), reason=reason,
                                       retained_bytes=evidence.directory_bytes(out)))
    except BaseException as exc:
        safe = str(exc).replace(runner.base.KEY, "<redacted>").replace(admin_key, "<redacted-admin-key>")
        save(out / "status.json", dict(state="budget_aborted" if "budget" in safe else
                                       "version_drift" if "version_drift" in safe else
                                       "invalid_facility", completed=len(results), error=safe))
        raise SystemExit(safe) from None


if __name__ == "__main__":
    main()
