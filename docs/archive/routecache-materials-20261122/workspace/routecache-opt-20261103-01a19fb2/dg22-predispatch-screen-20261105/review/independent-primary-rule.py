"""Independent reconstruction of only the registered exact-pressure rule.

Consumes blind feature/history artifacts, never native timing outcomes or O arms.
"""
import argparse
import copy
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL_SHA = "8745a38fba93ef901ff6e33107d3d35a4dc3f765c255c8c7f7f3bd4e191efbaa"
AGE = 60_000_000_000
ANCHORS = {2: "2026-11-05T22:08:24.569871+08:00", 3: "2026-11-05T22:12:50.5962356+08:00"}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def exact_ns(value):
    whole, offset = value[:-6], value[-6:]
    if "." in whole:
        whole, frac = whole.split(".")
    else:
        frac = ""
    instant = dt.datetime.fromisoformat(whole + offset)
    elapsed = instant - dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
    return (elapsed.days * 86400 + elapsed.seconds) * 1_000_000_000 + int(frac.ljust(9, "0"))


ANCHOR_NS = {arm: exact_ns(value) for arm, value in ANCHORS.items()}


def decide(query, catalog):
    """Field whitelist is explicit; audit metadata and model predictions ignored."""
    meta = query["metadata_not_rule_features"]
    features = query["rule_feature_envelope"]
    arm, rid, at = meta["arm"], meta["request_id"], meta.get("selected_ns")
    choice = meta.get("baseline_P_actual_chosen_node_audit_only")
    phase = meta["recorded_guard_phase"]
    result = dict(arm=arm, request_id=rid, original=choice, destination=choice,
                  phase=phase, eligible=False, reason="no_origin", node_evidence=[])
    if features is None:
        return result
    if phase not in ("fit", "calibration"):
        result["reason"] = "outside_fit_calibration"
        return result
    candidates = features["candidates"]
    assert len(candidates) == 2 and len({c["opaque_node_id"] for c in candidates}) == 2
    assert choice in {c["opaque_node_id"] for c in candidates}
    for candidate in candidates:
        node = candidate["opaque_node_id"]
        raw, reserved = candidate["raw_inflight"], candidate["reserved"]
        assert type(raw) is int and raw >= 0 and type(reserved) is int and reserved >= 0
        pressure = raw + reserved
        samples = [s for s in catalog if s["arm"] == arm and s["source_request_id"] != rid
                   and s["opaque_node_id"] == node
                   and s["conservative_available_ns"] < at
                   and 0 <= at - s["source_first_visible_measurement_ns"] <= AGE
                   and s["prompt_bucket"] == features["prompt_bucket"]
                   and s["expected_output_bucket"] == features["expected_output_bucket"]
                   and s["source_exact_continuous_pressure"] == pressure]
        fit = sum(0 <= s["source_observed_ns"] - ANCHOR_NS[arm] < 10_000_000_000 for s in samples)
        cal = sum(10_000_000_000 <= s["source_observed_ns"] - ANCHOR_NS[arm] < 20_000_000_000 for s in samples)
        result["node_evidence"].append(dict(node=node, pressure=pressure, N=len(samples), fit=fit, calibration=cal,
            minimum=min((s["first_body_T_ms"] for s in samples), default=None),
            maximum=max((s["first_body_T_ms"] for s in samples), default=None)))
    if not all(n["fit"] >= 8 and n["calibration"] >= 8 for n in result["node_evidence"]):
        result["reason"] = "insufficient_history"
        return result
    original = next(n for n in result["node_evidence"] if n["node"] == choice)
    alternate = next(n for n in result["node_evidence"] if n["node"] != choice)
    if alternate["maximum"] >= original["minimum"]:
        result["reason"] = "envelopes_not_strictly_separated"
    elif alternate["pressure"] > original["pressure"]:
        result["reason"] = "alternate_more_busy"
    else:
        result.update(eligible=True, reason="empirically_separated", destination=alternate["node"])
    return result


