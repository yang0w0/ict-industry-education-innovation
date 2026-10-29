#!/usr/bin/env python3
"""Why are "repeat but missed" requests slower than "new" requests?

Splits the MISS population by (semantic_reason, input_class) and reports TTFT
plus the semantic query cost actually paid, joined from the gateway access log
by request_id.  This separates
  * the upstream cost that every request pays, and
  * the cache tax: the semantic query the cache ran before falling back.

  python tests/tail-opt/analyze_repeat_miss_cost.py --evidence <dir> --out <json>
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path


def pct(values: list[float], p: float):
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(values) - 1) * p
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    frac = rank - lo
    return ordered[lo] * (1 - frac) + ordered[hi] * frac


def avg(values: list[float]):
    return sum(values) / len(values) if values else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    evidence = Path(args.evidence)
    label_file = evidence / "label.json"
    label = json.loads(label_file.read_text(encoding="utf-8")).get("label") if label_file.exists() else evidence.name
    arm = [p for p in evidence.iterdir() if p.is_dir() and (p / "measured" / "requests.csv").exists()][0]

    reasons: dict[str, str] = {}
    query: dict[str, float] = {}
    with (arm / "gateway.log").open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.startswith("{"):
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            rid = d.get("request_id")
            if not rid:
                continue
            if "semantic_reason" in d:
                reasons[rid] = d.get("semantic_reason") or ""
            if d.get("semantic_query_ms") is not None:
                query[rid] = float(d["semantic_query_ms"])

    classes: dict[int, str] = {}
    for line in (evidence / "measured.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            classes[int(row["i"])] = row.get("input_class") or "unspecified"

    with (arm / "measured" / "requests.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    formal = [r for r in rows if r.get("request_state") != "outside_send_window" and r.get("warmup") != "true"]
    formal.sort(key=lambda r: int(r["trace_index"]))

    buckets: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in formal:
        if r.get("cache_status") != "MISS":
            continue
        raw = r.get("first_content_elapsed_ns") or ""
        visible = r.get("first_visible_content_ttft_ms") or ""
        ttft = None
        if raw:
            ttft = int(raw) / 1e6
        elif visible:
            ttft = float(visible)
        rid = r.get("request_id") or ""
        kind = r.get("kind") or "repeat"
        reason = reasons.get(rid, "(no-reason)")
        iclass = classes.get(int(r["trace_index"]), "unspecified")
        buckets[(kind, reason, iclass)].append({
            "ttft": ttft,
            "query": query.get(rid),
        })

    out = {
        "label": label,
        "evidence_directory": str(evidence),
        "note": "每条 MISS 请求的 TTFT 与它实付的 L3 查询成本按 (kind, semantic_reason, input_class) 分组。",
        "groups": {},
    }
    for (kind, reason, iclass), items in sorted(buckets.items()):
        ttfts = [i["ttft"] for i in items if i["ttft"] is not None]
        qs = [i["query"] for i in items if i["query"] is not None]
        out["groups"].setdefault(f"{kind}/{reason}", []).append({
            "input_class": iclass,
            "count": len(items),
            "ttft_mean_ms": avg(ttfts),
            "ttft_p99_ms": pct(ttfts, 0.99),
            "query_mean_ms": avg(qs),
            "query_p95_ms": pct(qs, 0.95),
        })

    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"=== {label} ===")
    for key, rows_ in out["groups"].items():
        for row in rows_:
            print(f"  {key:34} {row['input_class']:9} n={row['count']:5} "
                  f"TTFT mean={row['ttft_mean_ms']:9.2f} p99={row['ttft_p99_ms']:9.2f} "
                  f"| query mean={row['query_mean_ms']:.2f} p95={row['query_p95_ms']:.2f}")


if __name__ == "__main__":
    main()
