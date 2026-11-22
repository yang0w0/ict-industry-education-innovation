"""Sweep training scores and freeze the policy before opening the held-out fold."""

from collections import Counter
from itertools import product
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from pipeline import FILES, digest


ROOT = Path(__file__).resolve().parent
TRAIN = ROOT / "train.decisions.safe.jsonl"
POLICY = ROOT / "selected-thresholds.safe.json"
TARGET = .80
MARGINS = (.04, .08, .12, .16)


def counts(rows):
    return Counter(row["role"] for row in rows)


def predicted_hit(row, e, r, m):
    scoring = row.get("scoring")
    if not scoring or not scoring["attribute_ranking"]:
        return row["hit"]
    candidates = [value for value in scoring["candidates"] if value["semantic"] >= e]
    if not candidates or candidates[0]["rerank"] < r:
        return False
    alternative = candidates[1]["rerank"] if len(candidates) > 1 else 0
    return candidates[0]["rerank"] - alternative >= m


def evaluate(rows, e, r, m, positives, negatives):
    true_hits = false_hits = wrong_answers = 0
    for row in rows:
        if not predicted_hit(row, e, r, m):
            continue
        if row["role"] == "training_positive":
            if row.get("answer") == row["gold"]:
                true_hits += 1
            else:
                wrong_answers += 1
        else:
            false_hits += 1
    return {
        "embedding_floor": e, "rerank_floor": r, "margin": m,
        "true_hits": true_hits, "false_hits": false_hits, "wrong_answers": wrong_answers,
        "recall": true_hits / positives, "false_hit_rate": false_hits / negatives,
        "precision": true_hits / max(1, true_hits + false_hits + wrong_answers),
    }


with TRAIN.open(encoding="utf-8") as file:
    rows = list(map(json.loads, file))
sized = counts(rows)
assert sized == {"training_positive": 2146, "training_negative": 2146, "control_negative": 1}
for row in rows:
    if row["role"] == "training_positive" and row["hit"]:
        assert row["answer"] == row["gold"]
    count = len(row.get("scoring", {}).get("candidates", []))
    # Real task contexts are primed with one source. Only the deliberate
    # conflicting-answer control contributes a two-answer margin.
    assert count <= 1 or row["id"] == "tie-miss"
positives, negatives = sized["training_positive"], sized["training_negative"] + sized["control_negative"]

coarse = (.75, .76, .77, .78, .79, .80)
rerank = (.70, .75, .80, .85, .88, .90, .92, .94, .95, .96, .97, .98, .99, .995)
grid = [evaluate(rows, e, r, m, positives, negatives) for e, r, m in product(coarse, rerank, MARGINS)]
with (ROOT / "threshold-sweep.safe.csv").open("w", encoding="utf-8-sig", newline="") as file:
    writer = csv.DictWriter(file, fieldnames=list(grid[0]))
    writer.writeheader()
    writer.writerows(grid)
safe = [point for point in grid if point["false_hits"] == point["wrong_answers"] == 0]
passing = [point for point in safe if point["recall"] >= TARGET]
if not passing:
    raise SystemExit(f"No training point meets zero errors and {TARGET:.0%} recall. Max safe recall {max(x['recall'] for x in safe):.2%}")
# At tied measured recall choose higher relevance floors. The production
# margin .08 stays in place whenever the training evidence cannot distinguish it.
chosen = max(passing, key=lambda p: (p["recall"], p["rerank_floor"], p["embedding_floor"], -abs(p["margin"]-.08)))
thresholds = {key: chosen[key] for key in ("embedding_floor", "rerank_floor", "margin")}
manifest = {
    "split_sha256": digest(ROOT / "split.safe.jsonl"),
    "training_evidence_sha256": digest(TRAIN),
    "implementation_sha256": {name: digest(ROOT / path) for name, path in FILES.items()},
    "thresholds": thresholds,
    "selection": "maximum training recall at zero false hits and wrong replay; stricter score floors on ties; margin .08 if tied",
    "results": chosen,
    "positive_n": positives,
    "negative_n": negatives,
    "strict_092_control": evaluate(rows, .92, .92, .08, positives, negatives),
}

fig, (pr, fr) = plt.subplots(1, 2, figsize=(10, 4.5), layout="constrained")
colors = plt.get_cmap("viridis")
for i, e in enumerate(coarse):
    points = [p for p in grid if p["embedding_floor"] == e and p["margin"] == chosen["margin"]]
    color = colors(i / (len(coarse) - 1))
    for pair, x_key in ((pr, "precision"), (fr, "false_hit_rate")):
        pair.scatter([p[x_key] * 100 for p in points], [p["recall"] * 100 for p in points],
                     s=25, alpha=.7, color=color, label=f"cosine {e:.2f}")
for axis in (pr, fr):
    axis.axhline(80, color="#474747", linestyle="--", linewidth=.9)
    axis.set_ylabel("Correct recall (%)")
    axis.set_ylim(0, 101)
    axis.grid(alpha=.18)
pr.scatter([chosen["precision"]*100], [chosen["recall"]*100], s=140, color="#bc4931", marker="*",
           label="selected", zorder=5)
fr.scatter([chosen["false_hit_rate"]*100], [chosen["recall"]*100], s=140, color="#bc4931", marker="*", zorder=5)
pr.set_xlabel("Precision (%)")
pr.set_title("Precision–recall")
pr.set_xlim(97, 100.35)
fr.set_xlabel("False hit rate (%)")
fr.set_title("False hits vs. recall")
fr.set_xlim(-.05, .50)
pr.legend(loc="lower left", fontsize=8, ncol=2)
fig.suptitle(f"Training fold   {positives:,} positives · {negatives:,} negatives   |   margin {chosen['margin']:.2f}")
fig.savefig(ROOT / "precision-recall.png", dpi=170)
with POLICY.open("x", encoding="utf-8", newline="\n") as file:
    json.dump(manifest, file, indent=2)
    file.write("\n")
print("Frozen thresholds", thresholds, "training", chosen, "strict control", manifest["strict_092_control"], flush=True)
