"""Summarize frozen Mock route runs without filtering or rewriting raw inputs."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path


def q(values: list[float], p: float):
    values = sorted(values)
    if not values:
        return None
    pos = (len(values) - 1) * p
    lo, hi = math.floor(pos), math.ceil(pos)
    return values[lo] if lo == hi else values[lo] + (values[hi] - values[lo]) * (pos - lo)


def load_json_lines(path: Path):
    rows = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        at = line.find("{")
        if at >= 0:
            try:
                rows.append(json.loads(line[at:]))
            except json.JSONDecodeError:
                pass
    return rows


def analyze_run(directory: Path):
    validity = json.loads((directory / "run-validity.json").read_text(encoding="utf-8-sig"))
    csv_rows = list(csv.DictReader((directory / "requests.csv").open(encoding="utf-8-sig", newline=""))) if (directory / "requests.csv").exists() else []
    measured = [r for r in csv_rows if r.get("warmup", "").lower() != "true"]
    stage_rows = []
    for node in ("A", "B"):
        stage_rows += [r for r in load_json_lines(directory / f"{node}.stderr.log") if r.get("event") == "mock_request_stages"]
    stage_by_id = {r.get("request_id"): r for r in stage_rows}
    joins = [stage_by_id[r["request_id"]] for r in measured if r.get("request_id") in stage_by_id]
    ttft = [float(r["first_visible_content_ttft_ms"]) for r in measured if r.get("first_visible_content_ttft_ms")]
    tpot = [float(s["decode_wall_ms"]) / float(s["output_work_units"]) for s in joins if float(s.get("output_work_units", 0)) > 0 and s.get("status") == "completed"]
    queue = [float(s["queue_wall_ms"]) for s in joins if s.get("status") == "completed"]
    allocations = {}
    by_tier = {}
    max_wait = 0.0
    for r in measured:
        node = r.get("backend_id", "")
        allocations[node] = allocations.get(node, 0) + 1
        tier = r.get("length_tier", "unknown")
        by_tier.setdefault(tier, []).append(float(r["first_visible_content_ttft_ms"]) if r.get("first_visible_content_ttft_ms") else math.nan)
        if r.get("total_ms"):
            max_wait = max(max_wait, float(r["total_ms"]))
    return {
        "validity": validity,
        "n": len(measured),
        "ttft": {f"p{int(p*100)}": q(ttft, p) for p in (.50, .95, .99)},
        "tpot": {f"p{int(p*100)}": q(tpot, p) for p in (.50, .95, .99)},
        "queue": {f"p{int(p*100)}": q(queue, p) for p in (.50, .95, .99)},
        "allocation": allocations,
        "tiers": {k: {"n": sum(math.isfinite(x) for x in v), "ttft_p99": q([x for x in v if math.isfinite(x)], .99)} for k, v in by_tier.items()},
        "longest_total_ms": max_wait,
        "errors": sum(1 for r in measured if r.get("status_code") != "200" or r.get("error") or r.get("in_flight", "").lower() == "true"),
        "actual_rps": validity.get("actual_arrival_rps"),
        "dispatch_p95": validity.get("dispatch_p95_ms"),
        "dispatch_p99": validity.get("dispatch_p99_ms"),
    }


def pct_improvement(base, candidate):
    if base is None or candidate is None or base <= 0:
        return None
    return 100 * (base - candidate) / base


def fmt(value, digits=2):
    return "—" if value is None else f"{value:.{digits}f}"


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    exp = root / "experiments" / "MOCK-ROUTING-GENERALIZATION-20261001"
    v2 = root / "experiments" / "MOCK-ROUTING-GENERALIZATION-20261001-v2"
    runs = {}
    for run_dir in (exp / "raw" / "route").glob("*"):
        if (run_dir / "run-validity.json").exists():
            runs[run_dir.name] = analyze_run(run_dir)
    for run_dir in (v2 / "raw" / "route").glob("*"):
        if (run_dir / "run-validity.json").exists():
            runs[run_dir.name] = analyze_run(run_dir)

    lines = ["# Mock 路由泛化结果", "", "日期：2026-10-01（Asia/Shanghai）。本报告仅为 Mock 结果；真实模型和 race 未验证。", "", "## 每 run 结果", "", "| 场景 / 策略 / 重复 | 有效性 | n | 实际 req/s | 派发 P95/P99 ms | TTFT P50/P95/P99 ms | TPOT P50/P95/P99 ms/unit | 队列 P99 ms | 后端分配 A/B | 错误 | 最长总时延 ms |", "|---|---:|---:|---:|---:|---|---|---:|---|---:|---:|"]
    for name in sorted(runs):
        x = runs[name]; v = x["validity"]
        t = x["ttft"]; d = x["tpot"]; a = x["allocation"]
        lines.append(f"| {name} | {'VALID' if v.get('valid') else 'INVALID'} | {x['n']} | {fmt(x['actual_rps'])} | {fmt(x['dispatch_p95'])}/{fmt(x['dispatch_p99'])} | {fmt(t['p50'])}/{fmt(t['p95'])}/{fmt(t['p99'])} | {fmt(d['p50'])}/{fmt(d['p95'])}/{fmt(d['p99'])} | {fmt(x['queue']['p99'])} | {a.get('A',0)}/{a.get('B',0)} | {x['errors']} | {fmt(x['longest_total_ms'])} |")
    lines += ["", "## 新策略相对两个基线", "", "仅在同一场景的 paired runs 均 VALID 时计算；INVALID 原始分位保留在上表但不作收益结论。", "", "| 场景 / 重复 | 对比基线 | TTFT P99 改善 % | TPOT P99 改善 % | 同时达到 30%/20% |", "|---|---|---:|---:|---|"]
    comparisons = []
    for scene in ("heterogeneous-knee", "burst-hotspot-recovery"):
        for repeat in (1, 2):
            candidate = runs.get(f"{scene}-new-rep{repeat}")
            for baseline in ("round_robin", "legacy"):
                base = runs.get(f"{scene}-{baseline}-rep{repeat}")
                if not candidate or not base or not candidate["validity"].get("valid") or not base["validity"].get("valid"):
                    lines.append(f"| {scene} / rep{repeat} | {baseline} | 不可计算（paired run INVALID / 缺失） | — | — |")
                    continue
                ti = pct_improvement(base["ttft"]["p99"], candidate["ttft"]["p99"])
                di = pct_improvement(base["tpot"]["p99"], candidate["tpot"]["p99"])
                passed = ti is not None and di is not None and ti >= 30 and di >= 20
                comparisons.append((scene, repeat, baseline, ti, di))
                lines.append(f"| {scene} / rep{repeat} | {baseline} | {fmt(ti)} | {fmt(di)} | {'是' if passed else '否'} |")
    lines += ["", "## 数据有效性与边界", ""]
    for name, x in sorted(runs.items()):
        v = x["validity"]
        if not v.get("valid"):
            reasons = "; ".join(v.get("invalid_reasons", []))
            lines.append(f"- `{name}` 保留为 INVALID：{reasons}。")
    lines += ["", "预测误差、预测选点与实测收益须分别解读。此批记录未采集/未生成可配对预测误差汇总，故不从服务曲线预测值推断收益。实测 TPOT 只用 Mock 完成 decode wall 除以输出工作单位。", ""]
    out = exp / "MOCK-ROUTING-GENERALIZATION-REPORT.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
