#!/usr/bin/env python3
"""Split MISS latency into "upstream cost" and "cache tax".

Question: the cache hit rate went up, so why did neither TTFT nor TPOT improve?

This script splits the MISS population of every arm into
  * new requests      - the cache can never hit them, so they are pure upstream;
  * repeat requests  - the cache *should* have hit them but did not; they pay
                       the semantic query cost first and then the upstream cost.

If the cache itself were slowing the upstream path down, the "new" subset would
show it.  If instead only the "repeat-miss" subset is slower, the extra cost
belongs to the query the cache ran before falling back.

  python tests/tail-opt/analyze_miss_split.py --evidence <dir> [...] --out <json>
"""
from __future__ import annotations

import argparse
import csv
import json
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
    ap.add_argument("--evidence", action="append", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    out_groups = {}
    limit = None
    for item in args.evidence:
        evidence = Path(item)
        label_file = evidence / "label.json"
        label = json.loads(label_file.read_text(encoding="utf-8")).get("label") if label_file.exists() else evidence.name
        arm = [p for p in evidence.iterdir() if p.is_dir() and (p / "measured" / "requests.csv").exists()][0]
        with (arm / "measured" / "requests.csv").open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        formal = [r for r in rows if r.get("request_state") != "outside_send_window" and r.get("warmup") != "true"]
        formal.sort(key=lambda r: int(r["trace_index"]))
        if limit is None:
            limit = len(rows)
        prefix = formal[:limit]

        def split(source: list[dict]) -> dict:
            out = {}
            for name, want in (("new_miss", "new"), ("repeat_miss", "repeat")):
                subset = [r for r in source
                          if r.get("cache_status") == "MISS" and (r.get("kind") or "repeat") == want]
                ttfts = []
                tpots = []
                for r in subset:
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
                out[name] = {
                    "count": len(subset),
                    "ttft_mean_ms": avg(ttfts),
                    "ttft_p99_ms": pct(ttfts, 0.99),
                    "tpot_mean_ms": avg(tpots),
                    "tpot_p99_ms": pct(tpots, 0.99),
                }
            return out

        out_groups[label] = {
            "evidence_directory": str(evidence),
            "full_window": split(formal),
            "common_prefix": split(prefix),
            "prefix_rows": len(prefix),
        }

    Path(args.out).write_text(json.dumps(out_groups, ensure_ascii=False, indent=2), encoding="utf-8")
    for label, g in out_groups.items():
        print(f"\n=== {label} ===")
        for scope in ("full_window", "common_prefix"):
            print(f"  {scope}")
            for name, m in g[scope].items():
                if not m["count"]:
                    print(f"    {name:12} n=0")
                    continue
                print(f"    {name:12} n={m['count']:5}  TTFT mean={m['ttft_mean_ms']:.2f} p99={m['ttft_p99_ms']:.2f}"
                      f"  |  TPOT mean={m['tpot_mean_ms']:.4f}")


if __name__ == "__main__":
    main()
