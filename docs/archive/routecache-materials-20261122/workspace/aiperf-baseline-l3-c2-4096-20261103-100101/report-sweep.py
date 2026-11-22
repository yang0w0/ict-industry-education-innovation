"""Summarize owned AIPerf exports without loading raw responses into memory."""
from __future__ import annotations

import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONCURRENCIES = [2 ** n for n in range(1, 13)]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}


def metric(data, name, stat="avg"):
    value = data.get(name, {}).get(stat)
    return value if isinstance(value, (int, float)) and math.isfinite(value) else None


def percentile(values, fraction=.99):
    return sorted(values)[max(0, math.ceil(len(values) * fraction) - 1)] if values else None


def average(values):
    return sum(values) / len(values) if values else None


def prom_counters(path):
    result = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            match = re.fullmatch(r'(routecache_requests_total|routecache_cache_layer_hits_total)(\{[^\n]*\})?\s+([-+0-9.eE]+)(?:\s+\d+)?', line)
            if match:
                result[(match[1], match[2] or "")] = float(match[3])
    return result


def cache_delta(batch):
    before = prom_counters(batch / "native-snapshots/before/gateway-metrics.txt")
    after = prom_counters(batch / "native-snapshots/after/gateway-metrics.txt")
    by_status, by_layer = Counter(), Counter()
    for (name, labels), value in after.items():
        delta = value - before.get((name, labels), 0)
        if delta < 0:
            raise ValueError(f"Counter decreased in {batch.name}: {name}{labels}")
        key = "cache_status" if name == "routecache_requests_total" else "layer"
        match = re.search(r'\b' + key + r'="([^"]+)"', labels)
        if match:
            (by_status if key == "cache_status" else by_layer)[match[1]] += delta
    return dict(by_status), dict(by_layer)


def interval_concurrency(intervals):
    if not intervals:
        return {"count": 0, "avg": None, "peak": None, "span_seconds": None, "start_span_seconds": None}
    starts = sorted(item[0] for item in intervals)
    ends = sorted(item[1] for item in intervals)
    active = peak = finish_index = 0
    for start in starts:
        while finish_index < len(ends) and ends[finish_index] <= start:
            active -= 1
            finish_index += 1
        active += 1
        peak = max(peak, active)
    span = ends[-1] - starts[0]
    return {"count": len(intervals), "avg": sum(end - start for start, end in intervals) / span if span else None,
        "peak": peak, "span_seconds": span / 1e9, "start_span_seconds": (starts[-1] - starts[0]) / 1e9}


