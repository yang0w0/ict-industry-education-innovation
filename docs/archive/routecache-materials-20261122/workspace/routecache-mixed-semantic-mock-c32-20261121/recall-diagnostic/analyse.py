"""Summarize the frozen CPU probe and its original-window labels."""

from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
from statistics import median


ROOT = Path(__file__).resolve().parent
with (ROOT / "request-diagnostics.safe.csv").open(encoding="utf-8-sig", newline="") as file:
    rows = list(csv.DictReader(file))
assert len(rows) == len({row["ordinal"] for row in rows}) == 7150
for row in rows:
    for field in ("cpu_semantic", "cpu_rerank", "cpu_fused"):
        row[field] = float(row[field])
        assert 0 <= row[field] <= 1
    assert abs(row["cpu_fused"] - row["cpu_semantic"] * row["cpu_rerank"]) < 1e-12
    row["same_prompt_scope"] = row["same_prompt_scope"] == "True"
    row["target_mismatch"] = row["target_mismatch"] == "True"
    row["slot_delta"] = json.loads(row["slot_delta"])


def score_gate(row, threshold):
    embed = row["cpu_semantic"] >= threshold
    rerank = row["cpu_rerank"] >= threshold
    return {(True, True): "both_pass", (True, False): "rerank_only_below",
            (False, True): "embedding_only_below", (False, False): "both_below"}[embed, rerank]


def eligible(row):
    return row["same_prompt_scope"] and row["slot_gate"] == "match" and not row["target_mismatch"]


def summary(part):
    gate_rows = [r for r in part if r["slot_gate"] == "match"]
    missing = [r for r in part if r["semantic_reason"] == "missing_slot"]
    return {
        "n": len(part),
        "historical_reasons": Counter(r["semantic_reason"] for r in part),
        "historical_reuse": sum(r["historical_layer"] == "L3" for r in part),
        "seed_slot_gate": Counter(r["slot_gate"] for r in part),
        "seed_slot_deltas_for_historical_missing_slot": Counter(key for r in missing for key in r["slot_delta"]),
        "seed_slot_pass_score_gate_092": Counter(score_gate(r, .92) for r in gate_rows),
        "seed_cosine_p50": median(r["cpu_semantic"] for r in part),
        "seed_rerank_p50": median(r["cpu_rerank"] for r in part),
    }


def describe_form(intent, question, part):
    result = summary(part)
    return {
        "intent": intent, "main_ask": question, "n": result["n"],
        "historical_hits": result["historical_reuse"],
        "historical_low_score": result["historical_reasons"]["low_score"],
        "historical_missing_slot": result["historical_reasons"]["missing_slot"],
        "other_reasons": json.dumps({k: v for k, v in result["historical_reasons"].items()
                                    if k not in ("accepted", "low_score", "missing_slot")}),
        "cpu_embedding_p50": result["seed_cosine_p50"], "cpu_rerank_p50": result["seed_rerank_p50"],
        "cpu_slot_pass": result["seed_slot_gate"]["match"], "example_ordinal": part[0]["ordinal"],
    }


positives = [r for r in rows if r["cohort"] == "semantic" and r["same_prompt_scope"]]
negatives = [r for r in rows if r["cohort"] != "semantic"]
cold = [r for r in rows if r["cohort"] == "semantic" and not r["same_prompt_scope"]]
assert (len(positives), len(negatives), len(cold)) == (2682, 3575, 893)
assert sum(r["historical_layer"] == "L3" for r in negatives + cold) == 0
topics, forms = defaultdict(list), defaultdict(list)
for row in positives:
    topics[row["intent"]].append(row)
    section = re.split(r"[？?]", row["question"], maxsplit=1)[0].rsplit("，", maxsplit=1)[-1]
    forms[row["intent"], section].append(row)
families = [describe_form(*key, value) for key, value in sorted(forms.items())]
with (ROOT / "paraphrase-families.safe.csv").open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(families[0]))
    writer.writeheader()
    writer.writerows(families)

result = {
    "scoped_positive": summary(positives), "negative": summary(negatives), "cold_positive": summary(cold),
    "positive_topics": {topic: summary(part) for topic, part in sorted(topics.items())},
    "near_negative": summary([r for r in negatives if r["cohort"] == "near_negative"]),
    "new_fact": summary([r for r in negatives if r["cohort"] == "new_fact"]),
    "family_count": len(families),
    "threshold_sweep_single_seed_no_margin": [{
        "threshold": limit, "scoped_positive_both_scores_pass": sum(score_gate(r, limit) == "both_pass" for r in positives),
        "scoped_positive_all_gates_pass": sum(eligible(r) and score_gate(r, limit) == "both_pass" for r in positives),
        "scoped_negative_both_scores_pass": sum(r["same_prompt_scope"] and score_gate(r, limit) == "both_pass"
                                               for r in negatives),
        "scoped_negative_all_gates_pass": sum(eligible(r) and score_gate(r, limit) == "both_pass" for r in negatives),
    } for limit in (.92, .85, .80, .75, .70, .60)],
}
assert result["scoped_positive"]["historical_reuse"] == 202
with (ROOT / "summary.safe.json").open("w", encoding="utf-8", newline="\n") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
    f.write("\n")
print("Verified", len(rows), "requests and", len(families), "paraphrase families")