def pure_tests():
    anchor = ANCHOR_NS[2]
    query = dict(metadata_not_rule_features=dict(arm=2, request_id="current", selected_ns=anchor+19_000_000_000,
        baseline_P_actual_chosen_node_audit_only="X", recorded_guard_phase="calibration"),
        rule_feature_envelope=dict(prompt_bucket=1, expected_output_bucket=2, candidates=[
            dict(opaque_node_id="X", raw_inflight=5, reserved=0), dict(opaque_node_id="Y", raw_inflight=4, reserved=0)]))
    catalog = []
    for node, pressure, value in [("X", 5, 20.0), ("Y", 4, 2.0)]:
        for period, moment in [("fit", 1_000_000_000), ("cal", 11_000_000_000)]:
            for i in range(8):
                catalog.append(dict(arm=2, source_request_id=f"{node}-{period}-{i}", opaque_node_id=node,
                    conservative_available_ns=anchor+moment+10, source_observed_ns=anchor+moment,
                    source_first_visible_measurement_ns=anchor+moment-10,
                    prompt_bucket=1, expected_output_bucket=2, source_exact_continuous_pressure=pressure,
                    first_body_T_ms=value))
    passed = []

    def check(name, expression):
        assert expression, name
        passed.append(name)

    base = decide(query, catalog)
    check("positive_control8fit8cal", base["eligible"] and base["destination"] == "Y")
    check("one_cal_missing_denies", not decide(query, catalog[:-1])["eligible"])
    changed = copy.deepcopy(catalog)
    changed[-1]["conservative_available_ns"] = query["metadata_not_rule_features"]["selected_ns"]
    check("equal_availability_cannot_complete_minimum", not decide(query, changed)["eligible"])
    changed[-1]["conservative_available_ns"] += 1
    check("future_availability_cannot_complete_minimum", not decide(query, changed)["eligible"])
    changed = copy.deepcopy(catalog)
    changed[-1]["source_request_id"] = "current"
    check("current_request_cannot_complete_minimum", not decide(query, changed)["eligible"])
    changed = copy.deepcopy(catalog)
    changed[-1]["source_first_visible_measurement_ns"] = query["metadata_not_rule_features"]["selected_ns"]-AGE-1
    check("stale_measurement_cannot_complete_minimum", not decide(query, changed)["eligible"])
    changed = copy.deepcopy(catalog)
    changed[-1]["source_exact_continuous_pressure"] += 1
    check("nearby_pressure_not_pooled", not decide(query, changed)["eligible"])
    outlier = dict(catalog[-1], source_request_id="outlier", first_body_T_ms=21)
    check("all_history_extreme_kept_not_quantile", not decide(query, catalog+[outlier])["eligible"])
    outlier["first_body_T_ms"] = 20
    check("equal_envelope_not_separated", not decide(query, catalog+[outlier])["eligible"])
    changedq = copy.deepcopy(query)
    changedq["rule_feature_envelope"]["candidates"][1]["raw_inflight"] = 6
    changedc = copy.deepcopy(catalog)
    for s in changedc:
        if s["opaque_node_id"] == "Y": s["source_exact_continuous_pressure"] = 6
    check("busy_alternate_denied", not decide(changedq, changedc)["eligible"])
    changedq = copy.deepcopy(query)
    changedq["metadata_not_rule_features"].update(native_TTFT_ms=-1, TPOT_ms=9999, tail=True, O_choice="Y", fast_node="X")
    changedq["rule_feature_envelope"].update(reference_ms=0, fitted_TMS=10000, fitted_DMS=-10000)
    check("current_outcome_tail_O_labels_model_injection_ignored", decide(changedq, catalog) == base)
    changedq = copy.deepcopy(query)
    changedq["metadata_not_rule_features"]["recorded_guard_phase"] = "evaluation"
    check("evaluation_outside_fixed_domain", not decide(changedq, catalog)["eligible"])
    rename = {"X": "Z-opaque", "Y": "A-opaque"}
    changedq, changedc = copy.deepcopy(query), copy.deepcopy(catalog)
    changedq["metadata_not_rule_features"]["baseline_P_actual_chosen_node_audit_only"] = rename["X"]
    for c in changedq["rule_feature_envelope"]["candidates"]: c["opaque_node_id"] = rename[c["opaque_node_id"]]
    changedq["rule_feature_envelope"]["candidates"].reverse()
    for s in changedc: s["opaque_node_id"] = rename[s["opaque_node_id"]]
    changed = decide(changedq, changedc)
    check("opaque_bijection_and_candidate_order_equivariant", changed["eligible"] == base["eligible"] and changed["destination"] == rename[base["destination"]])
    return passed


def lines(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    assert sha(ROOT/"PROTOCOL.json") == PROTOCOL_SHA
    feature = args.features / "all4599-blind-predecision-feature-envelope.jsonl.gz"
    catalog_path = args.features / "all3099-completed-native-history-catalog.jsonl.gz"
    queries, catalog = lines(feature), lines(catalog_path)
    assert len(queries) == 4599 and len(catalog) == 3099
    for s in catalog:
        assert s["conservative_available_ns"] == max(s["availability_components_ns"].values())
        assert s["source_selected_ns"] < s["source_first_visible_measurement_ns"] <= s["source_observed_ns"] <= s["conservative_available_ns"]
        assert s["serialized_clock_fit_window_eligible"] == (0 <= s["source_observed_ns"]-ANCHOR_NS[s["arm"]] < 10_000_000_000)
        assert s["serialized_clock_calibration_window_eligible"] == (10_000_000_000 <= s["source_observed_ns"]-ANCHOR_NS[s["arm"]] < 20_000_000_000)
    decisions = [decide(q, catalog) for q in queries]
    summary = {}
    for arm in (2, 3):
        selected = [r for r in decisions if r["arm"] == arm]
        fitcal = [r for r in selected if r["phase"] in ("fit", "calibration")]
        summary[str(arm)] = dict(N=len(selected), fitcal=len(fitcal), eligible=sum(r["eligible"] for r in selected),
            reasons=dict(Counter(r["reason"] for r in selected)),
            both_nodes_min8fit8cal=sum(all(n["fit"] >= 8 and n["calibration"] >= 8 for n in r["node_evidence"]) for r in fitcal))
    args.output.mkdir(exist_ok=False)
    decision_bytes = ("\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in decisions)+"\n").encode()
    (args.output/"independent-decisions.jsonl.gz").write_bytes(gzip.compress(decision_bytes, mtime=0))
    report = dict(schema="independent_frozen_primary_screen_review_v1", passed=True, protocol_sha256=PROTOCOL_SHA,
        pure_tests=pure_tests(), arms=summary, sample_windows_independently_recomputed=3099,
        input_bindings={str(p): sha(p) for p in [feature, catalog_path, Path(__file__), ROOT/"PROTOCOL.json"]},
        rule_outcome_inputs_read=False, O_inputs_read=False, new_business_requests=0, services=0, RPC=0,
        limits=["This is one conservative empirical history rule, not a claim that all bootstrap algorithms are impossible.",
                "The reconstructed log observer is hypothetical; M7 accepted sample populations and deployment are not proven.",
                "Strict serialized gateway wall nanoseconds do not recover Go monotonic clock state.",
                "Empirical separation does not establish alternate-node counterfactual outcome, P99 improvement or TPOT safety."])
    (args.output/"independent-primary-review.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
