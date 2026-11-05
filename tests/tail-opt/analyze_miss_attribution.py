#!/usr/bin/env python3
"""Attribute the MISS-path TTFT difference between arms.

Two candidate causes for "MISS is slower when L3 is on":
  (a) every MISS pays one semantic query before falling back to origin;
  (b) the closed loop keeps pushing harder (hits free up concurrency), so the
      upstream queue is longer.

(a) is measured directly from the gateway access log (`semantic_query_ms`).
(b) is measured by looking at the **new-request** subset only: a new request
    can never hit, so it always goes upstream and isolates the upstream path
    under each arm's own load.

  python tests/tail-opt/analyze_miss_attribution.py --evidence <dir> [...] --out <json>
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


def ttft_ms(row: dict):
    raw = row.get("first_content_elapsed_ns") or ""
    visible = row.get("first_visible_content_ttft_ms") or ""
    if raw:
        return int(raw) / 1e6
    if visible:
        return float(visible)
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", action="append", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    out_groups = {}
    for item in args.evidence:
        evidence = Path(item)
        label_file = evidence / "label.json"
        label = json.loads(label_file.read_text(encoding="utf-8")).get("label") if label_file.exists() else evidence.name
        arm = [p for p in evidence.iterdir() if p.is_dir() and (p / "measured" / "requests.csv").exists()][0]
        with (arm / "measured" / "requests.csv").open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        formal = [r for r in rows if r.get("request_state") != "outside_send_window" and r.get("warmup") != "true"]
        formal.sort(key=lambda r: int(r["trace_index"]))

        # (a) L3 query cost actually paid, from the gateway access log.
        query_ms: list[float] = []
        by_reason: dict[str, list[float]] = {}
        log = arm / "gateway.log"
        if log.exists():
            with log.open(encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    if not line.startswith("{"):
                        continue
                    try:
                        d = json.loads(line)
                    except Exception:
                        continue
                    value = d.get("semantic_query_ms")
                    if value is None:
                        continue
                    reason = d.get("semantic_reason") or ""
                    query_ms.append(float(value))
                    by_reason.setdefault(reason, []).append(float(value))

        new_rows = [r for r in formal if r.get("kind") == "new"]
        new_ttfts = [t for t in (ttft_ms(r) for r in new_rows) if t is not None]
        miss_rows = [r for r in formal if r.get("cache_status") == "MISS"]
        miss_ttfts = [t for t in (ttft_ms(r) for r in miss_rows) if t is not None]

        audit_path = arm / "independent-audit.json"
        audit = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.exists() else {}

        out_groups[label] = {
            "evidence_directory": str(evidence),
            "_throughput": {
                "offered_per_send_second": audit.get("offered_per_send_second"),
                "send_span_seconds": audit.get("send_span_seconds"),
            },
            "formal_rows": len(formal),
            "new_subset": {
                "count": len(new_rows),
                "ttft_mean_ms": mean(new_ttfts),
                "ttft_p99_ms": percentile(new_ttfts, 0.99),
            },
            "miss_subset": {
                "count": len(miss_rows),
                "ttft_mean_ms": mean(miss_ttfts),
                "ttft_p99_ms": percentile(miss_ttfts, 0.99),
            },
            "semantic_query_ms": {
                "samples": len(query_ms),
                "mean_ms": mean(query_ms),
                "p50_ms": percentile(query_ms, 0.50),
                "p95_ms": percentile(query_ms, 0.95),
                "p99_ms": percentile(query_ms, 0.99),
                "by_reason": {k: {"n": len(v), "mean_ms": mean(v), "p50_ms": percentile(v, 0.50),
                                  "p95_ms": percentile(v, 0.95)}
                              for k, v in sorted(by_reason.items())},
            },
        }

    Path(args.out).write_text(json.dumps(out_groups, ensure_ascii=False, indent=2), encoding="utf-8")
    for label, g in out_groups.items():
        print(f"\n=== {label} ===")
        n, m = g["new_subset"], g["miss_subset"]
        print(f"  全新请求(必回源) n={n['count']:5}  TTFT mean={n['ttft_mean_ms']} p99={n['ttft_p99_ms']}")
        print(f"  MISS          n={m['count']:5}  TTFT mean={m['ttft_mean_ms']} p99={m['ttft_p99_ms']}")
        q = g["semantic_query_ms"]
        if q["samples"]:
            print(f"  L3 查询成本 ms: n={q['samples']} mean={q['mean_ms']:.2f} p50={q['p50_ms']:.2f} "
                  f"p95={q['p95_ms']:.2f} p99={q['p99_ms']:.2f}")
            for reason, s in q["by_reason"].items():
                print(f"     {reason:16} n={s['n']:5} mean={s['mean_ms']:.2f} p50={s['p50_ms']:.2f} p95={s['p95_ms']:.2f}")


if __name__ == "__main__":
    main()
