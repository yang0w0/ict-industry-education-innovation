"""Pure leakage/future/permutation tests of the actual registered consumer."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/"analysis/apply_registered_envelope.py"
spec = importlib.util.spec_from_file_location("registered", SOURCE)
rule = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rule)


def fixtures():
    anchor = 1_000_000_000
    current = dict(arm=2, request_id="now", phase="calibration", selected_ns=anchor+19_000_000_000,
                   s1_choice="opaque-X", prompt_bucket=1, output_bucket=2)
    nodes = []
    for node, pressure, value in [("opaque-X", 5, 20.0), ("opaque-Y", 4, 2.0)]:
        history = []
        for window, moment in [("f", 1_000_000_000), ("c", 11_000_000_000)]:
            for i in range(8):
                history.append(dict(sample_id=f"{node}-{window}-{i}", arm=2,
                    request_id=f"{node}-{window}-{i}", node_id=node,
                    selected_ns=anchor+moment-100, measurement_ns=anchor+moment-50,
                    observed_ns=anchor+moment, available_ns=anchor+moment+10,
                    anchor_ns=anchor, prompt_bucket=1, output_bucket=2,
                    raw_inflight=pressure, reserved=0, T_ms=value, complete=True))
        nodes.append(dict(node_id=node, raw_inflight=pressure, reserved=0, history=history))
    return current, nodes


def run():
    current, nodes = fixtures()
    cases = []

    def check(name, value):
        assert value, name
        cases.append(dict(name=name, passed=True))

    baseline = rule.judge(current, nodes)
    check("positive_control", baseline["EMPIRICAL_JUDGABLE"] and baseline["action_node"] == "opaque-Y")
    for name, changes in [
        ("equal_availability_rejected", dict(available_ns=current["selected_ns"])),
        ("future_availability_rejected", dict(available_ns=current["selected_ns"]+1)),
        ("self_current_outcome_rejected", dict(request_id="now")),
        ("cross_arm_rejected", dict(arm=3)),
        ("stale_measurement_rejected", dict(measurement_ns=current["selected_ns"]-rule.core.MAX_AGE_NS-1)),
        ("exact_pressure_not_broadened", dict(raw_inflight=3)),
        ("length_bin_not_broadened", dict(prompt_bucket=0)),
        ("incomplete_origin_rejected", dict(complete=False)),
    ]:
        altered = copy.deepcopy(nodes)
        altered[1]["history"][-1].update(changes)
        check(name, not rule.judge(current, altered)["EMPIRICAL_JUDGABLE"])
    altered = copy.deepcopy(nodes)
    altered[1]["history"][-1]["T_ms"] = 20
    check("equal_max_min_is_not_separation", not rule.judge(current, altered)["EMPIRICAL_JUDGABLE"])
    altered[1]["history"][-1]["T_ms"] = 21
    check("entire_extreme_retained_not_Q95", not rule.judge(current, altered)["EMPIRICAL_JUDGABLE"])
    altered = copy.deepcopy(nodes)
    altered[1]["raw_inflight"] = 6
    for s in altered[1]["history"]: s["raw_inflight"] = 6
    check("busy_alternate_rejected", not rule.judge(current, altered)["EMPIRICAL_JUDGABLE"])
    altered_current = dict(current, phase="evaluation")
    check("evaluation_domain_excluded", not rule.judge(altered_current, nodes)["EMPIRICAL_JUDGABLE"])
    for field in ("native_TTFT_ms", "TPOT", "tail", "O_choice", "fast_node", "fitted_TMS", "reference_line"):
        try:
            rule.judge(dict(current, **{field: 1}), nodes)
        except ValueError:
            rejected = True
        else:
            rejected = False
        check(f"forbidden_current_key_{field}_rejected", rejected)
    altered_current, altered = copy.deepcopy(current), copy.deepcopy(nodes)
    rename = {"opaque-X": "node-Z", "opaque-Y": "node-A"}
    altered_current["s1_choice"] = rename[current["s1_choice"]]
    for node in altered:
        node["node_id"] = rename[node["node_id"]]
        for s in node["history"]: s["node_id"] = rename[s["node_id"]]
    altered.reverse()
    renamed = rule.judge(altered_current, altered)
    check("opaque_node_bijection_and_order_equivariant", renamed["EMPIRICAL_JUDGABLE"] == baseline["EMPIRICAL_JUDGABLE"] and renamed["action_node"] == rename[baseline["action_node"]])
    # The one-way projection ignores poisoned audit/model/current-outcome fields.
    meta = dict(arm=2, request_id="now", recorded_guard_phase="calibration", selected_ns=current["selected_ns"],
        baseline_P_actual_chosen_node_audit_only=current["s1_choice"], baseline_current_P_choice_preserves_S1=True)
    catalog, candidates = {}, []
    for node in nodes:
        ids = []
        for s in node["history"]:
            ids.append(s["sample_id"])
            catalog[s["sample_id"]] = dict(arm=s["arm"], source_request_id=s["request_id"], opaque_node_id=s["node_id"],
                source_selected_ns=s["selected_ns"], source_first_visible_measurement_ns=s["measurement_ns"],
                source_observed_ns=s["observed_ns"], conservative_available_ns=s["available_ns"],
                source_anchor_ns=s["anchor_ns"], prompt_bucket=s["prompt_bucket"], expected_output_bucket=s["output_bucket"],
                source_raw_inflight=s["raw_inflight"], source_reserved=s["reserved"], first_body_T_ms=s["T_ms"],
                first_visible_time_corresponds_to_observed_T_ms=True, raw_observation_submitted=True)
        candidates.append(dict(opaque_node_id=node["node_id"], raw_inflight=node["raw_inflight"], reserved=node["reserved"], same_exact_pressure_history_ids=ids))
    row = dict(metadata_not_rule_features=meta, rule_feature_envelope=dict(prompt_bucket=1, expected_output_bucket=2, candidates=candidates))
    projected = rule.build_inputs(row, catalog)
    poisoned = copy.deepcopy(row)
    poisoned["metadata_not_rule_features"].update(native_TTFT_ms=99999, TPOT_ms=99999, O_choice="opaque-Y", tail=True,
        candidate_model_witnesses_audit_only=[dict(TMS=-10000, DMS=-10000)])
    poisoned["rule_feature_envelope"].update(fast_node="opaque-X", reference_line=0)
    for node in poisoned["rule_feature_envelope"]["candidates"]:
        node.update(current_model_witness=dict(TMS=-9999), actual_future_TTFT=0)
    check("projection_excludes_current_outcomes_models_tail_labels_and_O", rule.build_inputs(poisoned, catalog) == projected)
    check("projection_keeps_exact_whitelist", set(projected[0]) == rule.CURRENT_KEYS and all(set(n) == rule.CANDIDATE_KEYS for n in projected[1]))
    return dict(schema="independent_actual_registered_rule_fixtures_v1", passed=True, cases=cases,
                source=dict(path=str(SOURCE), sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest()),
                new_requests=0, services=0, RPC=0, native_outcomes_read=False)


if __name__ == "__main__":
    output = Path(__file__).with_name("registered-rule-fixture.json")
    with output.open("x", encoding="utf-8") as stream:
        json.dump(run(), stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(str(output))
