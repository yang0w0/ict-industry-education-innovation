"""Offline-only cap2048 sweep: ten fresh D and ten fresh O windows, no imports.

Run only after checkpoint.state is complete/incomplete and finished_at_utc exists.
Two sequential CSV passes retain numeric arrays, per-worker digests and byte flags,
not request bodies or the full row table. Sources are never changed.
"""
from __future__ import annotations

import argparse
from array import array
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import sys

GRID = tuple(2 ** p for p in range(1, 11))
ARMS = ("baseline", "l3")
HASH_RE = re.compile(r"[0-9a-fA-F]{64}\Z")


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError, OverflowError):
        return None


def integer(value):
    parsed = number(value)
    return int(parsed) if parsed is not None and parsed.is_integer() else None


def percentile(values):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.99 * len(ordered)) - 1)]


def improvement(before, after):
    if before is None or after is None or before <= 0:
        return None
    return (1.0 - after / before) * 100.0


def ratio(top, bottom):
    return top / bottom if bottom else None


def fingerprint(path: Path):
    stat = path.stat()
    return {"path": str(path), "bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns}


def small_file_evidence(path: Path):
    if not path.exists():
        return {"path": str(path), "exists": False}
    return dict(fingerprint(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def hashed_csv_lines(stream, digest):
    first = True
    for line in stream:
        digest.update(line)
        yield line.decode("utf-8-sig" if first else "utf-8")
        first = False


def row_ok(row):
    return row.get("success", "").lower() == "true" and row.get("terminal_kind") == "success"


def normalize_row(row):
    # DictReader uses None for missing fields/extra columns on a truncated row.
    # Keep the row in the failed/unknown denominator instead of crashing.
    malformed = None in row or any(value is None for value in row.values())
    return {key: value if isinstance(value, str) else "" for key, value in row.items() if key is not None}, malformed


def backend_value(row):
    if not row_ok(row) or row.get("request_class") != "NEW" or row.get("cache_status", "").upper() in {"HIT", "MERGED"}:
        return None
    wall = number(row.get("backend_decode_ms"))
    units = integer(row.get("backend_workunits"))
    if wall is None or wall < 0 or units is None or units <= 0:
        return None
    return wall / units


def input_bytes(row):
    # Each worker's rows must be contiguous/in order. Hash input identity only;
    # output content can vary and is not asserted equal by this report.
    fields = ("worker_index", "worker_seq", "request_class", "body_sha256", "case_key",
              "global_input_index", "pool_index", "pool_cycle", "intent_id", "input_source")
    return (json.dumps([row.get(key, "") for key in fields], ensure_ascii=True,
                       separators=(",", ":")) + "\n").encode("ascii")


def new_counts():
    return {"rows": 0, "success": 0, "failed": 0, "http_statuses": Counter(),
            "response_codes": Counter(), "terminal_kinds": Counter(), "cohorts": Counter(),
            "failure_error_codes": Counter(), "failure_timeout_kinds": Counter(),
            "successful_cohorts": Counter(), "cache_statuses": Counter(), "cache_tiers": Counter(),
            "cache_status_layer": Counter(), "successful_l3_hits": 0, "successful_cache_hits": 0,
            "successful_completions_within_60_seconds": 0, "last_terminal_ms": 0.0,
            "new_uncached_successes": 0, "backend_new_samples": 0, "ttft_samples": 0}


def add_counts(stats, row):
    ok = row_ok(row)
    cohort = row.get("request_class", "UNKNOWN")
    status = row.get("cache_status", "")
    tier = row.get("cache_tier", "")
    stats["rows"] += 1
    stats["success" if ok else "failed"] += 1
    stats["http_statuses"][row.get("http_status") or "NO_HTTP_STATUS"] += 1
    stats["response_codes"][row.get("responseCode", "UNKNOWN")] += 1
    stats["terminal_kinds"][row.get("terminal_kind", "UNKNOWN")] += 1
    if not ok:
        stats["failure_error_codes"][row.get("error_code") or "UNREPORTED"] += 1
        stats["failure_timeout_kinds"][row.get("timeout_kind") or "NO_TIMEOUT_REPORTED"] += 1
    stats["cohorts"][cohort] += 1
    stats["cache_statuses"][status] += 1
    stats["cache_tiers"][tier] += 1
    stats["cache_status_layer"][(status + "/" + tier).strip("/")] += 1
    end = number(row.get("terminal_elapsed_ms"))
    if end is not None:
        stats["last_terminal_ms"] = max(stats["last_terminal_ms"], end)
    if ok:
        stats["successful_cohorts"][cohort] += 1
        if end is not None and end <= 60000:
            stats["successful_completions_within_60_seconds"] += 1
        if status.upper() == "HIT":
            stats["successful_cache_hits"] += 1
            if tier.upper() == "L3":
                stats["successful_l3_hits"] += 1
        if cohort == "NEW" and status.upper() not in {"HIT", "MERGED"}:
            stats["new_uncached_successes"] += 1
        if number(row.get("ttft_ms")) is not None:
            stats["ttft_samples"] += 1
    if backend_value(row) is not None:
        stats["backend_new_samples"] += 1


def finish_counts(stats):
    result = {key: dict(value) if isinstance(value, Counter) else value for key, value in stats.items()}
    result.update(
        failure_rate=ratio(stats["failed"], stats["rows"]),
        successful_l3_hit_rate_all_requests=ratio(stats["successful_l3_hits"], stats["rows"]),
        successful_l3_hit_rate_successes=ratio(stats["successful_l3_hits"], stats["success"]),
        successful_cache_hit_rate_all_requests=ratio(stats["successful_cache_hits"], stats["rows"]),
        ttft_success_coverage=ratio(stats["ttft_samples"], stats["success"]),
        backend_new_coverage=ratio(stats["backend_new_samples"], stats["new_uncached_successes"]),
    )
    return result


def scan_full(path: Path, concurrency: int, arm: str, run_id: str):
    """First pass: all-population counts/quantiles and compact pairing indexes."""
    initial = fingerprint(path)
    stats = new_counts()
    issues = Counter()
    ttfts, decodes = array("d"), array("d")
    last = defaultdict(int)
    prefix = defaultdict(int)
    broken = set()
    flags = defaultdict(bytearray)
    digests = {}
    previous_end = {}
    non_profile = 0
    max_http_attempt = 0.0
    timeout_rows = invalid_intervals = 0
    jtl_digest = hashlib.sha256()
    with path.open("rb") as stream:
        reader = csv.DictReader(hashed_csv_lines(stream, jtl_digest))
        required = {"phase", "arm", "worker_index", "worker_seq", "body_sha256", "request_class",
                    "start_elapsed_ms", "terminal_elapsed_ms", "success", "terminal_kind", "ttft_ms"}
        if not required.issubset(reader.fieldnames or []):
            issues["missing_required_jtl_columns"] += 1
        for raw_row in reader:
            row, malformed = normalize_row(raw_row)
            if malformed:
                issues["malformed_csv_row"] += 1
            if row.get("phase") != "profile":
                non_profile += 1
                issues["non_profile_jtl_rows"] += 1
                continue
            add_counts(stats, row)
            if row.get("arm") != arm:
                issues["wrong_arm"] += 1
            start = number(row.get("start_elapsed_ms"))
            end = number(row.get("terminal_elapsed_ms"))
            if start is None or end is None or start < 0 or end < start:
                issues["invalid_request_interval"] += 1
                invalid_intervals += 1
            else:
                duration = end - start
                max_http_attempt = max(max_http_attempt, duration)
                if start >= 60000:
                    issues["dispatch_after_60_seconds"] += 1
            timeout_signal = " ".join(row.get(k, "") for k in ("terminal_kind", "timeout_kind", "error_code", "error_detail", "responseMessage"))
            timeout_rows += int(bool(row.get("timeout_kind")) or bool(re.search(r"timeout|timed[ _-]?out", timeout_signal, re.I)))
            worker, seq = integer(row.get("worker_index")), integer(row.get("worker_seq"))
            valid_worker = worker is not None and 1 <= worker <= concurrency
            valid_seq = seq is not None and 1 <= seq <= 200000
            if not valid_worker or not valid_seq:
                issues["invalid_worker_sequence_identity"] += 1
            else:
                expected = last[worker] + 1
                if seq != expected:
                    issues["worker_sequence_gap_duplicate_or_reorder"] += 1
                    broken.add(worker)
                last[worker] = max(last[worker], seq)
                if row.get("request_class") != ("NEW" if seq % 2 else "REPEAT"):
                    issues["cohort_sequence_mismatch"] += 1
                if not run_id or row.get("request_id") != f"{run_id}-w{worker}-s{seq}":
                    issues["request_id_identity_mismatch"] += 1
                if start is not None and worker in previous_end and start < previous_end[worker] - 1e-6:
                    issues["overlapping_requests_in_one_worker"] += 1
                if end is not None:
                    previous_end[worker] = end
                if worker not in broken:
                    prefix[worker] = seq
                    flags[worker].append(int(backend_value(row) is not None))
                digests.setdefault(worker, hashlib.sha256()).update(input_bytes(row))
            if not HASH_RE.fullmatch(row.get("body_sha256", "")):
                issues["missing_or_invalid_body_sha256"] += 1
            if row_ok(row):
                code = integer(row.get("http_status"))
                if code is None or not 200 <= code < 300 or row.get("done", "").lower() != "true" or not row.get("finish_reason"):
                    issues["success_without_complete_http_stream"] += 1
                ttft = number(row.get("ttft_ms"))
                if ttft is None or ttft < 0:
                    issues["success_missing_or_invalid_ttft"] += 1
                else:
                    ttfts.append(ttft)
            backend = backend_value(row)
            if backend is not None:
                recorded = number(row.get("backend_decode_ms_per_workunit"))
                if recorded is None or not math.isclose(recorded, backend, rel_tol=1e-6, abs_tol=1e-6):
                    issues["backend_wall_workunit_ratio_mismatch"] += 1
                decodes.append(backend)
    if fingerprint(path) != initial:
        issues["jtl_changed_during_first_scan"] += 1
    result = finish_counts(stats)
    result.update(ttft_ms_p99_success_subset=percentile(ttfts),
                  new_backend_decode_ms_per_mock_workunit_p99=percentile(decodes),
                  dispatch_rps=stats["rows"] / 60,
                  success_rps_within_60_seconds=stats["successful_completions_within_60_seconds"] / 60,
                  eventual_success_rps_including_drain=ratio(stats["success"], stats["last_terminal_ms"] / 1000),
                  non_profile_jtl_rows=non_profile, jtl_evidence=initial,
                  jtl_sha256=jtl_digest.hexdigest(), observed_max_http_attempt_ms=max_http_attempt,
                  timeout_rows=timeout_rows,
                  invalid_intervals=invalid_intervals,
                  worker_last_seq={str(k): v for k, v in sorted(last.items())})
    context = {"path": path, "snapshot": initial, "prefix": dict(prefix), "last": dict(last),
               "backend_flags": dict(flags), "full_input_digests": {k: v.hexdigest() for k, v in digests.items()}}
    return result, context, issues


def scan_prefix(context, bounds, intersection):
    """Second pass: matched even prefix; keep all unpaired tail denominators."""
    prefix, tail = new_counts(), new_counts()
    ttfts, decodes = array("d"), array("d")
    digests = {}
    issues = Counter()
    with context["path"].open(encoding="utf-8-sig", newline="") as stream:
        for raw_row in csv.DictReader(stream):
            row, malformed = normalize_row(raw_row)
            if malformed:
                issues["malformed_csv_row_second_scan"] += 1
            if row.get("phase") != "profile":
                continue
            worker, seq = integer(row.get("worker_index")), integer(row.get("worker_seq"))
            selected = worker in bounds and seq is not None and 0 < seq <= bounds[worker]
            add_counts(prefix if selected else tail, row)
            if not selected:
                continue
            digests.setdefault(worker, hashlib.sha256()).update(input_bytes(row))
            ttft = number(row.get("ttft_ms"))
            if row_ok(row) and ttft is not None and ttft >= 0:
                ttfts.append(ttft)
            if worker in intersection and seq <= len(intersection[worker]) and intersection[worker][seq - 1]:
                backend = backend_value(row)
                if backend is None:
                    issues["matched_backend_eligibility_changed"] += 1
                else:
                    decodes.append(backend)
    if fingerprint(context["path"]) != context["snapshot"]:
        issues["jtl_changed_between_scans"] += 1
    matched = finish_counts(prefix)
    matched.update(ttft_ms_p99_success_subset=percentile(ttfts),
                   matched_new_backend_samples=len(decodes),
                   matched_new_backend_decode_ms_per_mock_workunit_p99=percentile(decodes),
                   input_digest_per_worker={str(k): v.hexdigest() for k, v in sorted(digests.items())})
    return matched, finish_counts(tail), issues


def check_declared(result, observed, final, issues):
    for field, value in (("started", observed["rows"]), ("success", observed["success"]), ("failed", observed["failed"])):
        if result.get(field) != value:
            issues["result_" + field + "_mismatch"] += 1
    for field, observed_field in (("actual_cohorts", "cohorts"), ("successful_cohorts", "successful_cohorts"),
                                  ("cache_status_layer", "cache_status_layer")):
        if result.get(field) != observed[observed_field]:
            issues["result_" + field + "_mismatch"] += 1
    for field in ("ttft_ms_p99_success_subset", "new_backend_decode_ms_per_mock_workunit_p99",
                  "success_rps_within_60_seconds", "eventual_success_rps_including_drain"):
        old, new = number(result.get(field)), number(observed.get(field))
        if (old is None) != (new is None) or (old is not None and not math.isclose(old, new, rel_tol=1e-6, abs_tol=1e-6)):
            issues["result_" + field + "_mismatch"] += 1
    if not isinstance(final, dict):
        issues["missing_sampler_final"] += 1
    else:
        if final.get("accounting_closed") is not True or final.get("started") != observed["rows"] or final.get("terminal") != observed["rows"]:
            issues["final_accounting_not_closed"] += 1
        if final.get("full_dispatch_window") is not True:
            issues["not_full_60_second_window"] += 1
        if final.get("control_reason"):
            issues["control_reason:" + str(final["control_reason"])] += 1
    peak = integer(result.get("actual_client_attempt_peak"))
    if peak is None or peak > result.get("concurrency", 0) or result.get("final_client_attempts") != 0:
        issues["controller_inflight_reconstruction_invalid"] += 1
    if result.get("jmeter_exit_code") != 0:
        issues["jmeter_nonzero_or_unknown_exit"] += 1
    if observed["rows"] == 0:
        issues["zero_request_population"] += 1


def sampled_mock_running(path):
    """Read sealed one-second server gauge samples; missing/error stays null."""
    result = {"sampled_mock_running_peak": None, "mock_running_valid_samples": 0,
              "mock_running_null_or_invalid_samples": 0, "mock_running_missing_field_samples": 0,
              "mock_running_poll_errors": {}, "malformed_resource_lines": 0,
              "mock_running_evidence": {"path": str(path), "exists": path.exists()},
              "mock_running_observation": "one-second Go Mock vllm:num_requests_running samples; sampled peak can miss true peak"}
    if not path.exists():
        result["mock_running_observation_status"] = "UNAVAILABLE"
        return result, False
    initial = fingerprint(path)
    errors = Counter()
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except (ValueError, TypeError):
                result["malformed_resource_lines"] += 1
                continue
            if not isinstance(item, dict):
                result["malformed_resource_lines"] += 1
                continue
            if "mock_running" not in item:
                result["mock_running_missing_field_samples"] += 1
            running = integer(item.get("mock_running"))
            if running is None or running < 0:
                result["mock_running_null_or_invalid_samples"] += 1
                error = item.get("mock_running_error") or item.get("mock_metrics_error") or item.get("mock_error") or item.get("error") or "no valid mock_running observation"
                errors[str(error)[:256]] += 1
                continue
            result["mock_running_valid_samples"] += 1
            peak = result["sampled_mock_running_peak"]
            result["sampled_mock_running_peak"] = running if peak is None else max(peak, running)
    result["mock_running_poll_errors"] = dict(errors)
    result["mock_running_evidence"] = initial
    result["mock_running_observation_status"] = "OBSERVED" if result["mock_running_valid_samples"] else "UNAVAILABLE"
    return result, fingerprint(path) != initial


def analyze_arm(root, concurrency, arm, ledger):
    case = f"c{concurrency:04d}-{arm}"
    directory = root / "batches" / case
    result_path = directory / "result.json"
    record = {"case": case, "arm": arm, "concurrency": concurrency,
              "measurement_origin": "new_D_unrun" if arm == "baseline" else "new_O_unrun",
              "fresh_execution": False,
              "formal_qualification": False, "evidence_valid": False, "capacity_all_success": False}
    if not result_path.exists():
        partial = directory.exists() and any(directory.iterdir())
        record.update(status="PARTIAL_UNSEALED" if partial or ledger else "UNRUN", source_result=None,
                      issues={"missing_sealed_batch_result": 1} if partial or ledger else {}, full_population=None)
        return record, None
    result = load_json(result_path)
    record["source_result"] = result
    record["measurement_origin"] = "new_D_attempt" if arm == "baseline" else "new_O_attempt"
    issues = Counter()
    if result.get("is_imported_baseline") or (directory / "import-receipt.json").exists():
        record.update(status="REJECTED_HISTORICAL_IMPORT", measurement_origin="rejected_historical_evidence",
                      issues={"historical_import_not_allowed_in_fresh_v3_matrix": 1}, full_population=None)
        return record, None
    if (result.get("case"), result.get("arm"), result.get("concurrency")) != (case, arm, concurrency):
        issues["result_window_identity_mismatch"] += 1
    if len(ledger) != 1:
        issues["missing_or_duplicate_campaign_ledger_entry"] += 1
    elif ledger[0] != result:
        issues["campaign_ledger_and_sealed_result_differ"] += 1
    for error in result.get("errors", []):
        issues["controller:" + str(error)] += 1
    jtl = directory / "requests.jtl"
    if not jtl.exists():
        record.update(status="EVIDENCE_INVALID", issues={"missing_jtl": 1}, full_population=None)
        return record, None
    start_path = directory / "sampler-start.json"
    start = load_json(start_path) if start_path.exists() else {}
    launch_path = directory / "launch.json"
    launch = load_json(launch_path) if launch_path.exists() else {}
    run_id = start.get("run_id")
    if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,96}", run_id):
        issues["missing_or_invalid_sampler_run_id"] += 1
        run_id = ""
    elif not run_id.startswith("cap2048-"):
        issues["run_id_outside_fresh_v3_namespace"] += 1
    argv = launch.get("argv")
    launch_ids = [argument.partition("=")[2] for argument in argv
                  if isinstance(argument, str) and argument.startswith("-Jrun_id=")] if isinstance(argv, list) else []
    if len(launch_ids) != 1 or launch_ids[0] != run_id:
        issues["launch_and_sampler_run_id_binding_mismatch"] += 1
    record["run_id_binding"] = {"sampler_run_id": run_id, "launch_run_ids": launch_ids,
                                "matches": bool(run_id) and len(launch_ids) == 1 and launch_ids[0] == run_id,
                                "launch_evidence": small_file_evidence(launch_path)}
    if "run_id_outside_fresh_v3_namespace" in issues:
        record.update(status="REJECTED_HISTORICAL_NAMESPACE", measurement_origin="rejected_historical_evidence",
                      issues=dict(issues), full_population=None)
        return record, None
    observed, context, scan_issues = scan_full(jtl, concurrency, arm, run_id)
    record["fresh_execution"] = observed["rows"] > 0
    prefix = "new_D" if arm == "baseline" else "new_O"
    record["measurement_origin"] = prefix + ("_execution" if observed["rows"] > 0 else "_zero_dispatch_attempt")
    issues.update(scan_issues)
    final_path = directory / "sampler-final.json"
    final = load_json(final_path) if final_path.exists() else None
    check_declared(result, observed, final, issues)
    for key in ("request_timeout_seconds", "drain_timeout_seconds"):
        if start.get(key) != 150:
            issues["sampler_control_metadata_mismatch:" + key] += 1
    gauge, changed = sampled_mock_running(directory / "resources.jsonl")
    record.update(gauge)
    if changed:
        issues["mock_resource_samples_changed_during_read"] += 1
    valid = result.get("evidence_valid") is True and not issues
    all_success = valid and result.get("capacity_all_success") is True and observed["rows"] > 0 and observed["failed"] == 0
    if any("LIMIT_REACHED" in item for item in issues):
        status = "LIMIT_REACHED"
    elif not valid:
        status = "EVIDENCE_INVALID"
    else:
        status = "VALID_ALL_SUCCESS" if all_success else "VALID_WITH_FAILURES"
    record.update(status=status, evidence_valid=valid, capacity_all_success=all_success,
                  issues=dict(issues), full_population=observed,
                  actual_client_attempt_peak_from_controller=result.get("actual_client_attempt_peak"),
                  jmeter_exit_code=result.get("jmeter_exit_code"),
                  sealed_result_evidence=small_file_evidence(result_path),
                  final_accounting_evidence=small_file_evidence(final_path),
                  sampler_start_evidence=small_file_evidence(start_path))
    return record, context


def pair_point(concurrency, arms, contexts, original):
    d, o = arms["baseline"], arms["l3"]
    result = {"concurrency": concurrency, "both_arms_valid_and_all_success":
              d["capacity_all_success"] and o["capacity_all_success"],
              "formal_qualification": False, "original_objective_assessed": False,
              "fresh_paired_execution": d["fresh_execution"] and o["fresh_execution"],
              "comparison_scope": "fresh cap2048 D/O within this matrix, same frozen inputs; diagnostic only",
              "original_pair_ledger": original, "comparison_allowed": False,
              "derived_metadata_warnings": [],
              "full_population_differences_diagnostic": None, "common_even_prefix": None}
    if not all(contexts.values()):
        result["comparison_reason"] = "missing sealed full-population evidence for one or both arms"
        return result
    dc, oc = contexts["baseline"], contexts["l3"]
    bounds = {w: min(dc["prefix"].get(w, 0), oc["prefix"].get(w, 0)) // 2 * 2 for w in range(1, concurrency + 1)}
    intersection = {}
    for worker, bound in bounds.items():
        a, b = dc["backend_flags"].get(worker, b""), oc["backend_flags"].get(worker, b"")
        intersection[worker] = bytearray(int(i < len(a) and i < len(b) and a[i] and b[i]) for i in range(bound))
    matched, tails, pair_issues = {}, {}, Counter()
    for arm in ARMS:
        matched[arm], tails[arm], errors = scan_prefix(contexts[arm], bounds, intersection)
        pair_issues.update(errors)
    expected = sum(bounds.values())
    for arm in ARMS:
        if matched[arm]["rows"] != expected:
            pair_issues["matched_prefix_population_mismatch"] += 1
    body_match = matched["baseline"]["input_digest_per_worker"] == matched["l3"]["input_digest_per_worker"]
    if not body_match:
        pair_issues["matched_prefix_input_identity_mismatch"] += 1
    original_bounds = original.get("common_even_prefix_per_worker") if isinstance(original, dict) else None
    if original_bounds is not None and {str(k): v for k, v in bounds.items()} != original_bounds:
        result["derived_metadata_warnings"].append({
            "code": "original_pair_prefix_lengths_differ",
            "source": "paired-results.json common_even_prefix_per_worker",
            "reason": "original helper prefix metadata differs from independently rebuilt JTL prefixes",
            "authority": "independently reconstructed contiguous worker/seq and input-body digests from both sealed JTL files",
            "effect": "derived-metadata warning only; original ledger retained; real input/population/control errors remain blocking"
        })
    allowed = result["both_arms_valid_and_all_success"] and expected > 0 and body_match and not pair_issues
    result.update(comparison_allowed=allowed, pairing_issues=dict(pair_issues),
                  equal_full_population_verified=dc["last"] == oc["last"] and dc["full_input_digests"] == oc["full_input_digests"],
                  common_even_prefix={"rows_per_arm": expected, "per_worker": {str(k): v for k, v in bounds.items()},
                                      "input_identity_matches": body_match, "arms": matched, "unpaired_tails": tails,
                                      "matched_new_backend_identity_count": sum(sum(v) for v in intersection.values()),
                                      "ttft_improvement_pct_diagnostic": None, "new_backend_improvement_pct_diagnostic": None})
    if allowed:
        full_d, full_o = d["full_population"], o["full_population"]
        result["full_population_differences_diagnostic"] = {
            "warning": "all-success windows, but full counts and input populations may differ; this is not an equal-population pair",
            "ttft_improvement_pct": improvement(full_d["ttft_ms_p99_success_subset"], full_o["ttft_ms_p99_success_subset"]),
            "new_backend_coverage_complete_both_arms": full_d["backend_new_coverage"] == full_o["backend_new_coverage"] == 1,
            "new_backend_improvement_pct": improvement(full_d["new_backend_decode_ms_per_mock_workunit_p99"], full_o["new_backend_decode_ms_per_mock_workunit_p99"])
                if full_d["backend_new_coverage"] == full_o["backend_new_coverage"] == 1 else None
        }
        prefix = result["common_even_prefix"]
        a, b = matched["baseline"], matched["l3"]
        if a["ttft_samples"] == b["ttft_samples"] == expected:
            prefix["ttft_improvement_pct_diagnostic"] = improvement(a["ttft_ms_p99_success_subset"], b["ttft_ms_p99_success_subset"])
        count = prefix["matched_new_backend_identity_count"]
        if count > 0 and a["matched_new_backend_samples"] == b["matched_new_backend_samples"] == count:
            prefix["new_backend_improvement_pct_diagnostic"] = improvement(
                a["matched_new_backend_decode_ms_per_mock_workunit_p99"], b["matched_new_backend_decode_ms_per_mock_workunit_p99"])
        result["comparison_reason"] = "eligible fresh within-matrix diagnostic pair only; no formal or50/30 objective verdict"
    else:
        result["comparison_reason"] = "not comparable: failed/invalid/unrun arm, empty prefix, input mismatch or pairing audit error"
    return result


def display(value, digits=3):
    if value is None:
        return "—"
    return f"{value:.{digits}f}" if isinstance(value, float) else str(value)


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("|", "\\|")


def render_markdown(summary):
    lines = ["# JMeter Mock cap2048 全新扫描报告", "",
             "本轮计划全新执行10个 D（直连 Go Mock）和10个 O（完整网关 L1/L2/L3 栈），共20个独立窗口；不导入旧轮结果。实际派发与封存数量如下，零派发、未测、失败和无效均不默认通过。",
             f"Campaign：`{summary['campaign_state']}`；新测 D {summary['physically_new_D_windows']}/10，新测 O {summary['physically_new_O_windows']}/10；封存记录 {summary['sealed_arm_records']}/20。",
             f"有效且两臂全成功的离散档位：{summary['sampled_both_arms_valid_and_all_success_points']}。10个离散档位不能证明连续成功区间或最小/最大连续边界。", "",
             "配置：Mock max_inflight=2048、Gateway实例准入=2048、short/long队列容量各2048，Gateway max_wait=120000ms；两臂客户端 request/drain=150s，派发窗口各60s。Mock延迟曲线仍为queue_slope=30ms、max_queue_delay=800ms、base=120ms、TPOT基准8ms。",
             "准入配置值不等于实际在途，也不保证没有连接拒绝或其他失败。客户端请求区间峰值与Go Mock每秒采样的running峰值分开陈列，采样缺失为null；每秒采样可能漏过真实瞬时峰值。",
             "本报告仅作本矩阵内部JMeter诊断。Mock工作单位不是真实模型tokenizer token，没有真实模型/GPU性能结论；未评定旧formal协议或50%/30%总目标，也不是孤立L3因果归因。", "",
             f"工具停止控制配置：{compact(summary['current_shutdown_properties'])}；本根实际工具修订记录 {len(summary['tool_amendments'])} 条，存在的原始记录及配置SHA均保留在summary.json。", "",
             "## 各臂全人口", "",
             "TTFT P99只含成功子集，须与全部成功/失败分母一起阅读。NEW backend P99=实际Mock decode_wall_ms/output_work_units，排除HIT/MERGED并披露样本覆盖；正文事件数不当作工作单位。",
             "RPS60=60秒内成功终结数/60；RPS+drain=全部最终成功数/最后终结秒数。L3 hit率分母为全部请求，缺失响应头不猜测为MISS。", "",
             "|C|新测臂|客户端实际峰值(区间重建)|Mock sampled running peak (有效采样n)|全人口 N / 成功 / 失败|HTTP状态|TTFT P99 ms(成功子集)|NEW backend P99 ms/WU(样本/应观测)|RPS60 / +drain|成功 HIT / HIT-L3 / 全人口|有效 / 全成功|状态|",
             "|---:|:--|---:|:--|:--|:--|--:|:--|:--|:--|:--|:--|"]
    for record in summary["arms"]:
        stats = record.get("full_population")
        if stats is None:
            cells = [record["concurrency"], record["arm"], "—", "—", "—", "—", "—", "—", "—", "—", "false / false", record["status"]]
        else:
            cells = [record["concurrency"], record["arm"], display(record.get("actual_client_attempt_peak_from_controller")),
                     f"{display(record.get('sampled_mock_running_peak'))} ({record.get('mock_running_valid_samples', 0)})",
                     f"{stats['rows']} / {stats['success']} / {stats['failed']}", compact(stats["http_statuses"]),
                     display(stats["ttft_ms_p99_success_subset"]),
                     f"{display(stats['new_backend_decode_ms_per_mock_workunit_p99'])} ({stats['backend_new_samples']}/{stats['new_uncached_successes']})",
                     f"{display(stats['success_rps_within_60_seconds'])} / {display(stats['eventual_success_rps_including_drain'])}",
                     f"{stats['successful_cache_hits']} / {stats['successful_l3_hits']} / {stats['rows']} (L3 {display(None if stats['successful_l3_hit_rate_all_requests'] is None else stats['successful_l3_hit_rate_all_requests'] * 100)}%)",
                     f"{str(record['evidence_valid']).lower()} / {str(record['capacity_all_success']).lower()}", record["status"]]
        lines.append("|" + "|".join(map(str, cells)) + "|")
    lines += ["", "## 同输入共同偶数前缀", "",
              "每worker取从seq=1开始的连续共同前缀并向下取偶，逐worker核对输入身份和body SHA。全人口与所有未配对尾部仍完整保留，不把两臂不同请求数称为等人口。",
              "NEW backend再取两臂同worker/seq均成功、非HIT/MERGED且有真实Mock诊断的交集，保留缓存排除和覆盖率。改善率=(D−O)/D，只在有效且两臂全成功、输入一致时作诊断差异；失败点改善率为null。", "",
              "|C|两臂有效且全成功|共同N/臂|TTFT P99 D / O ms|TTFT改善%|共同NEW backend n|backend P99 D / O ms/WU|backend改善%|未配对尾部 D / O(失败D / O)|",
              "|---:|:--|---:|:--|--:|---:|:--|--:|:--|"]
    for pair in summary["pairs"]:
        prefix = pair.get("common_even_prefix")
        if prefix is None:
            cells = [pair["concurrency"], "false", "—", "—", "—", "—", "—", "—", "—"]
        else:
            d, o = prefix["arms"]["baseline"], prefix["arms"]["l3"]
            dt, ot = prefix["unpaired_tails"]["baseline"], prefix["unpaired_tails"]["l3"]
            cells = [pair["concurrency"], str(pair["both_arms_valid_and_all_success"]).lower(), prefix["rows_per_arm"],
                     f"{display(d['ttft_ms_p99_success_subset'])} / {display(o['ttft_ms_p99_success_subset'])}",
                     display(prefix["ttft_improvement_pct_diagnostic"]), prefix["matched_new_backend_identity_count"],
                     f"{display(d['matched_new_backend_decode_ms_per_mock_workunit_p99'])} / {display(o['matched_new_backend_decode_ms_per_mock_workunit_p99'])}",
                     display(prefix["new_backend_improvement_pct_diagnostic"]),
                     f"{dt['rows']} / {ot['rows']} ({dt['failed']} / {ot['failed']})"]
        lines.append("|" + "|".join(map(str, cells)) + "|")
    lines += ["", "## 证据与失败局限", "",
              "- sampler-start.run_id与launch的唯一-Jrun_id参数独立匹配，再逐请求验证ID；文件夹case名不替代wire身份。",
              "- 相同人口计数、连续worker/seq、body、完整终结和真实控制错误仍阻断比较。原helper长度若与JTL重建不符，只列派生元数据警告，原paired-results.json保持不变。",
              "- Mock running仅来自本臂resources.jsonl的真实每秒指标观测；有效样本数、null/错误和采样来源均保留。没观测到超过200不能推断后端实际达到1024，配置2048也不能替代实测。",
              "- 所有HTTP失败、client_error、连接拒绝、timeout均保留原分类与完整分母；不能把非HTTP客户端异常归为503或等待问题。",
              "- 全部缓存分层、NEW/REPEAT、未配对尾部状态/成功/失败与backend覆盖保留在summary.json及原JTL；分位数为nearest-rank，缺失指标为null。", ""]
    for record in summary["arms"]:
        stats = record.get("full_population") or {}
        if stats.get("failed"):
            lines.append(f"- `{record['case']}` 失败分类：{compact(stats.get('terminal_kinds'))}；错误码：{compact(stats.get('failure_error_codes'))}；timeout：{compact(stats.get('failure_timeout_kinds'))}。")
        if record.get("issues"):
            lines.append(f"- `{record['case']}` 证据问题：{compact(record['issues'])}")
        if record.get("mock_running_null_or_invalid_samples") or record.get("malformed_resource_lines"):
            lines.append(f"- `{record['case']}` Mock采样缺失/无效={record.get('mock_running_null_or_invalid_samples', 0)}，格式错误={record.get('malformed_resource_lines', 0)}，原因={compact(record.get('mock_running_poll_errors'))}。")
    for pair in summary["pairs"]:
        if pair.get("pairing_issues"):
            lines.append(f"- C={pair['concurrency']}真实配对问题：{compact(pair['pairing_issues'])}")
        if pair.get("derived_metadata_warnings"):
            lines.append(f"- C={pair['concurrency']}原helper派生警告：{compact(pair['derived_metadata_warnings'])}")
    if summary.get("warnings"):
        lines.append(f"- 汇总警告：{compact(summary['warnings'])}")
    lines += ["", "## 历史范围", "",
              "旧v1/v2的Mock cap200高并发D、Gateway cap16各O，以及旧等待策略结果只保留为历史；本表、分位数和改善率均不混入。旧AIPerf的默认延迟曲线也不同，不能跨工具比较并声称提升。", "",
              f"图表状态：{summary['plot_status']}。", ""]
    if summary["plot_status"] == "generated":
        lines += ["![Fresh Mock diagnostic comparison](comparison.png)", ""]
    return "\n".join(lines)


def make_plot(root, summary, enabled):
    if not enabled:
        return "disabled"
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return "unavailable: matplotlib not installed; no dependency installation attempted"
    by_key = {(r["concurrency"], r["arm"]): r for r in summary["arms"]}
    charts = [("ttft_ms_p99_success_subset", "TTFT P99, successful subset (ms)"),
              ("new_backend_decode_ms_per_mock_workunit_p99", "NEW backend P99 (ms / Mock work unit)"),
              ("success_rps_within_60_seconds", "Successful completions within 60s / 60"),
              ("failure_rate", "Failure fraction, all attempted requests"),
              ("sampled_mock_running_peak", "Go Mock sampled running peak (1s sampling)"),
              ("actual_client_attempt_peak_from_controller", "Client peak reconstructed from request intervals")]
    fig, axes = plt.subplots(2, 3, figsize=(16, 9), constrained_layout=True)
    for ax, (metric, title) in zip(axes.flat, charts):
        for arm in ARMS:
            values = [by_key[c, arm].get(metric, (by_key[c, arm].get("full_population") or {}).get(metric)) for c in GRID]
            label = "D: fresh direct Mock" if arm == "baseline" else "O: fresh gateway"
            ax.plot(GRID, [v if v is not None else math.nan for v in values], marker="o", label=label)
            bad_x = [c for c, v in zip(GRID, values) if v is not None and not by_key[c, arm]["capacity_all_success"]]
            if bad_x:
                ax.scatter(bad_x, [by_key[c, arm].get(metric, (by_key[c, arm].get("full_population") or {}).get(metric)) for c in bad_x], marker="x", color="red", zorder=5)
        if metric in {"sampled_mock_running_peak", "actual_client_attempt_peak_from_controller"}:
            ax.plot(GRID, GRID, linestyle=":", color="gray", label="Configured C, reference only")
        ax.set_xscale("log", base=2)
        ax.set_xticks(GRID, labels=[str(c) for c in GRID])
        ax.set_xlabel("Configured concurrency (discrete samples)")
        ax.set_title(title)
        ax.grid(alpha=0.25)
        ax.legend()
    fig.suptitle("Fresh cap2048 matrix: 10 D + 10 O; red x = invalid/not all-success; no continuous boundary")
    fig.savefig(root / "comparison.png", dpi=160)
    plt.close(fig)
    return "generated"


def write_csv(root, summary):
    fields = ["concurrency", "arm", "measurement_origin", "fresh_execution", "jtl_sha256",
              "observed_max_http_attempt_ms", "timeout_rows",
              "invalid_intervals", "status", "evidence_valid", "capacity_all_success", "rows", "success", "failed",
              "http_statuses", "terminal_kinds", "failure_error_codes", "failure_timeout_kinds",
              "cohorts", "cache_statuses", "cache_tiers", "cache_status_layer",
              "ttft_ms_p99_success_subset", "ttft_samples", "new_backend_decode_ms_per_mock_workunit_p99",
              "backend_new_samples", "new_uncached_successes", "dispatch_rps", "success_rps_within_60_seconds",
              "eventual_success_rps_including_drain", "successful_l3_hits", "successful_l3_hit_rate_all_requests",
              "actual_client_attempt_peak_from_controller", "sampled_mock_running_peak", "mock_running_valid_samples",
              "mock_running_null_or_invalid_samples", "mock_running_missing_field_samples", "mock_running_poll_errors",
              "mock_running_observation_status", "issues", "both_arms_valid_and_all_success", "comparison_allowed",
              "derived_metadata_warning_codes",
              "common_prefix_rows", "common_prefix_ttft_p99_ms", "common_backend_identity_count", "common_backend_p99_ms_per_mock_workunit",
              "common_ttft_improvement_pct", "common_backend_improvement_pct", "unpaired_tail_rows", "unpaired_tail_success",
              "unpaired_tail_failed", "unpaired_tail_http_statuses", "unpaired_tail_cohorts", "unpaired_tail_cache_status_layer", "formal_qualification"]
    pair_by_c = {pair["concurrency"]: pair for pair in summary["pairs"]}
    with (root / "results.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for record in summary["arms"]:
            flattened = dict(record.get("full_population") or {}, **{k: record.get(k) for k in fields if k in record})
            pair = pair_by_c[record["concurrency"]]
            flattened.update(both_arms_valid_and_all_success=pair["both_arms_valid_and_all_success"], comparison_allowed=pair["comparison_allowed"])
            flattened["derived_metadata_warning_codes"] = [warning["code"] for warning in pair["derived_metadata_warnings"]]
            prefix = pair.get("common_even_prefix")
            if prefix is not None:
                arm_prefix, tail = prefix["arms"][record["arm"]], prefix["unpaired_tails"][record["arm"]]
                flattened.update(common_prefix_rows=prefix["rows_per_arm"], common_prefix_ttft_p99_ms=arm_prefix["ttft_ms_p99_success_subset"],
                                 common_backend_identity_count=prefix["matched_new_backend_identity_count"],
                                 common_backend_p99_ms_per_mock_workunit=arm_prefix["matched_new_backend_decode_ms_per_mock_workunit_p99"],
                                 common_ttft_improvement_pct=prefix["ttft_improvement_pct_diagnostic"],
                                 common_backend_improvement_pct=prefix["new_backend_improvement_pct_diagnostic"],
                                 unpaired_tail_rows=tail["rows"], unpaired_tail_success=tail["success"], unpaired_tail_failed=tail["failed"],
                                 unpaired_tail_http_statuses=tail["http_statuses"], unpaired_tail_cohorts=tail["cohorts"],
                                 unpaired_tail_cache_status_layer=tail["cache_status_layer"])
            writer.writerow({k: compact(flattened[k]) if isinstance(flattened.get(k), (dict, list)) else flattened.get(k) for k in fields})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--no-plot", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    checkpoint = load_json(root / "checkpoint.json")
    if checkpoint.get("state") not in {"complete", "incomplete"} or not checkpoint.get("finished_at_utc"):
        raise SystemExit("REFUSED: campaign is not terminal/sealed; no report scans or outputs were performed")
    csv.field_size_limit(1024 * 1024)
    ledger = defaultdict(list)
    warnings = []
    campaign_path = root / "campaign-results.jsonl"
    if campaign_path.exists():
        with campaign_path.open(encoding="utf-8-sig") as stream:
            for line_number, line in enumerate(stream, 1):
                if line.strip():
                    try:
                        item = json.loads(line)
                        ledger[item["case"]].append(item)
                    except (ValueError, KeyError, TypeError) as error:
                        warnings.append(f"invalid campaign JSONL line {line_number}: {type(error).__name__}")
    else:
        warnings.append("campaign-results.jsonl missing")
    pair_path = root / "paired-results.json"
    source_pairs = load_json(pair_path) if pair_path.exists() else []
    if not isinstance(source_pairs, list):
        raise SystemExit("paired-results.json must be an array")
    pair_ledgers = {}
    for item in source_pairs:
        c = item.get("concurrency")
        if c in pair_ledgers:
            warnings.append(f"duplicate paired ledger C={c}")
        pair_ledgers[c] = item
    records, pairs = [], []
    # Keep at most one point's compact indexes/numeric arrays alive at a time.
    for concurrency in GRID:
        arms, contexts = {}, {}
        for arm in ARMS:
            case = f"c{concurrency:04d}-{arm}"
            arms[arm], contexts[arm] = analyze_arm(root, concurrency, arm, ledger.get(case, []))
            records.append(arms[arm])
        pairs.append(pair_point(concurrency, arms, contexts, pair_ledgers.get(concurrency)))
    successful_points = [p["concurrency"] for p in pairs if p["both_arms_valid_and_all_success"]]
    protocol_path = root / "protocol.json"
    protocol = load_json(protocol_path) if protocol_path.exists() else None
    amendment_path = root / "tool-amendments.jsonl"
    amendments = []
    if amendment_path.exists():
        for index, line in enumerate(amendment_path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if line.strip():
                try:
                    amendments.append(json.loads(line))
                except ValueError:
                    warnings.append(f"invalid tool-amendments JSONL line {index}")
    properties_path = root / "jmeter" / "results.properties"
    shutdown_properties = {}
    if properties_path.exists():
        for line in properties_path.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith("jmeterengine.nongui.") and "=" in line:
                key, value = line.split("=", 1)
                shutdown_properties[key.strip()] = value.strip()
    summary = {
        "schema": "routecache-jmeter-cap2048-fresh-report-v3", "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "campaign_state": checkpoint["state"], "campaign_failure": checkpoint.get("failure"),
        "configured_grid": list(GRID), "expected_new_D_windows": 10, "expected_new_O_windows": 10, "expected_new_windows": 20,
        "sealed_arm_records": sum(r.get("source_result") is not None for r in records),
        "physically_new_O_windows": sum(r["arm"] == "l3" and (r.get("full_population") or {}).get("rows", 0) > 0 for r in records),
        "physically_new_D_windows": sum(r["arm"] == "baseline" and (r.get("full_population") or {}).get("rows", 0) > 0 for r in records),
        "physically_new_windows": sum((r.get("full_population") or {}).get("rows", 0) > 0 for r in records),
        "sealed_new_O_result_records": sum(r["arm"] == "l3" and r.get("source_result") is not None for r in records),
        "sealed_new_D_result_records": sum(r["arm"] == "baseline" and r.get("source_result") is not None for r in records),
        "referenced_historical_windows": 0,
        "all_expected_arm_records_present": all(r.get("source_result") is not None for r in records),
        "source_checkpoint_completed_windows": checkpoint.get("completed_windows"),
        "source_checkpoint_completed_new_windows": checkpoint.get("completed_new_windows"),
        "all_points_have_fresh_D_and_O": all(p["fresh_paired_execution"] for p in pairs),
        "formal_qualification": False, "original_objective_assessed": False,
        "scope": "20 fresh cap2048 windows:10 direct Go Mock D and10 full Gateway O; no historical imports; JMeter diagnostic only",
        "percentile": "nearest-rank", "mock_unit": "simulated output work unit, not tokenizer token",
        "sampled_both_arms_valid_and_all_success_points": successful_points,
        "sampled_all_success_min": min(successful_points) if successful_points else None,
        "sampled_all_success_max": max(successful_points) if successful_points else None,
        "continuous_boundary_established": False,
        "frozen_protocol": protocol,
        "tool_amendments": amendments, "current_shutdown_properties": shutdown_properties,
        "run_parameter_notes": {"basis": "fresh v3 campaign, explicit cap/queue2048 with original cl10 delay curve",
                                "mock_queue_slope_ms": 30, "mock_max_queue_delay_ms": 800, "gateway_instance_limit": 2048,
                                "l3_query_budget_ms": 1000, "l3_max_queries": 4,
                                "gateway_queue_max_wait_ms": 120000, "request_timeout_seconds_both_arms": 150,
                                "drain_timeout_seconds_both_arms": 150, "mock_hard_max_inflight": 2048,
                                "queue_short_capacity": 2048, "queue_long_capacity": 2048,
                                "historical_v1_v2_results_included": False,
                                "previous_aiperf_defaults_queue_slope": 40, "previous_aiperf_defaults_max_queue": 1500,
                                "cross_tool_performance_comparison_supported": False},
        "metric_definitions": {
            "ttft": "send/admission origin to first nonempty SSE delta.content; success subset P99",
            "backend_decode": "actual Mock decode_wall_ms/output_work_units; successful NEW non-HIT/non-MERGED only",
            "common_backend": "same worker/seq intersection eligible in both arms; excluded caches and missing diagnostics disclosed",
            "rps60": "successful terminal times <=60000ms divided by60",
            "rps_including_drain": "all eventual successful requests / last terminal elapsed seconds",
            "l3_hit_rate": "successful header HIT and tier L3 / all attempts; unknown headers retained",
            "pairing": "per-worker contiguous common prefix rounded down to even; full input rolling digests verified",
            "peak": "controller reconstruction from client request intervals, not configured threads or socket-level capture",
            "sampled_mock_running_peak": "max valid per-second resources.jsonl mock_running (actual Go Mock vllm:num_requests_running); null on unavailable observation, not configured capacity"
        },
        "sources": [small_file_evidence(p) for p in (root / "checkpoint.json", campaign_path, pair_path,
                                                     protocol_path, amendment_path,
                                                     properties_path, Path(__file__).resolve())],
        "warnings": warnings, "arms": records, "pairs": pairs,
    }
    try:
        summary["plot_status"] = make_plot(root, summary, not args.no_plot)
    except Exception as error:
        summary["plot_status"] = "failed: " + type(error).__name__ + ": " + str(error)[:256]
        warnings.append("optional plot failed; required JSON/CSV/Markdown reporting continues")
    write_csv(root, summary)
    (root / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (root / "FINAL-REPORT.md").write_text(render_markdown(summary), encoding="utf-8")
    print(json.dumps({"report": str(root / "FINAL-REPORT.md"), "new_O_windows": summary["physically_new_O_windows"],
                      "new_D_windows": summary["physically_new_D_windows"], "new_windows": summary["physically_new_windows"],
                      "historical_references": 0,
                      "all_success_sampled_points": successful_points, "continuous_boundary_established": False,
                      "formal_qualification": False, "warnings": warnings}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
