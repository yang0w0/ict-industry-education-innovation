"""Independent pure fixtures for the frozen screen's past-only extraction.

No campaign reads, services, subprocesses, native requests, or ledger writes.
"""
import copy
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "analysis" / "extract_predecision_history.py"
spec = importlib.util.spec_from_file_location("screen_extraction", SOURCE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def sample(**changes):
    row = dict(arm=2, source_request_id="past", opaque_node_id="node-X",
               conservative_available_ns=90, source_observed_ns=80,
               source_first_visible_measurement_ns=70,
               prompt_bucket=1, expected_output_bucket=2,
               source_exact_continuous_pressure=7, sample_id="s0",
               serialized_clock_fit_window_eligible=True,
               serialized_clock_calibration_window_eligible=False,
               first_body_T_ms=2.0)
    row.update(changes)
    return row


def query(**changes):
    metadata = dict(arm=2, request_id="current", selected_ns=100)
    metadata.update(changes)
    return dict(metadata_not_rule_features=metadata, rule_feature_envelope=dict(
        prompt_bucket=1, expected_output_bucket=2, candidates=[dict(
            opaque_node_id="node-X", exact_continuous_pressure=7)]))


def extract(rows, current=None):
    current = copy.deepcopy(current or query())
    module.add_past_only([current], sorted(copy.deepcopy(rows), key=lambda r: r["conservative_available_ns"]))
    return current["rule_feature_envelope"]["candidates"][0]


def run():
    results = []

    def check(name, condition):
        assert condition, name
        results.append(dict(name=name, passed=True))

    check("past_available_admitted", extract([sample()])["same_exact_pressure_history_ids"] == ["s0"])
    for name, changes in [
        ("equal_availability_rejected", dict(conservative_available_ns=100)),
        ("future_availability_rejected", dict(conservative_available_ns=101)),
        ("self_observation_rejected", dict(source_request_id="current")),
        ("other_arm_rejected", dict(arm=3)),
        ("other_opaque_node_rejected", dict(opaque_node_id="node-Y")),
        ("different_prompt_bin_rejected", dict(prompt_bucket=2)),
        ("different_output_bin_rejected", dict(expected_output_bucket=1)),
        ("pressure_not_rounded_or_bucketed", dict(source_exact_continuous_pressure=8)),
    ]:
        check(name, extract([sample(**changes)])["same_exact_pressure_history_ids"] == [])

    at_limit = query(selected_ns=module.MAX_AGE_NS + 70)
    check("measurement_age60s_inclusive", extract([sample()], at_limit)["same_exact_pressure_history_ids"] == ["s0"])
    too_old = query(selected_ns=module.MAX_AGE_NS + 71)
    check("measurement_age60s_plus1ns_rejected", extract([sample()], too_old)["same_exact_pressure_history_ids"] == [])

    q1, q2 = query(), query()
    q2["rule_feature_envelope"]["candidates"][0]["opaque_node_id"] = "opaque-renamed"
    a = extract([sample()], q1)
    b = extract([sample(opaque_node_id="opaque-renamed")], q2)
    a.pop("opaque_node_id"); b.pop("opaque_node_id")
    check("opaque_node_bijection_equivariant", a == b)

    rows = [sample(sample_id=f"f{i}", source_request_id=f"f{i}", first_body_T_ms=float(i + 1)) for i in range(8)]
    rows += [sample(sample_id=f"c{i}", source_request_id=f"c{i}", first_body_T_ms=float(10 + i),
                    serialized_clock_fit_window_eligible=False,
                    serialized_clock_calibration_window_eligible=True) for i in range(8)]
    exact = extract(rows)
    check("min8fit8cal_exact_counts", exact["exact_pressure_min8_fit_and8cal_eligible_count_only"] and exact["same_exact_pressure_fit_window_count"] == 8 and exact["same_exact_pressure_cal_window_count"] == 8)
    check("full_envelope_keeps_extrema", exact["same_exact_pressure_T_min_ms"] == 1.0 and exact["same_exact_pressure_T_max_ms"] == 17.0)
    check("one_calibration_short_denied", not extract(rows[:-1])["exact_pressure_min8_fit_and8cal_eligible_count_only"])
    check("integer_ns_preserves1ns", module.ns("2026-11-05T00:00:00.000000001Z") - module.ns("2026-11-05T00:00:00Z") == 1)
    return dict(schema="independent_past_only_extraction_fixture_v1", passed=True,
                cases=results, source=dict(path=str(SOURCE), sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest()),
                new_business_requests=0, services=0, RPC=0,
                scope="Pure synthetic extraction fixtures. Rule and posthoc evaluator independently reviewed separately.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("past-availability-fixture.json"))
    output = parser.parse_args().output
    with output.open("x", encoding="utf-8") as stream:
        json.dump(run(), stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(str(output))
