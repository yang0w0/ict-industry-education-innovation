#!/usr/bin/env python3
"""How many stored variants of the same intent coexist in the formal window?

`semanticSummaryRequest` canonicalizes every rewrite template of one topic into
the same model question ("第 N 题：请简要说明「topic」的3个要点。"). Each variant
is still stored as its own point with its own answer bytes, so two variants of
one intent become two candidates with the same embedding and different answers
— exactly what the top1/top2 margin gate is meant to distrust.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

SUMMARY_ORDINAL = re.compile(r"^(?:(?:高频)?问答)?第\s*([0-9]+)\s*题[:：]\s*")
SUBJECT = re.compile(r"「([^「」\r\n]+)」")


def canonical(question: str) -> str:
    """Mirror semanticSummaryRequest's canonical model question."""
    query = question.strip()
    for prefix in ["想请教一下，", "帮我看下，", "请教一下，", "问一下，", "咨询一下，", "麻烦问下，", "想了解一下，", "请帮忙，", "麻烦", "劳驾"]:
        if query.startswith(prefix):
            query = query[len(prefix):]
            break
    for suffix in ["谢谢。", "多谢。", "麻烦你了。", "感谢。", "辛苦了。", "拜托了。", "有劳。"]:
        if query.endswith(suffix):
            query = query[: -len(suffix)].strip()
            break
    ordinal = ""
    m = SUMMARY_ORDINAL.match(query)
    if m:
        ordinal = m.group(1)
        query = query[m.end():]
    quotes = SUBJECT.findall(query)
    if len(quotes) != 1:
        return query
    topic = quotes[0]
    count = 3
    return f"第 {ordinal} 题：请简要说明「{topic}」的{count}个要点。" if ordinal else f"请简要说明「{topic}」的{count}个要点。"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--trace", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    trace = [json.loads(l) for l in Path(args.trace).read_text(encoding="utf-8").splitlines() if l.strip()]
    canon_of_intent: dict[str, str] = {}
    for row in trace:
        canon_of_intent.setdefault(row["intent_id"], canonical(row["prompt"]))

    with open(args.csv, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    formal = [r for r in rows if r.get("request_state") != "outside_send_window" and r.get("warmup") != "true"]
    formal.sort(key=lambda r: int(r["trace_index"]))

    # How many distinct stored points would exist per canonical group over time?
    stored_points: Counter[str] = Counter()
    seen_point_text: set[tuple[str, str]] = set()
    per_request = []
    for r in formal:
        canon = canon_of_intent.get(r["intent_id"], "")
        key = (canon, r.get("rewrite_kind", ""))
        already = key in seen_point_text
        if not already:
            seen_point_text.add(key)
            stored_points[canon] += 1
        per_request.append({
            "intent": r["intent_id"], "canon": canon, "rewrite_kind": r.get("rewrite_kind"),
            "kind": r.get("kind"), "cache_status": r.get("cache_status"),
            "points_for_canon": stored_points[canon],
            "first_of_variant": not already,
        })

    hits = [p for p in per_request if p["cache_status"] in {"HIT", "MERGED"}]
    misses = [p for p in per_request if p["cache_status"] == "MISS"]
    print(f"formal rows={len(per_request)} hits={len(hits)} misses={len(misses)}")

    print("\n=== distinct stored points per canonical group at request time ===")
    buckets = Counter()
    for p in per_request:
        if p["kind"] == "new":
            continue
        buckets[p["points_for_canon"]] += 1
    for k in sorted(buckets):
        print(f"  points_available={k}: {buckets[k]} repeat requests")

    print("\n=== hit rate by points_available (repeat requests) ===")
    agg = defaultdict(lambda: Counter())
    for p in per_request:
        if p["kind"] == "new":
            continue
        agg[p["points_for_canon"]]["n"] += 1
        if p["cache_status"] in {"HIT", "MERGED"}:
            agg[p["points_for_canon"]]["hit"] += 1
        else:
            agg[p["points_for_canon"]]["miss"] += 1
    for k in sorted(agg):
        a = agg[k]
        rate = 100.0 * a["hit"] / a["n"] if a["n"] else 0
        print(f"  points_available={k}: n={a['n']:5} hit={a['hit']:4} miss={a['miss']:5} rate={rate:6.2f}%")

    print("\n=== new-request hit check (must be 0) ===")
    newhits = sum(1 for p in per_request if p["kind"] == "new" and p["cache_status"] in {"HIT", "MERGED"})
    print(f"  new hits: {newhits}")

    if args.out:
        Path(args.out).write_text(json.dumps({
            "hits": len(hits), "misses": len(misses),
            "repeat_by_points_available": {str(k): dict(v) for k, v in agg.items()},
            "new_false_hits": newhits,
        }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
