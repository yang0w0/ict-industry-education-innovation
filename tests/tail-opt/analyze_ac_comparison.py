#!/usr/bin/env python3
"""Read-only A/C audit and report for a frozen direct-versus-gateway comparison.

The script never re-runs anything and never rewrites the evidence: it reads the
protocol, the client CSV, the loadgen summary and the per-round summary that
`run_attribution.py` produced, and recomputes the per-round audit from them.

Quantiles use the repository-wide nearest-rank convention
(`ceil(p * n)`, 1-indexed).  Percentiles of **different populations are never
subtracted**: the report shows each population's own quantile and states the
sample count next to it.

Units: TTFT is milliseconds to the first non-empty content.  TPOT is
milliseconds **per Mock output work unit** (the same-request first-to-last
content window divided by `completion_tokens - 1`).  A Mock work unit is not a
tokenizer token; see docs/interfaces/mock-backend.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

# Direct (A) and optimised gateway (C) arms.
ARM_A = "direct_rr"
ARM_C = "gateway_delivery"

# Transport error classification.  The text is the client-side Go error; the
# categories are kept separate so an unknown transport failure never hides
# inside a known one.
ERROR_CLASSES = [
    ("connection_refused", ["connection refused", "actively refused", "no connection could be made"]),
    ("connection_reset", ["connection reset", "reset by peer", "broken pipe", "wsarecv", "forcibly closed"]),
    ("eof", ["eof", "unexpected end of"]),
    ("timeout", ["timeout", "deadline exceeded", "timed out", "context canceled"]),
    ("dns", ["no such host", "name resolution"]),
]


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def nearest_rank(values: list[float], p: float):
    """Repository-wide quantile convention: nearest rank, no interpolation."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(0, min(len(ordered) - 1, math.ceil(p * len(ordered)) - 1))
    return ordered[rank]


def quantiles(values: list[float]) -> dict:
    return {
        "n": len(values),
        "p50": nearest_rank(values, 0.50),
        "p95": nearest_rank(values, 0.95),
        "p99": nearest_rank(values, 0.99),
        "max": max(values) if values else None,
        "mean": (sum(values) / len(values)) if values else None,
    }


def number(row: dict, key: str):
    raw = row.get(key)
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def classify_error(row: dict) -> str:
    status = row.get("status_code") or ""
    if status and status != "200":
        return f"http_{status}"
    text = (row.get("error") or "").lower()
    if not text:
        return "none"
    for name, needles in ERROR_CLASSES:
        if any(needle in text for needle in needles):
            return name
    return "unknown_transport"


def is_success(row: dict) -> bool:
    return row.get("status_code") == "200" and row.get("request_state") == "completed"


def is_cache_replay(row: dict) -> bool:
    return (row.get("cache_status") or "") in {"HIT", "MERGED"}


def is_generation(row: dict) -> bool:
    """A request that really produced backend output for itself.

    Cache replays and merge waiters have no generation of their own, so they
    are excluded from the generation TPOT population.
    """
    if is_cache_replay(row):
        return False
    if not is_success(row):
        return False
    return (row.get("client_tpot_state") or "") == "valid"


def read_rows(folder: Path, ports: list[int] | None = None) -> list[dict]:
    path = folder / "measured" / "requests.csv"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = [row for row in csv.DictReader(handle)
                if row.get("request_state") != "outside_send_window" and row.get("warmup") != "true"]
    # The direct arm talks to the Mock without a proxy, so the Mock does not
    # echo an instance id.  The target URL still identifies the node, which is
    # how the per-node attribution is recovered for that arm.
    if ports:
        for row in rows:
            if row.get("backend_id"):
                continue
            target = row.get("target_url") or ""
            for index, port in enumerate(ports):
                if f":{port}" in target:
                    row["backend_id"] = f"node-{index + 1}"
                    break
    return rows


