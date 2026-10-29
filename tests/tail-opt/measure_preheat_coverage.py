#!/usr/bin/env python3
"""Measure how much of the repeat traffic the independent history can preheat."""
from __future__ import annotations

import collections
import json
from pathlib import Path

BASE = Path(r"E:\竞赛\tail-fixed-20261029-134959")


def load(name: str) -> list[dict]:
    return [json.loads(l) for l in (BASE / name).read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> None:
    measured = load("measured.jsonl")
    training = load("training.jsonl")
    warm = load("warm.jsonl")
    corpus = load("preheat/independent-corpus.jsonl")

    eval_text = {(x["system"], x["prompt"]) for x in measured}
    train = [r for r in training if r["kind"] == "repeat" and (r["system"], r["prompt"]) not in eval_text]
    picks: dict[tuple[str, str], dict] = {}
    for row in train:
        picks.setdefault((row["intent_id"], row["input_class"]), row)
    freq = collections.Counter(r["intent_id"] for r in train)
    intents = sorted({i for i, _ in picks})
    split = set(intents[: len(intents) // 2])

    warm_picks = [(i, c) for (i, c) in picks if i in split]
    corpus_picks = [(i, c) for (i, c) in picks if i not in split and freq[i] >= 3]
    print(f"training repeat rows={len(train)} intents={len(freq)} picks={len(picks)}")
    print(f"split={len(split)} warm_picks={len(warm_picks)} corpus_picks={len(corpus_picks)}")
    print("classes per hot intent:", dict(collections.Counter(collections.Counter(i for i, _ in picks).values())))
    print(f"warm.jsonl rows={len(warm)}  corpus rows={len(corpus)}")

    hot = {r["intent_id"] for r in measured if r["kind"] == "repeat"}
    print(f"measured: intents={len({r['intent_id'] for r in measured})} repeat intents={len(hot)}")
    combos_all = {(r["intent_id"], r["input_class"]) for r in training if r["intent_id"] in hot}
    combos_repeat = {(r["intent_id"], r["input_class"]) for r in train}
    print(f"history (intent,class) combos for hot intents: all={len(combos_all)} repeat-kind={len(combos_repeat)}")
    print(f"hot intents covered by warm+corpus picks: "
          f"{len({i for i, _ in warm_picks} | {i for i, _ in corpus_picks})}/{len(hot)}")
    covered = {(i, c) for i, c in warm_picks} | {(i, c) for i, c in corpus_picks}
    print(f"(intent,class) combos covered by warm+corpus: {len(covered)}/{len(combos_repeat)}")


if __name__ == "__main__":
    main()
