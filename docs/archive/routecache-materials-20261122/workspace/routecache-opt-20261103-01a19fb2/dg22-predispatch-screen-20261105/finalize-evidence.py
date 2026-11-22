"""Finalize this offline screen only; never starts services or edits source evidence."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CAP = 16 * 1024 * 1024

def read(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8-sig"))

def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()

def write(rel, value):
    (ROOT / rel).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def check_binding(bindings):
    for name, expected in bindings.items():
        expected_sha = expected if isinstance(expected, str) else expected["sha256"]
        assert sha(name) == expected_sha, name

sources = read("evidence/source-sha256.json")["files"]
check_binding(sources)
protocol_sha = sha(ROOT / "PROTOCOL.json")
decision_file = ROOT / "analysis/decisions-01/all4599-locked-decisions.jsonl.gz"
decision_sha = sha(decision_file)
assert protocol_sha == "8745a38fba93ef901ff6e33107d3d35a4dc3f765c255c8c7f7f3bd4e191efbaa"
assert decision_sha == "8d4a2ff3cb9c75286b3e128d0b1ce7f45fa6b1438aa751dff0cc970ebeec135c"
manifest = read("analysis/decisions-01/decision-manifest.json")
check_binding(manifest["inputs"])
assert manifest["decision_sha256"] == decision_sha
primary = read("review/primary-01/independent-primary-review.json")
comparison = read("review/locked-decision-comparison.json")
posthoc = read("review/posthoc-independent-review.json")
evaluation = read("analysis/evaluation-01/SUMMARY.json")
decisions = read("analysis/decisions-01/SUMMARY.json")
assert primary["passed"] and comparison["passed"] and posthoc["passed"]
assert comparison["mismatches"] == posthoc["mismatches"] == 0
assert comparison["request_action_phase_and_all_node_evidence_exactly_equal"] == 4599
assert posthoc["all_native_and_firstbody_and_TPOT_rows_independently_decoded"] == 4599
assert evaluation["locked_decision_sha256"] == decision_sha
check_binding(primary["input_bindings"])
check_binding(posthoc["input_bindings"])
fixture_counts = {}
for rel, expected in [("review/registered-rule-fixture.json", 23), ("review/past-availability-fixture-v2.json", 16)]:
    fixture = read(rel)
    assert fixture["passed"] and len(fixture["cases"]) == expected
    assert all(case["passed"] for case in fixture["cases"])
    assert sha(fixture["source"]["path"]) == fixture["source"]["sha256"]
    fixture_counts[rel] = expected
assert len(primary["pure_tests"]) == 13
for row, arm, full, origins, fitcal, comparable, busy, tail in zip(
    evaluation["arms"], [2, 3], [2377, 2222], [1549, 1550], [545, 541], [138, 114], [48, 40], [68, 34]
):
    assert (row["arm"], row["all_requests"], row["origin_requests"], row["fit_cal_origins"]) == (arm, full, origins, fitcal)
    gates = decisions["arms"][str(arm)]["populations"]["fit_cal_origins"]["gates"]
    assert gates["both_nodes_8fit8cal_comparable"]["count"] == comparable
    assert gates["alt_pressure_greater_rejected"]["count"] == busy
    assert gates["EMPIRICAL_JUDGABLE"]["count"] == 0
    coverage = row["reference_coverage_posthoc_only"]
    assert coverage["above_reference"] == coverage["uncovered_above_reference"] == tail
    assert coverage["qualified_count"] == coverage["qualified_above_reference"] == 0
    assert row["registered_eligible_only_oracle0_P99_ms"] == row["native_linear_P99_recomputed_ms"]
    assert not row["oracle0_P99_reference_necessary_screen_pass"]
    assert row["baseline_mean_TPOT_meets_historical20percent_reference"]
    assert row["no_intervention_added_admissions"] == 0
baseline = read("evidence/baseline.json")
ledger_inputs = [name for name, data in sources.items() if data["role"] == "current_zero_load_ledger_baseline"]
assert len(ledger_inputs) == 1
assert sha(ledger_inputs[0]) == baseline["current_ledger"]["sha256"]
verification = {
    "schema": "P_complete_trace_offline_single_rule_final_verification_v1",
    "verified_at_UTC": datetime.now(timezone.utc).isoformat(),
    "passed": True,
    "status": "STOP_HYPOTHESIS_RETAIN_S1",
    "registered_protocol_sha256": protocol_sha,
    "locked_decisions_sha256": decision_sha,
    "source_manifest_sha256": sha(ROOT / "evidence/source-sha256.json"),
    "all_source_manifest_entries_rehashed_unchanged": len(sources),
    "all_locked_decision_and_metric_rows_independently_equal": 4599,
    "mismatches": 0,
    "actual_consumer_fixture_counts": fixture_counts,
    "additional_independent_rule_tests": 13,
    "ledger": baseline["current_ledger"],
    "retained_C1": baseline["retained_C1"],
    "new_services": 0, "new_RPC": 0, "new_Go_builds": 0,
    "new_benchmark_requests": 0, "new_load_charge_seconds": 0,
    "source_weights_Mock_cache_thresholds_and_patch_edited": False,
    "new_contemporaneous_controls": False,
    "new_performance_result_claimed": False,
    "output_budget_bytes": CAP,
    "scope": "One frozen empirical history rule only. Historical reference and empty-set oracle are not new performance acceptance.",
    "result_summary": [
        {"arm": 2, "history_comparable": 138, "fitcal_denominator": 545, "eligible": 0, "tail_covered": 0, "tail_uncovered": 68},
        {"arm": 3, "history_comparable": 114, "fitcal_denominator": 541, "eligible": 0, "tail_covered": 0, "tail_uncovered": 34}
    ]
}
write("final-verification.json", verification)
files = {str(p.relative_to(ROOT)): {"bytes": p.stat().st_size, "sha256": sha(p)}
         for p in sorted(ROOT.rglob("*")) if p.is_file() and p.name != "evidence-index.json"}
index = {"schema": "offline_screen_output_SHA256_index_v1", "excludes_self": True,
         "files": files, "indexed_bytes": sum(row["bytes"] for row in files.values()),
         "output_budget_bytes": CAP}
write("evidence-index.json", index)
actual_bytes = sum(p.stat().st_size for p in ROOT.rglob("*") if p.is_file())
assert actual_bytes <= CAP, actual_bytes
print(json.dumps({"passed": True, "unchanged_source_entries": len(sources), "decisions_and_metrics": 4599,
                  "boundary_tests": sum(fixture_counts.values()), "independent_rule_tests": 13,
                  "output_files": len(files) + 1, "actual_output_bytes": actual_bytes,
                  "output_budget_bytes": CAP, "new_load": 0, "status": verification["status"]}, ensure_ascii=False))
