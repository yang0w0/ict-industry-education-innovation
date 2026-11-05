#!/usr/bin/env python3
"""Print the diagnostic repro as a compact, readable table."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    args = ap.parse_args()
    data = json.loads((Path(args.dir) / "requests-with-diagnostics.json").read_text(encoding="utf-8"))
    for r in data:
        g = r.get("diagnostic")
        if not g:
            print(f"i={r['i']} {r['intent_id']} {r['rewrite_kind']} NO DIAG")
            continue
        top1 = str(g.get("top1_id") or "")[:8]
        top2 = str(g.get("top2_id") or "")[:8]
        print(f"i={r['i']:<6} {r['intent_id']:<14} {r['rewrite_kind']:<14} reason={str(g.get('semantic_reason')):<16} "
              f"s1={g.get('stage1_verdict')}/{g.get('stage1_reason')} s1cand={g.get('stage1_candidates')} "
              f"qd={g.get('qdrant_returned')} sem={g.get('top1_semantic')} rr={g.get('top1_rerank')} "
              f"margin={g.get('margin')} top1={top1} top2={top2}")
        print(f"        prompt: {r.get('prompt','')[:90]}")
        for c in (g.get("candidates") or [])[:5]:
            print(f"          cand {str(c.get('id'))[:8]} sem={c.get('semantic')} rr={c.get('rerank')} raw={c.get('rerank_raw')} fused={c.get('fused')}")


if __name__ == "__main__":
    main()
