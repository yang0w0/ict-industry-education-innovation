#!/usr/bin/env python3
"""Create a bounded diagnostic report for the backend-timing TPOT contract."""

from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments" / "PREDICTION-SERVICECURVE-TPOT-CONTRACT-20261001"
RAW = EXP / "raw"
OUT = EXP / "CALIBRATION-REPORT.md"


def quantile(values: list[float], p: float) -> float | None:
    xs = sorted(v for v in values if math.isfinite(v))
    if not xs:
        return None
    pos = (len(xs) - 1) * p
    lo, hi = math.floor(pos), math.ceil(pos)
    return xs[lo] if lo == hi else xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def read_jsonl(path: Path) -> list[dict]:
    out = []
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        start = line.find("{")
        if start < 0:
            continue
        try:
            out.append(json.loads(line[start:]))
        except json.JSONDecodeError:
            continue
    return out


def number(obj: dict, key: str) -> float | None:
    try:
        value = float(obj.get(key, ""))
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def gateway_score(entry: dict) -> dict:
    evidence = entry.get("route_decision_evidence") or []
    for decision in evidence:
        if decision.get("decision_backend_matches_scheduler_choice") is False:
            continue
        scores = decision.get("candidate_scores") or []
        for score in scores:
            if score.get("selected_by_scheduler"):
                return score
    return {}


