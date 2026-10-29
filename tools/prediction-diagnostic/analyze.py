#!/usr/bin/env python3
"""Summarize frozen fixed-backend service-curve diagnostic runs."""

from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments" / "PREDICTION-SERVICECURVE-CALIBRATION-20261001"
RAW = EXP / "raw"
OUT = EXP / "CALIBRATION-REPORT.md"


def quantile(values: list[float], p: float) -> float | None:
    xs = sorted(v for v in values if math.isfinite(v))
    if not xs:
        return None
    x = (len(xs) - 1) * p
    lo, hi = math.floor(x), math.ceil(x)
    return xs[lo] if lo == hi else xs[lo] + (xs[hi] - xs[lo]) * (x - lo)


def nval(obj: dict, key: str) -> float | None:
    value = obj.get(key)
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def read_json_lines(path: Path) -> list[dict]:
    rows = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        start = line.find("{")
        if start < 0:
            continue
        try:
            value = json.loads(line[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            rows.append(value)
    return rows


def fmt(value: float | None, digits: int = 2) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def pct(values: list[float]) -> str:
    return fmt(100 * sum(values) / len(values) if values else None, 1) + "%"


def stage_candidate(gateway: dict, backend: str) -> dict | None:
    for evidence in gateway.get("route_decision_evidence", []) or []:
        for candidate in evidence.get("candidate_scores", []) or []:
            if candidate.get("backend_id") == backend and candidate.get("selected_by_scheduler"):
                return candidate
    return None


def load_rows():
    groups = defaultdict(list)
    runs = []
    for run_dir in sorted(p for p in RAW.iterdir() if p.is_dir()) if RAW.exists() else []:
        validity_path = run_dir / "run-validity.json"
        validity = json.loads(validity_path.read_text(encoding="utf-8-sig")) if validity_path.exists() else {"valid": False, "error": "missing validity result"}
        runs.append(validity)
        backend, load = validity.get("backend", "unknown"), validity.get("load", "unknown")
        gw = {r.get("request_id"): r for r in read_json_lines(run_dir / "gateway.stdout.jsonl") if r.get("request_id") and r.get("msg") == "request"}
        mock = {r.get("request_id"): r for r in read_json_lines(run_dir / "mock.stderr.log") if r.get("request_id") and r.get("event") == "mock_request_stages"}
        csv_path = run_dir / "requests.csv"
        if not csv_path.exists():
            continue
        with csv_path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row.get("warmup", "").lower() == "true":
                    continue
                reqid = row.get("request_id", "")
                g, m = gw.get(reqid, {}), mock.get(reqid, {})
                candidate = stage_candidate(g, backend) or {}
                inputs = []
                for evidence in g.get("route_decision_evidence", []) or []:
                    if evidence.get("selected_backend") == backend:
                        inputs.extend(evidence.get("fields", []) or [])
                ages = [x["age_at_decision_ms"] for x in inputs if x.get("participated") and isinstance(x.get("age_at_decision_ms"), (int, float))]
                sources = Counter(x.get("source", "missing") for x in inputs if x.get("participated"))
                record = {
                    "request_id": reqid, "backend": backend, "load": load,
                    "length": row.get("max_tokens", ""), "status": row.get("status_code", ""),
                    "completion": nval(row, "completion_tokens"), "output_work": nval(m, "output_work_units"),
                    "prediction_ttft": nval(candidate, "predicted_ttft_ms"),
                    "actual_ttft_gateway": nval(g, "first_visible_ttft_ms"),
                    "actual_ttft_client": nval(row, "first_visible_content_ttft_ms"),
                    "prediction_tpot": nval(candidate, "predicted_tpot_ms"),
                    "actual_tpot_gateway": nval(g, "tpot_pure_ms"),
                    "actual_tpot_client": nval(row, "tpot_ms"),
                    "predicted_queue": nval(candidate, "predicted_queue_wait_ms"),
                    "predicted_prefill": nval(candidate, "predicted_prefill_ms"),
                    "base_tpot": nval(candidate, "service_curve_base_tpot_ms"),
                    "amplification": nval(candidate, "service_curve_amplification"),
                    "source": candidate.get("service_curve_source", "missing"),
                    "confidence": candidate.get("signal_confidence", "missing"),
                    "guard_penalty": max(0.0, (nval(candidate, "conservative_ttft_ms") or 0) - (nval(candidate, "predicted_ttft_ms") or 0)),
                    "residual_samples": candidate.get("ttft_residual_samples", 0),
                    "fallback": str(candidate.get("service_curve_source", "missing")).startswith("fallback_"),
                    "signal_age": median(ages) if ages else None,
                    "signal_sources": sources,
                    "gateway_decision_ms": nval(g, "gateway_decision_completed_elapsed_ms"),
                    "gateway_dispatch_ms": nval(g, "gateway_dispatch_started_elapsed_ms"),
                    "client_dispatch_lag": nval(row, "dispatch_lag_ms"),
                    "queue_rule": nval(m, "queue_rule_ms"), "queue_wall": nval(m, "queue_wall_ms"),
                    "prefill_rule": nval(m, "prefill_rule_ms"), "prefill_wall": nval(m, "prefill_wall_ms"),
                    "first_content_backend": nval(m, "first_content_elapsed_ms"),
                    "prefill_end_backend": nval(m, "prefill_end_elapsed_ms"),
                    "decode_wall_backend": nval(m, "decode_wall_ms"),
                    "decode_sleep_backend": nval(m, "decode_sleep_sum_ms"),
                    "mock_rule_tpot": (nval(m, "decode_sleep_sum_ms") / nval(m, "output_work_units")) if nval(m, "decode_sleep_sum_ms") is not None and nval(m, "output_work_units") else None,
                    "mock_status": m.get("status", "missing"),
                    "gateway_status": g.get("status", "missing"),
                    "cache": row.get("cache_status", ""),
                    "backend_id": row.get("backend_id", ""),
                    "dispatch_backend": m.get("backend_id", ""),
                    "request_error": row.get("error", ""),
                }
                groups[(backend, load, record["length"])].append(record)
    return groups, runs


def summarize(rows: list[dict]) -> dict:
    def nums(key): return [r[key] for r in rows if r[key] is not None]
    ttft_pairs = [(r["prediction_ttft"], r["actual_ttft_gateway"]) for r in rows if r["prediction_ttft"] is not None and r["actual_ttft_gateway"] is not None]
    tpot_pairs = [(r["prediction_tpot"], r["actual_tpot_gateway"]) for r in rows if r["prediction_tpot"] is not None and r["actual_tpot_gateway"] is not None]
    ttft_err = [actual - predicted for predicted, actual in ttft_pairs]
    tpot_err = [actual - predicted for predicted, actual in tpot_pairs]
    return {
        "n": len(rows), "pred_ttft": nums("prediction_ttft"), "actual_ttft": nums("actual_ttft_gateway"),
        "client_ttft": nums("actual_ttft_client"), "ttft_error": ttft_err,
        "ttft_under": [actual > predicted for predicted, actual in ttft_pairs],
        "pred_tpot": nums("prediction_tpot"), "actual_tpot": nums("actual_tpot_gateway"), "client_tpot": nums("actual_tpot_client"),
        "tpot_error": tpot_err, "tpot_under": [actual > predicted for predicted, actual in tpot_pairs],
        "pred_queue": nums("predicted_queue"), "pred_prefill": nums("predicted_prefill"),
        "queue_rule": nums("queue_rule"), "queue_wall": nums("queue_wall"),
        "prefill_rule": nums("prefill_rule"), "prefill_wall": nums("prefill_wall"),
        "delivery": [r["first_content_backend"] - r["prefill_end_backend"] for r in rows if r["first_content_backend"] is not None and r["prefill_end_backend"] is not None],
        "decode_wall": nums("decode_wall_backend"), "decode_sleep": nums("decode_sleep_backend"), "mock_rule_tpot": nums("mock_rule_tpot"),
        "base_tpot": nums("base_tpot"), "amplification": nums("amplification"),
        "guard_penalty": nums("guard_penalty"), "signal_age": nums("signal_age"),
        "fallback_n": sum(r["fallback"] for r in rows),
        "source": Counter(r["source"] for r in rows), "confidence": Counter(r["confidence"] for r in rows),
        "work_mismatch": sum(r["completion"] != r["output_work"] for r in rows if r["completion"] is not None and r["output_work"] is not None),
        "success": sum(str(r["status"]) == "200" and r["mock_status"] == "completed" for r in rows),
        "error_cancel_incomplete": sum(str(r["status"]) != "200" or r["mock_status"] != "completed" for r in rows),
        "other_backend": sum(r["backend_id"] != r["backend"] or r["dispatch_backend"] != r["backend"] for r in rows),
        "missing_request_id": sum(not r["request_id"] for r in rows),
        "dispatch_lag": nums("client_dispatch_lag"), "decision_ms": nums("gateway_decision_ms"), "dispatch_ms": nums("gateway_dispatch_ms"),
    }


def line(label: str, values: list[float], p=50) -> str:
    return fmt(quantile(values, p / 100))


def main():
    groups, runs = load_rows()
    lines = [
        "# RouteCache Gateway 服务曲线固定后端校准报告",
        "",
        "## 范围与口径",
        "",
        "本报告仅评估冻结矩阵中分别固定到 `diag-a` / `diag-b` 的请求，不对未派发候选估计实际延迟，也不把单后端数据外推为原多后端请求的反事实。误差只在该行确实派发到目标后端且具有预测与完成观测时计算。",
        "",
        "Mock `completion_tokens` / loadgen TPOT 分母是 `mock_output_work_unit` 数，不是真实 tokenizer token。预测、网关、Mock、客户端时间各按其来源时钟分析；request ID 只用于连接记录，不跨时钟相减。Gateway TTFT 与决策预测来自同一 Gateway 单调时钟；客户端另列。阶段 `delivery` 是 Mock 首可见内容时刻减 Mock prefill end，来源相同。",
        "",
        "配置、速率、120 measured requests/run、10 秒预热、16/64 模拟输出单位各半、batching=none、cache/L3/prefix/Mock prefix cache 关闭、prediction guard 关闭，以及有效性门均见 `pre-run-freeze.json`。最多 12 runs；最多 120 measured rows/run。样本仅作诊断，不据此宣称稳定 P99。",
        "",
        "## 按后端、负载档和输出工作量",
        "",
        "预测/实测列给 p50，括号给 p95；误差定义为实测 Gateway 值减预测值，正值代表预测低估。低估比例 = 实测 > 预测的有效配对请求数 / 有效配对数。队列与 prefill 阶段分别给 Mock 规则/实测墙钟 p50；首内容交付给 Mock 本地 prefill end 到首内容时间 p50。",
        "",
        "| 后端 | 负载 | max work units | 配对 n | TTFT 预测 / 实测 ms p50 (p95) | TTFT 误差 p50 / 低估比例 | TPOT 预测 / 实测 ms/unit p50 (p95) | TPOT 误差 p50 / 低估比例 | queue 预测 / 规则 / 墙钟 ms | prefill 预测 / 规则 / 墙钟 ms | 首内容交付 ms | Mock decode sleep/work ms/unit |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key in sorted(groups):
        backend, load, length = key
        s = summarize(groups[key])
        tt_pair = [(r["prediction_ttft"], r["actual_ttft_gateway"]) for r in groups[key] if r["prediction_ttft"] is not None and r["actual_ttft_gateway"] is not None]
        tp_pair = [(r["prediction_tpot"], r["actual_tpot_gateway"]) for r in groups[key] if r["prediction_tpot"] is not None and r["actual_tpot_gateway"] is not None]
        tt_err = [a-p for p,a in tt_pair]; tp_err = [a-p for p,a in tp_pair]
        tt_pred=[p for p,a in tt_pair]; tt_act=[a for p,a in tt_pair]; tp_pred=[p for p,a in tp_pair]; tp_act=[a for p,a in tp_pair]
        lines.append(
            f"| {backend} | {load} | {length} | {len(tt_pair)} / {len(tp_pair)} "
            f"| {line('',tt_pred)} ({line('',tt_pred,95)}) / {line('',tt_act)} ({line('',tt_act,95)}) "
            f"| {line('',tt_err)} / {pct([a>p for p,a in tt_pair])} "
            f"| {line('',tp_pred)} ({line('',tp_pred,95)}) / {line('',tp_act)} ({line('',tp_act,95)}) "
            f"| {line('',tp_err)} / {pct([a>p for p,a in tp_pair])} "
            f"| {line('',s['pred_queue'])} / {line('',s['queue_rule'])} / {line('',s['queue_wall'])} "
            f"| {line('',s['pred_prefill'])} / {line('',s['prefill_rule'])} / {line('',s['prefill_wall'])} "
            f"| {line('',s['delivery'])} | {line('',s['mock_rule_tpot'])} |"
        )

    lines += ["", "## 预测来源、保护项与计数对账", "", "| 后端 | 负载 | 长度 | 样本 | TPOT base p50 | amplification p50 | 预测 guard 加项 p50 | fallback 请求 | 信号来源计数 | confidence 计数 | 信号年龄 p50 ms | 工作量不一致 | 错误/取消/未完成 | 非目标后端 |", "|---|---|---:|---:|---:|---:|---:|---:|---|---|---:|---:|---:|---:|"]
    for key in sorted(groups):
        backend, load, length = key; s=summarize(groups[key])
        lines.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
            backend,load,length,s['n'],line('',s['base_tpot']),line('',s['amplification']),line('',s['guard_penalty']),s['fallback_n'],
            ", ".join(f"{k}:{v}" for k,v in sorted(s['source'].items())),
            ", ".join(f"{k}:{v}" for k,v in sorted(s['confidence'].items())),line('',s['signal_age']),s['work_mismatch'],s['error_cancel_incomplete'],s['other_backend']))

    lines += ["", "## 完成状态、派发延迟及请求关联", "", "| run | 有效 | rows | warmup | measured | gateway | Mock stages | ID join errors | output mismatches | route errors |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in runs:
        lines.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(r.get('run','?'),r.get('valid',False),r.get('rows','?'),r.get('warmup','?'),r.get('measured','?'),r.get('gateway_rows','?'),r.get('mock_stage_rows','?'),r.get('id_join_errors','?'),r.get('output_reconcile_errors','?'),r.get('route_errors','?')))
    allrows = [r for rs in groups.values() for r in rs]
    lines += ["", f"Measured rows retained: {len(allrows)}. Client dispatch lag p50/p95: {line('',[r['client_dispatch_lag'] for r in allrows if r['client_dispatch_lag'] is not None])} / {line('',[r['client_dispatch_lag'] for r in allrows if r['client_dispatch_lag'] is not None],95)} ms. Gateway request-receive-to-decision-complete p50: {line('',[r['gateway_decision_ms'] for r in allrows if r['gateway_decision_ms'] is not None])} ms. Gateway request-receive-to-dispatch p50: {line('',[r['gateway_dispatch_ms'] for r in allrows if r['gateway_dispatch_ms'] is not None])} ms. These values stay within their own clocks.", ""]
    lines += ["## TPOT measurement meaning", "", "The configured Mock TPOT is milliseconds per Mock decode work unit. The prediction uses milliseconds per output work unit after its service amplification. loadgen/Gateway observed TPOT divides the first-visible-content-to-last-visible-content decode window by `completion_tokens - 1`; the Mock emits up to eight units per SSE content event, so the first content arrives only after several decode steps, while the denominator still counts all usage units minus one. This is a different observation window from per-step configured delay. The table reports it explicitly as ms/unit; it must not be called real-token TPOT. Compare configured base to `actual decode_sleep_sum / output_work_units` as the direct Mock rule check, and compare service prediction to the observed gateway/client estimator separately.", ""]
    lines += ["## Interpretation and next decision", "", "This report is diagnostic evidence for fixed-backend load conditions only. Any repair decision must classify the largest prediction error by queue, prefill, first-content delivery, TPOT estimator semantics, fallback, or service-curve load amplification. In particular, a service-curve amplification under Mock `batching=none` is a prediction protection term, not measured Mock service time. If that term is supported only by absent load-response evidence, the follow-up is a minimal workload-signal shadow input, not an automatic routing change. No candidate set expansion or controller change is made by this diagnostic.", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