def audit_round(folder: Path, protocol: dict) -> dict:
    run = load_json(folder / "run.json") or {}
    rows = read_rows(folder, run.get("ports"))
    summary = load_json(folder / "summary.json") or {}
    loadgen = load_json(folder / "measured" / "requests_summary.json") or {}

    states = Counter(row.get("request_state") or "" for row in rows)
    successes = [row for row in rows if is_success(row)]
    failures = [row for row in rows if not is_success(row)]
    error_classes = Counter(classify_error(row) for row in failures)
    incomplete = [row for row in successes
                  if row.get("response_complete") not in {"true", "1", "True"}
                  or row.get("output_units_valid") not in {"true", "1", "True"}]

    trace_indices = [row.get("trace_index") for row in rows]
    unique_indices = {value for value in trace_indices if value}
    duplicates = len(trace_indices) - len(unique_indices)
    request_ids = [row.get("request_id") or "" for row in rows]
    unique_request_ids = {value for value in request_ids if value}

    def ttft_of(row: dict):
        value = number(row, "first_content_elapsed_ns")
        if value is not None:
            return value / 1e6
        value = number(row, "first_visible_content_ttft_ms")
        return value

    def first_byte_of(row: dict):
        value = number(row, "first_response_byte_elapsed_ns")
        return value / 1e6 if value is not None else None

    def client_tpot_of(row: dict):
        return number(row, "client_tpot_valid_ms")

    def mock_tpot_of(row: dict):
        return number(row, "mock_decode_valid_ms_per_work_unit")

    cache_replays = [row for row in successes if is_cache_replay(row)]
    generation = [row for row in successes if is_generation(row)]
    hit_rows = [row for row in successes if (row.get("cache_status") or "") == "HIT"]
    merged_rows = [row for row in successes if (row.get("cache_status") or "") == "MERGED"]
    miss_rows = [row for row in successes if (row.get("cache_status") or "") in {"MISS", "NONE"}]

    duration = loadgen.get("duration_s")
    total = len(rows)
    dispatch_rate = (total / duration) if duration else None

    def workload(rows_subset: list[dict]) -> dict:
        prompts = [number(row, "prompt_tokens") for row in rows_subset]
        prompts = [value for value in prompts if value is not None]
        outputs = [number(row, "completion_tokens") for row in rows_subset]
        outputs = [value for value in outputs if value is not None]
        return {
            "n": len(rows_subset),
            "prompt_tokens_p50": nearest_rank(prompts, 0.50),
            "prompt_tokens_p95": nearest_rank(prompts, 0.95),
            "completion_tokens_p50": nearest_rank(outputs, 0.50),
            "completion_tokens_min": min(outputs) if outputs else None,
            "completion_tokens_max": max(outputs) if outputs else None,
        }

    nodes = Counter(row.get("backend_id") or "" for row in successes)
    node_load = (summary.get("load") or {}).get("nodes") or {}

    result = {
        "folder": folder.name,
        "arm": run.get("arm"),
        "round": run.get("round"),
        "rate": run.get("rate"),
        "counts": {
            "planned_requests": protocol.get("count"),
            "csv_rows_measured": total,
            "terminal_states": dict(states),
            "success": len(successes),
            "failed": len(failures),
            "success_rate": (len(successes) / total) if total else None,
            "dispatch_lag_p99_ms": (summary.get("dispatch_lag_ms") or {}).get("p99"),
        },
        "identity": {
            "unique_trace_indices": len(unique_indices),
            "duplicate_trace_indices": duplicates,
            "rows_with_response_id": len(unique_request_ids),
            "response_id_expected": (summary.get("audit") or {}).get("request_id_expected"),
            "gateway_log_join_n": (summary.get("audit") or {}).get("gateway_log_join_n"),
            "identity_valid": (summary.get("audit") or {}).get("identity_valid"),
            "backend_ids": dict(nodes),
        },
        "arrival": {
            "offered_rps": loadgen.get("offered_rate"),
            "actual_dispatch_rate": dispatch_rate,
            "rate_ok": loadgen.get("rate_ok"),
            "dispatch_lag_p50_ms": (loadgen.get("trace") or {}).get("dispatch_lag_p50"),
            "dispatch_lag_p95_ms": (loadgen.get("trace") or {}).get("dispatch_lag_p95"),
            "dispatch_lag_p99_ms": (loadgen.get("trace") or {}).get("dispatch_lag_p99"),
            "dispatch_lag_max_ms": (loadgen.get("trace") or {}).get("dispatch_lag_max"),
            "planned_span_ms": (loadgen.get("trace") or {}).get("planned_span_ms"),
        },
        "throughput": {
            "client_qps": loadgen.get("qps"),
            "client_in_flight_at_end": loadgen.get("in_flight"),
            "duration_s": duration,
            "tokens_per_sec": loadgen.get("tokens_per_sec"),
        },
        "failures": {
            "classes": dict(error_classes),
            "http_200_but_incomplete": len(incomplete),
            "short_output_n": (summary.get("audit") or {}).get("short_output_n"),
        },
        "ttft_ms": {
            "all_success": quantiles([ttft_of(row) for row in successes if ttft_of(row) is not None]),
            "first_byte_separate": quantiles([first_byte_of(row) for row in successes if first_byte_of(row) is not None]),
            "exact_hit": quantiles([ttft_of(row) for row in hit_rows if ttft_of(row) is not None]),
            "merged": quantiles([ttft_of(row) for row in merged_rows if ttft_of(row) is not None]),
            "backend_generation": quantiles([ttft_of(row) for row in generation if ttft_of(row) is not None]),
        },
        "tpot_ms_per_work_unit": {
            "client_generation": quantiles([client_tpot_of(row) for row in generation if client_tpot_of(row) is not None]),
            "mock_decode_generation": quantiles([mock_tpot_of(row) for row in generation if mock_tpot_of(row) is not None]),
            "generation_samples": len(generation),
            "cache_replay_samples": len(cache_replays),
            "hit_n": len(hit_rows),
            "merged_n": len(merged_rows),
            "miss_n": len(miss_rows),
            "cache_replay_share": (len(cache_replays) / len(successes)) if successes else None,
        },
        "workload": {
            "all_success": workload(successes),
            "generation_subset": workload(generation),
        },
        "node_load": {
            name: {
                "requests": nodes.get(name, 0),
                "inflight_mean": (values.get("inflight") or {}).get("mean"),
                "slot_ratio_mean": (values.get("rho") or {}).get("mean"),
                "backend_waiting_mean": (values.get("waiting") or {}).get("mean"),
            }
            for name, values in sorted(node_load.items())
        },
        "wall_seconds": run.get("wall_seconds"),
        "compaction": run.get("compaction"),
    }
    return result


