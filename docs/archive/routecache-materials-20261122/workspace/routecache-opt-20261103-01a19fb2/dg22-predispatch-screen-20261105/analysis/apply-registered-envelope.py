"""One preregistered empirical envelope screen. No metric/reference evaluator.

The pure judge receives only current whitelist fields and strictly past raw
first-body histories. Model TMS/DMS, costs and outcomes are never passed to it.
"""
from collections import Counter
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("_blind_history_io", HERE/"extract_predecision_history.py")
core = importlib.util.module_from_spec(spec); spec.loader.exec_module(core)
CURRENT_KEYS = {"arm", "request_id", "phase", "selected_ns", "s1_choice", "prompt_bucket", "output_bucket"}
CANDIDATE_KEYS = {"node_id", "raw_inflight", "reserved", "history"}
HISTORY_KEYS = {"sample_id", "arm", "request_id", "node_id", "selected_ns", "measurement_ns", "observed_ns",
                "available_ns", "anchor_ns", "prompt_bucket", "output_bucket", "raw_inflight", "reserved", "T_ms", "complete"}


def integral(value):
    return type(value) is int


def id_hash(ids):
    return hashlib.sha256(("\n".join(sorted(ids))+"\n").encode()).hexdigest()


def eligible(sample, current, candidate):
    if set(sample) != HISTORY_KEYS:
        raise ValueError("Historical input outside the fixed whitelist")
    integers = ("selected_ns", "measurement_ns", "observed_ns", "available_ns", "anchor_ns", "raw_inflight", "reserved")
    if not sample["complete"] or not all(integral(sample[k]) for k in integers):
        return False
    if not (sample["arm"] == current["arm"] and sample["request_id"] != current["request_id"]
            and sample["node_id"] == candidate["node_id"] and sample["prompt_bucket"] == current["prompt_bucket"]
            and sample["output_bucket"] == current["output_bucket"]):
        return False
    if not sample["selected_ns"] < sample["measurement_ns"] <= sample["observed_ns"] <= sample["available_ns"] < current["selected_ns"]:
        return False  # Equality at publication/selection is deliberately denied.
    if not 0 <= current["selected_ns"]-sample["measurement_ns"] <= core.MAX_AGE_NS:
        return False
    if sample["raw_inflight"] < 0 or sample["reserved"] < 0:
        return False
    if sample["raw_inflight"]+sample["reserved"] != candidate["raw_inflight"]+candidate["reserved"]:
        return False
    return core.finite(sample["T_ms"]) and sample["T_ms"] > 0


