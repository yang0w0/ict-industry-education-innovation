"""Offline evidence checks. Writes verification.json/SHA256SUMS only with --run."""
from __future__ import annotations

import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent
CONCURRENCIES = [2**n for n in range(1, 13)]
SEALED = {
    "gateway": "094c3676580a3a2ee54f7fcfc2bf19b0e0ba5be03589e9921d793ae0f4697381",
    "mock": "9ae942ffad5c35d32fde7824b6c379d620fa81cbf55a8da7135c5845134ce1b7",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def metric(export, name, stat="avg"):
    return export.get(name, {}).get(stat)


def peak(intervals):
    starts = sorted(a for a, _ in intervals)
    ends = sorted(b for _, b in intervals)
    active = maximum = index = 0
    for start in starts:
        while index < len(ends) and ends[index] <= start:
            active -= 1
            index += 1
        active += 1
        maximum = max(maximum, active)
    return maximum


def raw_check(path):
    counts, statuses, identifiers, error_types, error_causes = Counter(), Counter(), set(), Counter(), Counter()
    credits, wall_intervals, mono_intervals, request_mono_intervals = [], [], [], []
    units = 0
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip():
                continue
            record = json.loads(line)
            meta = record.get("metadata", {})
            counts["all_records"] += 1
            if meta.get("benchmark_phase", "profiling") != "profiling":
                counts["nonprofiling_records"] += 1
                continue
            counts["records"] += 1
            identity = meta.get("x_request_id")
            counts["missing_or_duplicate_ids"] += int(not identity or identity in identifiers)
            identifiers.add(identity)
            status = record.get("status")
            statuses[str(status)] += 1
            done, content, usage = False, False, None
            response_times = []
            for response in record.get("responses", []):
                stamp = response.get("perf_ns")
                if isinstance(stamp, int):
                    response_times.append(stamp)
                for packet in response.get("packets", []):
                    if packet.get("name") != "data":
                        continue
                    value = packet.get("value")
                    if value == "[DONE]":
                        done = True
                        continue
                    try:
                        payload = json.loads(value)
                    except (ValueError, TypeError):
                        counts["unparsed_data_packets"] += 1
                        continue
                    if isinstance(payload.get("usage"), dict):
                        usage = payload["usage"].get("completion_tokens")
                    content |= any(bool(choice.get("delta", {}).get("content"))
                                   for choice in payload.get("choices", []))
            cancelled = bool(meta.get("was_cancelled"))
            good_http = isinstance(status, int) and 200 <= status < 300
            good = good_http and not record.get("error") and not cancelled
            counts["successful" if good else "failed"] += 1
            counts["cancelled"] += int(cancelled)
            counts["missing_done"] += int(good and not done)
            counts["missing_content"] += int(good and not content)
            if record.get("error"):
                error_types[record["error"].get("type", "unknown")] += 1
                error_causes[str(record["error"].get("cause") or record["error"].get("message") or "unknown")] += 1
            if good and number(usage) and usage >= 0:
                units += usage
            elif good:
                counts["missing_success_usage"] += 1
            start, end = meta.get("request_start_ns"), meta.get("request_end_ns")
            if isinstance(start, int) and isinstance(end, int) and end > start:
                wall_intervals.append((start, end))
                raw_start = record.get("start_perf_ns")
                if isinstance(raw_start, int):
                    request_mono_intervals.append((raw_start, raw_start + end - start))
            else:
                counts["invalid_metadata_intervals" if good else "failed_missing_metadata_intervals"] += 1
            start = record.get("start_perf_ns")
            if isinstance(start, int) and response_times and max(response_times) > start:
                mono_intervals.append((start, max(response_times)))
            else:
                counts["invalid_monotonic_intervals" if good else "failed_without_response_intervals"] += 1
            credit = meta.get("credit_issued_ns")
            if isinstance(credit, int):
                credits.append(credit)
            else:
                counts["missing_credit_time"] += 1
    credits.sort()
    return {"counts": dict(counts), "http_statuses": dict(statuses), "error_types": dict(error_types),
            "error_causes": dict(error_causes), "output_units": units,
            "metadata_concurrency_peak": peak(wall_intervals),
            "monotonic_response_concurrency_peak": peak(mono_intervals),
            "metadata_duration_monotonic_request_peak": peak(request_mono_intervals),
            "metadata_interval_count": len(wall_intervals), "response_interval_count": len(mono_intervals),
            "credit_first_ns": credits[0] if credits else None,
            "credit_last_ns": credits[-1] if credits else None,
            "credit_span_seconds": (credits[-1] - credits[0]) / 1e9 if credits else None,
            "credit_max_gap_seconds": max((b-a for a, b in zip(credits, credits[1:])), default=0) / 1e9}


def check_arm(concurrency, arm, reported, corrected_cases, input_sha):
    case = f"c{concurrency:04d}-{arm}"
    batch = ROOT / "batches" / case
    checks, concerns = {}, []
    result = {"case": case, "checks": checks, "concerns": concerns}
    try:
        window = read(batch / "window.json")
        checks["window_complete"] = window.get("state") == "complete" and window.get("exit_code") == 0
        checks["window_no_failure_or_leftovers"] = not any(window.get(k) for k in
            ("failure", "limitations", "owned_children_still_alive"))
        status = read(batch / "native-snapshots/before/mock-status.txt")
        checks["mock_capacity_matches"] = status.get("max_inflight") == concurrency
        checks["mock_seed_matches"] = status.get("rng_seed", status.get("seed")) == 2026110101
        if arm == "l3":
            config = read(batch / "native/gateway-config-redacted.json")
            routing = config["routing"]
            checks["gateway_capacities_match"] = (routing.get("max_concurrency_per_instance") == concurrency
                and all(routing["queue"].get(k) == concurrency for k in ("short_capacity", "long_capacity")))
            checks["l3_enabled"] = config["cache"]["l3"].get("enabled") is True
        export = read(batch / "artifacts/profile_export_aiperf.json")
        corrected = (concurrency, arm) in corrected_cases
        result["continuation_cell"] = corrected
        phases = export.get("input_config", {}).get("phases", [])
        datasets = export.get("input_config", {}).get("datasets", [])
        checks["native_dataset_pool_unchanged"] = (len(datasets) == 1 and datasets[0].get("entries") == 14400
            and datasets[0].get("format") == "random_pool")
        profiling = [p for p in phases if p.get("kind", p.get("name")) == "profiling"]
        expected_cap = 2000000 if corrected else 500000
        checks["native_phase_configuration"] = (len(profiling) == 1 and profiling[0].get("duration") == 60
            and profiling[0].get("concurrency") == concurrency and profiling[0].get("requests") == expected_cap)
        if corrected:
            checks["corrected_export_no_session_cap"] = bool(profiling) and all(p.get("sessions") is None for p in phases)
        checks["aiperf_version"] = export.get("aiperf_version") == "0.13.0"
        checks["native_export_complete"] = export.get("is_complete") is True and not export.get("was_cancelled")
        checks["native_metrics_valid"] = all(number(metric(export, name, stat)) and metric(export, name, stat) >= 0
            for name, stat in (("time_to_first_token", "p99"), ("inter_token_latency", "p99"),
                               ("output_token_throughput", "avg"), ("request_throughput", "avg")))
        raw = raw_check(batch / "artifacts/profile_export_raw.jsonl")
        result["raw"] = raw
        counts = raw["counts"]
        checks["raw_success_done_usage"] = counts.get("records", 0) > 0 and all(counts.get(k, 0) == 0 for k in
            ("cancelled", "missing_done", "missing_content", "missing_success_usage", "missing_or_duplicate_ids",
             "unparsed_data_packets", "nonprofiling_records", "invalid_metadata_intervals", "invalid_monotonic_intervals", "missing_credit_time"))
        checks["native_count_reconciled"] = (metric(export, "request_count") == counts.get("successful", 0)
            and metric(export, "completed_request_count") == counts.get("records", 0))
        native_errors = metric(export, "error_request_count")
        if native_errors is None:
            native_errors = 0
        error_summary = export.get("error_summary", [])
        summary_error_count = sum(row.get("count", 0) for row in error_summary)
        checks["recorded_request_errors_reconciled"] = native_errors == summary_error_count == counts.get("failed", 0)
        summary_types, summary_causes = Counter(), Counter()
        for row in error_summary:
            details = row.get("error_details", {})
            summary_types[details.get("type", "unknown")] += row.get("count", 0)
            summary_causes[str(details.get("cause") or details.get("message") or "unknown")] += row.get("count", 0)
        checks["native_error_types_and_causes_reconciled"] = (dict(summary_types) == raw["error_types"]
            and dict(summary_causes) == raw["error_causes"])
        native_error_rate = metric(export, "request_error_rate")
        expected_error_rate = counts.get("failed", 0) / counts["records"] * 100 if counts.get("records") else None
        checks["native_error_rate_reconciled"] = (number(native_error_rate) and expected_error_rate is not None
            and math.isclose(native_error_rate, expected_error_rate, rel_tol=1e-9, abs_tol=1e-9))
        result["native_request_errors"] = native_errors
        result["native_error_summary"] = error_summary
        result["native_error_rate_percent"] = native_error_rate
        result["zero_request_errors"] = counts.get("failed", 0) == 0
        native_units = metric(export, "total_output_tokens")
        if native_units is None:
            native_units = metric(export, "total_osl")
        checks["native_output_units_reconciled"] = number(native_units) and math.isclose(native_units, raw["output_units"], abs_tol=1e-6)
        result["native_output_units"] = native_units
        checks["report_matches_raw"] = (reported.get("raw_successful") == counts.get("successful", 0)
            and reported.get("raw_failed", 0) == counts.get("failed", 0)
            and reported.get("raw_total_output_units") == raw["output_units"])
        launch = read(batch / "launch.json")
        argv = launch["argv"]
        checks["dataset_hash_unchanged"] = launch.get("input_sha256") == input_sha
        if corrected:
            checks["corrected_launch_uses_dataset_entries"] = ("--num-dataset-entries" in argv
                and int(argv[argv.index("--num-dataset-entries") + 1]) == 14400
                and not any(flag in argv for flag in ("--conversation-num", "--num-conversations", "--num-sessions")))
            checks["bounded_client_allowance_recorded"] = (launch.get("heartbeat_interval_s") == 5
                and launch.get("heartbeat_missed_threshold") == 24 and launch.get("heartbeat_suspicion_s") == 120
                and launch.get("artifact_limit_bytes") == 4 * 1024**3)
        if concurrency == 4096:
            checks["4096_pair_callback_limit_recorded"] = launch.get("zmq_pull_max_concurrency") == 1024
            checks["4096_client_workers_and_raw_preserved"] = (
                int(argv[argv.index("--workers-max") + 1]) == 16
                and int(argv[argv.index("--record-processors") + 1]) == 4
                and argv[argv.index("--export-level") + 1] == "raw"
                and float(argv[argv.index("--request-timeout-seconds") + 1]) == 120)
        elif profiling and profiling[0].get("sessions") is not None:
            checks["original_session_cap_not_reached"] = counts.get("records", 0) < profiling[0]["sessions"]
        duration = float(argv[argv.index("--benchmark-duration") + 1])
        cap = int(argv[argv.index("--request-count") + 1])
        checks["request_cap_matches_protocol"] = cap == expected_cap
        checks["configured_duration_and_concurrency"] = duration == 60 and int(argv[argv.index("--concurrency") + 1]) == concurrency
        checks["request_cap_not_reached"] = counts.get("records", 0) < cap
        result["native_duration_including_drain_seconds"] = metric(export, "benchmark_duration")
        checks["duration_at_least_60s_with_tolerance"] = number(metric(export, "benchmark_duration")) and metric(export, "benchmark_duration") >= 59.75
        span = raw["credit_span_seconds"]
        checks["credit_window_plausible"] = span is not None and 60 - raw["credit_max_gap_seconds"] - 1 <= span <= 61
        reached = raw["monotonic_response_concurrency_peak"]
        result["requested_concurrency"] = concurrency
        result["requested_concurrency_reached"] = reached >= concurrency
        result["monotonic_concurrency_bounded"] = reached <= concurrency
        if reached != concurrency:
            concerns.append(f"requested C={concurrency}, raw monotonic response-interval peak={reached}; preserve observed value")
        if raw["metadata_concurrency_peak"] != concurrency:
            concerns.append(f"wall-clock metadata interval peak={raw['metadata_concurrency_peak']}; this does not prove simultaneous socket count")
        closed = read(batch / "native/closed.json")
        checks["arm_processes_closed"] = bool(closed.get("process_exits")) and all(
            not item.get("surviving_owned_pids") and not item.get("unknown_owned_pids") for item in closed["process_exits"])
    except Exception as exc:
        result["exception"] = repr(exc)
        checks["evidence_readable"] = False
    result["all_evidence_checks_passed"] = bool(checks) and all(checks.values())
    return result


def verify():
    checkpoint = read(ROOT / "checkpoint.json")
    summary = read(ROOT / "summary.json")
    reported = {(r["concurrency"], r["arm"]): r for r in summary}
    checks = {"campaign_complete": checkpoint.get("state") == "complete",
              "24_windows_completed": checkpoint.get("completed_windows") == 24,
              "24_report_rows": len(summary) == 24 and len(reported) == 24}
    original = read(ROOT / "protocol.json")
    continuation = read(ROOT / "protocol-continuation.json")
    final = read(ROOT / "protocol-final.json")
    record_limit = read(ROOT / "protocol-record-limit.json")
    corrected_cases = {tuple(case) for case in final["remaining_cases"]}
    expected_corrected = {(512, "l3")} | {(c, arm) for c in (1024, 2048, 4096) for arm in ("baseline", "l3")}
    checks["continuation_case_set"] = (corrected_cases == expected_corrected
        and {tuple(case) for case in continuation["remaining_cases"]} == corrected_cases
        and continuation.get("unchanged_valid_cells") == 17)
    checks["original_scripts_retained"] = all(sha(ROOT / "attempts" / ("initial-" + name)) == expected
        for name, expected in original["script_sha256"].items())
    saved_continuation = {"runner.py": ROOT / "attempts/continuation-runner.py",
                          "continue_sweep.py": ROOT / "attempts/continuation-continue_sweep.py"}
    checks["continuation_scripts_retained"] = all(sha(saved_continuation.get(name, ROOT / name)) == expected
        for name, expected in continuation["new_script_sha256"].items())
    saved_final = {"runner.py": ROOT / "attempts/final-runner.py",
                   "continue_final.py": ROOT / "attempts/final-continue_final.py"}
    checks["final_scripts_retained"] = all(sha(saved_final.get(name, ROOT / name)) == expected
        for name, expected in final["new_script_sha256"].items())
    checks["record_limit_scripts_match"] = all(sha(ROOT / name) == expected for name, expected in record_limit["script_sha256"].items())
    checks["record_limit_protocol"] = (record_limit.get("preceding_protocol") == "protocol-final.json"
        and record_limit.get("retained_valid_cells") == 22
        and {tuple(case) for case in record_limit["cases"]} == {(4096, "baseline"), (4096, "l3")}
        and record_limit.get("client_change", {}).get("AIPERF_ZMQ_PULL_MAX_CONCURRENCY") == 1024)
    changes = final["client_changes"]
    checks["final_protocol_bounded_client_changes"] = (final.get("preceding_protocol") == "protocol-continuation.json"
        and final.get("retained_valid_cells") == 17 and changes.get("heartbeat_interval_s") == 5
        and changes.get("heartbeat_missed_threshold") == 24 and changes.get("heartbeat_suspicion_s") == 120
        and changes.get("request_ceiling") == 2000000 and changes.get("arm_artifact_limit_bytes") == 4 * 1024**3
        and changes.get("whole_artifact_limit_bytes") == 32 * 1024**3)
    input_sha = sha(ROOT / "inputs.jsonl")
    checks["original_input_hash_retained"] = input_sha == original["input_sources"]["input_sha256"]
    excluded = []
    for case in ("c0512-l3", "c1024-baseline"):
        attempt = ROOT / "attempts" / case
        export = read(attempt / "artifacts/profile_export_aiperf.json")
        phases = export.get("input_config", {}).get("phases", [])
        duration = metric(export, "benchmark_duration")
        preserved = all((attempt / path).is_file() for path in
            ("window.json", "launch.json", "artifacts/profile_export_aiperf.json", "artifacts/profile_export_raw.jsonl", "native/closed.json"))
        short_session_cap = (number(duration) and duration < 59.5 and metric(export, "request_count") == 14400
            and any(p.get("sessions") == 14400 for p in phases))
        excluded.append({"case": case, "path": str(attempt), "excluded_from_final_24": True,
                         "reason": "explicit 14400-session cap ended issuance before 60 seconds",
                         "native_duration_seconds": duration, "native_request_count": metric(export, "request_count"),
                         "retained_files_present": preserved, "short_session_cap_confirmed": short_session_cap})
    checks["short_attempts_preserved_and_excluded"] = all(r["retained_files_present"] and r["short_session_cap_confirmed"] for r in excluded)
    heartbeat_attempt = ROOT / "attempts/c0512-l3-heartbeat"
    heartbeat_export = read(heartbeat_attempt / "artifacts/profile_export_aiperf.json")
    heartbeat_window = read(heartbeat_attempt / "window.json")
    heartbeat_duration = metric(heartbeat_export, "benchmark_duration")
    heartbeat_failure = {"case": "c0512-l3-heartbeat", "path": str(heartbeat_attempt), "excluded_from_final_24": True,
        "reason": "AIPerf exit 1: RequiredServiceReaped during export after request processing",
        "native_request_count": metric(heartbeat_export, "request_count"),
        "native_duration_seconds": heartbeat_duration,
        "native_request_error_rate_percent": metric(heartbeat_export, "request_error_rate"),
        "window_exit_code": heartbeat_window.get("exit_code"),
        "retained_files_present": all((heartbeat_attempt / path).is_file() for path in
            ("window.json", "launch.json", "artifacts/profile_export_aiperf.json", "artifacts/profile_export_raw.jsonl", "native/closed.json")),
        "tool_failure_preserved": (heartbeat_window.get("state") == "failed" and heartbeat_window.get("exit_code") == 1
            and "RequiredServiceReaped" in (heartbeat_attempt / "aiperf.stdout.log").read_text(encoding="utf-8-sig")),
        "reported_request_processing_complete": (metric(heartbeat_export, "request_count") == 107145
            and metric(heartbeat_export, "request_error_rate") == 0 and number(heartbeat_duration) and heartbeat_duration >= 59.5)}
    checks["heartbeat_failure_retained_and_excluded"] = all(heartbeat_failure[k] for k in
        ("retained_files_present", "tool_failure_preserved", "reported_request_processing_complete"))
    checks["continuation_failed_checkpoint_retained"] = read(ROOT / "attempts/continuation-checkpoint.json").get("state") == "incomplete"
    checks["final_failed_checkpoint_retained"] = read(ROOT / "attempts/final-checkpoint.json").get("state") == "incomplete"
    memory_attempt = ROOT / "attempts/c4096-l3-memory"
    memory_window = read(memory_attempt / "window.json")
    memory_closed = read(memory_attempt / "native/closed.json")
    last_sample = None
    with (memory_attempt / "resources.jsonl").open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.strip():
                last_sample = json.loads(line)
    memory_failure = {"case": "c4096-l3-memory", "path": str(memory_attempt), "excluded_from_final_24": True,
        "reason": "controller stopped this incomplete attempt after host available memory crossed its 4 GiB floor",
        "backend_oom_status": "not established by this controller floor failure",
        "window_state": memory_window.get("state"), "window_failure": memory_window.get("failure"),
        "window_limitations": memory_window.get("limitations"),
        "last_available_memory_bytes": last_sample.get("available_memory_bytes") if last_sample else None,
        "native_export_present": (memory_attempt / "artifacts/profile_export_aiperf.json").is_file(),
        "partial_raw_files_retained": any((memory_attempt / "artifacts/raw_records").glob("*.jsonl")),
        "native_process_exits": memory_closed.get("process_exits", [])}
    checks["memory_floor_failure_retained_and_excluded"] = (memory_window.get("state") == "failed"
        and "available_memory_below_4GiB" in memory_window.get("limitations", [])
        and "available_memory_below_4GiB" in (memory_window.get("failure") or "")
        and number(memory_failure["last_available_memory_bytes"])
        and 0 < memory_failure["last_available_memory_bytes"] < 4 * 1024**3
        and memory_failure["partial_raw_files_retained"] and not memory_failure["native_export_present"])
    old_baseline = ROOT / "attempts/c4096-baseline-unbounded"
    old_baseline_export = read(old_baseline / "artifacts/profile_export_aiperf.json")
    old_baseline_window = read(old_baseline / "window.json")
    old_baseline_duration = metric(old_baseline_export, "benchmark_duration")
    superseded = {"case": "c4096-baseline-unbounded", "path": str(old_baseline), "excluded_from_final_24": True,
        "reason": "superseded so both canonical C4096 arms use the same parsed-callback limit",
        "window_state": old_baseline_window.get("state"), "window_exit_code": old_baseline_window.get("exit_code"),
        "native_request_count": metric(old_baseline_export, "request_count"),
        "native_duration_seconds": old_baseline_duration,
        "raw_export_retained": (old_baseline / "artifacts/profile_export_raw.jsonl").is_file()}
    checks["superseded_valid_baseline_retained"] = (old_baseline_window.get("state") == "complete"
        and old_baseline_window.get("exit_code") == 0 and old_baseline_export.get("is_complete") is True
        and number(old_baseline_duration) and old_baseline_duration >= 59.75 and superseded["raw_export_retained"])
    checks["controlled_stop_guard_retained"] = (ROOT / "attempts/c1024-l3/controller-stop.txt").is_file()
    stacks = ("native-stack", "native-stack-continuation", "native-stack-final", "native-stack-recordlimit")
    asset_sets = {name: read(ROOT / name / "asset-verification.json")["assets"] for name in stacks}
    assets = asset_sets["native-stack"]
    sealed = {}
    for role, expected in SEALED.items():
        evidence = assets[role]
        actual = sha(Path(evidence["path"]))
        sealed[role] = {"path": evidence["path"], "sha256": actual, "expected": expected,
                        "matches": actual == expected == evidence.get("sha256") == evidence.get("expected_sha256")}
    checks["sealed_binaries_match"] = all(row["matches"] for row in sealed.values()) and all(
        evidence[role].get("sha256") == expected == evidence[role].get("expected_sha256")
        for evidence in asset_sets.values() for role, expected in SEALED.items())
    lifecycle_by_stack = {name: [json.loads(line) for line in
        (ROOT / name / "lifecycle.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()] for name in stacks}
    lifecycle = [row for rows in lifecycle_by_stack.values() for row in rows]
    starts = [row for row in lifecycle if row.get("event") == "PROCESS_STARTED"]
    survivors, unknown = [], []
    for row in starts:
        try:
            proc = psutil.Process(row["pid"])
            if abs(proc.create_time() - row["create_time"]) < .001 and proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE:
                survivors.append({"pid": row["pid"], "create_time": row["create_time"]})
        except psutil.NoSuchProcess:
            pass
        except (psutil.AccessDenied, OSError) as exc:
            unknown.append({"pid": row["pid"], "error": repr(exc)})
    checks["owned_processes_exited_now"] = not survivors and not unknown
    checks["all_four_stacks_closed_receipts"] = all(rows and rows[-1].get("event") == "STACK_CLOSED" for rows in lifecycle_by_stack.values())
    arms = [check_arm(c, arm, reported.get((c, arm), {}), corrected_cases, input_sha)
            for c in CONCURRENCIES for arm in ("baseline", "l3")]
    checks["all_24_arm_evidence_checks"] = all(row["all_evidence_checks_passed"] for row in arms)
    return {"schema": "aiperf_sweep_evidence_verification_v1", "at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "all_evidence_checks_passed": all(checks.values()), "checks": checks, "arms": arms,
            "all_requested_concurrencies_reached": all(row.get("requested_concurrency_reached", False) for row in arms),
            "all_monotonic_peaks_bounded": all(row.get("monotonic_concurrency_bounded", False) for row in arms),
            "all_cells_zero_request_errors": all(row.get("zero_request_errors", False) for row in arms),
            "excluded_short_attempts": excluded, "verified_stack_directories": list(stacks),
            "excluded_export_failure": heartbeat_failure,
            "excluded_memory_failure": memory_failure, "superseded_valid_baseline": superseded,
            "sealed_tested_binaries": sealed, "owned_process_survivors": survivors, "owned_process_unknown": unknown,
            "limits": ["Measurements bind to sealed binaries; current dirty repository source is not the tested artifact.",
                       "TPOT and output units are synthetic Mock usage work units, not actual model tokens.",
                       "Evidence validity is separate from zero request errors; recorded errors and error summaries are reconciled and retained.",
                       "TCP failures without SSE have no response-monotonic interval; available metadata timing and missing-interval counts are preserved.",
                       "Concurrency interval reconstruction does not prove simultaneous sockets; lower/higher peaks remain concerns.",
                       "C4096 parsed-callback limit is 1024; ZMQ HWM remains unlimited, with no end-to-end queue-memory bound established.",
                       "Process exit checks do not establish semantic drain or historical campaign qualification."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="validate a finished sweep and write final evidence outputs")
    args = parser.parse_args()
    if not args.run:
        parser.print_help()
        return 0
    if read(ROOT / "checkpoint.json").get("state") != "complete":
        raise SystemExit("Sweep is not complete; final verification was not run or written.")
    result = verify()
    (ROOT / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    paths = sorted(path for path in ROOT.rglob("*") if path.is_file() and path.name != "SHA256SUMS" and "__pycache__" not in path.parts)
    (ROOT / "SHA256SUMS").write_text("".join(f"{sha(path)}  {path.relative_to(ROOT).as_posix()}\n" for path in paths), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("all_evidence_checks_passed", "all_requested_concurrencies_reached", "all_monotonic_peaks_bounded", "checks")}))
    return 0 if result["all_evidence_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
