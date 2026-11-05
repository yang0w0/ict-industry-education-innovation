#!/usr/bin/env python3
"""Audit fixed-arrival controls without declaring quantile differences causal."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import analyze_baseline_ledger as ledger


def client_phase_windows(row):
    flags = ["request_prep_observed", "request_written_observed", "first_response_byte_observed", "response_headers_available_observed", "first_content_observed"]
    if any(row.get(key) != "true" for key in flags):
        return "missing", None
    if any(ledger.num(row, key) != 1 for key in ["request_write_events", "first_response_byte_events"]):
        return "multiple_events", None
    names = ["request_prep_elapsed_ns", "request_written_elapsed_ns", "first_response_byte_elapsed_ns", "response_headers_available_elapsed_ns", "first_content_elapsed_ns"]
    points = [ledger.num(row, name) for name in names]
    if any(point is None for point in points):
        return "missing", None
    if any(right < left for left, right in zip([0]+points, points)):
        return "event_order_not_applicable", None
    phases = ["request_prep", "prep_to_written", "written_to_first_byte", "first_byte_to_headers", "headers_to_content"]
    return "valid", {name: (right-left)/1e6 for name, left, right in zip(phases, [0]+points[:-1], points)}


def request_rows(folder, ports):
    with (folder / "measured/requests.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    found = {}
    for row in rows:
        if row.get("warmup") == "true" or row.get("request_state") == "outside_send_window":
            continue
        index = int(row.get("trace_index") or row["index"])
        if index in found:
            raise ValueError(f"duplicate trace index {index}: {folder.name}")
        node = row.get("backend_id", "")
        if not node:
            node = next((f"node-{i+1}" for i, port in enumerate(ports) if f":{port}" in row.get("target_url", "")), "")
        row["_node"] = node
        row["_speed"] = "fast" if node in ledger.FAST else "slow" if node in ledger.SLOW else "unknown"
        found[index] = row
    return found


def analyze(out):
    data = json.loads((out / "results.json").read_text(encoding="utf-8"))
    runs, protocol = data["runs"], data["protocol"]
    comparisons, audits = [], []
    loaded = {}
    classes_by_rate = {}
    for run in runs:
        rows = request_rows(out / run["folder"], run["ports"])
        loaded[(run["rate"], run["round"], run["arm"])] = rows
        strata = Counter()
        if run["rate"] not in classes_by_rate:
            classes_by_rate[run["rate"]] = ledger.load_trace_class(out / f"trace-{run['rate']:g}.jsonl")
        classes = classes_by_rate[run["rate"]]
        for index, row in rows.items():
            strata[(classes.get(index, "unknown"), row["_speed"])] += 1
        summary = run["summary"]
        output_mock_tpot = {}
        for units in sorted({row.get("max_tokens") for row in rows.values() if row.get("max_tokens")}, key=int):
            values = [ledger.num(row, "mock_decode_valid_ms_per_work_unit") for row in rows.values()
                if row.get("max_tokens") == units and ledger.entered_decode(row)]
            output_mock_tpot[units] = ledger.quantiles([value for value in values if value is not None])
        gateway_logs = ledger.load_log(out / run["folder"] / "gateway.log") if (out / run["folder"] / "gateway.log").exists() else {}
        queue_fractions = []
        status_counts = Counter(row.get("status_code", "") for row in rows.values())
        status_state_counts = Counter((row.get("status_code", ""), row.get("request_state", "")) for row in rows.values())
        failed_queue_waits = []
        for row in rows.values():
            if row.get("status_code") == "200" and row.get("request_state") == "completed":
                continue
            log = gateway_logs.get(row.get("request_id"))
            if log and "queue_wait" in log["segments"]:
                failed_queue_waits.append(log["segments"]["queue_wait"])
        usable = sorted(((ledger.client_ttft(row), row) for row in rows.values()
            if row.get("status_code") == "200" and row.get("request_state") == "completed" and ledger.client_ttft(row) is not None), key=lambda item: item[0])
        tail_n = max(1, (len(usable) + 99) // 100)
        for ttft, row in usable[-tail_n:]:
            log = gateway_logs.get(row.get("request_id"))
            if log and ttft > 0:
                queue_fractions.append(log["segments"].get("queue_wait", 0) / ttft)
        ttft_pairs = [ledger.paired_ttft_window(row, gateway_logs.get(row.get("request_id"))) for _, row in usable]
        tail_pairs = [ledger.paired_ttft_window(row, gateway_logs.get(row.get("request_id"))) for _, row in usable[-tail_n:]]
        ttft_pairs = [pair for pair in ttft_pairs if pair is not None]
        tail_pairs = [pair for pair in tail_pairs if pair is not None]
        client_windows = [client_phase_windows(row) for _, row in usable]
        tail_windows = [client_phase_windows(row) for _, row in usable[-tail_n:]]
        valid_windows = [parts for state, parts in client_windows if state == "valid"]
        valid_tail = [parts for state, parts in tail_windows if state == "valid"]
        phase_names = ["request_prep", "prep_to_written", "written_to_first_byte", "first_byte_to_headers", "headers_to_content"]
        audits.append(dict(arm=run["arm"], round=run["round"], rate=run["rate"],
            trace_sha256=run["trace_sha256"], audit=summary["audit"],
            input_speed_strata={f"{key[0]}/{key[1]}": value for key, value in strata.items()},
            ttft_p99_ms=summary["ttft"]["cold"]["p99"],
            ttft_with_timeouts_p99_ms=summary["ttft"]["cold"]["p99_with_timeouts_at_deadline"],
            dispatch_lag_p99_ms=summary["dispatch_lag_ms"]["p99"],
            queue_wait_tail_mean_ms=summary["ttft_ledger"]["cold"]["mean_ms"]["queue_wait"],
            queue_wait_seen=summary["ttft_ledger"]["cold"]["observed"]["queue_wait"],
            queue_tail_fraction_mean=sum(queue_fractions)/len(queue_fractions) if queue_fractions else None,
            queue_tail_pair_n=len(queue_fractions),
            slot_occupancy_mean=summary["load"].get("cluster_rho", {}).get("mean"),
            status_counts=dict(status_counts),
            visible_application_retry_n=sum(ledger.is_retry(row, gateway_logs.get(row.get("request_id"))) for row in rows.values()),
            queue_redispatch_n=sum((gateway_logs.get(row.get("request_id")) or {}).get("redispatch", 0) > 0 for row in rows.values()),
            by_output_mock_tpot=output_mock_tpot,
            client_handler_ttft_gap_ms=ledger.quantiles([pair["signed_delta_ms"] for pair in ttft_pairs]),
            client_tail_handler_gap_mean_ms=sum(pair["signed_delta_ms"] for pair in tail_pairs)/len(tail_pairs) if tail_pairs else None,
            client_tail_handler_gap_pair_n=len(tail_pairs),
            client_phase_qualification=dict(Counter(state for state, _ in client_windows)),
            client_phases_ms={name: ledger.quantiles([parts[name] for parts in valid_windows]) for name in phase_names},
            client_tail_phases_mean_ms={name: sum(parts[name] for parts in valid_tail)/len(valid_tail) if valid_tail else None for name in phase_names},
            client_tail_phase_pair_n=len(valid_tail),
            ingress_ms={key: ledger.quantiles([gateway_logs[row["request_id"]][key]/1e6 for row in rows.values()
                if row.get("request_id") in gateway_logs and gateway_logs[row["request_id"]].get(key) is not None])
                for key in ["gateway_accept_to_active_ns", "gateway_active_to_handler_ns"]},
            status_state_counts={f"{status}/{state}": count for (status, state), count in status_state_counts.items()},
            failed_queue_wait_ms=ledger.quantiles(failed_queue_waits),
            errors=summary["rates"]["error_rate"], timeouts=summary["rates"]["timeout_rate"]))
    for number in sorted({run["round"] for run in runs}):
        for rate in protocol["rates"]:
            group = {run["arm"]: run for run in runs if run["round"] == number and run["rate"] == rate}
            for left, right in [("direct_rr", "gateway_rr"), ("gateway_rr", "gateway_first")]:
                if left not in group or right not in group:
                    continue
                a, b = group[left], group[right]
                ar, br = loaded[(rate, number, left)], loaded[(rate, number, right)]
                indices = ar.keys() & br.keys()
                known = [i for i in indices if ar[i]["_speed"] != "unknown" and br[i]["_speed"] != "unknown"]
                speed_match = sum(ar[i]["_speed"] == br[i]["_speed"] for i in known) / len(known) if known else None
                ap, bp = a["summary"]["ttft"]["cold"]["p99"], b["summary"]["ttft"]["cold"]["p99"]
                at, bt = a["summary"]["tpot"]["cold"]["p99"], b["summary"]["tpot"]["cold"]["p99"]
                comparisons.append(dict(round=number, rate=rate, left=left, right=right,
                    same_trace=a["trace_sha256"] == b["trace_sha256"], paired_trace_n=len(indices),
                    known_speed_pairs=len(known), speed_match=speed_match,
                    observed_ttft_p99_reduction=1-bp/ap if ap and bp else None,
                    observed_tpot_p99_reduction=1-bt/at if at and bt else None,
                    pure_forwarding_attribution=False))
    lines = ["# 开环对照归因复核", "", "比较的是各组实际表现；P99 的差或相对变化不是某阶段的因果耗时。当前报告独立于原固定全冷基线。", "",
        "| 轮 | 对照 | 同轨迹 | 配对请求数 | 实际快慢类别一致率 | TTFT P99 相对下降 | 客户端 TPOT P99 相对下降 |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: |"]
    for c in comparisons:
        lines.append(f"| {c['round']} | {c['left']} → {c['right']} | {c['same_trace']} | {c['paired_trace_n']} | {ledger.pct(c['speed_match'])} | {ledger.pct(c['observed_ttft_p99_reduction'])} | {ledger.pct(c['observed_tpot_p99_reduction'])} |")
    lines += ["", "## 有效性与限制", "",
        "- 每轮分开报告，不把三轮样本混合后重算 P99；负提升如实保留。",
        "- 同一请求、同一计划到达并不保证实际后端落点或并发时序相同。落点类别不一致时，直连与网关轮询差异尤其不能解释为纯转发开销。",
        "- 原轨迹输入长短交替，可能与静态轮询位置相关；逐输入档/快慢节点的交叉计数见 attribution-audit.json。此矩阵不单独证明普适路由收益。",
        "- 直连缺少 request ID 回传，不能与 Mock 阶段日志逐请求连接；CSV 同行的完整 decode 诊断仍保留。",
        "- 每 arm 的错误、超时、缺 TTFT、输出不足、日志配对覆盖和派发滞后必须与分位数一起看。",
        "- status=0 是客户端传输失败，不能算 HTTP 容量拒绝；503 不自动算超时。失败请求的网关排队分布在 audit JSON 单列。",
        "- 应用层可见重试与队列选点复检分列；旧summary.retry_rate曾混入复检，不能解读为HTTP重试率。客户端Do计数也不证明底层transport发送次数。",
        "- 同请求的客户端TTFT减网关first_visible_ttft只是两个本地耗时窗口的差，涵盖客户端/网络/入口与返回路径未定位区间，不能归给Mock或直接算成纯网关开销。",
        "- 保持冻结物理参数；不以调整 Mock 延迟或删去失败的方式宣称 50/30 达标。", "",
        "| 轮/arm/RPS | 身份/数量审计 | 错误率 | 超时率 | 派发滞后 P99 ms | 网关 queue_wait 尾部均值 ms |",
        "| --- | --- | ---: | ---: | ---: | ---: |"]
    for a in audits:
        lines.append(f"| {a['round']}/{a['arm']}/{a['rate']:g} | {a['audit']['identity_valid']} | {ledger.pct(a['errors'])} | {ledger.pct(a['timeouts'])} | {ledger.f(a['dispatch_lag_p99_ms'])} | {ledger.f(a['queue_wait_tail_mean_ms'])} |")
    lines += ["", "## 客户端与网关窗口缺口", "", "以下均为逐请求先配对相减；不是两个分位数相减。负值保留，缺失不填零。", "",
        "| arm/RPS | 全体配对n | 窗口差P99 ms | 客户端最慢1%内差值均值 ms | 尾部配对n |", "| --- | ---: | ---: | ---: | ---: |"]
    for a in audits:
        lines.append(f"| {a['arm']}/{a['rate']:g} | {a['client_handler_ttft_gap_ms']['n']} | {ledger.f(a['client_handler_ttft_gap_ms']['p99'])} | {ledger.f(a['client_tail_handler_gap_mean_ms'])} | {a['client_tail_handler_gap_pair_n']} |")
    lines += ["", "## 客户端本地闭合窗口", "", "只对事件观测完整、单次回调且顺序适用的成功请求分账。各段P99不能相加；同请求五段之和才等于该请求TTFT。旧CSV保持缺测，不补零。", "",
        "| arm/RPS | 完整窗口n | 缺测/多事件/顺序不适用 | 尾部完整窗口n | prep均值 | 写出前均值 | 写出至首字节均值 | 首字节至头可用均值 | 头可用至正文均值 |",
        "| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for a in audits:
        q = a["client_phase_qualification"]
        p = a["client_tail_phases_mean_ms"]
        values = " | ".join(ledger.f(p[name]) for name in ["request_prep", "prep_to_written", "written_to_first_byte", "first_byte_to_headers", "headers_to_content"])
        lines.append(f"| {a['arm']}/{a['rate']:g} | {q.get('valid',0)} | {q.get('missing',0)}/{q.get('multiple_events',0)}/{q.get('event_order_not_applicable',0)} | {a['client_tail_phase_pair_n']} | {values} |")
    if protocol["stage"] in {"gradient", "queue-budget"}:
        lines += ["", "## 网关排队验证条件", "", "在各请求内先计算 queue_wait/客户端TTFT，再对最慢1%的成功请求求均值。该比例是尾部请求内部构成，不是阶段均值除以P99，也不是优化收益承诺。", "",
            "| RPS | 集群槽占比均值 | 尾部请求排队比例均值 | 尾部配对数 | 错误率 |", "| ---: | ---: | ---: | ---: | ---: |"]
        for a in audits:
            lines.append(f"| {a['rate']:g} | {ledger.pct(a['slot_occupancy_mean'])} | {ledger.pct(a['queue_tail_fraction_mean'])} | {a['queue_tail_pair_n']} | {ledger.pct(a['errors'])} |")
        eligible = [a for a in audits if a['queue_tail_fraction_mean'] is not None and a['queue_tail_fraction_mean'] >= .2]
        lines += ["", f"首个已测满足20%诊断阈值的RPS：{min(a['rate'] for a in eligible):g}；这不是精确拐点，须结合拒绝率判断是否具备可接受的调度验证条件。" if eligible else "本次已测档位均未达到成功请求尾部20%诊断阈值：调度类杠杆暂不具备所约定的验证条件。该门槛不覆盖排队后拒绝的请求；若出现排队拒绝，仍是待验证的调度/准入空间，不能说网关排队无关。"]
    if protocol["stage"] in {"pools", "pools-shared"}:
        lines += ["", "## 按输出预算分报", "", "Mock 8 单位聚合首块导致客户端 TPOT 与完整 decode 窗口尤其在短输出上不同。下表保留两种口径，仅在同一输出档内比较。", "",
            "| arm | 输出预算 | n | TTFT P99 ms | 客户端 TPOT P99 ms | Mock TPOT P99 ms/工作单位 |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
        for run, audit in zip(runs, audits):
            for units, stats in run["summary"]["by_output"].items():
                lines.append(f"| {run['arm']} | {units} | {stats['n']} | {ledger.f(stats['ttft']['p99'])} | {ledger.f(stats['tpot']['p99'],3)} | {ledger.f(audit['by_output_mock_tpot'][units]['p99'],3)} |")
    (out / "ATTRIBUTION.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    (out / "attribution-audit.json").write_text(json.dumps(dict(comparisons=comparisons, runs=audits), ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(dict(runs=len(runs), comparisons=comparisons), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    analyze(parser.parse_args().directory.resolve())
