#!/usr/bin/env python3
"""Join the gateway access log's per-request semantic_reason with the CSV class.

The access log carries `semantic_reason` for every L3 lookup; the measured CSV
carries the request class (kind / rewrite_kind / intent). Joining them by
request_id gives a per-request miss-reason table that covers every formal
miss, split by whether a correct cache actually existed.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    reasons: dict[str, str] = {}
    with open(args.log, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            rid = d.get("request_id")
            if not rid or "semantic_reason" not in d:
                continue
            reasons[rid] = d.get("semantic_reason") or ""

    with open(args.csv, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    formal = [r for r in rows if r.get("request_state") != "outside_send_window" and r.get("warmup") != "true"]

    joined = 0
    missing = 0
    table = defaultdict(Counter)
    per_reason_kind = defaultdict(Counter)
    unmatched = []
    for r in formal:
        rid = r.get("request_id")
        reason = reasons.get(rid)
        if reason is None:
            missing += 1
            if len(unmatched) < 3:
                unmatched.append(rid)
            continue
        joined += 1
        kind = r.get("kind")
        rk = r.get("rewrite_kind")
        hit = r.get("cache_status") in {"HIT", "MERGED"}
        table[(kind, rk)][reason] += 1
        per_reason_kind[reason][kind] += 1

    print(f"access-log reasons: {len(reasons)}  joined: {joined}  unmatched formal rows: {missing}")
    if unmatched:
        print("  unmatched sample request_ids:", unmatched)
    print()
    for key in sorted(table, key=lambda k: (k[0] or "", k[1] or "")):
        c = table[key]
        total = sum(c.values())
        print(f"--- {key[0]}/{key[1]}  n={total}")
        for reason, n in c.most_common():
            print(f"      {reason:22} {n:6}  {100.0*n/total:6.2f}%")
    print()
    print("=== reason x kind ===")
    for reason in sorted(per_reason_kind):
        print(f"  {reason:22} {dict(per_reason_kind[reason])}")

    if args.out:
        Path(args.out).write_text(json.dumps({
            "joined": joined,
            "unmatched": missing,
            "table": {f"{k[0]}/{k[1]}": dict(v) for k, v in table.items()},
            "reason_x_kind": {k: dict(v) for k, v in per_reason_kind.items()},
        }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
