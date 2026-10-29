#!/usr/bin/env python3
"""Measure the L3 query latency distribution from the gateway access log.

`semantic_query_ms` is the wall time of the synchronous L3 lookup. Comparing it
with the configured query budget shows whether the budget is the binding
constraint and how much of the lookup budget is spent before the decision.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(ordered) - 1) * p
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    frac = rank - lo
    return ordered[lo] * (1 - frac) + ordered[hi] * frac


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--budget", type=float, default=45.0)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    by_reason: dict[str, list[float]] = defaultdict(list)
    all_lat: list[float] = []
    total = 0
    with open(args.log, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            if "semantic_query_ms" not in d:
                continue
            ms = float(d["semantic_query_ms"])
            reason = d.get("semantic_reason") or ""
            by_reason[reason].append(ms)
            all_lat.append(ms)
            total += 1

    print(f"lookups with timing: {total}")
    print(f"{'reason':22} {'n':>6} {'mean':>9} {'p50':>9} {'p95':>9} {'p99':>9} {'max':>9} {'>budget':>9}")
    for reason in sorted(by_reason, key=lambda r: -len(by_reason[r])):
        v = by_reason[reason]
        over = sum(1 for x in v if x > args.budget)
        print(f"{reason:22} {len(v):6} {sum(v)/len(v):9.2f} {percentile(v,0.50):9.2f} {percentile(v,0.95):9.2f} "
              f"{percentile(v,0.99):9.2f} {max(v):9.2f} {over:9}")
    print()
    print(f"ALL n={len(all_lat)} mean={sum(all_lat)/len(all_lat):.2f} "
          f"p50={percentile(all_lat,0.5):.2f} p95={percentile(all_lat,0.95):.2f} "
          f"p99={percentile(all_lat,0.99):.2f} max={max(all_lat):.2f}")
    print(f"budget={args.budget}ms  over budget: {sum(1 for x in all_lat if x > args.budget)}")

    if args.out:
        Path(args.out).write_text(json.dumps({
            "budget_ms": args.budget,
            "total": total,
            "by_reason": {r: {"n": len(v), "mean_ms": sum(v)/len(v),
                               "p50_ms": percentile(v,0.5), "p95_ms": percentile(v,0.95),
                               "p99_ms": percentile(v,0.99), "max_ms": max(v),
                               "over_budget": sum(1 for x in v if x > args.budget)}
                           for r, v in by_reason.items()},
        }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
