"""Rebuild strict labelled-cohort evidence from finalized native AIPerf exports."""
from __future__ import annotations

import argparse
from array import array
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path

from trace_report import access_index, json_lines, match_trace, mock_index, trace_index


ROOT = Path(__file__).resolve().parent
ACTIVE = {"starting", "preparing", "running", "profiling", "processing"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, value):
    temporary = path.with_name(path.name + ".report-tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def stats(values):
    if not values:
        return {"count": 0, "avg": None, **{key: None for key in ('p50', 'p90', 'p95', 'p99')}}
    ordered = sorted(values)
    return {"count": len(ordered), "avg": sum(ordered) / len(ordered),
            **{f'p{percent}': ordered[math.ceil(percent / 100 * len(ordered)) - 1]
               for percent in (50, 90, 95, 99)}}


def interval_summary(starts, ends):
    if not starts:
        return {"count": 0, "peak": None, "avg": None, "span_seconds": None}
    starts, ends = sorted(starts), sorted(ends)
    active = peak = position = 0
    for start in starts:
        while position < len(ends) and ends[position] <= start:
            active -= 1
            position += 1
        active += 1
        peak = max(peak, active)
    span = max(ends) - min(starts)
    return {"count": len(starts), "peak": peak, "avg": (sum(ends) - sum(starts)) / span if span else None,
            "span_seconds": span / 1e9}


def labels_index(root):
    labels, prompts, counts = {}, {}, Counter()
    for _, item in json_lines(root / "labels.jsonl"):
        identity = item["session_id"]
        digest = hashlib.sha256(item["prompt"].encode()).hexdigest()
        counts["duplicate_ids"] += identity in labels
        counts["duplicate_prompt_hashes"] += digest in prompts
        counts["incorrect_prompt_hashes"] += digest != item["prompt_sha256"]
        counts[item["cohort"]] += 1
        labels[identity], prompts[digest] = item, item
    workload = read_json(root / "workload-audit.json")
    bindings = {}
    for name in ("labels.jsonl", "requests.jsonl"):
        expected = workload.get("files", {}).get(name, {}).get("sha256")
        actual = sha(root / name)
        bindings[name] = {"actual_sha256": actual, "expected_sha256": expected,
                          "matches": actual == expected if expected else None}
    return labels, {"planned": len(labels), "cohort_counts": {key: counts[key] for key in ("NEW", "REPEAT")},
        "duplicate_ids": counts["duplicate_ids"], "duplicate_prompt_hashes": counts["duplicate_prompt_hashes"],
        "incorrect_prompt_hashes": counts["incorrect_prompt_hashes"], "file_bindings": bindings}


def decode_raw(record):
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
            except (ValueError, TypeError):
                continue
            if isinstance(payload.get("usage"), dict):
                usage = payload["usage"]
            for choice in payload.get("choices", []):
                content = choice.get("delta", {}).get("content")
                if isinstance(content, str) and content:
                    pieces.append(content)
                    stamps.append(response.get("perf_ns"))
    meta, status = record.get("metadata", {}), record.get("status")
    success = (isinstance(status, int) and 200 <= status < 300 and done
               and not record.get("error") and not meta.get("was_cancelled", False))
    units = usage.get("completion_tokens")
    ttft = tpot = None
    if success and stamps and all(isinstance(item, int) for item in stamps):
        start = record.get("start_perf_ns")
        if isinstance(start, int):
            ttft = (stamps[0] - start) / 1e6
        if isinstance(units, (int, float)) and units > 1:
            tpot = (stamps[-1] - stamps[0]) / 1e6 / (units - 1)
    return {"success": success, "done": done, "units": units, "ttft_ms": ttft,
            "delivery_tpot_ms": tpot, "events": len(stamps), "output": "".join(pieces)}


def classify(arm, headers):
    if arm == "baseline":
        return "DIRECT_MOCK"
    status, layer = headers.get("x-cache-status"), headers.get("x-cache-layer")
    if status == "HIT":
        return layer + "_HIT" if layer in ("L1", "L2", "L3") else "HIT_UNKNOWN_LAYER"
    return status if status in ("MISS", "MERGED", "BYPASS", "DISABLED", "ERROR") else "UNCLASSIFIED"


class Group:
    def __init__(self):
        self.counts = Counter()
        self.ttft, self.tpot, self.decode = array("d"), array("d"), array("d")

    def add(self, result, generation):
        self.counts["requests"] += 1
        self.counts["successful" if result["success"] else "failed"] += 1
        if result["success"] and isinstance(result["units"], (int, float)):
            self.counts["delivered_mock_units"] += result["units"]
        for field, collection in (("ttft_ms", self.ttft), ("delivery_tpot_ms", self.tpot)):
            if result[field] is not None:
                collection.append(result[field])
        if generation.get("status") == "completed":
            units, wall = generation.get("output_work_units"), generation.get("decode_wall_ms")
            if isinstance(units, (int, float)) and units > 0 and isinstance(wall, (int, float)):
                self.decode.append(wall / units)
                self.counts["backend_generated_mock_units"] += units

    def export(self, cohort, path):
        ttft, tpot, decode = stats(self.ttft), stats(self.tpot), stats(self.decode)
        return {"cohort": cohort, "path": path, **dict(self.counts),
                "ttft_content_avg_ms": ttft["avg"], "ttft_content_p99_ms": ttft["p99"],
                **{f'ttft_content_{key}_ms': ttft[key] for key in ('p50', 'p90', 'p95')},
                "ttft_sample_count": ttft["count"], "delivery_tpot_avg_ms": tpot["avg"],
                "new_window_p99_ms": tpot['p99'] if cohort == 'NEW' else None,
                "delivery_tpot_sample_count": tpot["count"],
                "mock_decode_ms_per_unit_avg": decode["avg"], "mock_decode_sample_count": decode["count"]}


REQUEST_FIELDS = ["session_id", "cohort", "client_request_id", "gateway_request_id", "http_status", "success",
    "path", "cache_status", "cache_layer", "cache_outcome", "delivery_mode", "ttft_content_ms",
    "delivery_tpot_ms", "completion_units", "content_events", "trace_join", "trace_session_matches",
    "label_prompt_sha_matches", "access_found", "access_status_matches", "access_layer_matches",
    "access_outcome_matches", "access_http_status_matches", "mock_generation_status", "mock_decode_ms_per_unit", "raw_line"]


def summarize(batch, arm, labels, label_audit):
    window = read_json(batch / "window.json")
    summary = {"case": batch.name, "arm": arm, "window": window,
               "state": window.get("state", "not_run"), "planned": len(labels)}
    raw_path = batch / "artifacts/profile_export_raw.jsonl"
    if not window or window.get("state") in ACTIVE or not (raw_path.is_file() or raw_path.with_name(raw_path.name + '.gz').is_file()):
        summary["analysis_state"] = "pending_or_no_final_raw"
        return summary, []
    traces = trace_index(batch)
    server_ids = {item["headers"].get("x-request-id") for item in traces["clients"].values()}
    server_ids.discard(None)
    access = access_index(batch, server_ids) if arm == "l3" else {"records": {}, "counts": {}, "available": False}
    generations = mock_index(batch)
    counts, cohorts, paths, seen, sample_counts = Counter(), Counter(), Counter(), set(), Counter()
    http_starts, http_ends = array("q"), array("q")
    request_starts, request_ends = array("q"), array("q")
    groups, samples, matched_clients = {}, [], set()
    csv_path = batch / "classified-requests.csv"
    temporary = csv_path.with_name(csv_path.name + ".report-tmp")
    with temporary.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=REQUEST_FIELDS)
        writer.writeheader()
        for number, record in json_lines(raw_path):
            meta = record.get("metadata", {})
            if meta.get("benchmark_phase", "profiling") != "profiling":
                continue
            counts["raw_records"] += 1
            start, end = meta.get("request_start_ns"), meta.get("request_end_ns")
            if isinstance(start, int) and isinstance(end, int) and end > start:
                request_starts.append(start)
                request_ends.append(end)
            response_times = [item["perf_ns"] for item in record.get("responses", []) if isinstance(item.get("perf_ns"), int)]
            raw_start = record.get("start_perf_ns")
            if isinstance(raw_start, int) and response_times and max(response_times) > raw_start:
                http_starts.append(raw_start)
                http_ends.append(max(response_times))
            identity, client = meta.get("conversation_id"), meta.get("x_request_id")
            label = labels.get(identity)
            if label is None:
                counts["unlabelled_records"] += 1
            counts["duplicate_label_records"] += identity in seen
            seen.add(identity)
            cohort = label["cohort"] if label else "UNKNOWN"
            cohorts[cohort] += 1
            trace, method = match_trace(meta, traces)
            counts["trace_join_" + method] += 1
            if trace:
                matched_clients.add(trace["client_id"])
            same_session = bool(trace) and trace.get("session_id") == identity
            counts["trace_session_mismatches"] += bool(trace) and not same_session
            headers = trace.get("headers", {})
            counts["responses_with_cache_status"] += bool(headers.get("x-cache-status"))
            counts["responses_with_gateway_id"] += bool(headers.get("x-request-id"))
            server = headers.get("x-request-id")
            result = decode_raw(record)
            counts["successful" if result["success"] else "failed"] += 1
            counts['cancelled'] += bool(meta.get('was_cancelled'))
            if not result['success']:
                error = record.get('error')
                counts['error:' + json.dumps(error, ensure_ascii=False, sort_keys=True)] += 1
                counts['incomplete_sse'] += not result['done']
            counts["http_" + str(record.get("status"))] += 1
            if result["success"]:
                counts["success_missing_ttft"] += result["ttft_ms"] is None
                counts["success_missing_tpot"] += result["delivery_tpot_ms"] is None
                counts["success_missing_usage"] += not isinstance(result["units"], (int, float))
            if trace.get("status") is not None:
                counts["trace_http_status_mismatches"] += trace["status"] != record.get("status")
            prompt = None
            for message in (record.get("payload") or {}).get("messages", []):
                if message.get("role") == "user" and isinstance(message.get("content"), str):
                    prompt = message["content"]
            prompt_match = None
            if prompt is not None and label:
                prompt_match = hashlib.sha256(prompt.encode()).hexdigest() == label["prompt_sha256"]
                counts["label_prompt_hash_mismatches"] += not prompt_match
            elif result["success"]:
                counts["success_missing_label_prompt"] += 1
            path = classify(arm, headers)
            paths[path] += 1
            if arm == "l3":
                counts["unclassified_success"] += result["success"] and path in ("UNCLASSIFIED", "HIT_UNKNOWN_LAYER")
                counts["l1_l2_hits"] += path in ("L1_HIT", "L2_HIT")
                counts["new_unexpected_reuse"] += cohort == "NEW" and path in ("L1_HIT", "L2_HIT", "L3_HIT", "MERGED")
                counts["new_l3_hits"] += cohort == "NEW" and path == "L3_HIT"
                counts["repeat_l3_lookup_hits"] += cohort == "REPEAT" and path == "L3_HIT"
                counts["repeat_l3_successful_hits"] += cohort == "REPEAT" and path == "L3_HIT" and result["success"]
            log = access["records"].get(server, {})
            access_status = bool(log) and log.get("cache_status") == headers.get("x-cache-status")
            access_layer = bool(log) and (log.get("cache_layer") or "") == (headers.get("x-cache-layer") or "")
            access_outcome = bool(log) and (log.get('cache_outcome') or '') == (headers.get('x-cache-outcome') or '')
            access_http = bool(log) and log.get("status") == record.get("status")
            if arm == "l3" and result["success"]:
                counts["successful_missing_access"] += not bool(log)
                counts["access_cache_status_mismatches"] += bool(log) and not access_status
                counts["access_cache_layer_mismatches"] += bool(log) and not access_layer
                counts['access_cache_outcome_mismatches'] += bool(log) and not access_outcome
                counts["access_http_status_mismatches"] += bool(log) and not access_http
            generation = generations["records"].get(server if arm == "l3" else client, {})
            for key in (("ALL", "ALL"), (cohort, "ALL"), (cohort, path)):
                groups.setdefault(key, Group()).add(result, generation)
            generation_units = generation.get("output_work_units")
            generation_wall = generation.get("decode_wall_ms")
            decode = generation_wall / generation_units if generation_units and isinstance(generation_wall, (int, float)) else None
            writer.writerow({"session_id": identity, "cohort": cohort, "client_request_id": client,
                "gateway_request_id": server, "http_status": record.get("status"), "success": result["success"],
                "path": path, "cache_status": headers.get("x-cache-status"), "cache_layer": headers.get("x-cache-layer"),
                "cache_outcome": headers.get("x-cache-outcome"), "delivery_mode": headers.get("x-singleflight-delivery-mode"),
                "ttft_content_ms": result["ttft_ms"], "delivery_tpot_ms": result["delivery_tpot_ms"],
                "completion_units": result["units"], "content_events": result["events"], "trace_join": method,
                "trace_session_matches": same_session, "label_prompt_sha_matches": prompt_match,
                "access_found": bool(log), "access_status_matches": access_status,
                "access_layer_matches": access_layer, "access_http_status_matches": access_http,
                "access_outcome_matches": access_outcome,
                "mock_generation_status": generation.get("status"), "mock_decode_ms_per_unit": decode, "raw_line": number})
            sample_key = cohort + ":" + path
            if sample_counts[sample_key] < 2:
                samples.append({"session_id": identity, "cohort": cohort, "path": path, "success": result["success"],
                    "response_headers": headers, "request_prompt": prompt, "output": result["output"],
                    "completion_units": result["units"], "ttft_content_ms": result["ttft_ms"],
                    "delivery_tpot_ms": result["delivery_tpot_ms"], "raw_line": number, "error": record.get("error")})
                sample_counts[sample_key] += 1
    temporary.replace(csv_path)
    save(batch / "output-samples.json", samples)
    exported = [group.export(*key) for key, group in sorted(groups.items())]
    all_group = groups.get(("ALL", "ALL"), Group()).export("ALL", "ALL")
    native = read_json(batch / "artifacts/profile_export_aiperf.json")
    native_units = native.get("total_output_tokens", native.get("total_osl", {})).get("avg")
    expected_cohorts = label_audit["cohort_counts"]
    identity_complete = (seen == set(labels) and not counts["duplicate_label_records"]
        and not counts["unlabelled_records"] and dict(cohorts) == expected_cohorts)
    trace_complete = (traces["available"] and traces["counts"].get("records") == counts["raw_records"]
        and len(matched_clients) == counts["raw_records"] and not traces["counts"].get("duplicate_client_ids")
        and not traces["counts"].get("duplicate_session_ids") and not counts["trace_session_mismatches"])
    defects = ("label_prompt_hash_mismatches", "success_missing_label_prompt", "success_missing_ttft",
        "success_missing_tpot", "success_missing_usage", "trace_http_status_mismatches", "unclassified_success",
        "successful_missing_access", "access_cache_status_mismatches", "access_cache_layer_mismatches", "access_cache_outcome_mismatches", "access_http_status_mismatches")
    bindings_valid = all(item["matches"] is True for item in label_audit["file_bindings"].values())
    evidence_complete = identity_complete and trace_complete and bindings_valid and not any(counts[key] for key in defects)
    repeat_planned = expected_cohorts.get("REPEAT", 0)
    flags = []
    if not evidence_complete:
        flags.append("incomplete_identity_or_path_evidence")
    if counts["failed"]:
        flags.append("request_errors")
    if counts["new_unexpected_reuse"]:
        flags.append("NEW_unexpected_reuse")
    if counts["l1_l2_hits"]:
        flags.append("L1_L2_contamination")
    if window.get("state") != "complete" or window.get("exit_code") != 0 or window.get("failure"):
        flags.append("controller_incomplete")
    if native_units is not None and all_group.get("delivered_mock_units", 0) != native_units:
        flags.append("native_usage_mismatch")
    def native_metric(name, statistic="avg"):
        return native.get(name, {}).get(statistic)
    observed_digest = hashlib.sha256("\n".join(sorted(str(item) for item in seen)).encode()).hexdigest()
    planned_digest = hashlib.sha256("\n".join(sorted(labels)).encode()).hexdigest()
    cohort_paths = {}
    for group in exported:
        if group["cohort"] != "ALL" and group["path"] != "ALL":
            cohort_paths.setdefault(group["cohort"], {})[group["path"]] = group.get("requests", 0)
    summary.update({"analysis_state": "analysed", "counts": dict(counts), "observed_cohorts": dict(cohorts),
        "observed_unique_ids": len(seen), "planned_id_set_sha256": planned_digest,
        "observed_id_set_sha256": observed_digest, "cohort_path_counts": cohort_paths,
        "path_counts": dict(paths), "missing_label_ids": len(set(labels) - seen),
        "unexpected_label_ids": sorted(str(item) for item in seen - set(labels))[:20],
        "trace_counts": traces["counts"], "access_counts": access["counts"], "mock_stage_counts": generations["counts"],
        "identity_complete": identity_complete, "trace_complete": trace_complete, "evidence_complete": evidence_complete,
        "repeat_l3_lookup_hit_rate_percent": 100 * counts["repeat_l3_lookup_hits"] / repeat_planned if repeat_planned else None,
        "repeat_l3_successful_hit_rate_percent": 100 * counts["repeat_l3_successful_hits"] / repeat_planned if repeat_planned else None,
        "overall_l3_lookup_hit_rate_percent": 100 * paths["L3_HIT"] / len(labels),
        "raw_minus_native_delivered_units": all_group.get("delivered_mock_units", 0) - native_units if native_units is not None else None,
        "native_error_summary": native.get("error_summary", []), "flags": flags,
        "native_ttft_p99_ms": native_metric("time_to_first_token", "p99"),
        "native_ttft_avg_ms": native_metric("time_to_first_token"),
        "native_tpot_avg_ms": native_metric("inter_token_latency"),
        "native_total_output_units": native_units,
        "native_duration_seconds": native_metric("benchmark_duration"),
        "native_effective_concurrency_avg": native_metric("effective_concurrency"),
        "native_effective_concurrency_peak": native_metric("effective_concurrency", "max"),
        "raw_http_response_intervals": interval_summary(http_starts, http_ends),
        "raw_metadata_intervals": interval_summary(request_starts, request_ends),
        "request_start_span_seconds": (max(request_starts) - min(request_starts)) / 1e9 if request_starts else None,
        "overall": all_group, "groups": exported})
    return summary, exported


