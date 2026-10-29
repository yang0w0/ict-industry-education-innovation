#!/usr/bin/env python3
"""Segment the gateway's TTFT and TPOT into comparable phases.

Why this exists
---------------
The gateway used to expose isolated timing fields (queue_wait_ms,
semantic_query_ms, stage_prefill_ms, conn_wait_ms). Each one is correct on its
own, but they do not share an origin or an end point, so the question
"which phase contributes the P99 tail?" had no answer: not because the data
was missing, but because the data could not be subtracted.

With `metrics.latency_phases.enabled`, every request carries a
`phase_segments` object in the access log. Every segment is measured inside
the gateway process with one monotonic origin, so the segments of one request
are directly comparable and their sum is the accounted part of the request.

This script turns that log into the two tables that decide where to work next:

  * TTFT: share of each phase inside the slowest 1% of requests.
  * TPOT: share of decode / batch wait / prefill interference in the slowest 1%.

A segment that was not observed is **absent**, never zero. The coverage ratio
tells the reader how much of the tail the table actually accounts for; a high
share computed over a small coverage is not an answer.

  python tests/tail-opt/analyze_phases.py --log <gateway.jsonl> [--out report.json]
  python tests/tail-opt/analyze_phases.py --log <gateway.jsonl> --markdown
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

TTFT_TOP_PHASES = [
    "gateway_auth",
    "gateway_parse",
    "cache_exact",
    "cache_semantic",
    "queue_wait",
    "dispatch",
    "retry",
    "upstream_headers",
    "first_token",
]

# upstream_headers 的内部子段。它们**不在**顶层可加构成里：
# 与 upstream_headers 相加会把同一段时间算两遍。
UPSTREAM_SUB_PHASES = ["conn_wait", "backend_queue", "prefill"]

TPOT_WINDOW_PHASES = ["batch_wait", "prefill_interference"]


def percentile(values: list[float], p: float):
    """Nearest-rank percentile.

    Nearest rank (not interpolation) because these numbers are read as
    "the slowest bucket", not as a smooth interpolation between samples.
    """
    if not values:
        return None
    ordered = sorted(values)
    rank = math.ceil(p * len(ordered)) - 1
    rank = max(0, min(rank, len(ordered) - 1))
    return ordered[rank]


def load_requests(path: Path) -> list[dict]:
    rows: list[dict] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("msg") != "request":
                continue
            rows.append(record)
    return rows


def segments_of(record: dict) -> dict[str, float]:
    raw = record.get("phase_segments")
    if not isinstance(raw, dict):
        return {}
    out: dict[str, float] = {}
    for key, value in raw.items():
        if not key.endswith("_ms"):
            continue
        try:
            out[key[: -len("_ms")]] = float(value)
        except (TypeError, ValueError):
            continue
    return out


def ttft_ms(record: dict):
    for key in ("first_visible_ttft_ms", "ttft_ms"):
        value = record.get(key)
        if value is None:
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return None


def tpot_ms(record: dict):
    """Pure-decode TPOT: the decode window, not the inclusive one.

    The inclusive `tpot_ms` contains queueing; the tail question here is
    about the decode phase itself, so the window measurement is used.
    """
    segments = segments_of(record)
    decode = segments.get("decode")
    if decode and decode > 0:
        return decode
    return None


def summarize_ttft(rows: list[dict], slow_fraction: float) -> dict:
    """TTFT is an **additive** decomposition.

    The top-level phases sum to the accounted part of TTFT; the coverage
    ratio tells the reader how much of the tail the table explains.
    `conn_wait` / `backend_queue` / `prefill` are sub-segments of
    `upstream_headers` and are reported separately: adding them to the top
    level would count the same milliseconds twice.
    """
    samples = []
    for record in rows:
        value = ttft_ms(record)
        if value is None:
            continue
        samples.append((value, segments_of(record), record.get("backend_id") or "unassigned"))
    if not samples:
        return {"observed": 0, "note": "没有可观测样本：确认 metrics.latency_phases.enabled 已开启"}

    values = [s[0] for s in samples]
    samples.sort(key=lambda s: s[0])
    slow_n = max(1, int(math.ceil(len(samples) * slow_fraction)))
    slow = samples[-slow_n:]

    top_sums = {name: 0.0 for name in TTFT_TOP_PHASES}
    sub_sums = {name: 0.0 for name in UPSTREAM_SUB_PHASES}
    observed_counts = {name: 0 for name in TTFT_TOP_PHASES}
    accounted = 0.0
    total = 0.0
    for value, segments, _ in slow:
        total += value
        for name in TTFT_TOP_PHASES:
            if name in segments:
                top_sums[name] += segments[name]
                observed_counts[name] += 1
                accounted += segments[name]
        for name in UPSTREAM_SUB_PHASES:
            if name in segments:
                sub_sums[name] += segments[name]

    share = {name: (top_sums[name] / accounted if accounted > 0 else 0.0) for name in TTFT_TOP_PHASES}
    mean = {name: (top_sums[name] / slow_n if slow_n else 0.0) for name in TTFT_TOP_PHASES}

    upstream_total = top_sums["upstream_headers"]
    breakdown = dict(sub_sums)
    explained = sum(sub_sums.values())
    if upstream_total > explained:
        breakdown["upstream_other"] = upstream_total - explained
    breakdown_share = (
        {name: value / upstream_total for name, value in breakdown.items()} if upstream_total > 0 else {}
    )

    by_instance: dict[str, int] = {}
    for _, _, instance in slow:
        by_instance[instance] = by_instance.get(instance, 0) + 1

    return {
        "observed": len(samples),
        "p50_ms": percentile(values, 0.50),
        "p90_ms": percentile(values, 0.90),
        "p99_ms": percentile(values, 0.99),
        "max_ms": percentile(values, 1.0),
        "slow_tail": {
            "count": slow_n,
            "fraction": slow_fraction,
            "total_ms": total,
            "accounted_ms": accounted,
            "coverage_ratio": (accounted / total) if total > 0 else 0.0,
            "phase_share": share,
            "phase_mean_ms": mean,
            "phase_observed": observed_counts,
            "upstream_breakdown": breakdown_share,
            "upstream_breakdown_ms": breakdown,
            "by_instance": by_instance,
        },
    }


def summarize_tpot(rows: list[dict], slow_fraction: float) -> dict:
    """TPOT is a **window**, not an additive decomposition.

    `decode` is the window itself; `batch_wait` and `prefill_interference`
    are quantities *inside* that window (and may overlap each other), so they
    are reported as a share of the window and may add up to more than 100%.
    """
    samples = []
    for record in rows:
        segments = segments_of(record)
        window = segments.get("decode")
        if not window or window <= 0:
            continue
        samples.append((window, segments, record.get("backend_id") or "unassigned"))
    if not samples:
        return {"observed": 0, "note": "没有可观测的解码窗口"}

    values = [s[0] for s in samples]
    samples.sort(key=lambda s: s[0])
    slow_n = max(1, int(math.ceil(len(samples) * slow_fraction)))
    slow = samples[-slow_n:]

    sums = {name: 0.0 for name in TPOT_WINDOW_PHASES}
    counts = {name: 0 for name in TPOT_WINDOW_PHASES}
    total = 0.0
    for value, segments, _ in slow:
        total += value
        for name in TPOT_WINDOW_PHASES:
            if name in segments:
                sums[name] += segments[name]
                counts[name] += 1

    share = {name: (sums[name] / total if total > 0 else 0.0) for name in TPOT_WINDOW_PHASES}
    mean = {name: (sums[name] / slow_n if slow_n else 0.0) for name in TPOT_WINDOW_PHASES}

    by_instance: dict[str, int] = {}
    for _, _, instance in slow:
        by_instance[instance] = by_instance.get(instance, 0) + 1

    return {
        "observed": len(samples),
        "p50_ms": percentile(values, 0.50),
        "p90_ms": percentile(values, 0.90),
        "p99_ms": percentile(values, 0.99),
        "max_ms": percentile(values, 1.0),
        "slow_tail": {
            "count": slow_n,
            "fraction": slow_fraction,
            "total_ms": total,
            "window_share": share,
            "window_mean_ms": mean,
            "window_observed": counts,
            "by_instance": by_instance,
        },
    }


def verdict(summary: dict) -> dict:
    """Turn the table into the decision the plan actually asks for.

    The plan's rule: if the queue segment is a single-digit share of the TTFT
    tail, routing and scheduling work should not be the next move.
    """
    if not summary or not summary.get("observed"):
        return {"available": False}
    slow = summary.get("slow_tail", {})
    share = slow.get("phase_share", {})
    coverage = slow.get("coverage_ratio", 0.0)
    queue_share = share.get("queue_wait")
    notes = []
    if coverage < 0.8:
        notes.append(
            f"覆盖率仅 {coverage:.1%}：未观测段较多，占比只能用于已计入部分，不足以单独定论"
        )
    if queue_share is None:
        verdict_value = "unknown"
    elif queue_share < 0.10:
        verdict_value = "queue_is_not_the_tail"
        notes.append(f"排队段占慢尾 {queue_share:.2%}（个位数）：按既定判据，暂不动路由与调度")
    else:
        verdict_value = "queue_matters"
        notes.append(f"排队段占慢尾 {queue_share:.2%}：排队确实是尾部来源之一")
    return {
        "available": True,
        "queue_share": queue_share,
        "signal": verdict_value,
        "notes": notes,
    }


def markdown(report: dict) -> str:
    lines = ["# 分段归因报告", ""]
    for name, key in (("TTFT", "ttft"), ("TPOT", "tpot")):
        summary = report.get(key, {})
        if not summary.get("observed"):
            lines.append(f"## {name}")
            lines.append("")
            lines.append(f"无可观测样本：{summary.get('note', '')}")
            lines.append("")
            continue
        slow = summary.get("slow_tail", {})
        lines.append(f"## {name}")
        lines.append("")
        lines.append(
            f"样本 {summary['observed']} 条；P50 {summary['p50_ms']:.1f}ms；"
            f"P90 {summary['p90_ms']:.1f}ms；P99 {summary['p99_ms']:.1f}ms；"
            f"max {summary['max_ms']:.1f}ms"
        )
        lines.append("")
        if key == "ttft":
            lines.append(
                f"最慢 {slow['count']} 条（{slow['fraction']:.2%}）："
                f"合计 {slow['total_ms']:.1f}ms，已计入 {slow['accounted_ms']:.1f}ms，"
                f"覆盖率 {slow['coverage_ratio']:.1%}"
            )
            lines.append("")
            lines.append("| 段（可加） | 占比 | 均值 ms | 观测条数 |")
            lines.append("| --- | ---: | ---: | ---: |")
            for phase, value in sorted(slow["phase_share"].items(), key=lambda kv: -kv[1]):
                lines.append(
                    f"| {phase} | {value:.2%} | {slow['phase_mean_ms'].get(phase, 0):.2f} | "
                    f"{slow['phase_observed'].get(phase, 0)} |"
                )
            lines.append("")
            breakdown = slow.get("upstream_breakdown", {})
            if breakdown:
                lines.append("upstream_headers 内部构成：")
                lines.append("")
                lines.append("| 子段 | 占上游窗口 | 合计 ms |")
                lines.append("| --- | ---: | ---: |")
                for phase, value in sorted(breakdown.items(), key=lambda kv: -kv[1]):
                    lines.append(
                        f"| {phase} | {value:.2%} | "
                        f"{slow.get('upstream_breakdown_ms', {}).get(phase, 0):.1f} |"
                    )
                lines.append("")
        else:
            lines.append(
                f"最慢 {slow['count']} 条（{slow['fraction']:.2%}）："
                f"解码窗口合计 {slow['total_ms']:.1f}ms"
            )
            lines.append("")
            lines.append("| 窗口内量 | 占窗口 | 均值 ms | 观测条数 |")
            lines.append("| --- | ---: | ---: | ---: |")
            for phase, value in sorted(slow["window_share"].items(), key=lambda kv: -kv[1]):
                lines.append(
                    f"| {phase} | {value:.2%} | {slow['window_mean_ms'].get(phase, 0):.2f} | "
                    f"{slow.get('window_observed', {}).get(phase, 0)} |"
                )
            lines.append("")
        lines.append("慢尾落在实例上：" + "，".join(
            f"{k}={v}" for k, v in sorted(slow["by_instance"].items(), key=lambda kv: -kv[1])
        ))
        lines.append("")
    signal = report.get("signal", {})
    if signal.get("available"):
        lines.append("## 判断信号")
        lines.append("")
        lines.append(f"结论：{signal.get('signal')}")
        for note in signal.get("notes", []):
            lines.append(f"- {note}")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True, help="网关访问日志（JSONL）")
    ap.add_argument("--slow-fraction", type=float, default=0.01)
    ap.add_argument("--out", help="写出 JSON 报告的路径")
    ap.add_argument("--markdown", action="store_true", help="打印 Markdown 表格")
    args = ap.parse_args()

    rows = load_requests(Path(args.log))
    ttft = summarize_ttft(rows, args.slow_fraction)
    tpot = summarize_tpot(rows, args.slow_fraction)
    report = {
        "log": str(args.log),
        "requests": len(rows),
        "ttft": ttft,
        "tpot": tpot,
        "signal": verdict(ttft),
    }
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.markdown:
        print(markdown(report))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
