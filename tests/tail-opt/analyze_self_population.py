#!/usr/bin/env python3
"""Split the formal repeats into self-populated vs preheat-only.

For every formal repeat we ask two things:
  * did an EARLIER formal request with the same canonical model question
    complete (so the cache already holds an answer for it), and
  * was the intent covered by the warm trace or the preheat corpus?

The first group is served by the cache's own write path; the second is served
only by preheating. That split decides where the remaining hit rate can come
from, and it is the denominator the report must use.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ORDINAL = re.compile(r"^(?:(?:高频)?问答)?第\s*([0-9]+)\s*题[:：]\s*")
SUBJECT = re.compile(r"「([^「」\r\n]+)」")
PREFIXES = ["想请教一下，", "帮我看下，", "请教一下，", "问一下，", "咨询一下，", "麻烦问下，", "想了解一下，", "请帮忙，", "麻烦", "劳驾"]
SUFFIXES = ["谢谢。", "多谢。", "麻烦你了。", "感谢。", "辛苦了。", "拜托了。", "有劳。"]


def canonical(question: str) -> str:
    """Mirror semanticSummaryRequest's canonical model question."""
    query = question.strip()
    for prefix in PREFIXES:
        if query.startswith(prefix):
            query = query[len(prefix):]
            break
    for suffix in SUFFIXES:
        if query.endswith(suffix):
            query = query[: -len(suffix)].strip()
            break
    ordinal = ""
    m = ORDINAL.match(query)
    if m:
        ordinal = m.group(1)
        query = query[m.end():]
    quotes = SUBJECT.findall(query)
    if len(quotes) != 1:
        return query
    return f"第 {ordinal} 题：请简要说明「{quotes[0]}」的3个要点。" if ordinal else f"请简要说明「{quotes[0]}」的3个要点。"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--trace", required=True)
    ap.add_argument("--warm", required=True)
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    trace = [json.loads(l) for l in Path(args.trace).read_text(encoding="utf-8").splitlines() if l.strip()]
    by_index = {int(r["i"]): r for r in trace}
    warm = [json.loads(l) for l in Path(args.warm).read_text(encoding="utf-8").splitlines() if l.strip()]
    corpus = [json.loads(l) for l in Path(args.corpus).read_text(encoding="utf-8").splitlines() if l.strip()]

    warm_canon = {canonical(r["prompt"]) for r in warm}
    corpus_canon = {canonical(r["messages"][1]["content"]) for r in corpus}

    with open(args.csv, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    formal = [r for r in rows if r.get("request_state") != "outside_send_window" and r.get("warmup") != "true"]
    formal.sort(key=lambda r: int(r["trace_index"]))

    answered: set[str] = set()
    stats = Counter()
    per_reason = defaultdict(Counter)
    canon_population = Counter()
    for r in formal:
        tr = by_index.get(int(r["trace_index"]))
        canon = canonical(tr["prompt"]) if tr else ""
        kind = r.get("kind")
        hit = r.get("cache_status") in {"HIT", "MERGED"}
        if kind == "new":
            stats["new"] += 1
            # A new request has a different topic, so it does not answer the
            # canonical question of the repeat set.
            continue
        seeded = canon in warm_canon or canon in corpus_canon
        self_populated = canon in answered
        if self_populated:
            bucket = "repeat_self_populated"
        elif seeded:
            bucket = "repeat_preseeded_only"
        else:
            bucket = "repeat_no_prior_answer"
        stats[bucket] += 1
        stats[bucket + "_hit"] += 1 if hit else 0
        per_reason[bucket][r.get("cache_status") or ""] += 1
        # The origin answer of this request becomes available to later ones
        # only for the same canonical question.
        if r.get("status_code") == "200":
            answered.add(canon)
        canon_population[canon] += 1

    total = sum(v for k, v in stats.items() if not k.endswith("_hit"))
    print(f"formal rows = {total}")
    for bucket in ("repeat_self_populated", "repeat_preseeded_only", "repeat_no_prior_answer"):
        n = stats[bucket]
        h = stats[bucket + "_hit"]
        print(f"  {bucket:28} n={n:5}  hits={h:4}  rate={100.0*h/n if n else 0:6.2f}%")
    print(f"  {'new':28} n={stats['new']:5}")
    print()
    print("per-bucket cache_status:")
    for bucket, c in per_reason.items():
        print(f"  {bucket:28} {dict(c)}")
    print()
    print(f"distinct canonical questions answered by formal traffic: {len(answered)}")
    print(f"warm canonical questions: {len(warm_canon)}  corpus canonical questions: {len(corpus_canon)}")

    if args.out:
        Path(args.out).write_text(json.dumps({
            "total_formal": total,
            "self_populated": stats["repeat_self_populated"],
            "self_populated_hits": stats["repeat_self_populated_hit"],
            "preseeded_only": stats["repeat_preseeded_only"],
            "preseeded_only_hits": stats["repeat_preseeded_only_hit"],
            "no_prior_answer": stats["repeat_no_prior_answer"],
            "no_prior_answer_hits": stats["repeat_no_prior_answer_hit"],
            "new": stats["new"],
            "per_bucket_status": {k: dict(v) for k, v in per_reason.items()},
            "canonical_questions_answered": len(answered),
            "warm_canon": len(warm_canon),
            "corpus_canon": len(corpus_canon),
        }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
