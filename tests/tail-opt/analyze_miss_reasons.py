#!/usr/bin/env python3
"""Break down L3 hit/miss by request class from a measured requests.csv.

The measured CSV is the only per-request record of what the gateway decided.
This script groups by (kind, rewrite_kind, expected_l3_hit) and reports hit
rates, so "50% repeat" is not treated as "50% should hit".
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def load(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    rows = load(Path(args.csv))
    measured = [r for r in rows if r.get("request_state") != "outside_send_window"]
    formal = [r for r in measured if r.get("warmup") != "true"]
    success = [r for r in formal if r.get("status_code") == "200"]

    def is_hit(r: dict) -> bool:
        return r.get("cache_status") in {"HIT", "MERGED"}

    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in success:
        groups[(r.get("kind"), r.get("rewrite_kind"), r.get("expected_l3_hit"))].append(r)

    print(f"csv rows={len(rows)} measured={len(measured)} formal={len(formal)} success={len(success)}")
    print()
    header = f"{'kind':8} {'rewrite_kind':14} {'exp_hit':8} {'n':>6} {'hits':>6} {'rate%':>8} {'ansid_uniq':>11}"
    print(header)
    print("-" * len(header))
    out_rows = []
    for key in sorted(groups, key=lambda k: (k[0] or "", k[1] or "", k[2] or "")):
        subset = groups[key]
        hits = sum(1 for r in subset if is_hit(r))
        rate = 100.0 * hits / len(subset)
        ans = len({r.get("answer_fingerprint") for r in subset})
        print(f"{key[0] or '':8} {key[1] or '':14} {key[2] or '':8} {len(subset):6} {hits:6} {rate:7.2f}% {ans:11}")
        out_rows.append({"kind": key[0], "rewrite_kind": key[1], "expected_l3_hit": key[2],
                         "n": len(subset), "hits": hits, "hit_rate_pct": rate,
                         "distinct_answer_fingerprints": ans})

    print()
    print("expected_l3_hit vs actual (formal success):")
    cross = defaultdict(Counter)
    for r in success:
        cross[r.get("expected_l3_hit")][r.get("cache_status") or ""] += 1
    for exp in sorted(cross):
        print(f"  expected={exp}: {dict(cross[exp])}")

    print()
    print("mutation values:", dict(Counter(r.get("mutation") for r in success)))
    print("changed_slots values:", dict(Counter(r.get("changed_slots") for r in success).most_common(12)))

    print()
    print("cache_status x rewrite_kind:")
    for rw in sorted({r.get("rewrite_kind") for r in success}):
        sub = [r for r in success if r.get("rewrite_kind") == rw]
        st = Counter(r.get("cache_status") for r in sub)
        print(f"  {rw or '':14} {dict(st)}")

    print()
    print("cache_outcome values:", dict(Counter(r.get("cache_outcome") for r in success).most_common(20)))

    if args.out:
        Path(args.out).write_text(json.dumps(out_rows, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
