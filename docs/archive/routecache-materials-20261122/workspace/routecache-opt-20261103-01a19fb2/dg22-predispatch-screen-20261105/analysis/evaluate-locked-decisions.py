"""Post-decision evaluation only. Never selects or changes a dispatch rule."""
from collections import Counter
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("_screen_evaluation_io", HERE/"extract_predecision_history.py")
core = importlib.util.module_from_spec(spec); spec.loader.exec_module(core)
LOCKED_SHA = "8d4a2ff3cb9c75286b3e128d0b1ce7f45fa6b1438aa751dff0cc970ebeec135c"


def linear_percentile(values, q):
    values = sorted(values)
    if not values: return None
    index = q*(len(values)-1)
    low, high = math.floor(index), math.ceil(index)
    return values[low]+(values[high]-values[low])*(index-low)


def summary(values):
    values = sorted(values)
    n = len(values)
    return {"count": n, "mean": math.fsum(values)/n if n else None,
            "median": (values[n//2] if n % 2 else (values[n//2-1]+values[n//2])/2) if n else None,
            "min": values[0] if n else None, "max": values[-1] if n else None}


def near(a, b):
    return core.finite(a) and core.finite(b) and math.isclose(a, b, abs_tol=1e-6, rel_tol=1e-9)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decisions", type=Path, required=True)
    parser.add_argument("--expected-decision-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source, output = args.decisions.resolve(), args.output.resolve()
    if output.exists() or not source.is_relative_to(HERE) or not output.is_relative_to(HERE):
        raise ValueError("Existing frozen decisions and fresh output under screen/analysis required")
    decision_path = source/"all4599-locked-decisions.jsonl.gz"
    if core.sha(decision_path) != args.expected_decision_sha256 != LOCKED_SHA:
        raise ValueError("Explicit locked decision SHA required")
    assert core.sha(decision_path) == args.expected_decision_sha256 == LOCKED_SHA
    output.mkdir()
    files = core.Files(output)
    files.track(Path(__file__)); files.track(HERE/"extract_predecision_history.py")
    assert core.sha(files.track(HERE.parent/"PROTOCOL.json")) == core.PROTOCOL_SHA
    protocol = files.read(HERE.parent/"PROTOCOL.json")  # First use of outcome references is after the decision lock.
    manifest = files.read(source/"decision-manifest.json")
    assert manifest["decision_sha256"] == LOCKED_SHA
    decisions = core.unique([r for _, r in files.lines(decision_path)], lambda r: (r["arm"], r["request_id"]))
    assert len(decisions) == 4599
    spec = importlib.util.spec_from_file_location("_screen_independent_SSE", files.track(core.BASE/"independent_verify.py"))
    native = importlib.util.module_from_spec(spec); spec.loader.exec_module(native)
    rows, arms, busy_rows = [], [], []
    for ordinal, (arm, old_b_arm) in enumerate(((2, 2), (3, 7))):
        batch = core.CAMPAIGN/f"a{arm:02d}/batches/c030-gateway"
        native.require_closed(batch)
        files.track(batch/"window.json"); files.track(batch/"native/closed.json")
        aggregate = files.read(batch/"artifacts/profile_export_aiperf.json")
        assert aggregate["is_complete"] is True and not aggregate.get("was_cancelled") and not aggregate.get("error_summary")
        old_native = files.read(core.BASE/f"dgci230/a{old_b_arm:02d}/batches/c030-gateway/artifacts/profile_export_aiperf.json")
        old_summary = files.read(core.BASE/f"dg22-cache-c30-infra2-20261105/results-recovery-01/arm-{old_b_arm:02d}/summary.json")
        old_p99 = old_native["time_to_first_token"]["p99"]
        old_tpot = old_summary["groups"]["ALL"]["delivery_TPOT_ms_per_Mock_unit"]["avg"]
        reference = old_p99*.6
        tpot_budget = old_tpot*.8
        assert reference == protocol["P99_reference_ms"][ordinal]
        assert near(tpot_budget, protocol["mean_TPOT_reference_ms_per_Mock_unit"][ordinal])
        traces = core.unique([r for _, r in files.lines(batch/"artifacts/profile_export.jsonl")], lambda r: r["metadata"]["x_request_id"])
        part = []
        for _, raw in files.lines(batch/"artifacts/profile_export_raw.jsonl"):
            uid = raw["metadata"]["x_request_id"]
            trace = traces[uid]
            headers = {k.lower(): str(v) for k, v in trace["trace_data"]["response_headers"].items()}
            rid = headers["x-request-id"]
            decision = decisions[(arm, rid)]
            assert raw["metadata"]["conversation_id"] == trace["metadata"]["conversation_id"] == decision["input_id"]
            decoded = native.decode_sse(raw)
            assert not decoded["errors"]
            ttft = native.native_value(trace, "time_to_first_token")
            assert core.finite(ttft) and core.finite(decoded["tpot_ms"])
            eligible = decision["EMPIRICAL_JUDGABLE"] is True
            above = ttft > reference
            row = {"arm": arm, "request_id": rid, "input_id": decision["input_id"], "cache_status": decision["cache_status"],
                "phase": decision["phase"], "locked_reason": decision["reason"], "EMPIRICAL_JUDGABLE": eligible,
                "feature_complete": decision["feature_complete"], "both_nodes_8fit8cal_comparable": decision["both_nodes_8fit8cal_comparable"],
                "alt_envelope_better_before_pressure_gate": decision["alt_envelope_better_before_pressure_gate"],
                "alt_pressure_greater_rejected": decision["alt_pressure_greater_rejected"],
                "native_TTFT_ms": ttft, "client_body_TTFT_ms": decoded["ttft_ms"],
                "delivery_TPOT_ms_per_Mock_unit": decoded["tpot_ms"], "historical_Bfull_x60percent_reference_ms": reference,
                "above_reference_posthoc_only": above,
                "qualified_covered_reference_request": eligible and above,
                "oracle0_TTFT_ms_fixed_trajectory_only": 0 if eligible else ttft,
                "oracle0_TPOT_ms_fixed_trajectory_only": 0 if eligible else decoded["tpot_ms"]}
            part.append(row); rows.append(row)
            if decision["alt_pressure_greater_rejected"]:
                original = next(n for n in decision["node_evidence"] if n["node_id"] == decision["baseline_current_P_node"])
                alternative = next(n for n in decision["node_evidence"] if n["node_id"] != decision["baseline_current_P_node"])
                busy_rows.append({"arm": arm, "request_id": rid, "input_id": decision["input_id"], "phase": decision["phase"],
                    "original_node": original["node_id"], "denied_alternative_node": alternative["node_id"],
                    "original_pressure": original["current_pressure"], "alternative_pressure": alternative["current_pressure"],
                    "pressure_difference_alt_minus_original": alternative["current_pressure"]-original["current_pressure"],
                    "above_reference_posthoc_only": above,
                    "not_a_recoverable_tail_claim": True, "not_a_second_policy": True})
        assert len(part) == protocol["full_request_denominators"][ordinal]
        observed_p99 = linear_percentile([r["native_TTFT_ms"] for r in part], .99)
        oracle_p99 = linear_percentile([r["oracle0_TTFT_ms_fixed_trajectory_only"] for r in part], .99)
        observed_tpot = math.fsum(r["delivery_TPOT_ms_per_Mock_unit"] for r in part)/len(part)
        oracle_tpot = math.fsum(r["oracle0_TPOT_ms_fixed_trajectory_only"] for r in part)/len(part)
        assert near(observed_p99, aggregate["time_to_first_token"]["p99"])
        above = [r for r in part if r["above_reference_posthoc_only"]]
        qualified = [r for r in part if r["EMPIRICAL_JUDGABLE"]]
        denied = [r for r in busy_rows if r["arm"] == arm]
        arms.append({"arm": arm, "all_requests": len(part), "origin_requests": sum(r["cache_status"] == "MISS" for r in part),
            "fit_cal_origins": sum(r["phase"] in ("fit", "calibration") for r in part),
            "historical_Bfull_reference": {"native_P99_ms": old_p99, "times60percent_ms": reference,
                "all_mean_TPOT_ms": old_tpot, "times80percent_budget_ms": tpot_budget},
            "reference_coverage_posthoc_only": {"above_reference": len(above), "above_reference_all_MISS": all(r["cache_status"] == "MISS" for r in above),
                "qualified_count": len(qualified), "qualified_above_reference": sum(r["EMPIRICAL_JUDGABLE"] for r in above),
                "uncovered_above_reference": sum(not r["EMPIRICAL_JUDGABLE"] for r in above)},
            "native_P99_ms_original_JSON": aggregate["time_to_first_token"]["p99"], "native_linear_P99_recomputed_ms": observed_p99,
            "registered_eligible_only_oracle0_P99_ms": oracle_p99, "oracle0_P99_reference_necessary_screen_pass": oracle_p99 <= reference,
            "baseline_request_equal_mean_TPOT_ms": observed_tpot, "baseline_TPOT_budget_headroom_ms": tpot_budget-observed_tpot,
            "baseline_mean_TPOT_meets_historical20percent_reference": observed_tpot <= tpot_budget,
            "registered_eligible_only_oracle0_mean_TPOT_ms": oracle_tpot,
            "busy_denied_candidates": {"count": len(denied), "denied_destination_distribution": dict(Counter(r["denied_alternative_node"] for r in denied)),
                "original_node_distribution": dict(Counter(r["original_node"] for r in denied)),
                "alt_minus_original_pressure": summary(r["pressure_difference_alt_minus_original"] for r in denied),
                "already_above_reference_posthoc_only": sum(r["above_reference_posthoc_only"] for r in denied),
                "not_recoverable_coverage_and_not_an_alternative_policy_result": True},
            "no_intervention_added_admissions": len(qualified),
            "mean_TPOT_safety_or_gain_after_rerouting": "UNKNOWN; no routing action accepted/measured",
            "relaxed_rule_load_feedback": "UNKNOWN; no claim of zero crowding risk"})
    assert len(rows) == 4599
    files.jsonl("all4599-posthoc-reference-evaluation.jsonl.gz", rows)
    files.jsonl("all88-load-denied-audit-not-policy.jsonl.gz", busy_rows)
    files.write("SUMMARY.json", {"schema": "post_locked_decision_historical_reference_evaluation_v1", "locked_decision_sha256": LOCKED_SHA,
        "protocol_sha256": core.PROTOCOL_SHA, "arms": arms, "new_requests": 0, "new_services": 0, "new_RPC": 0,
        "statistical_scope": "Old Bfull references are not contemporaneous formal acceptance. Oracle0 edits only preregistered eligible rows in the observed fixed trajectory; not counterfactual performance or a feedback simulation.",
        "decision_rule_unchanged_after_evaluation": core.sha(decision_path) == LOCKED_SHA,
        "stopping": "Fixed screen yields no intervention; empirical improvement support and mean-TPOT safety under any relaxation are not identified. No retuning or load recommended."})
    files.write("evidence-sha256.json", files.manifest)
    assert core.sha(decision_path) == LOCKED_SHA
    print(json.dumps({"arms": arms, "output": str(output), "encoded_bytes": files.spent}, ensure_ascii=False))


if __name__ == "__main__":
    main()
