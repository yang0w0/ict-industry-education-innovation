"""Rebuild read-only measurements from finalized AIPerf open-loop cells.

Only derived REPORT.md, summary.json, results.csv and output-samples.json are
written. Raw exports are consumed one line at a time; no service is contacted.
"""
from __future__ import annotations

import argparse
from array import array
from collections import Counter
import csv
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parent
DEFAULT_TIERS = ((128, 50), (256, 100), (512, 200), (1024, 400), (2048, 800), (4096, 1600))
ACTIVE = {"starting", "preparing", "running", "profiling", "processing"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}


def write_text(path, text):
    temporary = path.with_name(path.name + ".report-tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def write_json(path, value):
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def metric(export, name, stat="avg"):
    value = export.get(name, {}).get(stat)
    return value if isinstance(value, (int, float)) and math.isfinite(value) else None


def stats(values):
    if not values:
        return {"count": 0, "avg": None, "p50": None, "p99": None, "max": None}
    values = sorted(values)
    return {"count": len(values), "avg": sum(values) / len(values),
            "p50": values[math.ceil(len(values) * .5) - 1],
            "p99": values[math.ceil(len(values) * .99) - 1], "max": values[-1]}


def load_trace_plan(root, protocol, rate):
    entry = protocol.get("trace_files", {}).get(str(int(rate)), {})
    if isinstance(entry, str):
        entry = {"path": entry}
    path = Path(entry["path"]) if entry.get("path") else None
    if path is None:
        return {}, {"trace_plan_available": False, "trace_mapping_note": "no protocol trace_files path"}
    if not path.is_absolute():
        path = root / path
    if not path.is_file():
        return {}, {"trace_plan_available": False, "trace_mapping_note": "trace file unavailable", "trace_path": str(path)}
    plan, duplicates, invalid, digest = {}, 0, 0, hashlib.sha256()
    with path.open("rb") as stream:
        for line in stream:
            digest.update(line)
            if not line.strip():
                continue
            item = json.loads(line)
            identity, stamp = item.get("session_id"), item.get("timestamp")
            if not isinstance(identity, str) or not isinstance(stamp, (int, float)):
                invalid += 1
                continue
            duplicates += identity in plan
            plan[identity] = float(stamp)
    return plan, {"trace_plan_available": True, "trace_path": str(path),
                  "trace_plan_count": len(plan), "trace_plan_duplicate_ids": duplicates,
                  "trace_plan_invalid_rows": invalid, "trace_bound_sha256": entry.get("sha256"),
                  "trace_bound_count": entry.get("count"),
                  "trace_count_matches_protocol": len(plan) == entry["count"] if entry.get("count") is not None else None,
                  "trace_actual_sha256": digest.hexdigest(),
                  "trace_hash_matches_protocol": digest.hexdigest() == entry["sha256"] if entry.get("sha256") else None}


def cache_delta(batch):
    def counters(tag):
        path = batch / f"native-snapshots/{tag}/gateway-metrics.txt"
        found = {}
        if path.is_file():
            with path.open(encoding="utf-8-sig") as stream:
                for line in stream:
                    match = re.fullmatch(r'(routecache_requests_total|routecache_cache_layer_hits_total)(\{[^\n]*\})?\s+([-+0-9.eE]+)(?:\s+\d+)?\s*', line)
                    if match:
                        found[(match[1], match[2] or "")] = float(match[3])
        return found
    before, after = counters("before"), counters("after")
    by_status, by_layer, decreases = Counter(), Counter(), []
    for (name, labels), value in after.items():
        delta = value - before.get((name, labels), 0)
        if delta < 0:
            decreases.append(name + labels)
            continue
        field = "cache_status" if name == "routecache_requests_total" else "layer"
        match = re.search(r'\b' + field + r'="([^"]+)"', labels)
        if match:
            (by_status if field == "cache_status" else by_layer)[match[1]] += delta
    return {"cache_status_counts": dict(by_status), "cache_layer_hits": dict(by_layer),
            "cache_counter_decreases": decreases, "cache_snapshot_available": bool(after)}


def stage_summary(batch, priming_requests):
    """Priming is serial and finishes before measured traffic in NativeStack."""
    path = batch / "native/mock.stderr.log"
    if not path.is_file():
        return {"mock_stage_available": False}
    prime = read_json(batch / "native/prime/result.json")
    excluded = int(prime.get("source_requests", priming_requests))
    fields = ("queue_rule_ms", "queue_wall_ms", "prefill_wall_ms",
              "first_content_elapsed_ms", "decode_wall_ms")
    values = {field: array("d") for field in fields}
    statuses, seen, invalid = Counter(), 0, 0
    decode_per_unit, generated_units, queue_at_cap = array("d"), 0, 0
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            offset = line.find("{")
            if offset < 0:
                continue
            try:
                record = json.loads(line[offset:])
            except ValueError:
                invalid += 1
                continue
            if record.get("event") != "mock_request_stages":
                continue
            seen += 1
            if seen <= excluded:
                continue
            statuses[str(record.get("status"))] += 1
            if record.get("status") != "completed":
                continue
            cap = record.get("max_queue_delay_ms")
            if isinstance(cap, (int, float)) and cap > 0 and record.get("queue_rule_ms") == cap:
                queue_at_cap += 1
            units = record.get("output_work_units")
            decode_wall = record.get("decode_wall_ms")
            if isinstance(units, (int, float)) and units > 0:
                generated_units += units
                if isinstance(decode_wall, (int, float)):
                    decode_per_unit.append(decode_wall / units)
            for field in fields:
                value = record.get(field)
                if isinstance(value, (int, float)) and math.isfinite(value):
                    values[field].append(value)
    return {"mock_stage_available": True, "mock_stage_status_counts": dict(statuses),
            "mock_stage_priming_records_excluded": min(seen, excluded),
            "mock_stage_priming_exclusion": "first serial source_requests stage records; completed measured requests only",
            "mock_stage_unparsed_json_lines": invalid,
            "mock_queue_rule_at_cap_count": queue_at_cap,
            "mock_queue_rule_at_cap_percent": 100 * queue_at_cap / statuses["completed"] if statuses["completed"] else None,
            "mock_completed_output_units": generated_units,
            "mock_decode_wall_ms_per_output_unit": stats(decode_per_unit),
            "mock_stages": {field: stats(items) for field, items in values.items()}}


def failure_summary(row):
    parts = []
    rejected = row.get("mock_stage_status_counts", {}).get("capacity_rejected", 0)
    if rejected:
        parts.append(f"Mock容量拒绝 {rejected}（HTTP 503）")
    connection, other = Counter(), Counter()
    for item in row.get("aiperf_error_summary", []):
        details, count = item.get("error_details", {}), item.get("count", 0)
        kind = details.get("type", "unknown")
        if kind == "ClientConnectorError":
            cause = str(details.get("cause", details.get("message", "")))
            match = re.search(r"(?:ConnectionRefusedError|OSError)\((\d+)", cause)
            connection[match[1] if match else "unknown"] += count
        elif not (rejected and details.get("code") == 503):
            other[kind] += count
    if connection:
        parts.append("客户端连接建立失败 " + ", ".join(f"{code}×{count}" for code, count in sorted(connection.items())))
    if other:
        parts.append(json.dumps(dict(other), ensure_ascii=False))
    return "；".join(parts) or ("无请求错误" if row.get("failed") == 0 else "—")


def campaign_audit(root, protocol):
    scripts = {}
    for name, expected in protocol.get("script_sha256", {}).items():
        path = root / name
        actual = None
        if path.is_file():
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
        scripts[name] = {"expected_sha256": expected, "actual_sha256": actual, "matches": actual == expected}
    resources, minimum = {}, None
    for batch in sorted((root / "batches").iterdir()) if (root / "batches").is_dir() else []:
        path = batch / "resources.jsonl"
        if not path.is_file():
            continue
        entry = {"resource_samples": 0, "minimum_available_memory_bytes": None,
                 "minimum_volume_free_bytes": None, "maximum_process_rss_sum_bytes": 0,
                 "maximum_host_cpu_percent": 0}
        with path.open(encoding="utf-8-sig") as stream:
            for line in stream:
                if not line.strip():
                    continue
                item = json.loads(line)
                entry["resource_samples"] += 1
                for source, target in (("available_memory_bytes", "minimum_available_memory_bytes"),
                                       ("volume_free_bytes", "minimum_volume_free_bytes")):
                    value = item.get(source)
                    if isinstance(value, (int, float)):
                        entry[target] = value if entry[target] is None else min(value, entry[target])
                rss = sum(proc.get("rss", 0) for proc in item.get("processes", []))
                entry["maximum_process_rss_sum_bytes"] = max(entry["maximum_process_rss_sum_bytes"], rss)
                entry["maximum_host_cpu_percent"] = max(entry["maximum_host_cpu_percent"], item.get("host_cpu_percent", 0))
                available = item.get("available_memory_bytes")
                if isinstance(available, (int, float)) and (minimum is None or available < minimum["bytes"]):
                    minimum = {"case": batch.name, "bytes": available, "at_utc": item.get("at_utc"),
                               "elapsed_seconds": item.get("elapsed_seconds")}
        resources[batch.name] = entry
    setup = []
    setup_root = root / "attempts/setup-cache-permission"
    if setup_root.is_dir():
        for path in sorted(setup_root.rglob("window.json")):
            window = read_json(path)
            setup.append({"path": str(path.relative_to(root)), "state": window.get("state"),
                          "exit_code": window.get("exit_code"), "failure": window.get("failure"),
                          "raw_export_exists": (path.parent / "artifacts/profile_export_raw.jsonl").is_file()})
    return {"reported_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "frozen_script_checks": scripts, "all_frozen_scripts_match": bool(scripts) and all(item["matches"] for item in scripts.values()),
            "resources_by_case": resources, "minimum_sampled_available_memory": minimum,
            "available_memory_floor_bytes": protocol.get("available_memory_floor_bytes"),
            "excluded_setup_windows": setup, "checkpoint": read_json(root / "checkpoint.json")}


def raw_summary(batch, seconds, trace_plan=None):
    path = batch / "artifacts/profile_export_raw.jsonl"
    if not path.is_file():
        return {"raw_available": False}, []
    counts, sample_counts, statuses = Counter(), Counter(), Counter()
    samples, starts, credits = [], array("q"), array("q")
    ttft, tpot, multi_tpot = array("d"), array("d"), array("d")
    trace_plan = trace_plan or {}
    credit_offsets, start_offsets, start_credit = array("d"), array("d"), array("d")
    matched_ids, mapping_fields = set(), Counter()
    anchor_time, anchor_offset, anchor_identity = None, None, None
    total_units, invalid_lines = 0, 0
    with path.open(encoding="utf-8-sig") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except ValueError:
                invalid_lines += 1
                continue
            meta = record.get("metadata", {})
            if meta.get("benchmark_phase", "profiling") != "profiling":
                continue
            counts["records"] += 1
            start, credit = meta.get("request_start_ns"), meta.get("credit_issued_ns")
            if isinstance(start, int):
                starts.append(start)
            if isinstance(credit, int):
                credits.append(credit)
            if isinstance(start, int) and isinstance(credit, int):
                start_credit.append((start - credit) / 1e6)
            identity = None
            for field in ("conversation_id", "session_id", "x_correlation_id", "root_correlation_id"):
                candidate = meta.get(field)
                if isinstance(candidate, str) and candidate.startswith("fixed-schedule-"):
                    candidate = candidate.removeprefix("fixed-schedule-")
                if isinstance(candidate, str) and candidate in trace_plan:
                    identity = candidate
                    mapping_fields[field] += 1
                    break
            if identity is not None:
                counts["schedule_id_matched"] += 1
                counts["schedule_duplicate_id_records"] += identity in matched_ids
                matched_ids.add(identity)
                planned_ms = trace_plan[identity]
                if isinstance(credit, int):
                    offset = credit / 1e6 - planned_ms
                    credit_offsets.append(offset)
                    if anchor_time is None or planned_ms < anchor_time:
                        anchor_time, anchor_offset, anchor_identity = planned_ms, offset, identity
                if isinstance(start, int):
                    start_offsets.append(start / 1e6 - planned_ms)
            elif trace_plan:
                counts["schedule_id_unmapped"] += 1
            pieces, stamps, usage, done = [], [], {}, False
            for response in record.get("responses", []):
                for packet in response.get("packets", []):
                    if packet.get("name") != "data":
                        continue
                    value = packet.get("value")
                    if value == "[DONE]":
                        done = True
                        continue
                    try:
                        payload = json.loads(value)
                    except (TypeError, ValueError):
                        counts["unparsed_sse_data"] += 1
                        continue
                    if isinstance(payload.get("usage"), dict):
                        usage = payload["usage"]
                    for choice in payload.get("choices", []):
                        content = choice.get("delta", {}).get("content")
                        if isinstance(content, str) and content:
                            pieces.append(content)
                            stamps.append(response.get("perf_ns"))
            status = record.get("status")
            statuses[str(status)] += 1
            good = (isinstance(status, int) and 200 <= status < 300 and done
                    and not record.get("error") and not meta.get("was_cancelled", False))
            counts["successful" if good else "failed"] += 1
            group = ("single_content_event" if len(stamps) == 1 else
                     "multiple_content_events" if len(stamps) > 1 else "no_content")
            if good:
                counts[group] += 1
            units = usage.get("completion_tokens")
            if good and isinstance(units, (int, float)):
                total_units += units
            elif good:
                counts["missing_success_usage"] += 1
            item_ttft = item_tpot = None
            raw_start = record.get("start_perf_ns")
            if good and stamps and all(isinstance(item, int) for item in stamps):
                if isinstance(raw_start, int):
                    item_ttft = (stamps[0] - raw_start) / 1e6
                    ttft.append(item_ttft)
                if isinstance(units, (int, float)) and units > 1:
                    item_tpot = (stamps[-1] - stamps[0]) / 1e6 / (units - 1)
                    tpot.append(item_tpot)
                    if len(stamps) > 1:
                        multi_tpot.append(item_tpot)
            sample_group = group if good else "failed"
            if sample_counts[sample_group] < 2:
                samples.append({"sample_group": sample_group, "raw_line": line_number,
                    "request_id": meta.get("x_request_id"), "status": status,
                    "success": good, "content_event_count": len(stamps), "sse_done": done,
                    "usage": usage, "output": "".join(pieces), "ttft_content_ms": item_ttft,
                    "tpot_content_ms_per_mock_unit": item_tpot,
                    "request_messages": record.get("payload", {}).get("messages"),
                    "error": record.get("error")})
                sample_counts[sample_group] += 1
    first_start = min(starts) if starts else None
    last_start = max(starts) if starts else None
    first_credit = min(credits) if credits else None
    last_credit = max(credits) if credits else None
    origin = first_credit if first_credit is not None else first_start
    in_window = sum(origin <= item < origin + seconds * 1e9 for item in starts) if origin is not None else 0
    credit_residuals = array("d", (item - anchor_offset for item in credit_offsets)) if anchor_offset is not None else array("d")
    start_residuals = array("d", (item - anchor_offset for item in start_offsets)) if anchor_offset is not None else array("d")
    schedule = {"schedule_mapping_available": bool(trace_plan),
        "schedule_matched_unique_ids": len(matched_ids),
        "schedule_missing_plan_ids": len(trace_plan) - len(matched_ids),
        "schedule_mapping_fields": dict(mapping_fields),
        "schedule_identity_complete": bool(trace_plan) and len(matched_ids) == len(trace_plan)
            and not counts["schedule_duplicate_id_records"] and not counts["schedule_id_unmapped"],
        "schedule_offset_anchor_id": anchor_identity, "schedule_offset_anchor_planned_ms": anchor_time,
        "schedule_offset_method": "credit timestamp minus planned timestamp of earliest planned mapped request; common offset removed, not absolute lateness",
        "credit_schedule_residual_ms": stats(credit_residuals),
        "start_schedule_residual_ms": stats(start_residuals),
        "credit_schedule_abs_residual_ms": stats(array("d", (abs(item) for item in credit_residuals))),
        "start_schedule_abs_residual_ms": stats(array("d", (abs(item) for item in start_residuals))),
        "start_minus_credit_ms": stats(start_credit)}
    return {"raw_available": True, "raw_counts": dict(counts), "raw_unparsed_lines": invalid_lines,
            "raw_http_status_counts": dict(statuses), "raw_successful": counts["successful"],
            "raw_failed": counts["failed"], "raw_total_output_units": total_units,
            "raw_output_units_per_nominal_second": total_units / seconds,
            "request_starts": len(starts), "request_start_rps_over_nominal_duration": len(starts) / seconds,
            "request_start_span_seconds": (last_start - first_start) / 1e9 if starts else None,
            "credit_count": len(credits), "credit_rps_over_nominal_duration": len(credits) / seconds,
            "credit_issuance_span_seconds": (last_credit - first_credit) / 1e9 if credits else None,
            "nominal_start_window_origin": "first credit_issued_ns" if credits else "first request_start_ns",
            "request_starts_within_nominal_window": in_window,
            "request_starts_outside_nominal_window": len(starts) - in_window,
            "request_start_rps_within_nominal_window": in_window / seconds,
            "raw_content_ttft_ms": stats(ttft), "raw_content_tpot_ms": stats(tpot),
            "raw_multi_content_tpot_ms": stats(multi_tpot), **schedule}, samples


def summarize(batch, requested_rate, arm, protocol, trace_plan=None, trace_info=None, capacity=None):
    window = read_json(batch / "window.json")
    export = read_json(batch / "artifacts/profile_export_aiperf.json") if window.get("state") not in ACTIVE else {}
    seconds = float(window.get("seconds", protocol.get("seconds_each", 60)))
    rate = float(window.get("requested_rate", requested_rate))
    tolerance = float(protocol.get("arrival_rate_relative_tolerance", .01))
    duration_tolerance = float(protocol.get("duration_boundary_tolerance_seconds", .25))
    credit_tolerance = float(protocol.get("credit_schedule_residual_p99_limit_ms",
        float(protocol.get("credit_schedule_p99_tolerance_seconds", .05)) * 1000))
    start_tolerance = float(protocol.get("start_schedule_residual_p99_limit_ms",
        float(protocol.get("start_schedule_p99_tolerance_seconds", .1)) * 1000))
    row = {"case": batch.name, "requested_rate": rate, "capacity": window.get("capacity", capacity if capacity is not None else int(rate)),
           "arm": arm, "seconds": seconds, "window_state": window.get("state", "not_run"),
           "aiperf_version": export.get("aiperf_version"), "aiperf_is_complete": export.get("is_complete"),
           "successful": metric(export, "request_count"), "failed": metric(export, "error_request_count"),
           "completed": metric(export, "completed_request_count"),
           "ttft_avg_ms": metric(export, "time_to_first_token"),
           "ttft_p99_ms": metric(export, "time_to_first_token", "p99"),
           "tpot_avg_ms": metric(export, "inter_token_latency"),
           "tpot_p99_ms": metric(export, "inter_token_latency", "p99"),
           "output_units_per_second": metric(export, "output_token_throughput"),
           "total_output_units": metric(export, "total_output_tokens"),
           "request_throughput_rps": metric(export, "request_throughput"),
           "benchmark_duration_seconds": metric(export, "benchmark_duration"),
           "effective_concurrency_avg": metric(export, "effective_concurrency"),
           "effective_concurrency_peak": metric(export, "effective_concurrency", "max"),
           "aiperf_error_summary": export.get("error_summary", []), "controller_window": window,
           "arrival_rate_relative_tolerance": tolerance, "duration_boundary_tolerance_seconds": duration_tolerance,
           "credit_schedule_p99_tolerance_ms": credit_tolerance, "start_schedule_p99_tolerance_ms": start_tolerance}
    row.update(trace_info or {})
    if row["total_output_units"] is None:
        row["total_output_units"] = metric(export, "total_osl")
    tags, samples = [], []
    if not window:
        tags.append("not_run")
    elif window.get("state") in ACTIVE:
        tags.append(window["state"])
    else:
        raw, samples = raw_summary(batch, seconds, trace_plan)
        row.update(raw)
        row.update(cache_delta(batch))
        row.update(stage_summary(batch, protocol.get("priming_requests_each", 4)))
        if not export:
            tags.append("no_native_export")
        if raw.get("raw_available"):
            row["successful"], row["failed"] = raw["raw_successful"], raw["raw_failed"]
            if row["total_output_units"] is not None:
                row["raw_minus_native_output_units"] = raw["raw_total_output_units"] - row["total_output_units"]
            ratio = raw["request_start_rps_over_nominal_duration"] / rate
            row["request_start_rate_ratio"] = ratio
            row["start_count_rate_target_met"] = abs(ratio - 1) <= tolerance
            span = raw["request_start_span_seconds"]
            row["start_window_target_met"] = (row["start_count_rate_target_met"]
                and span is not None and span >= seconds - duration_tolerance
                and raw["request_starts_outside_nominal_window"] <= rate * seconds * tolerance)
            if not row["start_window_target_met"]:
                tags.append("load_not_reached")
            if raw["raw_unparsed_lines"]:
                tags.append("raw_parse_errors")
            if trace_plan and not raw["schedule_identity_complete"]:
                tags.append("schedule_identity_incomplete")
            elif trace_info and not trace_info.get("trace_plan_available"):
                tags.append("schedule_mapping_unverified")
            if trace_info and trace_info.get("trace_hash_matches_protocol") is False:
                tags.append("trace_hash_mismatch")
            if trace_info and trace_info.get("trace_count_matches_protocol") is False:
                tags.append("trace_count_mismatch")
            if trace_info and (trace_info.get("trace_plan_duplicate_ids") or trace_info.get("trace_plan_invalid_rows")):
                tags.append("invalid_trace_plan")
            credit_p99 = raw["credit_schedule_abs_residual_ms"]["p99"]
            start_p99 = raw["start_schedule_abs_residual_ms"]["p99"]
            row["timing_target_met"] = (raw["schedule_identity_complete"]
                and raw["credit_schedule_abs_residual_ms"]["count"] == raw["raw_counts"]["records"]
                and raw["start_schedule_abs_residual_ms"]["count"] == raw["raw_counts"]["records"]
                and credit_p99 is not None and credit_p99 <= credit_tolerance
                and start_p99 is not None and start_p99 <= start_tolerance)
            if not row["timing_target_met"]:
                tags.append("invalid_timing")
        else:
            tags.extend(("load_unverified", "invalid_timing"))
            row["timing_target_met"] = False
        if window.get("state") != "complete" or window.get("failure") or window.get("error"):
            tags.append("window_incomplete")
        if window.get("exit_code") not in (None, 0):
            tags.append("client_exit_error")
        reason = str(window.get("failure", "")) + str(window.get("stop_reason", ""))
        if any(word in reason.lower() for word in ("memory", "resource", "disk", "volume", "evidence", "host", "timeout")):
            tags.append("resource_or_bound_stop")
        if export.get("is_complete") is False:
            tags.append("native_incomplete")
        duration = row["benchmark_duration_seconds"]
        if duration is not None and duration < seconds - duration_tolerance:
            tags.append("short_window")
        if row.get("failed"):
            tags.append("request_errors")
        if window.get("owned_children_still_alive"):
            tags.append("owned_processes_remaining")
        if row.get("cache_counter_decreases"):
            tags.append("counter_decreased")
    row["matched_openloop"] = bool(window and export and window.get("state") == "complete"
        and window.get("exit_code") == 0 and export.get("is_complete") is True
        and not window.get("failure") and not window.get("error")
        and row.get("schedule_identity_complete") is True
        and row.get("trace_hash_matches_protocol") is True
        and row.get("trace_count_matches_protocol") is True
        and row.get("trace_plan_count") == rate * seconds
        and row.get("request_starts") == rate * seconds
        and row.get("start_window_target_met") is True
        and row.get("timing_target_met") is True
        and row.get("benchmark_duration_seconds") is not None
        and row["benchmark_duration_seconds"] >= seconds - duration_tolerance)
    if window and window.get("state") not in ACTIVE and not row["matched_openloop"]:
        tags.append("unmatched_openloop")
    row["flags"] = tags
    row["valid_load_window"] = bool(window and export and not tags)
    return row, samples


def fmt(value, places=2):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (int, float)):
        return f"{value:.{places}f}"
    return str(value).replace("|", "\\|").replace("\n", " ")