def judge(current, candidates):
    """Return empirical support, never confidence/counterfactual performance."""
    if set(current) != CURRENT_KEYS or any(set(node) != CANDIDATE_KEYS for node in candidates):
        raise ValueError("Current feature input outside the fixed whitelist")
    complete = (integral(current["selected_ns"]) and integral(current["prompt_bucket"]) and integral(current["output_bucket"])
        and len(candidates) == 2 and len({n["node_id"] for n in candidates}) == 2
        and current["s1_choice"] in {n["node_id"] for n in candidates}
        and all(integral(n["raw_inflight"]) and n["raw_inflight"] >= 0 and integral(n["reserved"]) and n["reserved"] >= 0 for n in candidates))
    result = {"feature_complete": complete, "in_fitcal_scope": current["phase"] in ("fit", "calibration"),
        "both_nodes_8fit8cal_comparable": False, "alt_envelope_better_before_pressure_gate": False,
        "alt_pressure_greater_rejected": False, "EMPIRICAL_JUDGABLE": False,
        "action_node": current["s1_choice"], "reason": "KEEP_BASELINE_OUTSIDE_FIT_CAL", "node_evidence": []}
    if not complete:
        result["reason"] = "NO_DISPATCH_OR_INCOMPLETE_FEATURES"
        return result
    if not result["in_fitcal_scope"]:
        return result
    node_evidence = []
    for node in candidates:
        accepted, seen = [], set()
        for source in node["history"]:
            if source["sample_id"] in seen:
                raise ValueError("Duplicate historical sample; no double counting")
            seen.add(source["sample_id"])
            if eligible(source, current, node): accepted.append(source)
        fit = [s for s in accepted if 0 <= s["observed_ns"]-s["anchor_ns"] < core.FIT_NS]
        cal = [s for s in accepted if core.FIT_NS <= s["observed_ns"]-s["anchor_ns"] < core.CAL_END_NS]
        minimum = min((s["T_ms"] for s in accepted), default=None)
        maximum = max((s["T_ms"] for s in accepted), default=None)
        node_evidence.append({"node_id": node["node_id"], "current_raw_inflight": node["raw_inflight"],
            "current_reserved": node["reserved"], "current_pressure": node["raw_inflight"]+node["reserved"],
            "qualified_observations": len(accepted), "fit_window_observations": len(fit), "cal_window_observations": len(cal),
            "fit8cal8": len(fit) >= core.MIN_FIT and len(cal) >= core.MIN_CAL,
            "T_min_ms": minimum, "T_max_ms": maximum,
            "qualified_sample_ids_sha256": id_hash(s["sample_id"] for s in accepted),
            "T_min_source_ids": [s["sample_id"] for s in accepted if s["T_ms"] == minimum],
            "T_max_source_ids": [s["sample_id"] for s in accepted if s["T_ms"] == maximum],
            "measurement_age_max_ns": max((current["selected_ns"]-s["measurement_ns"] for s in accepted), default=None),
            "available_age_min_ns": min((current["selected_ns"]-s["available_ns"] for s in accepted), default=None)})
    result["node_evidence"] = node_evidence
    result["both_nodes_8fit8cal_comparable"] = all(n["fit8cal8"] for n in node_evidence)
    if not result["both_nodes_8fit8cal_comparable"]:
        result["reason"] = "KEEP_S1_INSUFFICIENT_8FIT8CAL_MATCHED_HISTORY"
        return result
    original = next(n for n in node_evidence if n["node_id"] == current["s1_choice"])
    alternative = next(n for n in node_evidence if n["node_id"] != current["s1_choice"])
    result["alt_envelope_better_before_pressure_gate"] = alternative["T_max_ms"] < original["T_min_ms"]
    if not result["alt_envelope_better_before_pressure_gate"]:
        result["reason"] = "KEEP_S1_EMPIRICAL_ENVELOPES_NOT_SEPARATED"
        return result
    if alternative["current_pressure"] > original["current_pressure"]:
        result["alt_pressure_greater_rejected"] = True
        result["reason"] = "KEEP_S1_ALT_PRESSURE_GREATER"
        return result
    result.update(EMPIRICAL_JUDGABLE=True, action_node=alternative["node_id"], reason="EMPIRICAL_JUDGABLE_FULL_ENVELOPE_AND_LOAD")
    return result


