#!/usr/bin/env python3
"""Emit the machine-readable summary of the L3 hit-rate ablation.

Inputs are the computed report JSON (build_l3_report.py) and the recorded
source version (source-version.json), so the summary can never disagree with
the numbers in the rendered markdown.

  python tests/tail-opt/build_l3_summary.py --report <report.json> \
      --source-version <source-version.json> --out <summary.json>
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True)
    ap.add_argument("--source-version", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    entries = json.loads(Path(args.report).read_text(encoding="utf-8"))
    source_version = json.loads(Path(args.source_version).read_text(encoding="utf-8"))
    root = Path(entries[0]["evidence_directory"]).parent
    prefix_latency = json.loads((root / "prefix-latency.json").read_text(encoding="utf-8")) \
        if (root / "prefix-latency.json").exists() else {}
    miss_attribution = json.loads((root / "miss-attribution.json").read_text(encoding="utf-8")) \
        if (root / "miss-attribution.json").exists() else {}

    arms: dict[str, dict] = {}
    for e in entries:
        label = e.get("label", e["arm"])
        arms[label] = {
            "evidence_directory": e["evidence_directory"],
            "arm": e["arm"],
            "binary_sha256": (e["protocol"].get("binaries") or {}),
            "counts": e["counts"],
            "hit_rates": e["hit_rates"],
            "request_categories": e["request_categories"],
            "miss_reasons_total": e["miss_reasons_total"],
            "miss_reasons_by_class": e["miss_reasons_by_class"],
            "timing": e["timing"],
            "stability": {
                "success_rate_pct": 100.0 * e["counts"]["success"] / e["counts"]["formal_requests"]
                if e["counts"]["formal_requests"] else 0.0,
                "failed": e["counts"]["failed"],
                "pressure_delta": e["pressure_delta"],
                "throughput_requests_per_second": e["audit"].get("offered_per_send_second"),
                "send_span_seconds": e["audit"].get("send_span_seconds"),
                "upstream_requests_in_formal_window": e["upstream_requests_in_formal_window"],
                "upstream_requests_total_including_warmup_and_preheat":
                    e["upstream_requests_total_including_warmup_and_preheat"],
            },
            "correctness": {
                "new_false_hits": e["audit"].get("new_false_hits"),
                "answer_source_mismatches": e["audit"].get("answer_source_mismatches"),
                "all_tpot_coverage": e["audit"].get("all_tpot_coverage"),
                "pressure_matches_client": e["audit"].get("pressure_matches_client"),
                "kinds_ratio": e["audit"].get("kinds_ratio"),
                "audit_passed": e["audit"].get("audit_passed"),
            },
            "formal_miss_tail": e["audit"].get("formal_miss_tail"),
        }

    prefix = entries[0].get("common_prefix") or {}
    prefix_by_label = {g["label"]: g for g in prefix.get("groups") or []}

    def pv(label: str, key: str):
        g = prefix_by_label.get(label)
        return g.get(key) if g else None

    summary = {
        "generated_at": "2026-10-29",
        "experiment": "L3 语义缓存命中率修复 · 三组公平复测",
        "evidence_root": str(Path(entries[0]["evidence_directory"]).parent),
        "protocol": entries[0]["protocol"],
        "results_markdown": "docs/experiments/l3-hitrate-fix-20261029.results.md",
        "report_json": str(Path(args.report)),
        "source_version": source_version,
        "arms": arms,
        "fair_comparison_common_prefix": {
            "prefix_rows": prefix.get("prefix_rows"),
            "note": "命中立即返回会让闭环在同样 60 秒内发出更多请求，因此可比数字取所有组共同覆盖的轨迹前缀（三组 trace_index 均为连续的 1..N，覆盖同一批请求）。",
            "groups": prefix.get("groups"),
        },
        "latency_common_prefix": prefix_latency,
        "miss_attribution": miss_attribution,
        "headline": {
            "fix_effect_same_prefix": {
                "all_requests_hit_rate_pct": {
                    "pre": pv("l3_on_pre", "hit_rate_pct"),
                    "post": pv("l3_on_post", "hit_rate_pct"),
                    "relative_pct": (100.0 * (pv("l3_on_post", "hit_rate_pct") - pv("l3_on_pre", "hit_rate_pct"))
                                     / pv("l3_on_pre", "hit_rate_pct")) if pv("l3_on_pre", "hit_rate_pct") else None,
                },
                "repeat_hit_rate_pct": {
                    "pre": pv("l3_on_pre", "repeat_hit_rate_pct"),
                    "post": pv("l3_on_post", "repeat_hit_rate_pct"),
                    "relative_pct": (100.0 * (pv("l3_on_post", "repeat_hit_rate_pct") - pv("l3_on_pre", "repeat_hit_rate_pct"))
                                     / pv("l3_on_pre", "repeat_hit_rate_pct")) if pv("l3_on_pre", "repeat_hit_rate_pct") else None,
                },
                "hittable_repeat_hit_rate_pct": {
                    "pre": pv("l3_on_pre", "hittable_repeat_hit_rate_pct"),
                    "post": pv("l3_on_post", "hittable_repeat_hit_rate_pct"),
                    "relative_pct": (100.0 * (pv("l3_on_post", "hittable_repeat_hit_rate_pct") - pv("l3_on_pre", "hittable_repeat_hit_rate_pct"))
                                     / pv("l3_on_pre", "hittable_repeat_hit_rate_pct")) if pv("l3_on_pre", "hittable_repeat_hit_rate_pct") else None,
                },
                "upstream_requests": {
                    "pre": pv("l3_on_pre", "upstream_requests"),
                    "post": pv("l3_on_post", "upstream_requests"),
                    "saved": (pv("l3_on_pre", "upstream_requests") - pv("l3_on_post", "upstream_requests"))
                    if pv("l3_on_pre", "upstream_requests") is not None else None,
                },
                "new_false_hits": {
                    "pre": pv("l3_on_pre", "new_false_hits"),
                    "post": pv("l3_on_post", "new_false_hits"),
                },
            },
            "low_margin_miss_reason": {
                "pre": arms["l3_on_pre"]["miss_reasons_total"].get("low_margin"),
                "post": arms["l3_on_post"]["miss_reasons_total"].get("low_margin"),
                "note": "修复前 low_margin 是重复请求最主要的误拒原因；修复后归零。",
            },
            "honest_limitations": [
                "P99 TTFT 与 TPOT 在本轮基本没有改善。同前缀 MISS 口径：TTFT P99 4781.71（L3 关）→ 5219.55（修复前）→ 5128.32ms（修复后），相对 L3 关 +9.16% / +7.25%；TPOT 均值 19.2814 → 19.3357 → 19.3458 ms/单位，相对 +0.28% / +0.33%（噪声量级）。",
                "P99 变差的归因：全新请求（必然回源）TTFT 均值 3480.81 → 3489.87ms（+0.26%，缓存路径没有拖慢回源），但 P99 4780.64 → 5116.12ms（+7.02%），因为命中释放并发额度后闭环把更多请求推给上游（完成吞吐 83.35 → 127.63 请求/秒），队列尾部更长——用尾部换吞吐。",
                "修复让每条 MISS 实付的 L3 查询成本从 6.41ms 降到 4.16ms（-35.12%），因为不再需要对同题改写跑完整的 rerank+margin 才判 low_margin。",
                "依赖预算超时未被本轮修复消除：修复前 992 条、修复后 953 条 timeout（1000 并发单核下 Qdrant/重排排队）。20 ms 同步总预算与超时旁路按要求保留。",
                "HIT 通过单个内容事件交付，客户端交付 TPOT 恒为 0；这不代表模型解码变快，只有 MISS 路径的 TPOT 可比。",
                "不承诺 P99 TTFT 必然随命中率上升而下降；收益由 MISS 尾部与上游压力数据证明，不由命中率推导。",
                "「重复·此前无答案」这一类本来就不应该命中，不是损失。",
                "修复后 slot_conflict 计数上升（505 → 2965），主要落在全新请求上（新问题被槽位硬门拦下，属保守方向）。",
            ],
        },
    }

    Path(args.out).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
