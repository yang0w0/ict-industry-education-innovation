"""Emit aggregate-only evidence for a completed private C64 gateway window."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import sys

from long_window_summary import distribution, jsonlines, slice_metrics, span, summarize as long_summary


SECONDS = 600
STATUS = {"HIT", "MERGED", "MISS", "BYPASS", "ERROR", "DISABLED", "UNKNOWN"}
LAYERS = {"L1", "L2", "L3", "MERGE"}
KIND = {"semantic", "new"}
AMBIGUOUS = object()
SHA = re.compile(r"[0-9a-f]{64}").fullmatch


def _map(value):
    return value if isinstance(value, dict) else {}


def _positive_int(value):
    return type(value) is int and value > 0


def _identifier(value):
    return value if isinstance(value, str) and value else None


def _is_sha(value):
    return isinstance(value, str) and SHA(value) is not None


def _numeric(value):
    return type(value) in (int, float) and math.isfinite(value)


def _enum(value, options):
    return value.upper() if isinstance(value, str) and value.upper() in options else None


def _key(fields, id_field):
    position, identifier = fields.get("session_num"), _identifier(fields.get(id_field))
    return (position, identifier) if type(position) is int and position >= 0 and identifier else None


def _optional_json(path):
    return _map(json.loads(path.read_bytes())) if path.is_file() else {}


def _file_digest(path):
    if not path.is_file():
        return None
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _response_id(headers):
    values = {_identifier(value) for name, value in _map(headers).items() if name.lower() == "x-request-id"}
    values.discard(None)
    return next(iter(values)) if len(values) == 1 else AMBIGUOUS if values else None


def _native_artifact(case, paths, name):
    indexed, duplicate_keys, counts, files = {}, set(), Counter(), []
    for path in paths:
        digest = hashlib.sha256()
        file_counts = Counter()
        with path.open("rb") as stream:
            for line in stream:
                digest.update(line)
                if not line.strip():
                    continue
                file_counts["records"] += 1
                try:
                    row = _map(json.loads(line))
                except (ValueError, UnicodeError):
                    file_counts["invalid_json"] += 1
                    continue
                meta = _map(row.get("metadata"))
                phase = meta.get("benchmark_phase")
                if phase != "profiling":
                    file_counts["warmup" if phase == "warmup" else "unknown_phase"] += 1
                    continue
                file_counts["profiling"] += 1
                key = _key(meta, "x_request_id")
                if key is None:
                    file_counts["unkeyed_profiling"] += 1
                    continue
                if key in indexed:
                    duplicate_keys.add(key)
                    file_counts["duplicate_key_records"] += 1
                    continue
                headers = (row.get("response_headers") if name == "raw"
                           else _map(row.get("trace_data")).get("response_headers"))
                start = row.get("start_perf_ns") if name == "raw" else None
                indexed[key] = (meta.get("request_start_ns"), meta.get("request_end_ns"), _response_id(headers), start)
        counts.update(file_counts)
        files.append({"file": path.relative_to(case).as_posix(), "sha256": digest.hexdigest(), **dict(file_counts)})
    return indexed, duplicate_keys, {"file_count": len(files), "files": files, "unique_keys": len(indexed),
                                     "duplicate_keys": len(duplicate_keys), **dict(counts)}


def _audit(path):
    indexed, rows, duplicates, counts = {}, [], set(), Counter()
    kept = ("session_num", "request_id", "start_ns", "end_ns", "status", "ok", "oracle_ok", "truncated", "done",
            "kind", "cache_status", "cache_layer", "ttft_ms", "delivery_tpot_ms")
    for source in jsonlines(path):
        row = {key: source[key] for key in kept if key in source}
        row["measurement_errors"] = bool(source.get("measurement_errors"))
        key = _key(source, "client_request_id")
        row["_native_key"] = key
        rows.append(row)
        if key is None:
            counts["unkeyed"] += 1
        elif key in indexed:
            duplicates.add(key)
            counts["duplicate_records"] += 1
        else:
            indexed[key] = row
    return rows, indexed, duplicates, {"records": len(rows), "unique_keys": len(indexed),
                                      "duplicate_keys": len(duplicates), "sha256": _file_digest(path), **dict(counts)}


def _bind_native(case, rows, audit, audit_dup, original_counts):
    artifacts = case / "native" / "artifacts"
    raw_paths = sorted(artifacts.rglob("profile_export_raw.jsonl")) or sorted(artifacts.rglob("raw_records_*.jsonl"))
    raw, raw_dup, raw_report = _native_artifact(case, raw_paths, "raw")
    metric, metric_dup, metric_report = _native_artifact(case, sorted(artifacts.rglob("profile_export.jsonl")), "metrics")
    keys = raw.keys() & metric.keys() & audit.keys()
    usable = keys - (raw_dup | metric_dup | audit_dup)
    counts = Counter()
    for key in usable:
        raw_start, raw_end, raw_id, start = raw[key]
        metric_start, metric_end, metric_id, _ = metric[key]
        row = audit[key]
        audit_id = _identifier(row.get("request_id"))
        references = {value for value in (raw_id, metric_id, audit_id) if value is not None}
        if AMBIGUOUS in references or len(references) > 1:
            counts["response_id_conflict"] += 1
            continue
        if raw_id or metric_id:
            counts["native_response_id_observed"] += 1
        counts["response_id_witness_all_three"] += all((raw_id, metric_id, audit_id))
        valid_clock = (_positive_int(raw_start) and _positive_int(raw_end) and raw_start <= raw_end
                       and raw_start == metric_start and raw_end == metric_end)
        if valid_clock:
            counts["native_metadata_clock_match"] += 1
            counts["audit_wall_clock_match"] += raw_start == row.get("start_ns") and raw_end == row.get("end_ns")
        if _positive_int(start) and valid_clock:
            row["_raw_issue_perf_ns"] = start
            counts["raw_issue_perf_ns"] += 1
        row["_native_bound"] = True
    census = (bool(rows) and raw.keys() == metric.keys() == audit.keys()
              and len(rows) == len(usable) == original_counts.get("requests")
              and not counts["response_id_conflict"]
              and all(report["file_count"] and not any(report.get(key, 0) for key in
                      ("invalid_json", "unknown_phase", "unkeyed_profiling", "duplicate_key_records"))
                      for report in (raw_report, metric_report))
              and raw_report.get("profiling") == original_counts.get("native_raw_records")
              and metric_report.get("profiling") == original_counts.get("native_metric_records"))
    return {"raw": raw_report, "metrics": metric_report, "three_source_keys": len(keys),
            "unique_three_source_keys": len(usable),
            "usable_three_source_keys": len(usable)-counts["response_id_conflict"], "census_exactly_reconciled": census,
            "raw_without_metric": len(raw.keys() - metric.keys()), "metrics_without_raw": len(metric.keys() - raw.keys()),
            "native_keys_without_audit": len((raw.keys() | metric.keys()) - audit.keys()),
            "audit_without_either_native_source": len(audit.keys() - keys), **dict(counts)}


def _gateway_access(case, rows):
    source = case / "gateway.log"
    counts = Counter()
    if not source.is_file():
        return {"present": False, "sha256": None, "matched_unique": 0}
    by_id = defaultdict(list)
    for row in rows:
        identifier = _identifier(row.get("request_id"))
        if identifier:
            by_id[identifier].append(row)
        else:
            counts["audit_without_gateway_request_id"] += 1
    counts["duplicate_audit_gateway_ids"] = sum(len(items) > 1 for items in by_id.values())
    matches, duplicates = {}, set()
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for line in stream:
            digest.update(line)
            if not line.strip():
                continue
            counts["nonblank_lines"] += 1
            try:
                event = _map(json.loads(line))
            except (ValueError, UnicodeError):
                counts["non_json_lines"] += 1
                continue
            if event.get("msg") != "request":
                continue
            counts["access_events"] += 1
            key = _identifier(event.get("request_id"))
            if not key:
                counts["unkeyed_access_events"] += 1
                continue
            if key not in by_id:
                counts["outside_audit_access_events"] += 1
                continue
            counts["candidate_access_events"] += 1
            if key in matches:
                duplicates.add(key)
                continue
            matches[key] = (_enum(event.get("cache_status"), STATUS), _enum(event.get("cache_layer"), LAYERS),
                            event.get("semantic_query_observed"), event.get("semantic_timeout"),
                            event.get("semantic_failure_open"))
    counts["duplicate_access_ids"] = len(duplicates)
    for key, (status, layer, semantic, timeout, fail_open) in matches.items():
        matches_audit = by_id[key]
        if len(matches_audit) != 1 or key in duplicates:
            continue
        row = matches_audit[0]
        counts["matched_unique"] += 1
        actual_status, actual_layer = (_enum(row.get("cache_status"), STATUS), _enum(row.get("cache_layer"), LAYERS))
        if (status is not None and actual_status is not None and status != actual_status
                or layer is not None and actual_layer is not None and layer != actual_layer):
            counts["matched_cache_outcome_conflicts"] += 1
            row["_access_conflict"] = True
            continue
        if not row.get("_native_bound"):
            counts["matched_without_usable_native_identity"] += 1
            continue
        row["_usable_access"] = True
        row["_semantic_query_observed"] = semantic if type(semantic) is bool else None
        row["_semantic_timeout"] = timeout is True
        row["_semantic_fail_open"] = fail_open is True
        counts["matched_usable"] += 1
    return {"present": True, "sha256": digest.hexdigest(), **dict(counts)}


def _latency_300(rows):
    values = [row["ttft_ms"] for row in rows if row.get("ok") is True
              and _numeric(row.get("ttft_ms")) and row["ttft_ms"] >= 0]
    p99 = distribution(values)["p99"]
    return {"threshold_ms": 300, "issued_denominator": len(rows), "measured": len(values),
            "missing": len(rows)-len(values), "below": sum(value < 300 for value in values),
            "equal": sum(value == 300 for value in values), "above": sum(value > 300 for value in values),
            "observed_ttft_p99_ms": p99, "observed_p99_strictly_below": p99 < 300 if p99 is not None else None}


def _stats(rows, ttft_300):
    metrics = slice_metrics(rows)
    metrics["done"] = {"true": sum(row.get("done") is True for row in rows),
                       "false": sum(row.get("done") is False for row in rows),
                       "missing": sum(type(row.get("done")) is not bool for row in rows)}
    if ttft_300:
        metrics["ttft_300ms"] = _latency_300(rows)
    return metrics


def _is_l3_hit(row):
    return row["cache_status"] == "HIT" and row["cache_layer"] == "L3"


def _query_partition(rows):
    observed = [row for row in rows if row.get("_semantic_query_observed") is True]
    hit = [row for row in observed if _is_l3_hit(row)]
    missed = [row for row in observed if row["cache_status"] == "MISS"]
    good_hit = [row for row in hit if row.get("ok") is True]
    measured_hits = sum(type(row.get("oracle_ok")) is bool for row in good_hit)
    correct = sum(row.get("oracle_ok") is True for row in good_hit)
    non_query = sum(row.get("_semantic_query_observed") is False for row in rows)
    return observed, hit, missed, {
        "issued": len(rows), "query_observed": len(observed), "query_explicitly_not_observed": non_query,
        "query_flag_missing": len(rows)-len(observed)-non_query,
        "query_flag_missing_with_usable_access": sum(row.get("_usable_access") is True
                                                   and row.get("_semantic_query_observed") is None for row in rows),
        "usable_gateway_access": sum(row.get("_usable_access") is True for row in rows),
        "l3_hit": len(hit), "explicit_miss": len(missed), "other_outcome": len(observed)-len(hit)-len(missed),
        "semantic_timeout": sum(row.get("_semantic_timeout") is True for row in observed),
        "semantic_failure_open": sum(row.get("_semantic_fail_open") is True for row in observed),
        "successful_l3_hit": len(good_hit), "oracle_measured_l3_hit": measured_hits,
        "correct_l3_hit": correct, "wrong_l3_hit": measured_hits-correct,
        "unmeasured_l3_hit": len(good_hit)-measured_hits,
        "l3_hit_fraction_per_observed_query": len(hit)/len(observed) if observed else None,
    }


def _cohort(rows, ttft_300):
    observed, obs_hit, obs_miss, query_counts = _query_partition(rows)
    l3 = [row for row in rows if _is_l3_hit(row)]
    miss = [row for row in rows if row["cache_status"] == "MISS"]
    l3_metrics, miss_metrics = _stats(l3, ttft_300), _stats(miss, ttft_300)
    measured = l3_metrics["oracle"]["correct"] + l3_metrics["oracle"]["wrong"]
    _, timing = span(rows, SECONDS)
    return {
        "totals": _stats(rows, ttft_300),
        "cache_status_counts": dict(Counter(row["cache_status"] or "missing" for row in rows)),
        "hit_layer_counts": dict(Counter(row["cache_layer"] or "missing" for row in rows if row["cache_status"] == "HIT")),
        "timing": timing, "l3_hit": l3_metrics, "explicit_miss": miss_metrics,
        "l3_hit_denominators": {"all_issued": len(rows), "l3_hits": len(l3),
                                "successful_l3_hits": l3_metrics["successful"],
                                "oracle_measured_l3_hits": measured,
                                "correct_l3_hits": l3_metrics["oracle"]["correct"],
                                "wrong_l3_hits": l3_metrics["oracle"]["wrong"],
                                "unmeasured_l3_hits": l3_metrics["oracle"]["unmeasured"],
                                "correct_fraction_per_successful_l3_hit": (
                                    l3_metrics["oracle"]["correct"] / l3_metrics["successful"]
                                    if l3_metrics["successful"] else None),
                                "accuracy_on_measured_l3_hits": (
                                    l3_metrics["oracle"]["correct"] / measured if measured else None)},
        "actual_l3_query": {**query_counts, "overall": _stats(observed, ttft_300),
                            "l3_hit_metrics": _stats(obs_hit, ttft_300), "explicit_miss_metrics": _stats(obs_miss, ttft_300)},
    }


def _window_slices(rows, order):
    raw_full = all(_positive_int(row.get("_raw_issue_perf_ns")) for row in rows)
    wall_full = all(_positive_int(row.get("start_ns")) for row in rows)
    issue_field = "_raw_issue_perf_ns" if raw_full else "start_ns" if wall_full else None
    timed = sorted(rows, key=lambda row: row[issue_field]) if rows and issue_field else None
    verified_slices = {}
    if order["sequence_verified"]:
        first, wrapped = [], []
        for row in rows:
            (first if row["session_num"] < order["label_rows"] else wrapped).append(row)
        verified_slices = {"first_pass": first, "wrapped": wrapped}
    return {
        "all": rows,
        "first64": timed[:64] if timed is not None else None,
        "later": timed[64:] if timed is not None else None,
        "first_pass": verified_slices.get("first_pass"),
        "wrapped": verified_slices.get("wrapped"),
    }, {"issue_order_source": ("native_raw.start_perf_ns" if issue_field == "_raw_issue_perf_ns" else
                                "native_audit.start_ns" if issue_field == "start_ns" else None),
        "issue_tie_breaker": "preserved native audit order", "first64_available": timed is not None and len(timed) >= 64,
        "first_pass_available": order["sequence_verified"], "complete_first_pass": order["first_traversal_complete"]}


def _lifecycle(case, analysis, manifest, command, census):
    result_path = case / "native-result.json"
    result = _optional_json(result_path)
    native = _map(analysis.get("native_summary"))
    err = result.get("error")
    returncode = result.get("returncode")
    if type(returncode) is not int:
        returncode = None
    state = json.dumps(err, ensure_ascii=True).lower() if err else ""
    error_kind = None
    if state:
        error_kind = ("service_heartbeat" if "heartbeat" in state else "timeout" if "timeout" in state or "timed out" in state
                      else "cancelled" if "cancel" in state else "native_error")
    elif returncode not in (None, 0):
        error_kind = "nonzero_process_exit"
    complete = native.get("is_complete") is True and native.get("was_cancelled") is False
    clean = returncode == 0 and not bool(err)
    archive_intact = census["census_exactly_reconciled"]
    if clean and complete and archive_intact:
        evidence = "clean_process_native_complete_and_census_reconciled"
    elif error_kind and complete and archive_intact:
        evidence = "native_process_error_with_measured_complete_archive"
    elif error_kind:
        evidence = "native_process_error_with_incomplete_or_unreconciled_evidence"
    else:
        evidence = "native_completion_unverified"
    input_sha = manifest.get("input_sha256")
    resolved = _map(command.get("resolved"))
    return {
        "manifest_role_g": manifest.get("role") == "G", "manifest_c64": manifest.get("concurrency") == 64,
        "manifest_issue_seconds": manifest.get("issue_seconds") if type(manifest.get("issue_seconds")) is int else None,
        "native_command_issue_seconds": resolved.get("duration") if _numeric(resolved.get("duration")) else None,
        "input_sha256": input_sha if _is_sha(input_sha) else None,
        "native_command_input_matches_manifest": _is_sha(input_sha) and command.get("input_sha256") == input_sha,
        "native_result_present": result_path.is_file(), "native_returncode": returncode,
        "native_error_present": bool(err), "native_error_class": error_kind,
        "native_clean_process_exit": clean, "native_summary_marked_complete": native.get("is_complete") is True,
        "native_summary_was_cancelled": native.get("was_cancelled") if type(native.get("was_cancelled")) is bool else None,
        "evidence_state": evidence,
        "native_process_failure_preserved": bool(error_kind),
    }


def summarize(case, *, input_labels=None, ttft_300=False):
    """Read only the completed job case and return fixed aggregate fields."""
    case = Path(case)
    labels = Path(input_labels) if input_labels is not None else case.parent / "inputs" / "main.labels.jsonl"
    metrics = long_summary(case, input_labels=labels, expected_seconds=SECONDS)
    # The shared summary sources these values directly from native metadata.
    # Keep the aggregate schema typed even if an artifact contains an error string.
    for key in ("native_is_complete", "native_was_cancelled"):
        if type(metrics.get(key)) is not bool:
            metrics[key] = None
    if type(metrics.get("native_metric_records")) is not int:
        metrics["native_metric_records"] = None
    duration = metrics["duration_policy"]
    for key in ("configured_duration_seconds", "configured_request_cap", "configured_grace_seconds",
                "native_benchmark_duration_seconds", "native_process_elapsed_seconds"):
        if not _numeric(duration.get(key)):
            duration[key] = None
    audit_path = case / "requests-audited.jsonl"
    analysis_path = case / "analysis.json"
    manifest_path = case / "manifest.json"
    command_path = case / "native" / "command.json"
    analysis, manifest, command = (_optional_json(path) for path in (analysis_path, manifest_path, command_path))
    rows, audit, duplicate_keys, audit_details = _audit(audit_path)
    for row in rows:
        row["kind"] = row.get("kind") if row.get("kind") in KIND else "unknown"
        row["cache_status"] = _enum(row.get("cache_status"), STATUS)
        row["cache_layer"] = _enum(row.get("cache_layer"), LAYERS)
    native = _bind_native(case, rows, audit, duplicate_keys, _map(analysis.get("counts")))
    access = _gateway_access(case, rows)
    groups, selection = _window_slices(rows, metrics["input_order"])
    cohorts = {name: _cohort(subset, ttft_300) if subset is not None else None for name, subset in groups.items()}
    first = groups["first_pass"]
    by_kind = ({kind: _cohort([row for row in first if row["kind"] == kind], ttft_300)
                for kind in ("semantic", "new", "unknown")} if first is not None else None)
    lifecycle = _lifecycle(case, analysis, manifest, command, native)
    return {
        "schema": "routecache.d52.g600-diagnostic.v1", "role": "G", "issue_seconds_requested": SECONDS,
        "diagnostic_only": True, "formal_acceptance": False,
        "manifest_and_analysis_scope_verified": (lifecycle["manifest_role_g"] and lifecycle["manifest_c64"]
            and lifecycle["manifest_issue_seconds"] == SECONDS and lifecycle["native_command_issue_seconds"] == SECONDS
            and lifecycle["native_command_input_matches_manifest"] and metrics["role_is_gateway"] and metrics["concurrency_is_64"]
            and metrics["observed_issue_duration_in_analysis_matches"]),
        "native_lifecycle": lifecycle,
        "source_integrity": {"native": native, "audit": audit_details, "gateway_access": access,
                             "manifest_sha256": _file_digest(manifest_path), "command_sha256": _file_digest(command_path),
                             "analysis_sha256": _file_digest(analysis_path), "labels_sha256": _file_digest(labels),
                             "native_result_sha256": _file_digest(case / "native-result.json")},
        "selection": selection, "cohorts": cohorts, "first_pass_by_kind": by_kind, "native_window": metrics,
        "definitions": {
            "identity": "Raw and metrics join by native profiling (session, X-Request-ID). Audit joins by the same native session and client ID. Gateway access joins by a unique audited gateway response request ID, rejecting available native response-ID conflicts.",
            "actual_l3_query": "A unique usable gateway access event explicitly records semantic_query_observed=true. This is a lookup observation and does not imply a remote embedding, vector, or reranker request.",
            "miss": "Explicit gateway cache status MISS. A MISS with an observed L3 lookup is reported separately. BYPASS and unknown outcomes are separate counts.",
            "quality": "Oracle correctness is measured among successful requests. Successful L3 hit and oracle-measured L3 hit denominators are both shown. Failed, unmeasured, and NEW reuse are retained.",
            "absolute_ttft": "When enabled, 300 ms counts use audited TTFT from successful requests. Missing includes requests without eligible measured TTFT. The strict criterion compares observed interpolated P99 with <300 ms.",
            "lifecycle": "Native measurement completion, process return code and archive census are independent. A complete archive can coexist with a native process error.",
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--input-labels", type=Path)
    parser.add_argument("--ttft-300", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = summarize(args.case, input_labels=args.input_labels, ttft_300=args.ttft_300)
        encoded = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    except (OSError, ValueError, TypeError, KeyError):
        parser.exit(1, "Unable to read a valid private G600 analysis archive.\n")
    sys.stdout.write(encoded + "\n")


if __name__ == "__main__":
    main()
