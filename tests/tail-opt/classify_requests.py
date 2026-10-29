#!/usr/bin/env python3
"""Establish the hittable-repeat denominator from the trace, not from "50% repeat".

Categories required by the task:
  1. exact byte-identical repeats
  2. semantic rewrites whose answer is reusable
  3. brand new requests
  4. first occurrence of a repeat set (no cache existed yet)
  5. repeats that had a correct cache and should have hit

A repeat is "hittable" when a cacheable answer for the same intent was already
available (warm trace, preheat corpus, or an earlier completed formal request
that was written to L3).
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace", required=True)
    ap.add_argument("--warm", required=True)
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    trace = load_jsonl(Path(args.trace))
    warm = load_jsonl(Path(args.warm))
    corpus = load_jsonl(Path(args.corpus))
    rows = load_csv(Path(args.csv))

    formal = [r for r in rows if r.get("request_state") != "outside_send_window" and r.get("warmup") != "true"]
    formal.sort(key=lambda r: int(r["trace_index"]))

    warm_intents = {r["intent_id"] for r in warm}
    corpus_intents = {r["intent_id"] for r in corpus}
    trace_intents = {r["intent_id"] for r in trace}

    print(f"trace intents={len(trace_intents)} warm intents={len(warm_intents)} corpus intents={len(corpus_intents)}")
    print(f"corpus intents present in trace: {len(corpus_intents & trace_intents)}/{len(corpus_intents)}")
    print(f"warm intents present in trace:   {len(warm_intents & trace_intents)}/{len(warm_intents)}")

    # prompt text -> intent for the covered set
    warm_text = {(r["system"], r["prompt"]) for r in warm}
    corpus_text = {(json.loads(json.dumps(r["messages"]))[0]["content"], json.loads(json.dumps(r["messages"]))[1]["content"]) for r in corpus}

    # Per-intent formal request ordering.
    by_intent: dict[str, list[dict]] = defaultdict(list)
    for r in formal:
        by_intent[r["intent_id"]].append(r)

    # An intent is "pre-seeded" if warm or the preheat corpus already covers it.
    preseeded = warm_intents | corpus_intents

    cats = Counter()
    detail = Counter()
    for intent, rs in by_intent.items():
        rs.sort(key=lambda r: int(r["trace_index"]))
        seeded = intent in preseeded
        seen_before = False
        for r in rs:
            hit = r.get("cache_status") in {"HIT", "MERGED"}
            kind = r.get("kind")
            rk = r.get("rewrite_kind")
            if kind == "new":
                cats["new_request"] += 1
                detail[f"new/{rk}"] += 1
                seen_before = True
                continue
            # repeat
            if not seen_before and not seeded:
                cats["repeat_first_occurrence_no_cache"] += 1
                detail[f"repeat_first/{rk}"] += 1
            else:
                cats["repeat_with_existing_cache"] += 1
                detail[f"repeat_cached/{rk}"] += 1
            seen_before = True
            detail[f"repeat_cached_hit/{rk}"] += 1 if hit else 0
            detail[f"repeat_cached_miss/{rk}"] += 0 if hit else 1

    print()
    print("=== request categories (formal window only) ===")
    total = sum(cats.values())
    for k, v in cats.most_common():
        print(f"  {k:42} {v:6}  {100.0*v/total:6.2f}%")
    print(f"  {'TOTAL':42} {total:6}")

    print()
    print("=== hits by category ===")
    hittable = cats["repeat_with_existing_cache"]
    hits = sum(1 for r in formal if r.get("cache_status") in {"HIT", "MERGED"})
    print(f"  hits (all)                                {hits}")
    print(f"  hittable repeats (cache existed)           {hittable}")
    print(f"  hit rate on hittable repeats               {100.0*hits/hittable if hittable else 0:.2f}%")
    print(f"  hit rate on first-occurrence repeats       0 by construction")

    print()
    print("=== detail ===")
    for k in sorted(detail):
        if detail[k]:
            print(f"  {k:42} {detail[k]:6}")

    print()
    print("=== per rewrite_kind on repeats with existing cache ===")
    agg = defaultdict(lambda: Counter())
    for r in formal:
        if r.get("kind") == "new":
            continue
        intent = r["intent_id"]
        rs = sorted(by_intent[intent], key=lambda x: int(x["trace_index"]))
        idx = rs.index(r)
        seeded = intent in preseeded
        if idx == 0 and not seeded:
            continue
        agg[r.get("rewrite_kind")]["n"] += 1
        if r.get("cache_status") in {"HIT", "MERGED"}:
            agg[r.get("rewrite_kind")]["hit"] += 1
        else:
            agg[r.get("rewrite_kind")]["miss"] += 1
    for rk in sorted(agg):
        a = agg[rk]
        print(f"  {rk:16} n={a['n']:5} hit={a['hit']:4} miss={a['miss']:5} rate={100.0*a['hit']/a['n'] if a['n'] else 0:6.2f}%")

    if args.out:
        Path(args.out).write_text(json.dumps({
            "categories": dict(cats),
            "detail": dict(detail),
            "hits_total": hits,
            "hittable_repeats": hittable,
            "hit_rate_hittable_pct": 100.0 * hits / hittable if hittable else 0.0,
            "warm_intents": len(warm_intents),
            "corpus_intents": len(corpus_intents),
            "trace_intents": len(trace_intents),
            "preseeded_intents": len(preseeded),
        }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