def raw_summary(batch):
    path = batch / "artifacts/profile_export_raw.jsonl"
    if not path.is_file():
        return {"raw_available": False}
    counts, status_counts, samples = Counter(), Counter(), []
    sample_counts = Counter()
    ttft, content_tpot, multi_tpot, single_tpot = [], [], [], []
    intervals, monotonic_intervals = [], []
    worker_intervals = defaultdict(list)
    worker_requests = Counter()
    first_credit = last_credit = None
    unit_sum = 0
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip():
                continue
            record = json.loads(line)
            meta = record.get("metadata", {})
            if meta.get("benchmark_phase", "profiling") != "profiling":
                continue
            counts["records"] += 1
            worker = str(meta.get("worker_id", "unknown"))
            worker_requests[worker] += 1
            credit = meta.get("credit_issued_ns")
            if isinstance(credit, int):
                first_credit = min(first_credit, credit) if first_credit is not None else credit
                last_credit = max(last_credit, credit) if last_credit is not None else credit
            start, end = meta.get("request_start_ns"), meta.get("request_end_ns")
            if isinstance(start, int) and isinstance(end, int) and end > start:
                intervals.append((start, end))
                worker_intervals[worker].append((start, end))
            else:
                counts["invalid_metadata_intervals"] += 1
            raw_start = record.get("start_perf_ns")
            raw_ends = [response.get("perf_ns") for response in record.get("responses", [])
                        if isinstance(response.get("perf_ns"), int)]
            if isinstance(raw_start, int) and raw_ends and max(raw_ends) > raw_start:
                monotonic_intervals.append((raw_start, max(raw_ends)))
            status = record.get("status")
            status_counts[str(status)] += 1
            pieces, stamps, usage, done, finish_reasons = [], [], {}, False, []
            for response in record.get("responses", []):
                for packet in response.get("packets", []):
                    if packet.get("name") != "data":
                        continue
                    value = packet.get("value", "")
                    if value == "[DONE]":
                        done = True
                        continue
                    try:
                        payload = json.loads(value)
                    except (ValueError, TypeError):
                        counts["unparsed_data_packets"] += 1
                        continue
                    if isinstance(payload.get("usage"), dict):
                        usage = payload["usage"]
                    for choice in payload.get("choices", []):
                        content = choice.get("delta", {}).get("content")
                        if isinstance(content, str) and content:
                            pieces.append(content)
                            stamps.append(response.get("perf_ns"))
                        if choice.get("finish_reason"):
                            finish_reasons.append(choice["finish_reason"])
            good_http = isinstance(status, int) and 200 <= status < 300
            good = good_http and done and not record.get("error") and not meta.get("was_cancelled", False)
            counts["successful" if good else "failed"] += 1
            if good_http and not done:
                counts["missing_done"] += 1
            group = "single_content_event" if len(stamps) == 1 else "multiple_content_events" if len(stamps) > 1 else "no_content"
            if good:
                counts[group] += 1
            units = usage.get("completion_tokens")
            if good and isinstance(units, (int, float)):
                unit_sum += units
            else:
                counts["missing_success_usage"] += int(good)
            independent_ttft, independent_tpot = None, None
            if good and stamps and all(isinstance(s, (int, float)) for s in stamps):
                start = record.get("start_perf_ns")
                if isinstance(start, (int, float)):
                    independent_ttft = (stamps[0] - start) / 1e6
                    ttft.append(independent_ttft)
                if isinstance(units, (int, float)) and units > 1:
                    independent_tpot = (stamps[-1] - stamps[0]) / 1e6 / (units - 1)
                    content_tpot.append(independent_tpot)
                    (multi_tpot if len(stamps) > 1 else single_tpot).append(independent_tpot)
            sample_group = group if good else "failed"
            if sample_counts[sample_group] < (4 if good else 2):
                samples.append({"request_id": meta.get("x_request_id"), "status": status,
                    "success": good, "content_event_count": len(stamps), "sse_done": done,
                    "finish_reasons": finish_reasons, "usage": usage, "output": "".join(pieces),
                    "ttft_content_ms": independent_ttft, "tpot_content_ms_per_mock_unit": independent_tpot,
                    "request_messages": record.get("payload", {}).get("messages"),
                    "error": record.get("error")})
                sample_counts[sample_group] += 1
    (batch / "output-samples.json").write_text(json.dumps(samples, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    concurrency = interval_concurrency(intervals)
    monotonic = interval_concurrency(monotonic_intervals)
    workers = {worker: {"requests": worker_requests[worker], **interval_concurrency(values)}
               for worker, values in sorted(worker_intervals.items())}
    return {"raw_available": True, "raw_counts": dict(counts), "http_status_counts": dict(status_counts),
        "raw_metadata_concurrency_avg": concurrency["avg"], "raw_metadata_concurrency_peak": concurrency["peak"],
        "raw_metadata_interval_count": concurrency["count"], "raw_metadata_span_seconds": concurrency["span_seconds"],
        "request_start_span_seconds": concurrency["start_span_seconds"],
        "credit_issuance_span_seconds": (last_credit - first_credit) / 1e9 if first_credit is not None else None,
        "raw_monotonic_response_concurrency_avg": monotonic["avg"], "raw_monotonic_response_concurrency_peak": monotonic["peak"],
        "raw_worker_request_counts": dict(sorted(worker_requests.items())), "raw_worker_intervals": workers,
        "raw_successful": counts["successful"], "raw_failed": counts["failed"],
        "raw_total_output_units": unit_sum, "raw_content_ttft_p99_ms": percentile(ttft),
        "content_tpot_avg_ms": average(content_tpot), "content_tpot_p99_ms": percentile(content_tpot),
        "multi_content_tpot_avg_ms": average(multi_tpot), "multi_content_tpot_p99_ms": percentile(multi_tpot),
        "single_content_tpot_avg_ms": average(single_tpot),
        "multi_content_count": counts["multiple_content_events"], "single_content_count": counts["single_content_event"]}


def summarize(batch, concurrency, arm):
    export = read_json(batch / "artifacts/profile_export_aiperf.json")
    window = read_json(batch / "window.json")
    row = {"concurrency": concurrency, "arm": arm, "state": "exported" if export else "not_run_or_no_export",
        "aiperf_version": export.get("aiperf_version"), "aiperf_is_complete": export.get("is_complete"),
        "successful": metric(export, "request_count"), "completed": metric(export, "completed_request_count"),
        "error_rate_percent": metric(export, "request_error_rate"),
        "ttft_p99_ms": metric(export, "time_to_first_token", "p99"),
        "ttft_avg_ms": metric(export, "time_to_first_token"),
        "tpot_avg_ms": metric(export, "inter_token_latency"),
        "tpot_p99_ms": metric(export, "inter_token_latency", "p99"),
        "request_latency_p99_ms": metric(export, "request_latency", "p99"),
        "output_units_per_second": metric(export, "output_token_throughput"),
        "total_output_units": metric(export, "total_output_tokens") if metric(export, "total_output_tokens") is not None else metric(export, "total_osl"),
        "output_units_avg": metric(export, "output_sequence_length"),
        "request_throughput_rps": metric(export, "request_throughput"),
        "observed_concurrency_avg": metric(export, "effective_concurrency"),
        "observed_concurrency_max": metric(export, "effective_concurrency", "max"),
        "benchmark_duration_seconds": metric(export, "benchmark_duration"),
        "requested_duration_seconds": window.get("seconds", 60),
        "aiperf_error_summary": export.get("error_summary", []), "controller_window": window}
    if batch.is_dir():
        if window.get("state") in ("complete", "failed"):
            row.update(raw_summary(batch))
        elif window.get("state") in ("preparing", "running"):
            row["state"] = window["state"]
        row["cache_status_counts"], row["cache_layer_hits"] = cache_delta(batch)
        if row.get("raw_available"):
            row["successful"], row["failed"] = row["raw_successful"], row["raw_failed"]
            if row["total_output_units"] is not None:
                row["raw_minus_native_output_units"] = row["raw_total_output_units"] - row["total_output_units"]
        if (export.get("is_complete") is False or window.get("failure") or window.get("error")
                or window.get("state") == "failed" or window.get("exit_code", 0) != 0
                or window.get("owned_children_still_alive")):
            row["state"] = "incomplete"
        row["native_duration_below_target"] = (row["benchmark_duration_seconds"] < row["requested_duration_seconds"]
                                               if row["benchmark_duration_seconds"] is not None else None)
        row["duration_boundary_tolerance_seconds"] = .25
        row["native_duration_materially_below_target"] = (row["benchmark_duration_seconds"] < row["requested_duration_seconds"] - .25
                                                          if row["benchmark_duration_seconds"] is not None else None)
        if row["state"] == "exported" and row["native_duration_materially_below_target"]:
            row["state"] = "short_window"
    return row


def fmt(value, places=2):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return str(value)
    return f"{value:.{places}f}" if isinstance(value, (int, float)) else str(value)


def main():
    rows = [summarize(ROOT / f"batches/c{c:04d}-{arm}", c, arm) for c in CONCURRENCIES for arm in ("baseline", "l3")]
    (ROOT / "summary.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fields = [key for key in rows[0] if key not in ("controller_window",)]
    for row in rows:
        fields.extend(key for key in row if key not in fields and key != "controller_window")
    with (ROOT / "results.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value for key, value in row.items()})
    finished = sum(row["state"] == "exported" and row.get("aiperf_is_complete") is not False for row in rows)
    zero_error = sum(row["state"] == "exported" and row.get("aiperf_is_complete") is not False and row.get("failed") == 0 for row in rows)
    error_cases = [f"c{row['concurrency']:04d}-{row['arm']}：成功 {row.get('successful')}、失败 {row.get('failed')}" for row in rows if row.get("failed", 0)]
    lines = ["# AIPerf 基线 / L3 并发测试", "", f"完成导出且通过时长核对的组数为 {finished}/24，其中零请求错误 {zero_error}/24。" + ("请求错误保留：" + "；".join(error_cases) + "。" if error_cases else "") + "下表仅使用本轮规范 batches 目录中的 AIPerf 导出，缺测显示 —。", "",
        "24 个配置档位完成测试并不表示所有档位都达到了同数目的成功 HTTP 重叠并发。4096 L3 的单调响应观测区间峰值为 3653，低于配置的 4096；连接失败且没有响应的区间不会进入该观测列。原生/元数据记录区间另含连接处理，应与响应观测分别阅读。完整 4096 成功 HTTP 重叠并发尚未证明，该档未通过完整并发验收；本轮保留这一负面结果。", "",
        "基线为直接请求 Mock；L3 为启用 L1/L2/L3 的完整 Gateway，包含真实 CPU embedding/reranker 与 Qdrant。每组目标发压 60 秒，仅 Mock max-inflight、Gateway 每实例并发和队列容量跟随该组并发；具体参数与输入绑定见 protocol.json、各组 native/ready.json 和配置快照。", "",
        "Mock KV 指标池仍为 65536，每个在途请求计 512，指标约在 128 个请求时饱和；这不代表实际容量也扩展或限制在 128。本轮已检查的 c0008-l3 启动配置为 strategy=weighted_cost、capacity=off、overload_enabled=false，该 KV 指标未形成硬准入限制。AIPerf 在 Windows 的 HTTP 连接限制为每个 worker 384，实际达到的并发须以下方独立区间扫描与 worker 统计为准。", "",
        "本轮测试已封存且经 native ASSETS 哈希校验的二进制：Gateway SHA-256 `094c3676580a3a2ee54f7fcfc2bf19b0e0ba5be03589e9921d793ae0f4697381`；Mock SHA-256 `9ae942ffad5c35d32fde7824b6c379d620fa81cbf55a8da7135c5845134ce1b7`。结果只对应这些受测二进制，不能归属于当前包含未提交改动的仓库最新源码。", "",
        "数据集为同一 14400 条、名义上等量算术/语义提示词的固定 random_pool。该池会循环复用，不能将算术池或所谓 NEW 全部视作每次唯一的新请求；高并发及较长时间会改变重复暴露和缓存状态。续跑配置与哈希绑定见 protocol-continuation.json、protocol-final.json、protocol-record-limit.json，续跑依赖栈分别保留于 native-stack-continuation、native-stack-final、native-stack-recordlimit。", "",
        "|并发|路径|成功 / 失败|TTFT P99 ms|TPOT 均值 / P99 ms|输出工作单位/s|输出总单位|AIPerf 记录区间平均 / 峰值|", "|---:|:---|---:|---:|---:|---:|---:|---:|"]
    for row in rows:
        lines.append(f"|{row['concurrency']}|{row['arm']}|{fmt(row.get('successful'),0)} / {fmt(row.get('failed'),0)}|{fmt(row['ttft_p99_ms'])}|{fmt(row['tpot_avg_ms'])} / {fmt(row['tpot_p99_ms'])}|{fmt(row['output_units_per_second'])}|{fmt(row['total_output_units'],0)}|{fmt(row['observed_concurrency_avg'])} / {fmt(row['observed_concurrency_max'],0)}|")
    lines += ["", "## 同并发两臂诊断变化", "", "正值表示 L3 路径相比基线的聚合延迟降低，或客户端输出交付吞吐提升；失败和未完成组不作有效收益结论。两臂采用同一输入池，但完成请求数量、池重复暴露和缓存状态可以不同，并非逐请求严格匹配的人群。此处仅比较同并发两条完整路径的诊断结果，不能据此归因于孤立的 L3 因果效果。", "",
        "|并发|TTFT P99 降低|TPOT P99 降低|输出吞吐提升|", "|---:|---:|---:|---:|"]
    for baseline, l3 in zip(rows[::2], rows[1::2]):
        valid = all(r["state"] == "exported" and r.get("aiperf_is_complete") is not False and r.get("failed") == 0 for r in (baseline, l3))
        changes = []
        for key, direction in (("ttft_p99_ms", -1), ("tpot_p99_ms", -1), ("output_units_per_second", 1)):
            a, b = baseline.get(key), l3.get(key)
            changes.append(fmt(direction * (b / a - 1) * 100) + "%" if valid and isinstance(a, (int, float)) and a > 0 and isinstance(b, (int, float)) else "—")
        lines.append(f"|{baseline['concurrency']}|" + "|".join(changes) + "|")
    lines += ["", "## 原生请求错误核对", "", "逐组读取 AIPerf error_summary；客户端非零退出、短窗口和宿主下限停止仍在保留尝试中单独列出。", "",
        "|并发|路径|原生错误数|类型 / 底层原因 / 次数|", "|---:|:---|---:|:---|"]
    for row in rows:
        summaries, count = [], 0
        for error in row.get("aiperf_error_summary", []):
            details = error.get("error_details", {})
            number = error.get("count", 0)
            count += number
            cause = details.get("cause", "")
            code = re.search(r'\b(10061|10048)\b', cause)
            chain = details.get("cause_chain", [])
            label = " → ".join(chain) if chain else details.get("type", "unknown")
            summaries.append(f"{label}{' (' + code.group(1) + ')' if code else ''} × {number}")
        lines.append(f"|{row['concurrency']}|{row['arm']}|{count if row['aiperf_version'] else '—'}|{'；'.join(summaries) if summaries else '—'}|")
    if any(row["concurrency"] == 4096 and row["arm"] == "l3" and row.get("failed", 0) for row in rows):
        lines += ["", "4096 L3 本轮保留 5151 次连接建立失败：5150 次 ClientConnectorError / ConnectionRefusedError (10061)，1 次 ClientConnectorError / OSError (10048)。该组成功请求 353749，总请求 358900，原生错误率约 1.435219%。Gateway 进程覆盖完整发压阶段，发压在 10:59:42 左右结束后于 11:02 左右正常退出（退出码 0）；连接失败的具体来源尚未定位。本轮保留实际错误结果，不重跑筛选零错误成绩，且该组不提供有效收益比例。"]
    lines += ["", "## 输出与 TPOT 核对", "",
        "主表 TPOT 为本机 AIPerf 0.13 的 inter_token_latency，使用首末非空正文时间差除以服务端 usage 输出单位数−1。AIPerf 分位数沿用其原生线性插值。其原生时序指标可能包含已有可用时序的失败请求，主表同时列出失败数；下表从 raw SSE 只选 HTTP 成功、包含 [DONE] 且未取消的请求独立计算，P99 使用最近秩。单正文事件可能来自缓存回放，不能将零交付间隔解释为生成加速；多正文事件也不等于已证明 MISS。", "",
        "Mock usage 的 token 是模拟输出工作单位，TPOT 单位为 ms/Mock 输出工作单位，吞吐为 Mock 输出工作单位/s，均不能作为真实模型 token 性能。输出吞吐与输出总量统计客户端交付的服务端 usage 单位，包含缓存回放，并非后端实际新生成的工作单位或 token 总量；回放的 TPOT 和交付吞吐不能证明 decode 加速。完整 SSE、usage 和请求保留在各组 artifacts/profile_export_raw.jsonl；各组 output-samples.json 保存最多每类 4 条完整输出及错误样本。", "",
        "|并发|路径|单 / 多正文事件成功数|成功请求 TTFT P99 ms|成功请求 TPOT P99 ms|多正文事件 TPOT P99 ms|Gateway 缓存状态计数|真实命中层计数|", "|---:|:---|---:|---:|---:|---:|:---|:---|"]
    for row in rows:
        lines.append(f"|{row['concurrency']}|{row['arm']}|{fmt(row.get('single_content_count'),0)} / {fmt(row.get('multi_content_count'),0)}|{fmt(row.get('raw_content_ttft_p99_ms'))}|{fmt(row.get('content_tpot_p99_ms'))}|{fmt(row.get('multi_content_tpot_p99_ms'))}|{json.dumps(row.get('cache_status_counts',{}),ensure_ascii=False)}|{json.dumps(row.get('cache_layer_hits',{}),ensure_ascii=False)}|")
    lines += ["", "Gateway 计数来自测量前后 Prometheus 累积计数之差，排除四条 source priming；它们是服务端口径，不强行与 AIPerf 客户端完成数等同。高并发若实测平均并发低于配置值，应同时参考客户端吞吐、错误与资源日志。每档仅一轮，未覆盖重复试验方差或长时间稳定性。", "",
        "## 并发与输出总量独立核对", "",
        "元数据并发使用 raw 中 request_start_ns..request_end_ns 的半开区间扫描，结束事件先于同一时刻开始事件。单调时钟列使用 start_perf_ns..最后响应 perf_ns，为客户端已见响应区间并发；缺失响应请求不会计入该列。记录区间可与后一请求有短暂重叠：例如 c0004-l3 原生/元数据峰值 5，单调响应区间峰值 4；c0016-l3 分别为 17 和 16。这可能来自记录边界或响应后处理，不能仅凭该差异断言服务端实际超发。每个 worker 的请求数及独立峰值保存在 summary.json / results.csv 的 raw_worker_intervals。输出差额为 raw 完整成功请求的 usage 总和减 AIPerf 原生总量；有失败时过滤口径可能不同。", "",
        "|并发|路径|元数据平均 / 峰值|单调响应区间峰值|有请求 worker 数|raw−native 输出总量|", "|---:|:---|---:|---:|---:|---:|"]
    for row in rows:
        lines.append(f"|{row['concurrency']}|{row['arm']}|{fmt(row.get('raw_metadata_concurrency_avg'))} / {fmt(row.get('raw_metadata_concurrency_peak'),0)}|{fmt(row.get('raw_monotonic_response_concurrency_peak'),0)}|{len(row.get('raw_worker_request_counts',{})) if row.get('raw_available') else '—'}|{fmt(row.get('raw_minus_native_output_units'),0)}|")
    lines += ["", "## 测量时长核对", "",
        "原生 benchmark_duration 包含首请求至末响应的完成窗口；请求启动跨度与 credit 发放跨度分别由 raw 元数据重算，末次启动或发放通常早于 60 秒，因此不能把这两列直接等同于配置定时器。原生时长的精确数值全部列出；明显不足目标的组标记 short_window，检查时保留 0.25 秒的定时边界容差，该容差不代表补足了实际发压时间。短窗口不计入有效组数或配对收益；仍保留请求成绩且不把时长不足记为请求失败。客户端非零退出独立判为失败，即使原生 is_complete=true 也不作有效收益结论。", "",
        "|并发|路径|状态|目标 s|原生完成窗口 s|请求启动跨度 s|credit 发放跨度 s|", "|---:|:---|:---|---:|---:|---:|---:|"]
    for row in rows:
        lines.append(f"|{row['concurrency']}|{row['arm']}|{row['state']}|{fmt(row['requested_duration_seconds'],3)}|{fmt(row['benchmark_duration_seconds'],6)}|{fmt(row.get('request_start_span_seconds'),6)}|{fmt(row.get('credit_issuance_span_seconds'),6)}|")
    continuation = read_json(ROOT / "protocol-continuation.json")
    if continuation:
        lines += ["", "## 排除的短窗口尝试与续跑", "",
            "首次参数 --conversation-num 14400 同时设置了 profiling.sessions=14400，以下两次尝试在到达 14400 个 session 时提前结束，未构成 60 秒结果。其原始记录完整保存在 attempts，未计入规范 24 组，也未计为请求失败。随后仅将该参数替换为 --num-dataset-entries 14400，取消 session 上限并保持输入池不变；前 17 个有效组保留，余下 7 组按 protocol-continuation.json 续跑。", "",
            "|保留尝试|完成请求|原生完成窗口 s|原生请求错误率 %|", "|:---|---:|---:|---:|"]
        for relative in continuation.get("retained_attempts", []):
            attempt = read_json(ROOT / relative / "artifacts/profile_export_aiperf.json")
            lines.append(f"|{relative}|{fmt(metric(attempt,'completed_request_count'),0)}|{fmt(metric(attempt,'benchmark_duration'),9)}|{fmt(metric(attempt,'request_error_rate'),3)}|")
    final_protocol = read_json(ROOT / "protocol-final.json")
    if final_protocol:
        relative = final_protocol.get("retained_export_failure", "attempts/c0512-l3-heartbeat")
        attempt = read_json(ROOT / relative / "artifacts/profile_export_aiperf.json")
        attempt_window = read_json(ROOT / relative / "window.json")
        lines += ["", "## 排除的客户端导出失败尝试", "",
            "随后一次 c0512-l3 虽完成请求且没有原生请求错误，AIPerf 却在 raw 导出期间以 RequiredServiceReaped 非零退出。日志显示 record processor 已完成或被终止，约 20 秒的导出期间触发失联 watchdog；它作为客户端导出失败独立保留于下列 attempts 路径，不归入两次 session 上限短窗口，不计入规范 24 组或配对收益，也不把它改记成请求错误。", "",
            "|保留尝试|完成请求|原生完成窗口 s|原生请求错误率 %|客户端退出码|", "|:---|---:|---:|---:|---:|",
            f"|{relative}|{fmt(metric(attempt,'completed_request_count'),0)}|{fmt(metric(attempt,'benchmark_duration'),9)}|{fmt(metric(attempt,'request_error_rate'),3)}|{attempt_window.get('exit_code','—')}|", "",
            "第三阶段剩余 7 组客户端配置将 heartbeat missed threshold 设为 24、interval 设为 5 秒，基础阈值为 120 秒，失联判定另有两个 tick；此环境设置作用于整个客户端进程，并非只作用于导出。请求上限为 2000000、单组证据上限为 4 GiB。该阶段保留原先 17 个有效组，固定 60 秒配置、输入池、服务端容量/延迟、priming 和 usage 口径保持一致；配置及哈希见 protocol-final.json，后续 4096 两臂的客户端回调修正见下一节。"]
    record_protocol = read_json(ROOT / "protocol-record-limit.json")
    if record_protocol:
        memory_path = record_protocol.get("retained_memory_failure", "attempts/c4096-l3-memory")
        superseded_path = record_protocol.get("retained_superseded_baseline", "attempts/c4096-baseline-unbounded")
        superseded = read_json(ROOT / superseded_path / "artifacts/profile_export_aiperf.json")
        lines += ["", "## 4096 客户端回调限制与保留尝试", "",
            f"{memory_path} 在约 56.46 秒 profiling 时触发控制器的宿主可用内存 4 GiB 下限：当时宿主可用约 3.916 GiB，登记进程 RSS 合计约 14.39 GiB，其中客户端组约 10.024 GiB、Gateway 约 2.348 GiB。RSS 含共享页，合计数不能当作独占物理内存总量。控制器保留部分证据并停止该次尝试，未形成原生统计；这既不是完成的请求成绩，也不能证明后端 OOM 或后端容量失败。", "",
            f"{superseded_path} 是已成功完成的旧 4096 基线（{fmt(metric(superseded,'completed_request_count'),0)} 个完成请求，原生完成窗口 {fmt(metric(superseded,'benchmark_duration'),9)} 秒，错误率 {fmt(metric(superseded,'request_error_rate'),3)}%），为使同一 4096 对照的客户端设置一致而被替代；它作为有效但被替代的尝试保留，不记为失败。", "",
            "最终保留前 22 个有效组，将 4096 两臂统一设置 AIPERF_ZMQ_PULL_MAX_CONCURRENCY=1024 后重跑；默认值为 100000。此开关只限制并行执行的已解析 record callback，已安装 ZMQ 的 HWM 仍为 0/无限，不能据此声称序列化消息队列或整条采集链的内存已有上界。两臂仍采用 4096 个闭环请求并发、60 秒、16 个 worker、4 个 record processor 和 raw 导出；输入池、模型、Mock/Gateway 参数、priming、4 GiB 宿主下限及超时配置沿用前一阶段，来源见 protocol-record-limit.json。", "",
            "跨并发档位的客户端设置存在差异，尤其 4096 两臂的 callback 上限为 1024、其余档位为默认值；同一 4096 对照的两臂设置一致。结果用于完整路径诊断，不能将跨档差异解释为独立的 L3 因果收益或统一客户端配置下的容量曲线。保留的负面尝试共两次 session 短窗口、一次客户端导出失败、一次宿主内存下限停止；被替代的有效基线另列，不混入失败数。"]
    lines += ["",
        "指标定义参见 [NVIDIA AIPerf Metrics Reference](https://docs.nvidia.com/aiperf/reference/ai-perf-metrics-reference)。", ""]
    (ROOT / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"exported": finished, "rows": len(rows), "report": str(ROOT / "REPORT.md")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