def improvement(base_value, optimised_value):
    if base_value in (None, 0) or optimised_value is None:
        return None
    return (base_value - optimised_value) / base_value


def fmt(value, digits=2):
    if value is None:
        return "—"
    return f"{value:.{digits}f}"


def pct(value):
    return "—" if value is None else f"{value * 100:.2f}%"


def build_report(protocol: dict, rounds: list[dict]) -> tuple[str, dict]:
    lines: list[str] = []
    lines += [
        "# 直连基线（A）对当前网关（C）冻结 Mock 性能对照",
        "",
        "本报告只描述下面写明的那一套仿真协议。它的结论**不能**外推到真实推理引擎、",
        "其他后端参数、其他轨迹或其他负载档位。",
        "",
        "## 1. 协议摘要",
        "",
        f"- 版本：Git HEAD `{protocol.get('git', {}).get('commit', '见 protocol.json')}`；"
        f"工作区 {'有未提交修改' if protocol.get('git', {}).get('dirty') else '干净'}，"
        "补丁与二进制 SHA-256 见 `protocol.json`。",
        f"- C 臂配置模板：`{protocol.get('delivery_template')}`（SHA-256 `{protocol.get('delivery_template_sha256')}`），"
        "外加下列已登记的标定：",
    ]
    for item in protocol.get("delivery_calibrations", []):
        lines.append(f"  - {item}")
    lines += [
        f"- 后端：{len(protocol.get('mock', {}).get('base_latency_ms', []))} 个 Mock，"
        f"基础延迟 {protocol.get('mock', {}).get('base_latency_ms')} ms，"
        f"每工作单位 {protocol.get('mock', {}).get('tpot_ns')} ns，"
        f"准入上限 {protocol.get('mock', {}).get('max_inflight')}，"
        f"批量曲线 {protocol.get('mock', {}).get('batch_profile')}；两臂同参数、同实例数、同资源限制。",
        f"- 负载：每臂每轮 {protocol.get('count')} 条正式请求，速率 {protocol.get('rates')} RPS，"
        "开环固定到达计划（轨迹 `at_ms`），并发上限 {concurrency}。".format(concurrency=protocol.get("concurrency")),
        f"- 轨迹 SHA-256：`{protocol.get('generated_traces')}`；源轨迹 SHA-256：`{protocol.get('source_trace_sha256')}`。",
        f"- 阶段：预热（{protocol.get('phases', {}).get('warmup')}）与正式计量分离，预热不进入统计；"
        f"排空 {protocol.get('phases', {}).get('drain')}。",
        f"- 判定：{protocol.get('criteria', {}).get('quantile')}；{protocol.get('criteria', {}).get('ttft')}；"
        f"{protocol.get('criteria', {}).get('tpot')}；{protocol.get('criteria', {}).get('success')}。",
        "",
        "## 2. 逐轮逐臂审计",
        "",
        "| 轮 | 臂 | RPS | 计划 | CSV行 | 成功 | 失败 | 成功率 | 身份审计 | 响应ID | 日志配对 | 派发滞后P99 ms |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |",
    ]
    for item in rounds:
        counts = item["counts"]
        identity = item["identity"]
        lines.append(
            f"| {item['round']} | {item['arm']} | {item['rate']:g} | {counts['planned_requests']} | "
            f"{counts['csv_rows_measured']} | {counts['success']} | {counts['failed']} | {pct(counts['success_rate'])} | "
            f"{identity['identity_valid']} | {identity['rows_with_response_id']} | {identity['gateway_log_join_n']} | "
            f"{fmt(counts['dispatch_lag_p99_ms'])} |"
        )
    lines += [
        "",
        "### 终态与失败分类",
        "",
        "| 轮 | 臂 | RPS | 终态分布 | HTTP错误 | 连接拒绝 | reset | EOF | 超时 | 未知传输错误 | HTTP200但输出不完整 |",
        "| ---: | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in rounds:
        classes = item["failures"]["classes"]
        states = item["counts"]["terminal_states"]
        http_errors = sum(value for key, value in classes.items() if key.startswith("http_"))
        lines.append(
            f"| {item['round']} | {item['arm']} | {item['rate']:g} | {states} | {http_errors} | "
            f"{classes.get('connection_refused', 0)} | {classes.get('connection_reset', 0)} | "
            f"{classes.get('eof', 0)} | {classes.get('timeout', 0)} | {classes.get('unknown_transport', 0)} | "
            f"{item['failures']['http_200_but_incomplete']} |"
        )
    lines += [
        "",
        "## 3. 到达、吞吐与在途",
        "",
        "| 轮 | 臂 | RPS | offered RPS | 实际派发速率 | 成功吞吐 RPS | 计划跨度 ms | 客户端在途(收尾) |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in rounds:
        arrival = item["arrival"]
        throughput = item["throughput"]
        lines.append(
            f"| {item['round']} | {item['arm']} | {item['rate']:g} | {fmt(arrival['offered_rps'])} | "
            f"{fmt(arrival['actual_dispatch_rate'])} | {fmt(throughput['client_qps'])} | "
            f"{arrival['planned_span_ms']} | {throughput['client_in_flight_at_end']} |"
        )
    lines += [
        "",
        "## 4. TTFT（客户端首个非空正文，毫秒）",
        "",
        "| 轮 | 臂 | RPS | 全体 n | P50 | P95 | P99 | 首字节P99(另报) | 精确命中 n/P99 | 合并 n/P99 | 本请求后端生成 n/P99 |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |",
    ]
    for item in rounds:
        ttft = item["ttft_ms"]
        allq = ttft["all_success"]
        lines.append(
            f"| {item['round']} | {item['arm']} | {item['rate']:g} | {allq['n']} | {fmt(allq['p50'])} | "
            f"{fmt(allq['p95'])} | {fmt(allq['p99'])} | {fmt(ttft['first_byte_separate']['p99'])} | "
            f"{ttft['exact_hit']['n']}/{fmt(ttft['exact_hit']['p99'])} | "
            f"{ttft['merged']['n']}/{fmt(ttft['merged']['p99'])} | "
            f"{ttft['backend_generation']['n']}/{fmt(ttft['backend_generation']['p99'])} |"
        )
    lines += [
        "",
        "## 5. TPOT（毫秒 / Mock 输出工作单位）",
        "",
        "主生成口径只纳入**确有本请求后端生成且计时有效**的请求；缓存回放不计入生成统计，",
        "也不把它的零值填进分母。",
        "",
        "| 轮 | 臂 | RPS | 生成样本 n | 客户端TPOT P50/P95/P99 | Mock decode P50/P95/P99 | 缓存回放 n | 回放占比 |",
        "| ---: | --- | ---: | ---: | --- | --- | ---: | ---: |",
    ]
    for item in rounds:
        tpot = item["tpot_ms_per_work_unit"]
        client = tpot["client_generation"]
        mock = tpot["mock_decode_generation"]
        lines.append(
            f"| {item['round']} | {item['arm']} | {item['rate']:g} | {tpot['generation_samples']} | "
            f"{fmt(client['p50'], 3)} / {fmt(client['p95'], 3)} / {fmt(client['p99'], 3)} | "
            f"{fmt(mock['p50'], 3)} / {fmt(mock['p95'], 3)} / {fmt(mock['p99'], 3)} | "
            f"{tpot['cache_replay_samples']} | {pct(tpot['cache_replay_share'])} |"
        )
    lines += [
        "",
        "## 6. 生成子集的工作量对照（两臂是否可比）",
        "",
        "| 轮 | 臂 | 生成样本 n | prompt_tokens P50/P95 | completion_tokens P50 |",
        "| ---: | --- | ---: | --- | ---: |",
    ]
    for item in rounds:
        workload = item["workload"]["generation_subset"]
        lines.append(
            f"| {item['round']} | {item['arm']} | {workload['n']} | "
            f"{fmt(workload['prompt_tokens_p50'], 0)} / {fmt(workload['prompt_tokens_p95'], 0)} | "
            f"{fmt(workload['completion_tokens_p50'], 0)} |"
        )
    lines += [
        "",
        "## 7. 每节点请求量与后端在途",
        "",
        "在途÷max_inflight 是准入槽占比，不是 GPU 利用率。",
        "",
        "| 轮 | 臂 | RPS | 节点 | 请求数 | 平均在途 | 槽占比均值 | 后端 waiting 均值 ms |",
        "| ---: | --- | ---: | --- | ---: | ---: | ---: | ---: |",
    ]
    for item in rounds:
        for name, values in item["node_load"].items():
            lines.append(
                f"| {item['round']} | {item['arm']} | {item['rate']:g} | {name} | {values['requests']} | "
                f"{fmt(values['inflight_mean'])} | {pct(values['slot_ratio_mean'])} | {fmt(values['backend_waiting_mean'])} |"
            )

    # ---- A/C improvement, per round, never averaged across rounds ----
    by_round: dict[int, dict] = {}
    for item in rounds:
        by_round.setdefault(item["round"], {})[item["arm"]] = item
    comparisons = []
    for number in sorted(by_round):
        pair = by_round[number]
        if ARM_A not in pair or ARM_C not in pair:
            continue
        a, c = pair[ARM_A], pair[ARM_C]
        comparisons.append({
            "round": number,
            "rate": a["rate"],
            "ttft_p99_a": a["ttft_ms"]["all_success"]["p99"],
            "ttft_p99_c": c["ttft_ms"]["all_success"]["p99"],
            "ttft_p99_reduction": improvement(a["ttft_ms"]["all_success"]["p99"], c["ttft_ms"]["all_success"]["p99"]),
            "ttft_p50_a": a["ttft_ms"]["all_success"]["p50"],
            "ttft_p50_c": c["ttft_ms"]["all_success"]["p50"],
            "ttft_p50_reduction": improvement(a["ttft_ms"]["all_success"]["p50"], c["ttft_ms"]["all_success"]["p50"]),
            "ttft_p95_a": a["ttft_ms"]["all_success"]["p95"],
            "ttft_p95_c": c["ttft_ms"]["all_success"]["p95"],
            "ttft_p95_reduction": improvement(a["ttft_ms"]["all_success"]["p95"], c["ttft_ms"]["all_success"]["p95"]),
            "tpot_p99_a": a["tpot_ms_per_work_unit"]["client_generation"]["p99"],
            "tpot_p99_c": c["tpot_ms_per_work_unit"]["client_generation"]["p99"],
            "tpot_p99_reduction": improvement(a["tpot_ms_per_work_unit"]["client_generation"]["p99"],
                                             c["tpot_ms_per_work_unit"]["client_generation"]["p99"]),
            "tpot_p50_a": a["tpot_ms_per_work_unit"]["client_generation"]["p50"],
            "tpot_p50_c": c["tpot_ms_per_work_unit"]["client_generation"]["p50"],
            "tpot_p50_reduction": improvement(a["tpot_ms_per_work_unit"]["client_generation"]["p50"],
                                             c["tpot_ms_per_work_unit"]["client_generation"]["p50"]),
            "tpot_mock_p99_a": a["tpot_ms_per_work_unit"]["mock_decode_generation"]["p99"],
            "tpot_mock_p99_c": c["tpot_ms_per_work_unit"]["mock_decode_generation"]["p99"],
            "tpot_mock_p99_reduction": improvement(a["tpot_ms_per_work_unit"]["mock_decode_generation"]["p99"],
                                                  c["tpot_ms_per_work_unit"]["mock_decode_generation"]["p99"]),
            "generation_samples_a": a["tpot_ms_per_work_unit"]["generation_samples"],
            "generation_samples_c": c["tpot_ms_per_work_unit"]["generation_samples"],
            "failure_rate_a": a["counts"]["failed"] / a["counts"]["csv_rows_measured"] if a["counts"]["csv_rows_measured"] else None,
            "failure_rate_c": c["counts"]["failed"] / c["counts"]["csv_rows_measured"] if c["counts"]["csv_rows_measured"] else None,
        })
    lines += [
        "",
        "## 8. 改善比例（(A − C) ÷ A），逐轮",
        "",
        "| 轮 | RPS | TTFT P50 改善 | TTFT P95 改善 | TTFT P99 改善 | 生成TPOT P50 改善 | 生成TPOT P99 改善 | Mock decode P99 改善 | A失败率 | C失败率 |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in comparisons:
        lines.append(
            f"| {item['round']} | {item['rate']:g} | {pct(item['ttft_p50_reduction'])} | {pct(item['ttft_p95_reduction'])} | "
            f"{pct(item['ttft_p99_reduction'])} | {pct(item['tpot_p50_reduction'])} | {pct(item['tpot_p99_reduction'])} | "
            f"{pct(item['tpot_mock_p99_reduction'])} | {pct(item['failure_rate_a'])} | {pct(item['failure_rate_c'])} |"
        )
    if comparisons:
        ttft_values = [item["ttft_p99_reduction"] for item in comparisons if item["ttft_p99_reduction"] is not None]
        tpot_values = [item["tpot_p99_reduction"] for item in comparisons if item["tpot_p99_reduction"] is not None]
        lines += [
            "",
            "逐轮结果之间不平均 P99。上表每格都是**同一轮内** A 与 C 的比值；",
            "下表的“逐轮中位数”是这些**比值**的中位数，不是各轮 P99 的平均值。",
            "",
            f"- TTFT P99 逐轮改善比值：{', '.join(pct(value) for value in ttft_values)}；"
            f"中位数 {pct(nearest_rank(ttft_values, 0.50)) if ttft_values else '—'}。",
            f"- 生成 TPOT P99 逐轮改善比值：{', '.join(pct(value) for value in tpot_values)}；"
            f"中位数 {pct(nearest_rank(tpot_values, 0.50)) if tpot_values else '—'}。",
        ]
    lines += [
        "",
        "## 9. 限制",
        "",
        "- 结论只适用于本协议：Mock 后端参数、冻结轨迹、负载档位、两臂配置与缓存初始状态。",
        "- TTFT 的单位是毫秒；TPOT 的单位是**毫秒 / Mock 输出工作单位**。Mock 输出工作单位、",
        "  SSE 内容事件与真实 tokenizer token 是三个不同的量，不能互换，也不能当成真实模型 token 性能。",
        "- 直连臂没有缓存、没有调度、没有亲和；这正是赛题 Baseline 的定义，因此两臂差异包含",
        "  网关的**全部**已启用能力，不能归因到某一个单独杠杆。",
        "- 直连臂的 Mock 不回传 request id，身份由 trace index 与固定目标保留；该臂的网关日志配对为空。",
        "- 本轮没有真实推理上游；没有任何结论可外推到真机性能。",
    ]
    text = "\n".join(lines) + "\n"
    return text, dict(comparisons=comparisons)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    evidence = args.evidence.resolve()
    out = (args.out or evidence).resolve()
    out.mkdir(parents=True, exist_ok=True)
    protocol = load_json(evidence / "protocol.json") or {}
    folders = [path for path in evidence.glob("r*-*") if path.is_dir()]

    def sort_key(path: Path):
        run = load_json(path / "run.json") or {}
        return (run.get("round") or 0, run.get("rate") or 0, path.name)

    folders.sort(key=sort_key)
    rounds = [audit_round(folder, protocol) for folder in folders]
    text, comparison = build_report(protocol, rounds)
    (out / "AC-REPORT.md").write_text(text, encoding="utf-8")
    (out / "ac-audit.json").write_text(json.dumps(
        dict(protocol=protocol, rounds=rounds, comparison=comparison), ensure_ascii=False, indent=2), encoding="utf-8")
    print(str(out / "AC-REPORT.md"))


if __name__ == "__main__":
    main()
