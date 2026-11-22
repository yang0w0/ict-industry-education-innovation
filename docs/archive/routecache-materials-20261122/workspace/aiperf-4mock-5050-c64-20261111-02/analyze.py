"""Reconstruct finalized C64 NEW/REPEAT evidence; never starts traffic or services."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re
import statistics

FACES = ("baseline", "gateway")
PCTS = ("avg", "p50", "p95", "p99")
NATIVE_KEYS = ("request_throughput", "output_token_throughput", "time_to_first_token",
               "request_latency", "inter_token_latency", "request_count", "completed_request_count",
               "request_error_rate", "benchmark_duration", "effective_concurrency", "total_osl",
               "total_usage_completion_tokens", "output_sequence_length")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}


def rows(path):
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            if line.strip():
                try:
                    yield number, json.loads(line)
                except ValueError as error:
                    raise ValueError(f"{path}:{number}: invalid JSON") from error


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def stats(values):
    values = sorted(v for v in values if finite(v))
    if not values:
        return {"count": 0, **{key: None for key in (*PCTS, "min", "max", "std")}}
    return {"count": len(values), "avg": statistics.mean(values), "min": values[0], "max": values[-1],
            "std": statistics.pstdev(values),
            **{f"p{p}": values[math.ceil(len(values) * p / 100) - 1] for p in (50, 95, 99)}}


def metric(native, key):
    value = (native.get("metrics", {}).get(key) or {}).get("value")
    return value if finite(value) else None


def classify(face, headers):
    if face == "baseline":
        return "DIRECT_MOCK"
    status, layer = headers.get("x-cache-status"), headers.get("x-cache-layer")
    if status == "HIT":
        return f"{layer}_HIT" if layer in ("L1", "L2", "L3") else "HIT_UNKNOWN_LAYER"
    return status if status in ("MISS", "MERGED", "BYPASS", "DISABLED", "ERROR") else "UNCLASSIFIED"


def decode(raw):
    first = last = None
    events = 0
    usage = {}
    done = finish = False
    node = None
    for response in raw.get("responses") or []:
        for packet in response.get("packets") or []:
            value = packet.get("value")
            if value == "[DONE]":
                done = True
                continue
            try:
                body = json.loads(value)
            except (ValueError, TypeError):
                continue
            if not isinstance(body, dict):
                continue
            match = re.fullmatch(r"chatcmpl-mock-(.+)-[a-z0-9]+", body.get("id", ""))
            if match:
                node = match.group(1)
            if isinstance(body.get("usage"), dict):
                usage = body["usage"]
            for choice in body.get("choices") or []:
                finish |= choice.get("finish_reason") is not None
                content = (choice.get("delta") or {}).get("content")
                stamp = response.get("perf_ns")
                if isinstance(content, str) and content and isinstance(stamp, int):
                    first = stamp if first is None else first
                    last = stamp
                    events += 1
    units = usage.get("completion_tokens")
    start = raw.get("start_perf_ns")
    ttft = (first - start) / 1e6 if first is not None and isinstance(start, int) else None
    # A single content event supplies no observed inter-content interval.
    tpot = (last - first) / 1e6 / (units - 1) if events >= 2 and finite(units) and units > 1 else None
    return {"done": done, "finish": finish, "output_units": units, "input_units": usage.get("prompt_tokens"),
            "content_events": events, "content_ttft_ms": ttft, "receive_tpot_ms": tpot,
            "body_origin_node": node}


def concurrency(data, start_key, end_key, duration=60):
    pairs = [(r[start_key], r[end_key]) for r in data
             if isinstance(r.get(start_key), int) and isinstance(r.get(end_key), int) and r[end_key] >= r[start_key]]
    if not pairs:
        return {"intervals": 0, "missing_or_invalid": len(data), "peak": None, "terminal_active": None}
    first = min(a for a, _ in pairs)
    right = first + int(duration * 1e9)
    changes = Counter()
    for start, end in pairs:
        changes[start] += 1
        changes[end] -= 1
    active = peak = area = at64 = over64 = over64_first60 = 0
    over64_episodes = 0
    over64_start = None
    longest_over64 = 0
    previous = first
    for stamp, change in sorted(changes.items()):
        length = max(0, min(stamp, right) - max(previous, first))
        area += active * length
        at64 += length if active == 64 else 0
        if active > 64:
            over64 += stamp - previous
            over64_first60 += length
            if over64_start is None:
                over64_start = previous
                over64_episodes += 1
        elif over64_start is not None:
            longest_over64 = max(longest_over64, previous - over64_start)
            over64_start = None
        active += change
        peak = max(peak, active)
        previous = stamp
    if over64_start is not None:
        longest_over64 = max(longest_over64, previous - over64_start)
    return {"intervals": len(pairs), "missing_or_invalid": len(data) - len(pairs), "peak": peak,
            "terminal_active": active, "time_weighted_mean_first_60s": area / (duration * 1e9),
            "fraction_first_60s_at_64": at64 / (duration * 1e9),
            "over_64_total_ms": over64 / 1e6, "over_64_first_60s_ms": over64_first60 / 1e6,
            "over_64_episodes": over64_episodes, "longest_over_64_ms": longest_over64 / 1e6,
            "basis": f"all-worker half-open [{start_key},{end_key}) intervals; coincident ends/starts combined"}


def cohort(data):
    good = [r for r in data if r["success"]]
    generated = [r for r in good if r["generation_eligible"]]
    return {"dispatched": len(data), "success": len(good), "failed_or_incomplete": len(data) - len(good),
            "cancelled": sum(r["cancelled"] for r in data),
            "output_units_delivered": sum(r["output_units"] for r in good if finite(r["output_units"])),
            "cache_paths": dict(Counter(r["path"] for r in data)),
            "content_ttft_ms": stats(r["content_ttft_ms"] for r in good),
            "native_ttft_ms": stats(r["native_ttft_ms"] for r in good),
            "e2e_ms": stats(r["e2e_ms"] for r in good),
            "native_itl_ms": stats(r["native_itl_ms"] for r in good),
            "receive_delivery_tpot_ms": stats(r["receive_tpot_ms"] for r in good),
            "receive_generation_tpot_ms": stats(r["receive_tpot_ms"] for r in generated),
            "generation_eligible": len(generated),
            "receive_delivery_tpot_unavailable": sum(r["receive_tpot_ms"] is None for r in good),
            "receive_generation_tpot_unavailable": sum(r["receive_tpot_ms"] is None for r in generated),
            "mock_decode_wall_per_unit_ms": stats(r.get("mock_decode_wall_per_unit_ms") for r in generated)}


def log_indexes(folder):
    access, stages, counts = {}, {}, Counter()
    candidates = list(folder.glob("*.log")) + list((folder / "native").glob("*.log"))
    for path in sorted(set(candidates)):
        if "console" in path.name or "aiperf" in path.name:
            continue
        with path.open(encoding="utf-8-sig", errors="replace") as stream:
            for line in stream:
                offset = line.find("{")
                if offset < 0:
                    continue
                try:
                    item = json.loads(line[offset:])
                except ValueError:
                    continue
                identity = item.get("request_id")
                if not identity:
                    continue
                if item.get("msg") == "request":
                    counts["duplicate_access_ids"] += identity in access
                    access[identity] = item
                elif item.get("event") == "mock_request_stages":
                    counts["duplicate_mock_stage_ids"] += identity in stages
                    stages[identity] = item
    return access, stages, dict(counts)


def raw_sources(artifact):
    aggregate = artifact / "profile_export_raw.jsonl"
    if aggregate.is_file() and aggregate.stat().st_size:
        return [aggregate]
    sources = sorted((artifact / "raw_records").glob("raw_records_record_processor_*.jsonl"))
    return sources or sorted(artifact.rglob("raw_responses*.jsonl"))


def origin(label):
    for key in ("new_origin", "origin", "source_type", "source", "source_name"):
        if isinstance(label.get(key), str):
            return label[key]
    if label.get("operation"):
        return "synthetic_arithmetic/" + str(label["operation"])
    if label.get("prime_intent_id"):
        return "four_fact_paraphrase"
    return "UNKNOWN"


def analyze_face(root, face, labels):
    folder, artifact = root / face, root / face / "aiperf"
    export = read(artifact / "profile_export_aiperf.json")
    receipt = read(folder / "receipt.json")
    if export.get("is_complete") is not True:
        raise RuntimeError(f"{face}: export incomplete; do not inspect active raw")
    if receipt.get("state") in ("starting", "running", "profiling", "processing"):
        raise RuntimeError(f"{face}: receipt still active; do not inspect active raw")
    if not receipt.get("finished_unix") or receipt.get("export_complete") is not True:
        raise RuntimeError(f"{face}: finalized receipt/export marker missing; do not inspect active raw")
    sources = raw_sources(artifact)
    if not sources:
        raise RuntimeError(f"{face}: no finalized raw source")
    native, sessions, native_counts = {}, {}, Counter()
    for _, row in rows(artifact / "profile_export.jsonl"):
        meta = row.get("metadata") or {}
        if meta.get("benchmark_phase", "profiling") != "profiling":
            continue
        client, session = meta.get("x_request_id"), meta.get("conversation_id")
        native_counts["records"] += 1
        native_counts["duplicate_client_ids"] += client in native
        if client:
            native[client] = row
        if session:
            native_counts["duplicate_session_ids"] += session in sessions
            sessions[session] = row
    access, stages, log_counts = log_indexes(folder)
    data, seen, counts = [], set(), Counter()
    for source in sources:
        for line, raw in rows(source):
            meta = raw.get("metadata") or {}
            if meta.get("benchmark_phase", "profiling") != "profiling":
                continue
            session, client = meta.get("conversation_id"), meta.get("x_request_id")
            counts["duplicate_session_ids"] += session in seen
            seen.add(session)
            label = labels.get(session, {})
            row_native = native.get(client) or sessions.get(session) or {}
            counts["native_join_by_client"] += client in native
            counts["native_join_by_session_fallback"] += client not in native and session in sessions
            trace = row_native.get("trace_data") or {}
            headers = {str(k).lower(): str(v) for k, v in (trace.get("response_headers") or {}).items()}
            server = headers.get("x-request-id")
            logged = access.get(server, {})
            counts["trace_with_headers"] += bool(headers)
            counts["access_matched"] += bool(logged)
            counts["trace_status_mismatch"] += trace.get("response_status_code") is not None and trace["response_status_code"] != raw.get("status")
            for header, field in (("x-cache-status", "cache_status"), ("x-cache-layer", "cache_layer")):
                counts[f"access_{field}_mismatch"] += bool(logged) and header in headers and logged.get(field) != headers[header]
                if header not in headers and logged.get(field) is not None:
                    headers[header] = str(logged[field])
                    counts[f"{field}_from_access_fallback"] += 1
            decoded = decode(raw)
            cancelled = bool(meta.get("was_cancelled"))
            success = (isinstance(raw.get("status"), int) and 200 <= raw["status"] < 300
                       and decoded["done"] and decoded["finish"] and not cancelled
                       and not raw.get("error") and not row_native.get("error") and finite(decoded["output_units"]))
            path = classify(face, headers)
            payload = raw.get("payload") or {}
            text = "".join(m.get("content", "") for m in payload.get("messages", [])
                           if m.get("role") == "user" and isinstance(m.get("content"), str))
            expected_hash = label.get("prompt_sha256") or label.get("text_sha256")
            response_stamps = [r["perf_ns"] for r in raw.get("responses", []) if isinstance(r.get("perf_ns"), int)]
            generation = stages.get(server) or stages.get(client) or {}
            generated_units, wall = generation.get("output_work_units"), generation.get("decode_wall_ms")
            backend_tpot = wall / generated_units if generation.get("status") == "completed" and finite(wall) and finite(generated_units) and generated_units > 0 else None
            item = {"face": face, "session_id": session, "sequence": label.get("sequence", label.get("seq")),
                    "cohort": label.get("cohort", "UNKNOWN"), "workload_origin": origin(label),
                    "operation": label.get("operation"), "intent_id": label.get("intent_id"),
                    "prime_intent_id": label.get("prime_intent_id"),
                    "source_index": label.get("source_index"), "client_request_id": client, "gateway_request_id": server,
                    "status": raw.get("status"), "success": success, "cancelled": cancelled,
                    "error": raw.get("error") or row_native.get("error"), "path": path,
                    "cache_status": headers.get("x-cache-status"), "cache_layer": headers.get("x-cache-layer"),
                    "cache_outcome": headers.get("x-cache-outcome"), "access_found": bool(logged),
                    "generation_eligible": path in ("DIRECT_MOCK", "MISS", "BYPASS", "DISABLED"),
                    "start_ns": meta.get("request_start_ns"), "end_ns": meta.get("request_end_ns"),
                    "credit_ns": meta.get("credit_issued_ns"), "profiling_index": meta.get("profiling_index"),
                    "worker_id": meta.get("worker_id"), "record_processor_id": meta.get("record_processor_id"),
                    "start_perf_ns": raw.get("start_perf_ns"), "last_response_perf_ns": max(response_stamps, default=None),
                    "native_ttft_ms": metric(row_native, "time_to_first_token"),
                    "native_itl_ms": metric(row_native, "inter_token_latency"),
                    "e2e_ms": metric(row_native, "request_latency"),
                    "backend_id": headers.get("x-backend-id"), "payload_max_tokens": payload.get("max_tokens"),
                    "label_prompt_sha_matches": hashlib.sha256(text.encode()).hexdigest() == expected_hash if expected_hash else None,
                    "mock_stage_matched": bool(generation), "mock_decode_wall_per_unit_ms": backend_tpot,
                    "raw_source": str(source.relative_to(root)), "raw_line": line, **decoded}
            data.append(item)
    good = [r for r in data if r["success"]]
    manifest = read(root / "manifest.json")
    initial = {r.get("node_id"): r for r in receipt.get("initial_status", [])}
    final = {r.get("node_id"): r for r in receipt.get("final_status", [])}
    expected_nodes = {r["id"]: r for r in manifest.get("nodes", [])}
    curves = ("base_latency_ms", "tpot_ms", "tpot_duration_ns", "queue_threshold", "queue_slope_ms",
              "max_queue_delay_ms", "max_inflight", "tokens_range", "rng_seed", "model_name",
              "tpot_batch_profile", "tpot_batch_threshold", "tpot_batch_slope", "tpot_max_multiple",
              "prefix_cache_capacity", "error_rate", "overload_rate", "unavailable_rate")
    backend_deltas = {node: final[node].get("completed", 0) - initial[node].get("completed", 0)
                      for node in initial.keys() & final.keys()}
    observed_origins = Counter(r["body_origin_node"] for r in good if r["generation_eligible"])
    raw_units = sum(r["output_units"] for r in good if finite(r["output_units"]))
    sequences = [r["sequence"] for r in data]
    mixed = Counter(r["cohort"] for r in data)
    cc = concurrency(data, "start_ns", "end_ns")
    http_cc = concurrency(data, "start_perf_ns", "last_response_perf_ns")
    groups = {name: cohort([r for r in data if r["cohort"] == name]) for name in ("NEW", "REPEAT", "UNKNOWN")}
    groups["NEW_origin_only"] = cohort([r for r in data if r["cohort"] == "NEW" and r["generation_eligible"]])
    groups["REPEAT_origin_only"] = cohort([r for r in data if r["cohort"] == "REPEAT" and r["generation_eligible"]])
    groups.update({f"NEW_operation:{name}": cohort([r for r in data if r["cohort"] == "NEW" and r["operation"] == name])
                   for name in sorted({r["operation"] for r in data if r["cohort"] == "NEW" and r["operation"]})})
    start = min((r["start_ns"] for r in data if isinstance(r["start_ns"], int)), default=None)
    end = max((r["end_ns"] for r in data if isinstance(r["end_ns"], int)), default=None)
    native_count = (export.get("request_count") or {}).get("avg")
    native_success = (export.get("completed_request_count") or {}).get("avg")
    checks = {
        "all_raw_sessions_mapped": all(r["session_id"] in labels for r in data),
        "unique_sessions": len(seen) == len(data),
        "unique_client_request_ids": len({r["client_request_id"] for r in data}) == len(data),
        "native_client_ids_unique": native_counts["duplicate_client_ids"] == 0,
        "four_workers_observed": len({r["worker_id"] for r in data if r["worker_id"]}) == 4,
        "two_record_processors_observed": len({r["record_processor_id"] for r in data if r["record_processor_id"]}) == 2,
        "all_sequences_present": all(isinstance(s, int) for s in sequences),
        "dispatched_is_contiguous_sequence_prefix": set(sequences) == set(range(len(data))),
        "actual_new_repeat_difference_at_most_one": abs(mixed["NEW"] - mixed["REPEAT"]) <= 1 and mixed["UNKNOWN"] == 0,
        "raw_count_matches_native": len(data) == native_count,
        "complete_success_matches_native": len(good) == native_success,
        "native_records_match_raw": native_counts["records"] == len(data),
        "all_client_intervals_valid": cc["missing_or_invalid"] == 0,
        "all_http_observation_intervals_valid": http_cc["missing_or_invalid"] == 0,
        "global_http_peak_concurrency_at_most_64": http_cc["peak"] is not None and http_cc["peak"] <= 64 and http_cc["terminal_active"] == 0,
        "all_known_payload_hashes_match": all(r["label_prompt_sha_matches"] is not False for r in data),
        "no_trace_or_access_conflicts": all(counts[k] == 0 for k in ("trace_status_mismatch", "access_cache_status_mismatch", "access_cache_layer_mismatch")),
        "export_not_cancelled": not export.get("was_cancelled", False),
        "actual_four_backend_snapshots": set(initial) == set(final) == set(expected_nodes) and len(initial) == 4,
        "mock_parameters_unchanged": set(initial) == set(final) and all(initial[node].get(key) == final[node].get(key) for node in initial for key in curves),
        "actual_mock_speed_classes_match_manifest": all(node in initial and initial[node].get("base_latency_ms") == spec.get("base_ms") and initial[node].get("tpot_ms") == spec.get("tpot_ms") for node, spec in expected_nodes.items()),
        "no_final_backend_inflight": len(final) == 4 and all(r.get("inflight") == 0 for r in final.values()),
        "backend_completed_deltas_match_generated_client_rows": backend_deltas == {node: observed_origins.get(node, 0) for node in expected_nodes} and None not in observed_origins,
        "raw_usage_units_match_native_total": raw_units == (export.get("total_usage_completion_tokens") or {}).get("avg"),
        "usage_units_match_fixed_workload": all(r["output_units"] == manifest.get("output_work_units") == r["payload_max_tokens"] for r in good),
    }
    if face == "gateway":
        checks.update({"all_cache_paths_classified": all(r["path"] not in ("UNCLASSIFIED", "HIT_UNKNOWN_LAYER") for r in data),
                       "all_successful_access_matched": all(r["access_found"] for r in good),
                       "NEW_has_no_cache_reuse": not any(r["cohort"] == "NEW" and (r["path"].endswith("_HIT") or r["path"] == "MERGED") for r in data)})
    files = [artifact / "profile_export_aiperf.json", artifact / "profile_export.jsonl", *sources]
    summary = {"face": face, "aiperf_version": export.get("aiperf_version"), "receipt": receipt,
               "native": {key: export.get(key) for key in NATIVE_KEYS}, "native_error_summary": export.get("error_summary", []),
               "counts": {"dispatched": len(data), "success": len(good), "failed_or_incomplete": len(data) - len(good),
                          "cancelled": sum(r["cancelled"] for r in data), "cohorts": dict(mixed),
                          "status": dict(Counter(str(r["status"]) for r in data)), "paths": dict(Counter(r["path"] for r in data)),
                          "NEW_reused": sum(r["cohort"] == "NEW" and (r["path"].endswith("_HIT") or r["path"] == "MERGED") for r in data)},
               "timing": {"dispatch_span_s": (max(r["start_ns"] for r in data) - start) / 1e9 if start is not None else None,
                          "first_start_to_last_end_s": (end - start) / 1e9 if start is not None and end is not None else None},
               "client_concurrency": cc, "http_response_concurrency": http_cc,
               "all_requests": cohort(data), "groups": groups, "identity_and_join_counts": dict(counts),
               "native_record_counts": dict(native_counts), "log_counts": log_counts,
               "worker_request_counts": dict(Counter(r["worker_id"] for r in data)),
               "record_processor_request_counts": dict(Counter(r["record_processor_id"] for r in data)),
               "backend_completed_deltas": backend_deltas, "generated_body_origin_distribution": dict(observed_origins),
               "checks": checks, "all_checks_pass": all(checks.values()),
               "native_content_ttft_abs_difference_ms": stats(abs(r["native_ttft_ms"] - r["content_ttft_ms"]) for r in good if finite(r["native_ttft_ms"]) and finite(r["content_ttft_ms"])),
               "file_sha256": {str(p.relative_to(root)): sha(p) for p in files}}
    return summary, data


def fmt(value):
    return "N/A" if value is None else f"{value:,.3f}" if finite(value) else str(value).replace("|", "\\|")


def change(before, after, higher=False):
    if not finite(before) or not finite(after) or before == 0:
        return "N/A"
    value = (after - before) / before * 100
    label = "改善" if (value > 0) == higher else "退化"
    return f"{value:+.2f}%（{'相等' if value == 0 else label}）"


def render(result):
    baseline, gateway = (result["faces"][face] for face in FACES)
    valid = result["comparison_valid"]
    delta = change if valid else lambda *args: "N/A（无有效比较）"
    lines = ["# 四 Mock / C64 / NEW–REPEAT 压测" + ("" if valid else "：无有效比较，仅留诊断"), ""]
    if not valid:
        lines += ["本次不能作为正式性能对比。原因：" + "；".join(result["comparison_invalid_reasons"]) + "。以下为已封存记录的格式与完整性诊断，不得引用为性能提升证据。", ""]
    lines += [
             "基线轮询四节点与全缓存网关各一轮；每轮新增派发 60s、排空宽限 120s，4 workers、2 record processors。后端为两快节点 120ms/8ms、两慢节点 260ms/14ms 的 legacy Mock 配置；具体实际参数、二进制与依赖见 manifest/receipt 和文件哈希。", "",
             "这是 CPU 上运行的协议、路由与真实缓存依赖实验。Mock 参数是显式模拟假设，不能作为 Qwen3.8-27B、FlashAttention、两张 A100 或真实 GPU 利用率的测量结果。内容为合成算术 NEW 与四条预热事实的真实改写 REPEAT；mooncake_trace 只是 AIPerf 自定义输入格式，不是公开 Mooncake 语料来源。标签为 NEW/REPEAT 交替；闭环 60s 可能在奇数请求处停止，实际比例逐面列出。", "",
             "| 面 | 发出/成功/失败或不完整/取消 | 实际 NEW/REPEAT | HTTP峰值/记录峰值 | HTTP超64总ms | 首发至末完成 s | 完整性检查 |",
             "|---|---:|---:|---:|---:|---:|---|"]
    for face in FACES:
        arm = result["faces"][face]
        c = arm["counts"]
        lines.append(f"| {face} | {c['dispatched']}/{c['success']}/{c['failed_or_incomplete']}/{c['cancelled']} | {c['cohorts'].get('NEW',0)}/{c['cohorts'].get('REPEAT',0)} | {fmt(arm['http_response_concurrency']['peak'])}/{fmt(arm['client_concurrency']['peak'])} | {fmt(arm['http_response_concurrency']['over_64_total_ms'])} | {fmt(arm['timing']['first_start_to_last_end_s'])} | {'PASS' if arm['all_checks_pass'] else '需核对 summary.checks'} |")
    lines += ["", "HTTP并发从全部 workers 的 start_perf_ns→末响应perf_ns 半开区间重建；request_start_ns/request_end_ns 记录区间另列，包含不同的客户端收尾口径，两者不裁剪为64。HTTP超64持续总时长亦独立报告；缺失区间单列。官方吞吐分母为 AIPerf 完整计量窗口，包含尾部排空，不能将完成数直接除以 60。失败、取消及不完整请求保留，不填入成功延迟。", ""]
    for face in FACES:
        cc = result['faces'][face]['client_concurrency']
        lines.append(f"{face} 记录区间超64总时长={fmt(cc['over_64_total_ms'])}ms，最长连续区间={fmt(cc['longest_over_64_ms'])}ms；不据此改写HTTP观测峰值。")
    lines += ["",
              "| 全体指标 | 基线 | 网关 | 网关相对基线 |", "|---|---:|---:|---|"]
    for title, key in (("RPS", "request_throughput"), ("交付输出工作单位/s", "output_token_throughput")):
        b, g = ((arm["native"].get(key) or {}).get("avg") for arm in (baseline, gateway))
        lines.append(f"| {title} | {fmt(b)} | {fmt(g)} | {delta(b,g,True)} |")
    for title, key in (("AIPerf TTFT ms", "time_to_first_token"), ("AIPerf E2E ms", "request_latency"), ("AIPerf ITL ms/工作单位", "inter_token_latency")):
        for stat in PCTS:
            b, g = ((arm["native"].get(key) or {}).get(stat) for arm in (baseline, gateway))
            lines.append(f"| {title}/{stat} | {fmt(b)} | {fmt(g)} | {delta(b,g)} |")
    lines += ["", "AIPerf 原生分位数沿用其导出算法；本分析器从逐请求重算的分位数使用最近秩。ITL 含缓存交付，不能解释为生成性能。下面的接收生成 TPOT 排除 HIT/MERGED/未知缓存路径，且至少观察到两个非空正文事件；单事件及 N≤1 均为 N/A，不补零。", "",
              "| 面/指标 | 样本数 | 平均 | P50 | P95 | P99 |", "|---|---:|---:|---:|---:|---:|"]
    for face in FACES:
        arm = result["faces"][face]
        for title, key in (("正文 TTFT ms", "content_ttft_ms"), ("接收交付 TPOT ms/单位", "receive_delivery_tpot_ms"),
                           ("接收生成 TPOT ms/单位", "receive_generation_tpot_ms"), ("Mock decode 墙钟/N ms/单位", "mock_decode_wall_per_unit_ms")):
            value = arm["all_requests"][key]
            lines.append(f"| {face}/{title} | {value['count']} | " + " | ".join(fmt(value[k]) for k in PCTS) + " |")
    lines += ["", "接收 TPOT=(末正文−首正文)/(usage.completion_tokens−1)。Mock 日志 decode 墙钟/N 使用不同的完整循环口径，只计精确请求 ID 关联成功的生成；它仍是模拟工作单位，不是真实模型 token。", "",
              "| 面/标签 | 发出/成功 | 正文 TTFT 平均/P99 ms | E2E 平均/P99 ms | ITL 平均/P99 | 接收生成 TPOT 平均/P99 |",
              "|---|---:|---:|---:|---:|---:|"]
    for face in FACES:
        for name, group in result["faces"][face]["groups"].items():
            if not group["dispatched"]:
                continue
            cells = [f"{fmt(group[key]['avg'])}/{fmt(group[key]['p99'])}" for key in ("content_ttft_ms", "e2e_ms", "native_itl_ms", "receive_generation_tpot_ms")]
            lines.append(f"| {face}/{name} | {group['dispatched']}/{group['success']} | " + " | ".join(cells) + " |")
    lines += ["", "NEW_origin_only / REPEAT_origin_only 仅含实际 DIRECT_MOCK/MISS/BYPASS/DISABLED 路径，HIT/MERGED 与无法分类路径均排除；不是根据标签猜测回源。NEW_operation 是内容细分，不能替代 NEW 实际回源组。summary.json 为以上各分组保留平均/P50/P95/P99及缺测数量；requests.csv 保留每请求标签、来源、时序、缓存头、访问日志关联和 TPOT 是否可作为生成样本。", "",
              "| 网关标签 | L1 HIT | L2 HIT | L3 HIT | MISS | MERGED | 其他 |", "|---|---:|---:|---:|---:|---:|---:|"]
    for name in ("NEW", "REPEAT"):
        paths = gateway["groups"][name]["cache_paths"]
        known = ("L1_HIT", "L2_HIT", "L3_HIT", "MISS", "MERGED")
        lines.append(f"| {name} | " + " | ".join(str(paths.get(key, 0)) for key in known) + f" | {sum(n for key,n in paths.items() if key not in known)} |")
    common = result["common_prefix"]
    lines += ["", f"共同派发序号前缀为 0–{common['dispatched_count']-1}，共 {common['dispatched_count']} 条；双方均完整成功的配对为 {common['paired_success_count']} 条。仅比较这些相同标签/序号的延迟，不从子集拼造吞吐。闭环队列状态仍不同；单轮对比不作稳定收益或统计显著性承诺。", "",
              "| 共同前缀指标 | 基线 | 网关 | 网关相对基线 |", "|---|---:|---:|---|"]
    for title, key in (("正文 TTFT ms", "content_ttft_ms"), ("E2E ms", "e2e_ms"), ("原生 ITL ms/单位", "native_itl_ms"), ("接收生成 TPOT ms/单位", "receive_generation_tpot_ms")):
        for stat in PCTS:
            source = common["paired_generation"] if key == "receive_generation_tpot_ms" else common
            b, g = (source[face][key][stat] for face in FACES)
            lines.append(f"| {title}/{stat} | {fmt(b)} | {fmt(g)} | {delta(b,g)} |")
    lines += ["", f"共同前缀的生成 TPOT 额外限制为两面均实际回源的同序号请求，共 {common['paired_generation']['count']} 对，避免把基线全部生成与网关仅 NEW 的不同组成直接配对。", "",
              "缓存收益须结合实际 L1/L2/L3 路径判定；预热的四条事实与任何 L1/L2 命中均单列，不预设 REPEAT 必中 L3。原始闭环发出数、奇数停止造成的 ±1、NEW 意外复用和关联冲突均在 summary.json 保留。manifest/config 的 SHA256 绑定见 summary.root_evidence。", ""]
    return "\n".join(lines)


def self_test():
    assert stats([1, 2, 3, 4])["p95"] == 4
    assert classify("gateway", {}) == "UNCLASSIFIED"
    assert classify("gateway", {"x-cache-status": "HIT", "x-cache-layer": "L2"}) == "L2_HIT"
    packet = {"perf_ns": 20_000_000, "packets": [{"value": json.dumps({"choices": [{"delta": {"content": "abc"}, "finish_reason": "stop"}], "usage": {"completion_tokens": 3}})}]}
    assert decode({"start_perf_ns": 0, "responses": [packet]})["receive_tpot_ms"] is None
    assert concurrency([{"a": 0, "b": 10}, {"a": 10, "b": 20}], "a", "b")["peak"] == 1
    assert concurrency([{"a": 0, "b": 10_000_000}] * 65, "a", "b")["over_64_total_ms"] == 10
    cached = {"success": True, "cancelled": False, "generation_eligible": False, "output_units": 3,
              "path": "L3_HIT", "content_ttft_ms": 1, "native_ttft_ms": 1, "e2e_ms": 2,
              "native_itl_ms": 0.5, "receive_tpot_ms": 0}
    assert cohort([cached])["receive_generation_tpot_ms"]["count"] == 0
    print("self-test PASS; no workload artifacts read")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--finished", action="store_true", help="operator confirms both faces finished before reading raw")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if not args.finished:
        parser.error("Wait for both faces to finish, then pass --finished; active raw must not be read")
    root = args.root.resolve()
    labels, label_counts = {}, Counter()
    for _, label in rows(root / "labels.jsonl"):
        sid = label["session_id"]
        label_counts["duplicate_session_ids"] += sid in labels
        label_counts[label.get("cohort", "UNKNOWN")] += 1
        labels[sid] = label
    all_rows, faces = {}, {}
    for face in FACES:
        faces[face], all_rows[face] = analyze_face(root, face, labels)
    indexed = {face: {r["sequence"]: r for r in all_rows[face] if isinstance(r["sequence"], int)} for face in FACES}
    common_count = 0
    while common_count in indexed["baseline"] and common_count in indexed["gateway"]:
        common_count += 1
    paired = [seq for seq in range(common_count) if all(indexed[face][seq]["success"] for face in FACES)]
    paired_generation = [seq for seq in paired if all(indexed[face][seq]["generation_eligible"] for face in FACES)]
    common = {"dispatched_count": common_count, "paired_success_count": len(paired),
              "no_subset_throughput_inferred": True,
              "paired_generation": {"count": len(paired_generation),
                                    **{face: cohort([indexed[face][seq] for seq in paired_generation]) for face in FACES}},
              **{face: cohort([indexed[face][seq] for seq in paired]) for face in FACES}}
    evidence = {}
    for path in sorted(root.glob("*.json")) + sorted(root.glob("*.yaml")) + [root / "labels.jsonl"]:
        if path.name == "summary.json":
            continue
        evidence[path.name] = {"sha256": sha(path), "bytes": path.stat().st_size}
    manifest, config = read(root / "manifest.json"), read(root / "config.json")
    cache, l3 = config.get("cache", {}), config.get("cache", {}).get("l3", {})
    configuration = {"routing": config.get("routing"), "cache_enabled": cache.get("enabled"),
                     "l1": cache.get("l1"), "l2_driver": cache.get("l2", {}).get("driver"),
                     "l3_enabled": l3.get("enabled"), "l3_mode": l3.get("mode"),
                     "l3_score": l3.get("score"), "l3_query_budget_ms": l3.get("query_budget_ms"),
                     "l3_embedding_model": l3.get("embedding", {}).get("model"),
                     "l3_reranker_model": l3.get("reranker", {}).get("model"),
                     "l3_vector_driver": l3.get("vector_store", {}).get("driver")}
    result = {"created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
              "measurement_boundary": "4 legacy CPU Mock backends; generated/delivered units are not real model tokens or measured A100 performance",
              "quantiles": "nearest-rank for recomputed request groups; native exports retain AIPerf quantile algorithm",
              "manifest": manifest, "configuration_facts": configuration, "root_evidence": evidence,
              "label_audit": {"planned": len(labels), **dict(label_counts),
                              "alternating_NEW_even_REPEAT_odd": all(isinstance(label.get("sequence"), int) and label.get("cohort") == ("NEW" if label["sequence"] % 2 == 0 else "REPEAT") for label in labels.values()),
                              "manifest_labels_sha_matches": sha(root / "labels.jsonl") == manifest.get("labels_sha256"),
                              "manifest_config_sha_matches": sha(root / "config.json") == manifest.get("config_sha256")},
              "faces": faces, "common_prefix": common}
    validity = read(root / "attempt-validity.json")
    reasons = []
    if str(validity.get("status", "")).startswith("NOT_VALID"):
        reasons.append(validity.get("reason", validity["status"]))
    for face in FACES:
        arm = faces[face]
        if arm["receipt"].get("aiperf_exit_code") != 0:
            reasons.append(f"{face} AIPerf exit={arm['receipt'].get('aiperf_exit_code')}")
        failed_checks = [name for name, passed in arm["checks"].items() if not passed]
        if failed_checks:
            reasons.append(f"{face} 完整性检查失败: {','.join(failed_checks)}")
    result.update({"attempt_validity": validity, "comparison_valid": not reasons,
                   "comparison_invalid_reasons": reasons})
    with (root / "requests.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        data = all_rows["baseline"] + all_rows["gateway"]
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(key for row in data for key in row)))
        writer.writeheader()
        writer.writerows(data)
    (root / "summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (root / "REPORT.md").write_text(render(result), encoding="utf-8")
    print(json.dumps({"faces": {face: result["faces"][face]["counts"] for face in FACES}, "common_prefix": common_count, "report": str(root / "REPORT.md")}, ensure_ascii=True))


if __name__ == "__main__":
    main()
