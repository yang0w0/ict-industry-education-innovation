"""R2 pure file auditor. No process/network API; native execution is a separate tool."""

import argparse
import csv
import hashlib
import json
from fractions import Fraction
from pathlib import Path

CONTROLLER = "01a1d907-b2b5-7e43-8cdc-d985b0695553"
HERE = Path(__file__).resolve().parent
PROOF_CHECKS = (
    "source_binary_pins", "profile_cpu_policy", "input_parameters_prefix",
    "initial_database_four_primes", "native_raw_C128", "raw_native_timers",
    "mock_echo_seed_lineage", "origin_Do_cancel_Close_join", "proof_fences_thresholds",
)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def number(value):
    if value is None or isinstance(value, bool):
        raise ValueError("Unknown/non-numeric metric")
    return Fraction(str(value))  # Reject NaN/Infinity; exact decimal or exponent.


def nearest(values, percent):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[(len(ordered) * percent + 99) // 100 - 1]


def joint_gate(base, candidate):
    if any(x is None for x in (base["p50"], base["p99"], candidate["p50"], candidate["p99"])) or base["p99"] <= 0:
        return {"status": "UNKNOWN", "P99": None, "P50": None}
    tail = 10 * candidate["p99"] <= 7 * base["p99"]
    median = candidate["p50"] <= base["p50"]
    return {"status": "PASS_NUMERIC_ONLY" if tail and median else "FAIL", "P99": tail,
            "P50": median, "P99_improvement_pct_exact": 100 * (base["p99"] - candidate["p99"]) / base["p99"]}


def peak(intervals):
    events = []
    for start, end in intervals:
        if start is None or end is None or end <= start:
            raise ValueError("Missing/invalid interval")
        events.extend(((int(start), 1), (int(end), -1)))
    current = maximum = 0
    for _, delta in sorted(events):  # End before start at equal timestamps.
        current += delta
        maximum = max(maximum, current)
    if current:
        raise ValueError("Unclosed interval ledger")
    return maximum


def describe(rows, labels, no_cache):
    issues, values, tpots, origin_tpots, intervals = [], [], [], [], []
    sequences, ids, cohorts = [], set(), {"NEW": 0, "REPEAT": 0}
    for row in rows:
        seq = int(row["sequence"])
        sequences.append(seq)
        if row["session_id"] in ids:
            issues.append("duplicate_session_id")
        ids.add(row["session_id"])
        expected = labels.get(seq)
        if expected is None or expected["session_id"] != row["session_id"] or expected["cohort"] != row["cohort"]:
            issues.append("input_label_mismatch")
        cohorts[row["cohort"]] = cohorts.get(row["cohort"], 0) + 1
        success = row["success"] == "True" and row["http_status"] == "200" and row["cancelled"] == "False"
        if not success:
            issues.append("failed_or_cancelled_business_request")
        if row["payload_ok"] != "True" or row["output_units"] != "128":
            issues.append("payload_or_unit_mismatch")
        cached = row["cached"] == "True"
        if cached and row["cohort"] == "NEW":
            issues.append("forbidden_NEW_reuse")
        if no_cache and (cached or row["cache_status"] != "DISABLED"):
            issues.append("unexpected_cache_or_merge")
        if row["cache_layer"] in ("L1", "L2", "MERGED") or row["cache_status"] == "MERGED":
            issues.append("unique_input_exact_negative_control_failed")
        if success:
            try:
                value = number(row["ttft_ms"])
                if value <= 0:
                    raise ValueError("nonpositive TTFT")
                values.append(value)
            except (ValueError, ZeroDivisionError):
                issues.append("missing_invalid_native_TTFT")
            try:
                tpot = number(row["tpot_ms"])
                tpots.append(tpot)
                if row["origin"] == "True":
                    origin_tpots.append(tpot)
            except (ValueError, ZeroDivisionError):
                issues.append("missing_native_TPOT")
        intervals.append((int(row["start_perf_ns"]), int(row["last_response_perf_ns"])))
    if not rows or sorted(sequences) != list(range(len(rows))):
        issues.append("not_complete_ordered_input_prefix")
    if abs(cohorts.get("NEW", 0) - cohorts.get("REPEAT", 0)) > 1:
        issues.append("cohort_prefix_mismatch")
    raw_peak = peak(intervals) if intervals else None
    if raw_peak != 128:
        issues.append("actual_raw_C128_not_proved")
    span = max((b for _, b in intervals), default=0) - min((a for a, _ in intervals), default=0)
    successes = sum(row["success"] == "True" and row["http_status"] == "200" and row["cancelled"] == "False" for row in rows)
    return {"n": len(rows), "success_n": successes, "issues": issues, "raw_peak": raw_peak,
            "p50": nearest(values, 50), "p99": nearest(values, 99), "TTFT_values": values,
            "native_delivery_TPOT_n": len(tpots), "native_delivery_TPOT_mean": sum(tpots) / len(tpots) if tpots else None,
            "origin_TPOT_n": len(origin_tpots), "origin_TPOT_mean": sum(origin_tpots) / len(origin_tpots) if origin_tpots else None,
            "success_RPS_receive_span": Fraction(successes * 1000000000, span) if span > 0 else None,
            "N60": Fraction(len(rows), 60), "error_denominator": len(rows), "cohorts": cohorts}


def child(root, relative):
    result = (root / relative).resolve()
    if not result.is_relative_to(root) or result == root:
        raise ValueError("Input escapes frozen root")
    return result


def read_arm(root, spec, labels, series):
    csv_path, proof_path = child(root, spec["csv"]), child(root, spec["proof"])
    if digest(csv_path) != spec["csv_sha256"] or digest(proof_path) != spec["proof_sha256"]:
        raise ValueError("CSV/proof receipt identity mismatch")
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = [row for row in csv.DictReader(stream) if row["arm"] == spec["arm"]]
    result = describe(rows, labels, series == "SCHED" or spec["side"] == "control")
    proof = load(proof_path)
    needed = PROOF_CHECKS + (("L3_query_denominators",) if series == "FINAL" and spec["side"] == "candidate" else ())
    result["external_receipt_issues"] = [name for name in needed if proof.get("checks", {}).get(name) is not True]
    if proof.get("issuer") != CONTROLLER or proof.get("round") != "R2-20261115" or proof.get("csv_sha256") != spec["csv_sha256"] or proof.get("arm") != spec["arm"]:
        result["external_receipt_issues"].append("unbound_controller_proof_receipt")
    if proof.get("raw_n") != result["n"] or proof.get("native_n") != result["n"] or proof.get("dropped_n") != 0:
        result["external_receipt_issues"].append("raw_native_row_denominator")
    result["common_condition_sha256"] = proof.get("common_condition_sha256")
    result["run_id"] = proof.get("run_id")
    result["pair_id"] = proof.get("pair_id")
    result["series"] = proof.get("series")
    result["execution_position"] = proof.get("execution_position")
    result["native_export_RPS"] = proof.get("native_export_RPS")
    result["backend_decode_N"] = proof.get("backend_decode_N", "UNKNOWN")
    return result


def evaluate(root, campaign):
    if campaign.get("status") != "FROZEN" or campaign.get("series") not in ("SCHED", "FINAL") or campaign.get("round") != "R2-20261115":
        raise ValueError("Frozen named R2 main series required")
    labels_path = child(root, campaign["labels"])
    if digest(labels_path) != "1e091a82a39ed3baf5e11b29d215db40c10d7bc6537353dab4fd2023d93a6a08":
        raise ValueError("Frozen label ledger changed")
    labels = {}
    for line in labels_path.read_text(encoding="utf-8-sig").splitlines():
        row = json.loads(line)
        if row["sequence"] in labels:
            raise ValueError("Duplicate frozen sequence")
        labels[row["sequence"]] = row
    pairs, pooled, run_ids, pair_ids = [], {"control": [], "candidate": []}, set(), set()
    for pair in campaign["pairs"]:
        results = {side: read_arm(root, {**pair[side], "side": side}, labels, campaign["series"]) for side in pooled}
        issues = [side + ":" + why for side in results for why in results[side]["issues"] + results[side]["external_receipt_issues"]]
        keys = [results[side]["common_condition_sha256"] for side in results]
        if not keys[0] or keys[0] != keys[1]:
            issues.append("pair_common_conditions_not_identical")
        if pair["id"] in pair_ids or sorted(pair["order"]) != ["candidate", "control"]:
            issues.append("duplicate_pair_or_invalid_order")
        pair_ids.add(pair["id"])
        for side, result in results.items():
            if not result["run_id"] or result["run_id"] in run_ids:
                issues.append("missing_or_reused_independent_run")
            run_ids.add(result["run_id"])
            if result["pair_id"] != pair["id"] or result["series"] != campaign["series"] or pair["order"] not in (["control", "candidate"], ["candidate", "control"]) or result["execution_position"] != pair["order"].index(side):
                issues.append("proof_pair_series_order_mismatch")
        numeric = joint_gate(results["control"], results["candidate"])
        for side in pooled:
            pooled[side].extend(results[side].pop("TTFT_values"))
        pairs.append({"id": pair["id"], "order": pair["order"], "numeric": numeric, "quality_issues": issues, "arms": results})
    orders = {tuple(pair["order"]) for pair in pairs}
    repeated = len(pairs) >= 3 and {("control", "candidate"), ("candidate", "control")}.issubset(orders)
    pooled_gate = joint_gate(*[{"p50": nearest(pooled[side], 50), "p99": nearest(pooled[side], 99)} for side in ("control", "candidate")])
    okay = repeated and pooled_gate["status"] == "PASS_NUMERIC_ONLY" and all(pair["numeric"]["status"] == "PASS_NUMERIC_ONLY" and not pair["quality_issues"] for pair in pairs)
    return {"status": "JOINT_GATE_MET_CONDITIONAL_ON_CONTROLLER_PROOFS" if okay else "NOT_ACCEPTED", "pairs": pairs,
            "minimum_three_pairs_both_orders": repeated, "pooled_all_declared_attempts_numeric": pooled_gate,
            "pooled_qualifies": not any(pair["quality_issues"] for pair in pairs),
            "limits": "External raw/native/Mock/proof/lifecycle checks must be performed by controller/owner and bound in receipts; this CSV evaluator does not replace them. No real GPU/generalization claim."}


def query_denominators(rows, expected_business_ids):
    """Proposed owner-export adapter: one immutable logical lookup outcome per ID.

    RPC spans/counts remain separate; their sums need not equal lookup count or
    critical-path wait. This function does not infer actual execution from latency.
    """
    issues, seen, counts, executed = [], set(), {}, []
    classes = {"remote", "proved_local", "busy", "skip", "timeout", "error", "cancel"}
    rpc_counts = {"embedding": 0, "vector": 0, "rerank": 0}
    for row in rows:
        identity, kind = row["business_id"], row["execution_class"]
        if identity in seen or identity not in expected_business_ids or kind not in classes:
            issues.append("duplicate_unknown_or_unexpected_lookup")
        seen.add(identity)
        counts[kind] = counts.get(kind, 0) + 1
        if row.get("actual_query_executed") is True:
            try:
                duration = number(row.get("executed_query_ms"))
                if duration < 0 or kind in {"busy", "skip", "proved_local"}:
                    raise ValueError("Nonexecuted path cannot provide executed-query latency")
                executed.append(duration)
            except (ValueError, ZeroDivisionError):
                issues.append("invalid_executed_query_duration")
        elif row.get("executed_query_ms") is not None:
            issues.append("zero_imputed_or_unproved_execution")
        for stage in rpc_counts:
            value = row.get("RPC", {}).get(stage)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                issues.append("missing_invalid_RPC_count")
            else:
                rpc_counts[stage] += value
    if seen != set(expected_business_ids):
        issues.append("eligible_lookup_denominator_not_closed")
    return {"eligible_n": len(expected_business_ids), "outcome_n": len(rows), "classes": counts,
            "executed_query_n": len(executed), "executed_query_P50": nearest(executed, 50),
            "executed_query_P99": nearest(executed, 99), "RPC_counts": rpc_counts, "issues": issues,
            "limits": "Requires owner-proved eligibility/actual execution export. Busy/skip/proved-local durations are not substituted for executed-query spans."}


def serializable(value):
    if isinstance(value, Fraction):
        return str(value)  # Exact rational, never rounded for gate decisions.
    raise TypeError(type(value).__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, required=True)
    parser.add_argument("--campaign", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.input_root.resolve()
    if not args.input_root.is_absolute() or not args.output.resolve().is_relative_to(HERE) or args.output.exists():
        parser.error("Absolute input root and a new D-R2 output file required")
    result = evaluate(root, load(child(root, args.campaign)))
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, default=serializable, ensure_ascii=False, indent=2) + "\n")
    print(result["status"])


if __name__ == "__main__":
    main()
