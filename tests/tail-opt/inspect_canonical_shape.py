#!/usr/bin/env python3
"""Why do the formal repeats span 128 canonical questions but only 64 intents?"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
from pathlib import Path

ORDINAL = re.compile(r"^(?:(?:高频)?问答)?第\s*([0-9]+)\s*题[:：]\s*")
SUBJECT = re.compile(r"「([^「」\r\n]+)」")


def resolve_base(base=None) -> Path:
    value = base if base is not None else os.environ.get("MAAS_GATEWAY_EVIDENCE_ROOT")
    if not value:
        raise ValueError("--base or MAAS_GATEWAY_EVIDENCE_ROOT is required")
    root = Path(value)
    if not root.is_absolute() or not root.is_dir():
        raise ValueError("evidence root must be an existing absolute directory")
    target = root / "measured.jsonl"
    if not target.is_file():
        raise ValueError("missing evidence file: measured.jsonl")
    with target.open("rb"):
        pass
    return root.resolve()


def canonical(question: str) -> str:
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
    m = ORDINAL.match(query)
    if m:
        ordinal = m.group(1)
        query = query[m.end():]
    quotes = SUBJECT.findall(query)
    if len(quotes) != 1:
        return "RAW:" + query
    return f"第 {ordinal} 题：请简要说明「{quotes[0]}」的3个要点。" if ordinal else f"请简要说明「{quotes[0]}」的3个要点。"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", help="frozen evidence directory; overrides MAAS_GATEWAY_EVIDENCE_ROOT")
    args = ap.parse_args()
    BASE = resolve_base(args.base)
    measured = [json.loads(l) for l in (BASE / "measured.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    repeats = [r for r in measured if r["kind"] == "repeat"]
    by_intent: dict[str, list[dict]] = collections.defaultdict(list)
    for r in repeats:
        by_intent[r["intent_id"]].append(r)
    print(f"repeat intents={len(by_intent)} repeat rows={len(repeats)}")
    print("distinct canonical questions among repeats:",
          len({canonical(r["prompt"]) for r in repeats}))
    print("distinct (intent, input_class):", len({(r["intent_id"], r["input_class"]) for r in repeats}))

    target = sorted(by_intent)[0]
    print(f"\n--- {target} ---")
    for r in by_intent[target][:8]:
        print(f"  class={r['input_class']:6} rw={r['rewrite_kind']:14} canon_hash={hash(canonical(r['prompt'])) & 0xffffff:06x} prompt={r['prompt'][:70]}")
    print("  distinct canonical per intent (first 5):",
          [len({canonical(r["prompt"]) for r in by_intent[i]}) for i in sorted(by_intent)[:5]])

    # Do the short and long variants of one intent share the user prompt?
    same = 0
    diff = 0
    for intent, rows in by_intent.items():
        short = {r["prompt"] for r in rows if r["input_class"] == "short"}
        long = {r["prompt"] for r in rows if r["input_class"] == "long"}
        if short & long:
            same += 1
        else:
            diff += 1
    print(f"\nintents whose short and long variants share a prompt: {same}; disjoint: {diff}")


if __name__ == "__main__":
    main()
