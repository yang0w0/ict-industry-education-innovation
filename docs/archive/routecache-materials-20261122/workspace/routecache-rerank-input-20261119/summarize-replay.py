import collections
import hashlib
import json
import math
import pathlib
import statistics

root = pathlib.Path(__file__).resolve().parent
d52 = root.parent / "routecache-d52-latency-loop-20261118"
results = d52 / "results"

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def summarize(name):
    with (root / f"{name}.replay.jsonl").open(encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream]
    sizes = collections.Counter(row["candidate_count"] for row in rows if row["eligible"])
    paired = [row for row in rows if row["paired"]]
    decisions = ["full_decision", "top3_replay_decision", "top3_actual_decision"]
    def verdict(row, version):
        outcome = row[version]
        if outcome["reason"] != "accepted":
            return "rejected"
        return "correct_pass" if row["positive"] and outcome["answer"] == row["label"] else "wrong_pass"
    def stats(key):
        samples = sorted(row[key] for row in paired)
        return {
            "mean": statistics.mean(samples), "p50": statistics.median(samples),
            "p99": samples[math.ceil(len(samples)*.99)-1],
        } if samples else None
    return {
        "identity": read(root / f"{name}.identity.json"),
        "queries": len(rows),
        "positive_queries": sum(row["positive"] for row in rows),
        "eligible_by_batch_size": dict(sorted(sizes.items())),
        "paired_requests_actual_3_vs_4_or_5": len(paired),
        "documents_before": sum(count * n for count, n in sizes.items()),
        "documents_after": sum(min(count, 3) * n for count, n in sizes.items()),
        "scoring_outcomes_before_answer_guard": {
            version: {label: counts.get(label, 0) for label in ("correct_pass", "wrong_pass", "rejected")}
            for version in decisions
            for counts in [collections.Counter(verdict(row, version) for row in rows)]
        },
        "offline_prefix_verdict_flips": sum(verdict(row, decisions[0]) != verdict(row, decisions[1]) for row in rows),
        "actual_prefix_verdict_flips": sum(verdict(row, decisions[0]) != verdict(row, decisions[2]) for row in rows),
        "winner_id_flips_in_actual_paired_calls": sum(row[decisions[0]].get("winner") != row[decisions[2]].get("winner") for row in paired),
        "observed_competing_answers_in_full_reranks": sum(bool(row["full_decision"].get("rival")) for row in rows),
        "sequential_local_rerank_http_ms": {"full": stats("full_ms"), "short": stats("short_ms")},
    }

corpus = read(root / "d52-dataset.json")
rk2 = results / "c64-b216-rerank-gpu-ab-rk2"
rk3 = results / "c64-b216-rerank-gpu-ab-rk3"
probe_files = [
    rk2 / "rk2-parity.safe.json",
    rk2 / "rk2-holdout.safe.json",
    rk3 / "reranker-position-score-parity.json",
]
probes = {}
for p in probe_files:
    receipt = read(p)
    groups = [receipt] if "probes" in receipt else receipt["rounds"].values()
    scores = [arm["by_index"] for g in groups for probe in g["probes"] for arm in probe["responses"].values()]
    probes[p.name] = {
        "scored_http_responses": len(scores),
        "documents_per_response": sorted({len(s) for s in scores}),
        "raw_rerank_top1_was_index_3": sum(max(range(len(s)), key=lambda i:s[i]) == 3 for s in scores),
    }

local = {n: summarize(n) for n in ("d52-stratified", "d52-warmed", "echo32-acceptance")}
weight_key = "bge-reranker-base-q4_k_m.gguf"
archive_weights = read(rk3 / "reranker-position-config-proof.json")["weights_sha256"]
slots = read(d52 / "analysis/prefill2048-corroboration-close-r1-C64-reranker-slot-pressure.json")["counts"]
histogram = slots["complete_task_n_tokens_histogram"]
config_sha256 = hashlib.sha256((root / "gateway.yaml").read_bytes()).hexdigest()
assert all(profile["identity"]["config_sha256"] == config_sha256 for profile in local.values())
assert local["d52-warmed"]["paired_requests_actual_3_vs_4_or_5"] > 0
assert set(corpus["roles_in_full_input"]) == {"system", "user"}

receipt = {
    "config": {"sha256": config_sha256, "mode": "shadow", "shadow_sample_ratio": 1,
               "rerank_candidates": 3, "threshold": 0.92, "margin": 0.08},
    "archive_corpus": corpus,
    "archived_score_subset": probes,
    "archive_score_scope": "Four-document parity probes cover logits by document index. The rk3 workload handoff files cover timing events. Neither supplies per-request top-five semantic scores and answer equivalence for shortlist replay.",
    "evidence_fields": {
        "source_roles": ["tool", "function"],
        "d52_payloads_with_truncatable_evidence": 0,
        "candidate_token_savings_from_evidence_truncation": 0,
        "archived_prompt_done_logged_batch_tokens": slots["prompt_done_logged_batch_n_tokens"],
        "archived_complete_task_tokens_min_max": [min(map(int, histogram)), max(map(int, histogram))],
    },
    "local_replay": local,
    "quality_scope": "Source Go hybrid candidate, target gate, rerank, fusion and margin logic; local embed and reranker weights. The D52 warmed fixture gives each original intent up to four additional correct-answer paraphrase entries from the archived inputs, disjoint from measured queries. Integer labels stand for answer identity. Measurements end before answer guard and delivery. Local HTTP calls were sequential and pair order alternated.",
    "archived_reranker_weights_sha256": archive_weights,
    "local_reranker_weights_are_identical_to_archive": local["d52-warmed"]["identity"]["models_sha256"][weight_key] == archive_weights,
    "fourth_candidate_competitor": {
        "example": "TestOfflineRerankFourthCandidateMargin",
        "winner_changed": False,
        "full_margin": 0.02985, "full_verdict": "low_margin",
        "top3_margin": 0.98508, "top3_verdict": "accepted",
    },
    "validation": {
        "gateway_check_config": "passed",
        "focused_cache_tests": 106,
        "focused_cache_command": "go test ./internal/cache -run 'ShortlistForRerank|TestSemantic.*(Rerank|AnswerGuard)|RerankSpeculation' -count=1",
    },
}
(root / "validation.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(local["d52-warmed"], ensure_ascii=True, indent=2))