def fmt(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def percentile_text(values: list[float]) -> str:
    return f"{fmt(quantile(values, .50))} / {fmt(quantile(values, .95))} / {fmt(quantile(values, .99))}"


def main() -> None:
    manifest = json.loads((EXP / "pre-run-freeze.json").read_text(encoding="utf-8-sig"))
    run_validity = json.loads((EXP / "run-validity.json").read_text(encoding="utf-8-sig"))
    runs = []
    grouped: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    source_counts: Counter[str] = Counter()
    reason_counts: Counter[str] = Counter()
    prediction_sources: Counter[str] = Counter()
    totals = Counter()

    for validity in run_validity:
        name = validity["run"]
        directory = RAW / name
        with (directory / "requests.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        measured = [row for row in rows if row.get("warmup", "").lower() != "true"]
        gateway_logs = [row for row in read_jsonl(directory / "gateway.stdout.jsonl") if row.get("msg") == "request"]
        stages = [row for row in read_jsonl(directory / "mock.stderr.log") if row.get("event") == "mock_request_stages"]
        gw_by_id = {row.get("request_id"): row for row in gateway_logs if row.get("request_id")}
        stage_by_id = {row.get("request_id"): row for row in stages if row.get("request_id")}
        dispatch = [number(row, "dispatch_lag_ms") for row in measured]
        dispatch = [value for value in dispatch if value is not None]
        arrivals = sorted(row.get("started_at", "") for row in measured if row.get("started_at"))
        actual_qps = None
        if len(arrivals) > 1:
            from datetime import datetime

            parsed = [datetime.fromisoformat(value) for value in arrivals]
            span = (parsed[-1] - parsed[0]).total_seconds()
            actual_qps = (len(parsed) - 1) / span if span > 0 else None

        bad = sum(1 for row in measured if row.get("status_code") != "200" or row.get("error") or row.get("in_flight") == "true")
        incomplete = sum(1 for row in measured if row.get("status_code") == "200" and row.get("error"))
        backend = validity.get("backend", "unknown")
        load = validity.get("load", "unknown")
        for row in measured:
            request_id = row.get("request_id", "")
            log = gw_by_id.get(request_id, {})
            stage = stage_by_id.get(request_id, {})
            score = gateway_score(log)
            decisions = log.get("route_decision_evidence") or []
            selected_decision = next((d for d in decisions if d.get("decision_backend_matches_scheduler_choice") is not False), {})
            decision_fields = {field.get("field"): field for field in selected_decision.get("fields") or []}
            effective_tpot = decision_fields.get("effective_tpot_ms", {})
            prediction_reason = effective_tpot.get("fallback_reason", "") or ("service_curve_prediction_unavailable" if not score.get("predicted_tpot_ms") else "")
            prediction_source = score.get("service_curve_source", "none")
            tier = row.get("length_tier") or "unknown"
            units = number(stage, "output_work_units")
            wall = number(stage, "decode_wall_ms")
            sleep = number(stage, "decode_sleep_sum_ms")
            actual_wall_per_unit = wall / units if wall is not None and units else None
            actual_sleep_per_unit = sleep / units if sleep is not None and units else None
            row_data = {
                "row": row,
                "log": log,
                "stage": stage,
                "score": score,
                "units": units,
                "wall_per_unit": actual_wall_per_unit,
                "sleep_per_unit": actual_sleep_per_unit,
                "old_delivery": number(log, "tpot_pure_ms"),
                "training_valid": bool(log.get("service_curve_tpot_valid")),
                "training_source": log.get("service_curve_tpot_source", "missing"),
                "training_reason": log.get("service_curve_tpot_exclusion_reason", "valid"),
                "prediction_source": prediction_source,
                "prediction_reason": prediction_reason,
                "base": number(score, "service_curve_base_tpot_ms"),
                "amp": number(score, "service_curve_amplification"),
                "prediction": number(score, "predicted_tpot_ms"),
                "first_content": number(log, "first_visible_ttft_ms"),
                "client_first_content": number(row, "first_visible_content_ttft_ms"),
                "stage_status": stage.get("status", "unmatched"),
            }
            if validity.get("valid"):
                grouped[(backend, load, tier)].append(row_data)
                source_counts[row_data["training_source"]] += 1
                reason_counts[row_data["training_reason"]] += 1
                prediction_sources[f"{prediction_source}:{prediction_reason or 'available'}"] += 1
            totals["measured"] += 1
            totals["training_valid"] += int(row_data["training_valid"])
            totals["error"] += int(row.get("status_code") != "200" or bool(row.get("error")))
            totals["unmatched"] += int(request_id not in gw_by_id or request_id not in stage_by_id)
            if validity.get("valid"):
                totals["valid_measured"] += 1
                totals["valid_training"] += int(row_data["training_valid"])

        runs.append({
            "name": name,
            "valid": bool(validity.get("valid")),
            "reason": ", ".join(validity.get("invalid_reasons") or []) or "—",
            "backend": backend,
            "load": load,
            "measured": len(measured),
            "warmup": len(rows) - len(measured),
            "dispatch_p95": quantile(dispatch, .95),
            "dispatch_p99": quantile(dispatch, .99),
            "actual_qps": actual_qps,
            "errors": bad,
            "gateway_rows": len(gateway_logs),
            "mock_rows": len(stages),
        })

    all_valid = sum(int(row["valid"]) for row in runs)
    lines = [
        "# TPOT 训练语义固定后端校准诊断",
        "",
        f"实验身份：`{manifest['experiment']}`；采集源码 SHA：`{manifest['repository_head']}`；工具链：`{manifest['toolchain']}`。",
        "本报告只作诊断，不宣称 P99 达标或真实模型收益。Mock 输出计数均为 `mock_output_work_unit`，不是 tokenizer token。",
        "",
        "## 协议与有效性",
        "",
        "固定 2 backend × low/near-knee × 2 repeats（8 runs），每 run 120 measured，seed 20261002，输出长度 16/64 单位各半。缓存、L3、前缀亲和、Mock 前缀缓存及 prediction_guard 关闭；Mock 时延、队列、batch profile 和输出规则按旧校准保持不变。",
        "派发门在冻结前登记：每 run `dispatch_lag_ms` P95 ≤25ms 且 P99 ≤50ms。越门失败的 run 保留为 INVALID，不并入有效负载对照。首个 run 收集结束后 runner 因 PowerShell 变量名冲突未完成自动对账；初始失败 JSON 原样保存在该 run 目录，之后按冻结门槛离线重核请求数、状态、缓存、输出单位、三方 ID、路由及派发延迟，全部通过后才复用，不重放该 run。",
        "源码/二进制和冻结输入原始 SHA-256 见 `pre-run-freeze.json`。采集完成后加严了两个契约边界：usage 明确存在但输出数为 0 时与正数 backend timing 输出不匹配；若 `predicted_ms` 存在则须与 `predicted_per_token_ms × (predicted_n−1)` 在 5% 内一致。另修改离线分析器呈现预测不可用和放大链证据。8 runs 的 Mock 均无 backend timing，因此这些收尾校验不改变任何已采请求训练值；它们本来全部不可用。最终 build/vet/相关单测/结构门禁在此代码更新后重新通过。冻结原始二进制哈希仍指向实际执行文件。",
        "",
        "| Run | 有效 | measured/warmup | 实际到达 req/s | 派发 P95/P99 ms | 错误 | Gateway/Mock rows | 无效原因 |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for run in runs:
        lines.append(
            f"| {run['name']} | {'VALID' if run['valid'] else 'INVALID'} | {run['measured']}/{run['warmup']} | {fmt(run['actual_qps'], 3)} | {fmt(run['dispatch_p95'])}/{fmt(run['dispatch_p99'])} | {run['errors']} | {run['gateway_rows']}/{run['mock_rows']} | {run['reason']} |"
        )
    lines += [
        "",
        f"有效 run：{all_valid}/{len(runs)}。有效请求的预测误差只用确有预测且已派发到固定后端的请求；缺预测不会补 0。",
        "",
        "## 按后端、负载与输出档位对账",
        "",
        "TPOT 与窗口时间分列：Mock 实际 decode wall/work-unit；Mock sleep/work-unit；旧首可见内容到流末观测；新服务曲线样本；base、amplification、最终预测和实测误差。数值给 p50/p95/p99；`n/a` 表示没有有效样本。",
        "",
        "| 后端 | 负载 | 长度 | n | Mock wall ms/unit p50/p95/p99 | Mock sleep ms/unit p50/p95/p99 | 旧 delivery TPOT ms/unit p50/p95/p99 | 新训练有效/覆盖率 | 来源/排除原因 | base ms/unit | amp | 预测 ms/unit | 误差 实测−预测 ms/unit | Gateway/client first-content TTFT p50 ms | 输出单位总数 | 错误/未完成 |",
        "|---|---|---|---:|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for (backend, load, tier), items in sorted(grouped.items()):
        valid_training = [x for x in items if x["training_valid"]]
        walls = [x["wall_per_unit"] for x in items if x["wall_per_unit"] is not None]
        sleeps = [x["sleep_per_unit"] for x in items if x["sleep_per_unit"] is not None]
        old = [x["old_delivery"] for x in items if x["old_delivery"] is not None]
        bases = [x["base"] for x in items if x["base"] is not None and x["base"] > 0]
        amps = [x["amp"] for x in items if x["amp"] is not None and x["amp"] > 0]
        preds = [x["prediction"] for x in items if x["prediction"] is not None and x["prediction"] > 0]
        errors = []
        for item in items:
            if item["prediction"] and item["prediction"] > 0 and item["wall_per_unit"] is not None:
                errors.append(item["wall_per_unit"] - item["prediction"])
        gwttft = [x["first_content"] for x in items if x["first_content"] is not None]
        clttft = [x["client_first_content"] for x in items if x["client_first_content"] is not None]
        units = sum(int(x["units"] or 0) for x in items)
        err_count = sum(1 for x in items if x["row"].get("status_code") != "200" or x["row"].get("error"))
        incomplete_count = sum(1 for x in items if x["stage_status"] != "completed")
        reason = Counter(x["training_reason"] for x in items if not x["training_valid"])
        src = Counter(x["training_source"] for x in items)
        lines.append(
            f"| {backend} | {load} | {tier} | {len(items)} | {percentile_text(walls)} | {percentile_text(sleeps)} | {percentile_text(old)} | {len(valid_training)}/{len(items)} ({100*len(valid_training)/len(items):.1f}%) | src={dict(src)}; excluded={dict(reason)} | {fmt(quantile(bases,.50))} | {fmt(quantile(amps,.50),3)} | {fmt(quantile(preds,.50))} | {fmt(quantile(errors,.50))} | {fmt(quantile(gwttft,.50))}/{fmt(quantile(clttft,.50))} | {units} | {err_count}/{incomplete_count} |"
        )

    source_total = sum(source_counts.values())
    fallback_rate = 1 - totals["valid_training"] / max(totals["valid_measured"], 1)
    lines += [
        "",
        "负载分组仅汇总 VALID runs；INVALID runs 的全部行仍保留在 run 表及 raw 目录。`错误/未完成` 分别计数请求错误与 Mock stage 非 completed。",
        "",
        "## TPOT 来源和 amplification 结论",
        "",
        f"有效 run 内新契约样本 `{totals['valid_training']}/{totals['valid_measured']}`；不可用/fallback 比例 {fallback_rate*100:.1f}%。训练来源计数：`{dict(source_counts)}`；排除原因：`{dict(reason_counts)}`；服务曲线预测源/原因：`{dict(prediction_sources)}`。表中的 base、amplification、预测与误差在预测源缺失时显示 n/a，不把日志中的零占位值解释成预测。交付窗口旧值只用于兼容观测，绝不作为服务曲线训练值。Mock stage speed 是请求结束后关联的离线校准真值。",
        "",
        "旧报告低负载 amplification 为 diag-a 3.19–3.23、diag-b 4.00；旧日志全部 `service_cell`、guard 加项 0、fallback 0。它们不是 Mock batching=none 的实测服务速度。旧原始 `gateway.stdout.jsonl` 中低负载首条 16 单位请求的 `projected_decode_load` 为 3017、`projected_decode_tokens` 为 16，`projected_active_streams` 为 1；低负载 Mock queue 约 0ms。因此负载定义与输出工作量尺度不一致是直接证据，不能归咎于真实队列等待。",
        "",
        "放大链（本轮不调整）：调用点 `workTokens = needTokens + expectedOutput + contextSafetyMargin`；再加服务窗口在途输出量得到 `projected_decode_load`。因此输入 token 估算进入工作量维，但 TPOT 分母使用每流输出工作量。`projected_active_streams = active_decode + 1`。`tokensPerStream` 取窗口在途输出量/活跃流，窗口无值时退回预计输出量。knee/slope 优先在线估计，否则使用冷启动配置默认 knee 6 流、slope 0.08/流；计算 `amp_streams = 1+slope×max(0,streams−knee)`、`amp_load = 1+slope×max(0,(projected_load−knee×tokensPerStream)/tokensPerStream)`，取较大者并限制到 [1, max_amplification=4]；最终 `predicted_tpot = base × amplification`。base 优先窗口拐点内最低 TPOT，否则窗口均值，再回退 M4/backend/cluster 信号。旧请求日志没有记录实际 knee、slope 与 tokensPerStream，不能准确反解单条请求使用的是估计值还是冷启动值。",
        "",
        "历史倍数源明细：12 组均为 `service_cell` ×120、high confidence，base 来自旧首可见内容到流末窗口除以全量 completion 数减一；Mock 聚合输出导致窗口与分母不配，短输出误差尤其明显。base 低负载为 diag-a 4.40、diag-b 7.53 ms/unit；乘历史倍率后最终 TPOT 约 diag-a 14.04–14.21、diag-b 30.12 ms/unit。diag-b 低负载 4.00 倍触及上限；diag-a 约 3.2 倍未触及上限。原始数据能确认输入/输出工作量尺度差与 TPOT 样本污染同时存在，但缺 per-request knee/slope/tokensPerStream，无法把具体倍数在负载定义、拐点估计及斜率之间精确分摊。修复后 Mock 无 backend timing 时服务曲线源为 none，base/倍率/预测/误差均 unavailable；保留结果，不为压低数字修改负载、knee、slope 或上限。",
        "",
        "## 结论与下一步",
        "",
        "TPOT 训练口径已改为单位匹配的后端计时，并把旧可见交付窗口留作兼容观测；确定性测试确认同一生成速度在 1/8/不规则聚合、16/64 输出下不随 SSE 聚合改变，缺字段、计数不符、窗口不一致、取消、不完整流及缓存回放均不可用，不产生除零或假零速度。固定后端诊断 8/8 run 有效，但 0/960 可训练，故本轮不能量化修复后的 service-curve 预测误差，也不能声称更准确。",
        "",
        "旧低负载 amplification 仍未校准：负载输入包含 prompt 工作量，旧 service-cell TPOT 样本受交付窗口污染；原始记录未保存 knee/slope/tokensPerStream，无法将倍率精确归因。下一轮建议只做 shadow 诊断：记录决策时 knee/slope 来源和值，核对工作量输入与输出单位；本轮不改队列模型、候选集合或路由目标。",
        "",
        "## 限制",
        "",
        "本轮 Mock 没有在 SSE 中提供语义明确的 backend generation timing，因此 Mock 正式 run 若训练覆盖率为 0 是预期的不可用结果，不用 Mock 配置或阶段日志补进在线选择。Mock work unit 不是 tokenizer token。本报告是固定后端校准诊断，不代表真实模型吞吐收益、竞态验证或 P99 SLA 结论。",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT}; valid_runs={all_valid}/{len(runs)}; training={totals['valid_training']}/{totals['valid_measured']}; sources={dict(source_counts)}")


if __name__ == "__main__":
    main()
