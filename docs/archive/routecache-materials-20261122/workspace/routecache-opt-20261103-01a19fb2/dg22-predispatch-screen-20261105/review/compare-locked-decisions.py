"""Compare every locked decision to the independent blind reconstruction."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCKED_SHA = "8d4a2ff3cb9c75286b3e128d0b1ce7f45fa6b1438aa751dff0cc970ebeec135c"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def main():
    locked = ROOT/"analysis/decisions-01/all4599-locked-decisions.jsonl.gz"
    independent = ROOT/"review/primary-01/independent-decisions.jsonl.gz"
    assert sha(locked) == LOCKED_SHA
    original, rebuilt = read(locked), read(independent)
    left = {(r["arm"], r["request_id"]): r for r in original}
    right = {(r["arm"], r["request_id"]): r for r in rebuilt}
    assert len(left) == len(right) == len(original) == len(rebuilt) == 4599
    assert set(left) == set(right)
    rejected, arms = [], {}
    for key, actual in left.items():
        expected = right[key]
        assert actual["EMPIRICAL_JUDGABLE"] == expected["eligible"]
        assert actual["action_node"] == expected["destination"]
        assert actual["phase"] == expected["phase"]
        assert actual["baseline_current_P_node"] == expected["original"]
        a_nodes = {n["node_id"]: n for n in actual["node_evidence"]}
        e_nodes = {n["node"]: n for n in expected["node_evidence"]}
        assert a_nodes.keys() == e_nodes.keys()
        for node, a in a_nodes.items():
            e = e_nodes[node]
            for actual_field, expected_field in [("current_pressure", "pressure"), ("qualified_observations", "N"),
                ("fit_window_observations", "fit"), ("cal_window_observations", "calibration"),
                ("T_min_ms", "minimum"), ("T_max_ms", "maximum")]:
                assert a[actual_field] == e[expected_field], (key, node, actual_field)
        if actual["alt_pressure_greater_rejected"]:
            original_node = a_nodes[actual["baseline_current_P_node"]]
            alternate = next(n for node, n in a_nodes.items() if node != actual["baseline_current_P_node"])
            assert alternate["current_pressure"] > original_node["current_pressure"]
            assert alternate["T_max_ms"] < original_node["T_min_ms"]
            rejected.append(dict(arm=key[0], request_id=key[1], input_id=actual["input_id"],
                actual_S1_node=original_node["node_id"], hypothetical_destination_audit_only=alternate["node_id"],
                original_pressure=original_node["current_pressure"], alternate_pressure=alternate["current_pressure"],
                pressure_difference=alternate["current_pressure"]-original_node["current_pressure"],
                action="KEEP_S1", not_a_second_policy=True))
    for arm in (2, 3):
        rows = [r for r in original if r["arm"] == arm]
        pressure = [r for r in rejected if r["arm"] == arm]
        arms[str(arm)] = dict(full_denominator=len(rows), actionable=sum(r["EMPIRICAL_JUDGABLE"] for r in rows),
            direction_of_busy_rejections=dict(Counter(f'{r["actual_S1_node"]}->{r["hypothetical_destination_audit_only"]}' for r in pressure)),
            busy_rejections=len(pressure), positive_pressure_difference_min=min(r["pressure_difference"] for r in pressure),
            positive_pressure_difference_max=max(r["pressure_difference"] for r in pressure),
            actual_suggested_redirects=0)
    output = ROOT/"review/locked-decision-comparison.json"
    report = dict(schema="independent_all4599_locked_decision_comparison_v1", passed=True,
        request_action_phase_and_all_node_evidence_exactly_equal=4599, mismatches=0, arms=arms,
        busy_rejected_rows=rejected,
        input_bindings={str(path): sha(path) for path in [locked, independent, Path(__file__)]},
        current_outcomes_read=False, O_inputs_read=False, new_requests=0, services=0, RPC=0,
        boundary="Rejected alternatives are diagnostic only. No second policy, threshold sweep, relaxed busy guard or rerouting performance was evaluated.")
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps(arms))


if __name__ == "__main__":
    main()
