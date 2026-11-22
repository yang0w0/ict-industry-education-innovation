"""Offline selection amendment: retain the original Recall-only decision and require no extra gold loss."""
import datetime
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    source = OUT / "selection.json"
    previous = json.loads(source.read_text(encoding="utf-8"))
    if previous["hnsw_ef"] != 64 or not previous["quality_gate_passed"]:
        raise ValueError("expected the preserved Recall-only EF64 decision")
    native_attempt = Path(previous["source_attempt"])
    summary_path = native_attempt / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    exact = next(phase for phase in summary["phases"] if phase["name"] == "exact")
    required_gold = exact["gold_intents"]
    passing = [phase for phase in summary["phases"] if phase["hnsw_ef"] and phase["gate_pass"]
               and phase["mean_recall_at20"] >= 0.99 and phase["gold_intents"] >= required_gold
               and not phase["extra_ann_gold_loss"]]
    if not passing:
        raise ValueError("no positive candidate meets the amended exposed-calibration rule")
    selected = min(passing, key=lambda phase: phase["hnsw_ef"])
    directory = OUT / "hnsw32-layout" / ("gold-selection-amendment-" + datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%S%fZ"))
    directory.mkdir(parents=True, exist_ok=False)
    old = directory / "selection.min-recall-only64.original.json"
    old.write_bytes(source.read_bytes())
    (directory / "amend_gold_selection.executed-source.py").write_bytes(Path(__file__).read_bytes())
    decision = {"mode": "OFFLINE_GOLD_CONSTRAINT_AMENDMENT", "http_requests": 0,
                "native_source_attempt": str(native_attempt), "native_source_summary_sha256": sha(summary_path),
                "original_selection": str(old), "original_selection_sha256": sha(old),
                "rule": "minimum positive tested EF with unrounded mean Recall@20>=0.99, zero errors/scope violations, stable layout, gold coverage>=same exact oracle and no additional ANN gold losses",
                "recall_threshold_unchanged": 0.99, "exact_gold_intents": required_gold,
                "selected_ef": selected["hnsw_ef"], "selected_mean_recall_at20": selected["mean_recall_at20"],
                "selected_gold_intents": selected["gold_intents"],
                "excluded_recall_only_candidates": [{"hnsw_ef": phase["hnsw_ef"], "recall": phase["mean_recall_at20"],
                    "gold_intents": phase["gold_intents"], "additional_gold_loss_query_ids": phase["extra_ann_gold_loss"]}
                    for phase in summary["phases"] if phase["hnsw_ef"] and phase["gate_pass"]
                    and (phase["gold_intents"] < required_gold or phase["extra_ann_gold_loss"])],
                "fresh_v4_files_read": False, "answers_read": False, "heldout_files_read": False,
                "new_embeddings": 0, "queries_rerun": 0}
    decision_path = directory / "decision.json"
    write(decision_path, decision)
    current = {**previous, "hnsw_ef": selected["hnsw_ef"], "quality_gate_passed": True,
               "mean_recall_at20": selected["mean_recall_at20"], "gold_intent_coverage": selected["gold_intents"],
               "exact_gold_intent_coverage": required_gold, "additional_ann_gold_loss": selected["extra_ann_gold_loss"],
               "selection_rule": decision["rule"], "selection_amendment": str(decision_path),
               "selection_amendment_sha256": sha(decision_path), "prior_min_recall_only_selection": str(old),
               "prior_min_recall_only_selection_sha256": sha(old), "source_summary_sha256": sha(summary_path),
               "scope": "64 exposed old calibration vectors only; eight scopes/no has_id; native retrieval; smallest tested positive EF passing unchanged Recall>=0.99 AND no extra gold loss versus same exact oracle; not globally optimal or full pipeline/semantic quality"}
    for path in (source, OUT / "selection.layout-candidate.json", OUT / "hnsw32-layout" / "latest-result.json", directory / "selection.json"):
        write(path, current)
    (directory / "REPORT.md").write_text(
        "# Offline gold-preservation selection amendment\n\n"
        "Original Recall-only technical PASS EF64 is preserved byte-for-byte. Native search observations are unchanged and no HTTP was sent.\n\n"
        "The Recall>=0.99 threshold remains unchanged. The final rule additionally requires no extra gold-intent loss against the same exact oracle. EF64 covers58/64 and EF128 covers59/64 versus exact60/64, so both are excluded. The smallest measured positive EF satisfying both conditions is EF256: mean Recall@20=0.9984375 and gold60/64, with zero additional ANN gold losses.\n\n"
        "Four gold intents remain outside exact Top20 in this enlarged bank; choosing EF256 does not resolve that bank competition. This decision uses only the64 exposed old calibration vectors and makes no global-optimum, heldout, or final pipeline-quality claim.\n", encoding="utf-8")
    print(json.dumps({"selection": str(source), "selection_sha256": sha(source), "hnsw_ef": current["hnsw_ef"],
                      "recall": current["mean_recall_at20"], "gold": current["gold_intent_coverage"],
                      "exact_gold": required_gold, "decision": str(decision_path), "http_requests": 0}, ensure_ascii=True))


if __name__ == "__main__":
    main()