def report(rows, protocol, audit=None):
    valid = sum(row["valid_load_window"] for row in rows)
    lines = ["# AIPerf 开环到达率诊断", "",
        f"规范窗口 {len(rows)} 组；零请求错误且启动计数、时长及计划时序核对通过 {valid} 组。服务端容量C与计划RPS分别列示，任何缺测、错误或资源停止均保留。", "",
        "baseline 直接请求 Mock；l3 为完整 L1/L2/L3 Gateway。两臂共享计划trace，实际启动、credit时序与请求ID完整性另行核对；缓存状态与输出长度仍可能不同。本报告不将完整路径差异归为纯 L3 因果收益。", "",
        "输出单位为服务端 usage 声明的 Mock 工作单位，交付总量/吞吐包含缓存重放，不是后端新生成量。TPOT 是客户端首末正文窗口除以输出单位数−1，单正文回放可为0，不能证明生成加速。", "",
        "|容量C|计划RPS|路径|状态|成功/失败|TTFT均值/P99 ms|TPOT均值/P99 ms|交付单位/s|输出总单位|启动数/60s|启动跨度s|计数/时序核对|matched_openloop|",
        "|---:|---:|:---|:---|---:|---:|---:|---:|---:|---:|---:|:---|:---|"]
    for row in rows:
        lines.append(f"|{fmt(row['capacity'],0)}|{fmt(row['requested_rate'],0)}|{row['arm']}|{','.join(row['flags']) or 'complete'}|{fmt(row.get('successful'),0)}/{fmt(row.get('failed'),0)}|{fmt(row['ttft_avg_ms'])}/{fmt(row['ttft_p99_ms'])}|{fmt(row['tpot_avg_ms'])}/{fmt(row['tpot_p99_ms'])}|{fmt(row['output_units_per_second'])}|{fmt(row['total_output_units'],0)}|{fmt(row.get('request_start_rps_over_nominal_duration'))}|{fmt(row.get('request_start_span_seconds'),3)}|{fmt(row.get('start_window_target_met'))}/{fmt(row.get('timing_target_met'))}|{fmt(row['matched_openloop'])}|")
    lines += ["", "## 负载与错误", "",
        "启动RPS=profiling阶段有效request_start_ns条数/配置秒数，不以完成RPS代替。启动时长以首末启动之差计算；名义窗口以首个credit_issued_ns为起点（缺失时用首启动），另列超窗启动。默认速率容差1%、定时边界0.25s，可由protocol覆盖；这项核对仍不证明逐请求计划时刻、服务端接收时刻或两臂到达流完全相同。", "",
        "|容量C|计划RPS|路径|原生完成窗口s|credit数/s|名义窗口内启动/s|超窗启动数|记录平均/峰值并发|原生错误明细|",
        "|---:|---:|:---|---:|---:|---:|---:|---:|:---|"]
    for row in rows:
        errors = failure_summary(row)
        lines.append(f"|{fmt(row['capacity'],0)}|{fmt(row['requested_rate'],0)}|{row['arm']}|{fmt(row['benchmark_duration_seconds'],3)}|{fmt(row.get('credit_rps_over_nominal_duration'))}|{fmt(row.get('request_start_rps_within_nominal_window'))}|{fmt(row.get('request_starts_outside_nominal_window'),0)}|{fmt(row['effective_concurrency_avg'])}/{fmt(row['effective_concurrency_peak'],0)}|{fmt(errors)}|")
    lines += ["", "开环速率档位不等于成功HTTP重叠并发。这里的effective_concurrency沿用AIPerf记录口径，不能据此宣称128～4096持续成功HTTP并发；连接失败未证明监听、端口或某个具体组件根因。", "",
        "## 逐请求计划映射与调度", "",
        "按trace文件原始session_id与raw metadata.conversation_id精确映射；也接受原始session_id或固定调度器生成的fixed-schedule-相关ID，不按完成顺序或session_num猜测。相对计划残差统一减去最早计划时刻已映射请求的credit−计划时间偏移；这只消除共同启动偏移，不能还原未记录的绝对调度起点迟到，也不能证明服务端实际接收时刻。负残差表示相对此锚更早，原样保留。start−credit单独衡量发放到客户端请求启动延迟。", "",
        "|容量C|计划RPS|路径|映射唯一ID/计划数|ID完整|credit计划残差P50/P99/max ms|start−credit P50/P99/max ms|credit/start绝对残差P99 ms|时序核对|",
        "|---:|---:|:---|---:|:---|---:|---:|---:|:---|"]
    for row in rows:
        credit, delay = row.get('credit_schedule_residual_ms', {}), row.get('start_minus_credit_ms', {})
        credit_abs, start_abs = row.get('credit_schedule_abs_residual_ms', {}), row.get('start_schedule_abs_residual_ms', {})
        lines.append(f"|{fmt(row['capacity'],0)}|{fmt(row['requested_rate'],0)}|{row['arm']}|{fmt(row.get('schedule_matched_unique_ids'),0)}/{fmt(row.get('trace_plan_count'),0)}|{fmt(row.get('schedule_identity_complete'))}|{fmt(credit.get('p50'))}/{fmt(credit.get('p99'))}/{fmt(credit.get('max'))}|{fmt(delay.get('p50'))}/{fmt(delay.get('p99'))}/{fmt(delay.get('max'))}|{fmt(credit_abs.get('p99'))}/{fmt(start_abs.get('p99'))}|{fmt(row.get('timing_target_met'))}|")
    lines += ["", "未保存原始ID、trace缺失、ID缺口或重复时，保留未映射计数，不宣称计划逐请求回放已实现。时序核对默认要求去共同偏移后的credit绝对残差P99≤50ms、start绝对残差P99≤100ms（以protocol对应冻结值为准）；缺测或超限均标记invalid_timing。只有计划ID集合完整、trace实际哈希/条数与协议一致、启动数等于RPS×时长、启动/完成窗口与时序残差均达标且客户端完整结束，才判matched_openloop；该项是入口调度匹配核对，零请求错误另为valid_load_window的必要条件。实际trace哈希、锚ID、完整统计与各行实际容差见summary.json。", "",
        "## 缓存与Mock阶段", "",
        "缓存计数为测量前后Prometheus差值。Mock阶段只统计completed记录，排除启动前串行source_requests条预置；所有阶段均是Mock进程内单调时钟，不能跨进程绝对时钟相减。", "",
        "|容量C|计划RPS|路径|HIT/MISS/MERGED|命中层计数|Mock完成数|queue均值/P99 ms|排队规则封顶比例|prefill均值/P99 ms|Mock首正文P99 ms|",
        "|---:|---:|:---|:---|:---|---:|---:|---:|---:|---:|"]
    for row in rows:
        stages = row.get('mock_stages', {})
        queue, prefill, first = (stages.get(field, {}) for field in ('queue_wall_ms', 'prefill_wall_ms', 'first_content_elapsed_ms'))
        cache = json.dumps(row.get('cache_status_counts', {}), ensure_ascii=False)
        layers = json.dumps(row.get('cache_layer_hits', {}), ensure_ascii=False)
        lines.append(f"|{fmt(row['capacity'],0)}|{fmt(row['requested_rate'],0)}|{row['arm']}|{fmt(cache)}|{fmt(layers)}|{fmt(row.get('mock_stage_status_counts',{}).get('completed'),0)}|{fmt(queue.get('avg'))}/{fmt(queue.get('p99'))}|{fmt(row.get('mock_queue_rule_at_cap_percent'))}%|{fmt(prefill.get('avg'))}/{fmt(prefill.get('p99'))}|{fmt(first.get('p99'))}|")
    lines += ["", "Mock容量拒绝由运行阶段capacity_rejected记录与HTTP 503互证；客户端连接建立失败单独按AIPerf cause列示，10061/10048的具体来源未定位，不当作已证明的后端容量拒绝或OOM。", "",
        "原始SSE逐行核对，独立TTFT/交付TPOT、成功usage总和及差额见summary.json/results.csv。每个已终结窗口output-samples.json最多保留每类2条完整输出（单正文、多正文、无正文、失败）；该样本不能代表全量正确性。", "",
        "协议与实际启动参数分别见protocol.json和各窗口launch.json；控制器窗口状态与资源停止原因原样保存在summary.json的controller_window。已有失败尝试不并入规范窗口，原目录保留，不挑选重跑结果覆盖。", ""]
    if audit:
        checks = audit.get("frozen_script_checks", {})
        lines += ["## 资源与来源核对", "",
            f"协议冻结入口脚本哈希匹配 {sum(item['matches'] for item in checks.values())}/{len(checks)}；逐项expected/actual与控制器收尾状态保存在report-audit.json。", ""]
        minimum = audit.get("minimum_sampled_available_memory")
        floor = audit.get("available_memory_floor_bytes")
        if minimum:
            floor_text = f"，协议下限{floor / 1024**3:.3f} GiB" if floor is not None else ""
            lines += [f"最低采样可用内存为{minimum['bytes'] / 1024**3:.3f} GiB，出现在{minimum['case']}、elapsed={fmt(minimum.get('elapsed_seconds'),3)}s{floor_text}。采样值与完整收尾不建立长时稳定性或OOM结论。RSS合计包含共享页，不等于独占物理内存。", ""]
        lines += ["|容量C|计划RPS|路径|最低可用内存GiB|最低卷余量GiB|登记进程RSS合计峰值GiB|宿主CPU采样峰值%|",
                  "|---:|---:|:---|---:|---:|---:|---:|"]
        for row in rows:
            entry = audit.get("resources_by_case", {}).get(row["case"], {})
            def gib(field):
                value = entry.get(field)
                return value / 1024**3 if value is not None else None
            lines.append(f"|{fmt(row['capacity'],0)}|{fmt(row['requested_rate'],0)}|{row['arm']}|{fmt(gib('minimum_available_memory_bytes'),3)}|{fmt(gib('minimum_volume_free_bytes'),3)}|{fmt(gib('maximum_process_rss_sum_bytes'),3)}|{fmt(entry.get('maximum_host_cpu_percent'),1)}|")
        setup = audit.get("excluded_setup_windows", [])
        lines += ["", f"另保留 {len(setup)} 次启动配置失败于attempts/setup-cache-permission，不计入本轮12个性能窗口，不赋予性能成绩；是否存在raw导出与原始窗口状态见report-audit.json。", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--cases", nargs="*")
    args = parser.parse_args()
    root = args.root.resolve()
    protocol = read_json(root / "protocol.json")
    tiers = protocol.get("tiers") or [{"capacity": capacity, "requested_rate": rate} for capacity, rate in DEFAULT_TIERS]
    tier_rates = {int(tier["capacity"]): int(tier["requested_rate"]) for tier in tiers}
    cases = args.cases or [f"c{capacity:04d}-{arm}" for capacity in tier_rates for arm in ("baseline", "l3")]
    rows, trace_plans = [], {}
    for case in cases:
        match = re.fullmatch(r"c(\d+)-(baseline|l3)", case)
        if not match:
            parser.error(f"Invalid case: {case}")
        batch = root / "batches" / case
        capacity = int(match[1])
        if capacity not in tier_rates:
            parser.error(f"Capacity is not in protocol tiers: {capacity}")
        rate = tier_rates[capacity]
        if rate not in trace_plans:
            trace_plans[rate] = load_trace_plan(root, protocol, rate)
        plan, info = trace_plans[rate]
        row, samples = summarize(batch, rate, match[2], protocol, plan, info, capacity)
        rows.append(row)
        if row.get("raw_available"):
            write_json(batch / "output-samples.json", samples)
    audit = campaign_audit(root, protocol)
    for row in rows:
        row.update(audit.get("resources_by_case", {}).get(row["case"], {}))
        row["failure_summary"] = failure_summary(row)
    audit["measurement_checks"] = [{"case": row["case"],
        "trace_hash_matches_protocol": row.get("trace_hash_matches_protocol"),
        "trace_count_matches_protocol": row.get("trace_count_matches_protocol"),
        "schedule_identity_complete": row.get("schedule_identity_complete"),
        "raw_minus_native_output_units": row.get("raw_minus_native_output_units"),
        "matched_openloop": row["matched_openloop"], "valid_load_window": row["valid_load_window"]} for row in rows]
    write_json(root / "report-audit.json", audit)
    write_json(root / "summary.json", rows)
    fields = list(dict.fromkeys(key for row in rows for key in row if key != "controller_window"))
    csv_path = root / "results.csv"
    temporary = csv_path.with_name(csv_path.name + ".report-tmp")
    with temporary.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
                             for key, value in row.items() if key != "controller_window"})
    temporary.replace(csv_path)
    write_text(root / "REPORT.md", report(rows, protocol, audit))
    print(json.dumps({"rows": len(rows), "valid_load_windows": sum(row["valid_load_window"] for row in rows),
                      "report": str(root / "REPORT.md")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
