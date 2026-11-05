#!/usr/bin/env python3
"""Latency on the common trace prefix, per group.

The full-window averages are not comparable across groups: a group with more
hits sends more requests inside the same 60 s, and every hit lands in the "all"
bucket with a ~8 ms TTFT and a TPOT of 0.  This script recomputes TTFT and
client-delivery TPOT over the prefix that every group covered, split by
HIT / MISS, so the MISS path can be compared like for like.

  python tests/tail-opt/analyze_prefix_latency.py --evidence <dir> [...] --out <json>
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


def percentile(values: list[float], p: float):
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(values) - 1) * p
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    frac = rank - lo
    return ordered[lo] * (1 - frac) + ordered[hi] * frac


def mean(values: list[float]):
    return sum(values) / len(values) if values else None


def rows_of(evidence: Path) -> list[dict]:
    arm = [p for p in evidence.iterdir() if p.is_dir() and (p / "measured" / "requests.csv").exists()]
    if not arm:
        raise SystemExit(f"no measured arm under {evidence}")
    with (arm[0] / "measured" / "requests.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    formal = [r for r in rows if r.get("request_state") != "outside_send_window" and r.get("warmup") != "true"]
    formal.sort(key=lambda r: int(r["trace_index"]))
    return formal


def measure(rows: list[dict]) -> dict:
    ttfts, tpots = [], []
    for r in rows:
        raw = r.get("first_content_elapsed_ns") or ""
        visible = r.get("first_visible_content_ttft_ms") or ""
        if raw:
            ttfts.append(int(raw) / 1e6)
        elif visible:
            ttfts.append(float(visible))
        first = r.get("first_content_elapsed_ns") or ""
        last = r.get("last_content_elapsed_ns") or ""
        try:
            completion = int(r.get("completion_tokens") or "0")
        except ValueError:
            completion = 0
        if first and last and completion > 1:
            tpots.append((int(last) - int(first)) / 1e6 / (completion - 1))
    return {
        "count": len(rows),
        "ttft_mean_ms": mean(ttfts),
        "ttft_p99_ms": percentile(ttfts, 0.99),
        "ttft_max_ms": max(ttfts) if ttfts else None,
        "tpot_mean_ms": mean(tpots),
        "tpot_p99_ms": percentile(tpots, 0.99),
        "tpot_observed": len(tpots),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", action="append", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    groups = {}
    limit = None
    for item in args.evidence:
        evidence = Path(item)
        label_file = evidence / "label.json"
        label = json.loads(label_file.read_text(encoding="utf-8")).get("label") if label_file.exists() else evidence.name
        rows = rows_of(evidence)
        if limit is None:
            limit = len(rows)
        prefix = rows[:limit]

        def split(source: list[dict]) -> tuple[list[dict], list[dict]]:
            hits = [r for r in source if r.get("cache_status") in {"HIT", "MERGED"}]
            misses = [r for r in source if r.get("cache_status") == "MISS"]
            return hits, misses

        full_hits, full_misses = split(rows)
        pre_hits, pre_misses = split(prefix)
        groups[label] = {
            "evidence_directory": str(evidence),
            "full_window": {
                "all": measure(rows),
                "hit": measure(full_hits),
                "miss": measure(full_misses),
                "rows": len(rows),
            },
            "common_prefix": {
                "rows": len(prefix),
                "all": measure(prefix),
                "hit": measure(pre_hits),
                "miss": measure(pre_misses),
            },
        }

    out = {
        "prefix_rows": limit,
        "note": "同前缀 = 三组都覆盖到的前 N 条请求（trace_index 连续，同一批请求）。"
                "HIT 通过单个内容事件交付 → 交付 TPOT 恒为 0，不代表模型解码变快；只有 MISS 路径可比。",
        "groups": groups,
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    for label, g in groups.items():
        print(f"\n=== {label} ===")
        for scope in ("full_window", "common_prefix"):
            s = g[scope]
            print(f"  {scope} rows={s['rows']}")
            for key in ("all", "hit", "miss"):
                m = s[key]
                if not m["count"]:
                    print(f"    {key:5} n=0")
                    continue
                print(f"    {key:5} n={m['count']:5}  TTFT mean={m['ttft_mean_ms']:.2f} p99={m['ttft_p99_ms']:.2f} max={m['ttft_max_ms']:.2f}"
                      f"  |  TPOT mean={m['tpot_mean_ms']:.4f} p99={m['tpot_p99_ms']:.4f}")


if __name__ == "__main__":
    main()
