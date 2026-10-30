"""Paired output-sink diagnostic; all service lifecycle work reuses the runtime runner."""
from __future__ import annotations

import argparse
import collections
import datetime
import json
import os
from pathlib import Path
import shutil
import sys

import analyze_runtime_reproduction as analysis
import run_gateway_diagnosis as runner
import runtime_evidence as evidence

ORDER = [(1, "A", "pipe"), (1, "B", "direct"), (2, "B", "direct"),
         (2, "A", "pipe"), (3, "A", "pipe"), (3, "B", "direct")]


def version_check(source, protocol):
    def digest(path):
        try:
            return runner.base.sha256(path)
        except OSError:
            return None
    actual = {name: digest(source/name) for name in protocol["scripts"]}
    drift = {name: {"frozen": expected, "current": actual[name]}
             for name, expected in protocol["scripts"].items() if actual[name] != expected}
    other = {}
    for name, info in protocol.get("binaries", {}).items():
        value = digest(Path(info["path"]))
        if value != info["sha256"]:
            other["binary:"+name] = {"frozen": info["sha256"], "current": value}
    for name in ("trace", "warm"):
        if name in protocol:
            info = protocol[name]
            value = digest(Path(info["path"]))
            if value != info["sha256"]:
                other[name] = {"frozen": info["sha256"], "current": value}
    return dict(checked_at=datetime.datetime.now(datetime.timezone.utc).isoformat(), ok=not drift and not other,
        input_binary_drift=other,
        script_drift=drift, note="disk comparison, not proof of a running process hot-reloading changed source")


def decision(results):
    """Only complete pairs count; order and stop rules are registered before any service."""
    if not results or len(results) % 2:
        return "continue"
    pairs = [results[n:n+2] for n in range(0, len(results), 2)]
    if len(pairs) == 1 and not any(r["anomaly"] for r in results):
        return "stop_both_normal"
    if len(pairs) == 2:
        signatures = [tuple(sorted((r["arm"], r["anomaly"]) for r in pair)) for pair in pairs]
        if signatures[0] == signatures[1]:
            return "stop_repeated_pattern"
    return "stop_maximum_pairs" if len(pairs) == 3 else "continue"