def fmt(value, places=2):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "是" if value else "否"
    return f"{value:.{places}f}" if isinstance(value, (int, float)) else str(value).replace("|", "\\|")


def render(result):
    audit, arms = result["label_audit"], result["arms"]
    lines = ["# C1024 严格50/50标签请求诊断", "",
        f"计划{audit['planned']}个单轮唯一请求，NEW/REPEAT={audit['cohort_counts'].get('NEW',0)}/{audit['cohort_counts'].get('REPEAT',0)}。50/50是输入标签比例，实际缓存命中比例由真实响应头独立统计。", "",
        "baseline直连Mock；l3为完整L1/L2/L3网关。两臂共享冻结序列，1024是闭环请求并发上限，不是固定到达RPS。TTFT取首非空正文；主TPOT为首末正文窗口除以usage工作单位数−1的请求均值，不以TPOT P99作为主指标。", "",
        "缓存状态/层仅来自AIPerf --export-http-trace保存的真实响应头，再用响应X-Request-Id与Gateway访问日志独立对齐；原始客户端UUID不等于网关生成的请求ID。单个SSE事件不用于猜测命中层。缓存交付TPOT=0不代表新生成速度，Mock decode均值另列，所有单位均非真实模型token。", "",
        "|路径|成功/失败|标签集合完整|逐请求证据完整|原生TTFT均值/P99 ms|交付TPOT均值 ms/单位|REPEAT真实L3命中率|NEW意外复用|L1/L2命中|标记|",
        "|:---|---:|:---|:---|---:|---:|---:|---:|---:|:---|"]
    for arm in arms:
        overall, counts = arm.get("overall", {}), arm.get("counts", {})
        failed = counts.get('failed', 0) if arm.get('analysis_state') == 'analysed' else None
        lines.append(f"|{arm['arm']}|{fmt(counts.get('successful'),0)}/{fmt(failed,0)}|{fmt(arm.get('identity_complete'))}|{fmt(arm.get('evidence_complete'))}|{fmt(arm.get('native_ttft_avg_ms'))}/{fmt(arm.get('native_ttft_p99_ms'),6)}|{fmt(overall.get('delivery_tpot_avg_ms'))}|{fmt(arm.get('repeat_l3_lookup_hit_rate_percent'))}%|{fmt(counts.get('new_unexpected_reuse'),0)}|{fmt(counts.get('l1_l2_hits'),0)}|{','.join(arm.get('flags',[])) or arm.get('analysis_state')}|")
    lines += ["", "## 标签与实际交付路径", "",
        "以下标签/路径分表从raw SSE独立重算，P99使用最近秩；TTFT及交付TPOT只选HTTP成功、[DONE]完整且未取消的请求，失败数及缺测计数独立保留。Mock decode均值仅来自精确请求ID关联的后端完整生成阶段，不把HIT/MERGED记成生成样本。", "",
        "|路径|标签|真实路径|请求/成功/失败|TTFT均值/P99 ms|交付TPOT均值|Mock decode均值|",
        "|:---|:---|:---|---:|---:|---:|---:|"]
    for arm in arms:
        for group in arm.get("groups", []):
            lines.append(f"|{arm['arm']}|{group['cohort']}|{group['path']}|{group.get('requests',0)}/{group.get('successful',0)}/{group.get('failed',0)}|{fmt(group['ttft_content_avg_ms'])}/{fmt(group['ttft_content_p99_ms'])}|{fmt(group['delivery_tpot_avg_ms'])}|{fmt(group['mock_decode_ms_per_unit_avg'])}|")
    lines += ["", "REPEAT命中率分母为全部计划REPEAT请求；summary另列成功交付的L3命中率及全部请求L3命中率。NEW意外复用包括任意缓存HIT或MERGED，NEW_L3单独计数；这是违反冻结标签不应复用预期的观测，不证明Mock具有真实算术正确性。L1/L2命中单列，不能归为纯L3收益。", "",
        "## 原生指标与实际窗口", "",
        "raw P99使用成功完整请求的最近秩；原生分位数使用AIPerf线性插值，过滤口径可能不同。原生完成窗口包含尾部排空，控制器墙钟另含启动/导出；闭环两臂完成时长可以不同。HTTP观测并发按start_perf_ns到末次响应perf_ns半开区间独立扫描，缺失响应请求不计入该列，不把记录峰值直接当作成功HTTP并发。", "",
        "|路径|原生TTFT P99/raw P99 ms|原生/raw交付TPOT均值|原生完成窗口s|启动跨度s|控制器墙钟s|原生记录平均/峰值并发|HTTP观测平均/峰值并发|",
        "|:---|---:|---:|---:|---:|---:|---:|---:|"]
    for arm in arms:
        overall, intervals = arm.get("overall", {}), arm.get("raw_http_response_intervals", {})
        lines.append(f"|{arm['arm']}|{fmt(arm.get('native_ttft_p99_ms'))}/{fmt(overall.get('ttft_content_p99_ms'))}|{fmt(arm.get('native_tpot_avg_ms'))}/{fmt(overall.get('delivery_tpot_avg_ms'))}|{fmt(arm.get('native_duration_seconds'),3)}|{fmt(arm.get('request_start_span_seconds'),3)}|{fmt(arm.get('window',{}).get('benchmark_wall_seconds'),3)}|{fmt(arm.get('native_effective_concurrency_avg'))}/{fmt(arm.get('native_effective_concurrency_peak'),0)}|{fmt(intervals.get('avg'))}/{fmt(intervals.get('peak'),0)}|")
    lines += ["",
        "## 完整性核对", "",
        "|路径|raw数|trace数|raw→trace UUID关联|缺失标签ID|缺失成功访问日志|状态/层日志不符|usage差额|",
        "|:---|---:|---:|---:|---:|---:|---:|---:|"]
    for arm in arms:
        counts = arm.get("counts", {})
        lines.append(f"|{arm['arm']}|{fmt(counts.get('raw_records'),0)}|{fmt(arm.get('trace_counts',{}).get('records'),0)}|{fmt(counts.get('trace_join_client_id'),0)}|{fmt(arm.get('missing_label_ids'),0)}|{fmt(counts.get('successful_missing_access',0),0)}|{counts.get('access_cache_status_mismatches',0)}/{counts.get('access_cache_layer_mismatches',0)}|{fmt(arm.get('raw_minus_native_delivered_units'),0)}|")
    lines += ["", "labels/requests实际哈希与workload-audit绑定见summary.label_audit；每个请求的标签、客户端与网关ID、真实cache头、时序及访问日志核对见各窗口classified-requests.csv。样本最多每标签/实际路径2条完整输出；全量SSE与HTTP trace保留原文件。运行中窗口不读取raw。未分类、缺失或冲突均显式计数，不补成MISS或L3。", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--cases", nargs="*", default=["c1024-baseline", "c1024-l3"])
    args = parser.parse_args()
    root = args.root.resolve()
    labels, audit = labels_index(root)
    arms, rows = [], []
    for case in args.cases:
        if case not in ("c1024-baseline", "c1024-l3"):
            parser.error(f"Unsupported strict case: {case}")
        arm = case.removeprefix("c1024-")
        summary, groups = summarize(root / "batches" / case, arm, labels, audit)
        arms.append(summary)
        rows.extend({"arm": arm, **group} for group in groups)
    result = {"label_audit": audit, "arms": arms}
    save(root / "summary.json", result)
    if rows:
        destination = root / "results.csv"
        temporary = destination.with_name(destination.name + ".report-tmp")
        fields = list(dict.fromkeys(key for row in rows for key in row))
        with temporary.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        temporary.replace(destination)
    destination = root / "REPORT.md"
    temporary = destination.with_name(destination.name + ".report-tmp")
    temporary.write_text(render(result), encoding="utf-8")
    temporary.replace(destination)
    print(json.dumps({"arms": len(arms), "analysed": sum(arm.get("analysis_state") == "analysed" for arm in arms),
                      "report": str(destination)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