def build_inputs(row, catalog):
    """One-way projection: never passes model snapshots or metric outcomes."""
    meta, feature = row["metadata_not_rule_features"], row["rule_feature_envelope"]
    current = {"arm": meta["arm"], "request_id": meta["request_id"], "phase": meta["recorded_guard_phase"],
        "selected_ns": meta["selected_ns"], "s1_choice": meta["baseline_P_actual_chosen_node_audit_only"],
        "prompt_bucket": feature["prompt_bucket"] if feature else None,
        "output_bucket": feature["expected_output_bucket"] if feature else None}
    if current["phase"] in ("fit", "calibration"):
        assert meta["baseline_current_P_choice_preserves_S1"] is True
    candidates = []
    for node in feature["candidates"] if feature else []:
        history = []
        for identity in node["same_exact_pressure_history_ids"]:
            source = catalog[identity]
            history.append({"sample_id": identity, "arm": source["arm"], "request_id": source["source_request_id"],
                "node_id": source["opaque_node_id"], "selected_ns": source["source_selected_ns"],
                "measurement_ns": source["source_first_visible_measurement_ns"], "observed_ns": source["source_observed_ns"],
                "available_ns": source["conservative_available_ns"], "anchor_ns": source["source_anchor_ns"],
                "prompt_bucket": source["prompt_bucket"], "output_bucket": source["expected_output_bucket"],
                "raw_inflight": source["source_raw_inflight"], "reserved": source["source_reserved"], "T_ms": source["first_body_T_ms"],
                "complete": source["first_visible_time_corresponds_to_observed_T_ms"] is True and source["raw_observation_submitted"] is True})
        candidates.append({"node_id": node["opaque_node_id"], "raw_inflight": node["raw_inflight"], "reserved": node["reserved"], "history": history})
    return current, candidates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source, output = args.features.resolve(), args.output.resolve()
    if output.exists() or not output.is_relative_to(HERE) or not source.is_relative_to(HERE):
        raise ValueError("Fresh output under screen analysis required")
    output.mkdir()
    files = core.Files(output)
    files.track(Path(__file__)); files.track(HERE/"extract_predecision_history.py")
    assert core.sha(files.track(HERE.parent/"PROTOCOL.json")) == core.PROTOCOL_SHA
    features_summary = files.read(source/"SUMMARY.json")
    assert features_summary["all_requests"] == 4599 and features_summary["reference_cutoff_or_tail_members_read"] is False
    catalog = core.unique([r for _, r in files.lines(source/"all3099-completed-native-history-catalog.jsonl.gz")], lambda r: r["sample_id"])
    rows, summary = [], {}
    for _, row in files.lines(source/"all4599-blind-predecision-feature-envelope.jsonl.gz"):
        current, candidates = build_inputs(row, catalog)
        result = judge(current, candidates)
        meta = row["metadata_not_rule_features"]
        rows.append({"arm": current["arm"], "request_id": current["request_id"], "input_id": meta["input_id"],
            "cache_status": meta["cache_status"], "phase": current["phase"], "selected_ns": current["selected_ns"],
            "baseline_current_P_node": current["s1_choice"], **result})
    assert len(rows) == 4599
    gates = ("feature_complete", "both_nodes_8fit8cal_comparable", "alt_envelope_better_before_pressure_gate", "alt_pressure_greater_rejected", "EMPIRICAL_JUDGABLE")
    for arm in (2, 3):
        all_rows = [r for r in rows if r["arm"] == arm]
        origin = [r for r in all_rows if r["cache_status"] == "MISS"]
        fitcal = [r for r in origin if r["in_fitcal_scope"]]
        summary[str(arm)] = {"populations": {name: {"denominator": len(part),
            "gates": {key: {"count": sum(r[key] is True for r in part), "fraction": sum(r[key] is True for r in part)/len(part)} for key in gates}}
            for name, part in (("all_requests", all_rows), ("origins", origin), ("fit_cal_origins", fitcal))},
            "reason_counts_all_requests": dict(Counter(r["reason"] for r in all_rows)),
            "fit_cal_phase_counts": dict(Counter(r["phase"] for r in fitcal)),
            "pressure_rule_scope": "No intervention is a finding of this fixed rule; it is not proof of no crowding risk after relaxing the rule."}
    files.jsonl("all4599-locked-decisions.jsonl.gz", rows)
    decision = output/"all4599-locked-decisions.jsonl.gz"
    files.write("SUMMARY.json", {"schema": "preregistered_single_empirical_envelope_screen_v1", "protocol_sha256": core.PROTOCOL_SHA,
        "decisions_sha256": core.sha(decision), "arms": summary, "total_decisions": len(rows),
        "new_requests": 0, "reference_cutoffs_or_current_outcomes_consumed_by_judge": False,
        "statistical_scope": "Empirical past-history support only; no confidence guarantee/performance prediction/counterfactual outcome",
        "hypothesis_tuning_or_threshold_sweep": False})
    files.write("decision-manifest.json", {"protocol_sha256": core.PROTOCOL_SHA, "decision_path": str(decision),
        "decision_sha256": core.sha(decision), "rule_script_sha256": core.sha(__file__),
        "inputs": files.manifest, "evaluation_not_yet_attached": True})
    print(json.dumps({"decision_sha256": core.sha(decision), "arms": summary, "output": str(output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