def output_integrity(folder, expected_indices):
    rows = analysis.diag.load_client_rows(folder)
    warm_ids = set()
    import csv
    for warm_path in (folder/"warm").glob("*.csv"):
        with warm_path.open(encoding="utf-8-sig", newline="") as handle:
            warm_ids.update(r["request_id"] for r in csv.DictReader(handle) if r.get("request_id"))
    gateway, mocks = [], []
    with (folder/"gateway.log").open(encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            gateway.append(record)
    for path in folder.glob("mock-*.log"):
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                record = json.loads(line)
                mocks.append(record)
    outputs = json.loads((folder/"compact-stream-audit.json").read_text(encoding="utf-8"))
    pairs = evidence.pair_log_audit(rows, gateway, mocks, warm_ids, isolated_trace_scope=True)
    valid = pairs["ok"] and all(v.get("drained") and not v.get("partial_lines") and not v.get("invalid_json_lines")
                and v.get("input_lines") == v.get("output_lines") for v in outputs.values())
    return dict(valid=valid, log_pairing=pairs,
        request_audit=evidence.request_audit(folder/"measured/requests.csv", expected_indices, require_manifest=True), outputs=outputs)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--binaries", type=Path, required=True)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--warm", type=Path, required=True)
    parser.add_argument("--size-reference", type=Path, required=True,
                        help="prior campaign used only for disk-size estimation, never as a control arm")
    args = parser.parse_args()
    out, binaries, trace, warm = (p.resolve() for p in (args.out, args.binaries, args.trace, args.warm))
    if out.exists():
        parser.error("refusing an existing evidence directory")
    contract = evidence.trace_contract(trace, 10000, 120)
    prior = list(args.size_reference.resolve().glob("repro-*/compact-stream-audit.json"))
    if not prior:
        parser.error("missing prior size evidence")
    raw_estimate = max(json.loads(p.read_text(encoding="utf-8"))["gateway.log"]["input_bytes"] for p in prior)
    kept_estimate = max(evidence.directory_bytes(p.parent) for p in prior)
    # Conservative reservation includes one existing compact arm, raw direct output and its compact replacement.
    peak_estimate = int(raw_estimate*1.5 + kept_estimate*3)
    if peak_estimate >= 512 << 20 or shutil.disk_usage(out.parent).free < 512 << 20:
        parser.error("insufficient peak/free-space budget for the first direct arm")
    for name in ("gateway", "mock", "loadgen"):
        if not (binaries/f"{name}.exe").is_file():
            parser.error("missing reusable binary")
    env = dict(GOMAXPROCS="1", MAAS_GATEWAY_PROJECT_ROOT=str(runner.base.ROOT))
    accept = dict(enabled=True, capacity=4096, backlog_sample_interval_ms=100)
    plans = [runner.make_plan(out, binaries, warm, trace, number, 120, 10000, 4096,
             arm, None, "default", accept) for number, arm, mode in ORDER]
    for plan, (_, _, mode) in zip(plans, ORDER):
        plan["gateway_output"] = mode
    if len({plan["config_semantic_sha256"] for plan in plans}) != 1:
        parser.error("arm configs differ beyond ephemeral endpoint/corpus paths")
    out.mkdir(parents=True)
    source = Path(__file__).parent
    scripts = ["run_gateway_output_control.py", "run_gateway_diagnosis.py", "runtime_evidence.py",
        "analyze_runtime_reproduction.py", "diagnose_gateway_runtime.py", "reproduce.py",
        "run_baseline_ledger.py", "run_stability_matrix.py", "compact_for_report.py", "compact_evidence.py",
        "analyze_gateway_output_control.py"]
    protocol = dict(started_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        purpose="contemporaneous gateway stdout sink control; not a performance repair",
        only_variable="gateway stdout/stderr: live compact pipe vs direct file with post-shutdown compaction",
        binaries={n: runner.binary_info(binaries/f"{n}.exe") for n in ("gateway", "mock", "loadgen")},
        scripts={n: runner.base.sha256(source/n) for n in scripts}, git=runner.git_state(),
        trace=dict(path=str(trace), sha256=runner.base.sha256(trace)),
        warm=dict(path=str(warm), sha256=runner.base.sha256(warm)),
        trace_contract={k: v for k, v in contract.items() if k != "indices"}, plans=plans,
        audit_contract=dict(version=evidence.AUDIT_VERSION,
            local="manifest-generated run_id x frozen trace indices, one Client.Do and terminal row per identity",
            response="X-Request-Id is a response ID; transport failures without HTTP may lack it; duplicates/HTTP missing ID fail",
            logs="response-ID joins; isolated measured trace fallback; status0 server receipt neither required nor forbidden",
            performance="zero-failure criterion separate from local/response/log integrity; transport errors always retained"),
        rate=120, count=10000, maximum_pairs=3, order=[dict(pair=n, arm=a, mode=m) for n, a, m in ORDER],
        host=evidence.host_environment(), runtime_env={k: os.environ.get(k)
            for k in ("GOGC", "GOMEMLIMIT", "GODEBUG", "GOTRACEBACK")},
        process_env=env, profile="none", capture_on_anomaly=False,
        invariant=dict(gateway_gomaxprocs=1, mock_and_client_gomaxprocs=1, concurrency=4096,
            dial_concurrency=128, connection_warm=0, request_timeout="30s", drain="30s",
            warm_concurrency=64, accept_timing=accept, mock_stdout="compact pipe", loadgen_stdout="direct file",
            stderr="merged into stdout", logging="default, unchanged", cpu_sample_seconds=1, tcp_sample_seconds=5,
            shutdown="CTRL_BREAK targeted at owned gateway process group -> wait <=15s -> close/drain outputs; forced fallback invalidates arm"),
        implementation=dict(pipe="Popen PIPE, one Python reader thread, binary readline, shared transform, UTF-8 line write/flush; exceptions fail arm",
            direct="Popen stdout=open(gateway.log, wb), stderr=STDOUT; no parsing/flush/fsync/tee during measurement; close after process exit",
            compaction="identical transformation; closed direct file streams into a compact temporary representation then replaces raw file, without backup",
            cpu="runner process_time + gateway receiver thread_time; offline compaction excluded from measurement",
            backpressure="not directly measured", file_cache="not cleared or controlled"),
        anomaly_criteria=dict(transport="concrete status=0 transport errors", http="503 or deadline or HTTP200 incomplete reported independently",
            long_wait="same request unique ordered write/first-byte events; written->first-byte >=10000ms and client TTFT minus handler TTFT>=1000ms",
            consistency="same thresholds as prior reproduction; cross-process clocks are auxiliary only"),
        disk=dict(retained_mib=128, temporary_peak_mib=512, raw_reference_bytes=raw_estimate,
            estimated_raw_150pct_bytes=int(raw_estimate*1.5), estimated_compact_arm_bytes=kept_estimate,
            first_pair_peak_estimate_bytes=peak_estimate, free_bytes=shutil.disk_usage(out.parent).free,
            safety_reserve_mib=32, peak_measurement="logical file sizes every1s plus closed-file pre-replace peak; not filesystem block allocation",
            note="historical samples used only for disk-size forecast; not part of the concurrent comparison"),
        rules=dict(first_pair="A1 then B1; both normal -> stop",
            second_pair="any anomaly -> B2 then A2 if disk permits",
            third_pair="pair1 and pair2 anomaly signatures differ -> A3 then B3 if disk permits",
            facility="receiver error, bad shutdown/local identity/response-ID contract/log coverage/version drift invalidates arm; preserve and stop, no silent rerun",
            budget="reserve next arm size and stop safely if retained128MiB or temporary512MiB cannot be met"))
    runner.save(out/"protocol.json", protocol)
    results = []
    try:
        for index, (number, arm, mode) in enumerate(ORDER):
            slots = 2 if index % 2 == 0 else 1
            if evidence.directory_bytes(out)+int(kept_estimate*1.25)*slots > 128 << 20:
                reason = "stop_budget_reservation"
                break
            before = version_check(source, protocol)
            runner.save(out/f"versions-{arm}{number}-before.json", before)
            if not before["ok"]:
                raise RuntimeError(f"version_drift before {arm}{number}; no service started")
            runner.save(out/"status.json", dict(state="running", arm=arm, pair=number, completed=len(results)))
            print(json.dumps(dict(phase="starting", arm=arm, pair=number, mode=mode)), flush=True)
            try:
                meta = runner.run_group(out, binaries, trace, warm, number, 10000, 120, 4096, env, env,
                    None, "default", "none", 10, arm, accept_timing=accept, plan=plans[index],
                    compact_stream=True, record_host=True, capture_on_anomaly=False,
                    gateway_output=mode, disk_budget_mib=128, temporary_peak_mib=512)
            finally:
                after = version_check(source, protocol)
                runner.save(out/f"versions-{arm}{number}-after.json", after)
            if not after["ok"]:
                raise RuntimeError(f"version_drift after {arm}{number}; outputs retained, next arm not started")
            folder = out/f"{arm}-r{number}-120rps"
            integrity = output_integrity(folder, contract["indices"])
            runner.save(folder/"output-integrity.json", integrity)
            if (not integrity["valid"] or not integrity["request_audit"]["local"]["ok"]
                    or not integrity["request_audit"]["response_ids"]["ok"]):
                raise RuntimeError("facility_error: request or log integrity audit failed")
            stats = analysis.analyze(folder, contract["indices"])
            runner.save(folder/"arm-analysis.json", stats)
            led = stats["ledger"]
            anomaly = bool(led["transport_error_counts"] or stats["confirmed_long_waits"]
                           or led["http_error_counts"].get("503") or led["client_timeout_rows"]
                           or led["http_200_but_incomplete"])
            result = dict(arm=arm, pair=number, mode=mode, anomaly=anomaly,
                audit=meta["audit"], ledger=led, ttft_ms=stats["ttft_ms"], folder=folder.name,
                output_finalization=meta["output_finalization"],
                runner_cpu_measurement_seconds=meta["runner_cpu_measurement_seconds"],
                gateway_receiver_cpu_measurement_seconds=meta["gateway_receiver_cpu_measurement_seconds"])
            results.append(result)
            runner.save(out/"results.json", dict(results=results))
            reason = decision(results)
            print(json.dumps(dict(phase="finished", arm=arm, pair=number, anomaly=anomaly,
                                  audit=meta["audit"], decision=reason)), flush=True)
            if reason != "continue":
                break
        else:
            reason = "stop_maximum_pairs"
        runner.save(out/"status.json", dict(state="complete" if not reason.startswith("stop_budget") else "budget_stopped",
            completed=len(results), reason=reason, retained_bytes=evidence.directory_bytes(out)))
    except BaseException as exc:
        safe = str(exc).replace(runner.base.KEY, "<redacted>")
        runner.save(out/"status.json", dict(state="budget_aborted" if "budget" in safe else
            "version_drift" if "version_drift" in safe else "invalid_facility",
            completed=len(results), error=safe))
        raise SystemExit(safe) from None


if __name__ == "__main__":
    main()
