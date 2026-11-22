"""Window-level cache A/B analysis. Read completed, immutable results only."""
import argparse
import csv
import hashlib
import json
import math
import os
import statistics
from datetime import datetime
from fractions import Fraction
from collections import Counter, defaultdict
from pathlib import Path

T95_DF3 = 3.182446305284263
METRICS = {
    "ttft_p99": "lower", "ttft_p95": "lower", "ttft_p55": "lower",
    "tpot_all": "lower", "tpot_origin": "lower", "rps": "higher",
}
CORE = ("ttft_p99", "tpot_all", "rps")
GUARDS = ("ttft_p95", "ttft_p55", "tpot_origin")
NATIVE = ("native_ttft_p99", "native_ttft_p95", "native_ttft_p55")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def number(value, name, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"missing/nonfinite {name}: {value!r}")
    if value < 0 or (positive and value == 0):
        raise ValueError(f"invalid {name}: {value}")
    return float(value)


def quantile(values, q, method="nearest_rank"):
    values = sorted(values)
    if not values:
        return None
    if method == "nearest_rank":
        # Decimal percentiles have exact ranks: 1640 * .55 must ceil to 902,
        # not 903 because binary multiplication produced 902.0000000000001.
        return values[max(0, math.ceil(len(values) * Fraction(str(q))) - 1)]
    position = (len(values) - 1) * q
    low, high = math.floor(position), math.ceil(position)
    return values[low] + (values[high] - values[low]) * (position - low)


def percent_gain(a, b, direction):
    if a is None or b is None:
        return None  # Missing origin-only samples stay unknown, never zero.
    if a <= 0:
        raise ValueError("paired percent gain needs a positive A denominator")
    return 100 * ((b - a) if direction == "higher" else (a - b)) / a


def paired_result(a, b, direction):
    if len(a) != 4 or len(b) != 4:
        raise ValueError("exactly four independent paired windows required")
    gains = [percent_gain(x, y, direction) for x, y in zip(a, b)]
    mean = statistics.mean(gains)
    half = T95_DF3 * statistics.stdev(gains) / math.sqrt(4)
    low, high = mean - half, mean + half
    state = "NOT_DEMONSTRATED"
    if high < 0:
        state = "REGRESSION"
    elif low > 0 and all(value > 0 for value in gains):
        state = "STABLE_GAIN"
    return {
        "a": a, "b": b, "paired_gain_percent": gains,
        "mean_paired_gain_percent": mean, "ci95_percent": [low, high],
        "direction_counts": {"gain": sum(x > 0 for x in gains), "tie": sum(x == 0 for x in gains), "regression": sum(x < 0 for x in gains)},
        "status": state, "n_independent_pairs": 4, "degrees_of_freedom": 3,
        "small_n": True,
    }


def performance_status(metrics, reuse_evidence, validity=True):
    if not validity:
        return "INVALID"
    if any(metrics[key]["status"] == "REGRESSION" for key in CORE):
        return "REGRESSION"
    if any(metrics[key]["status"] == "REGRESSION" for key in GUARDS):
        return "TRADEOFF_NOT_OVERALL_STABLE"
    if not reuse_evidence:
        return "NO_REUSE_EVIDENCE"
    if all(metrics[key]["status"] == "STABLE_GAIN" for key in CORE):
        return "PASS_MOCK_PERFORMANCE_STABILITY"
    if metrics["ttft_p99"]["status"] == "STABLE_GAIN":
        return "P99_ONLY_SUPPORTED"
    return "NOT_DEMONSTRATED"


def inside(root, value):
    path = Path(value)
    path = (path if path.is_absolute() else root / path).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"input path outside run root: {path}")
    return path


def read_rows(path):
    if path.suffix == ".jsonl":
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    else:
        rows = load_json(path)
    if isinstance(rows, dict):
        rows = rows.get("rows", rows.get("requests", rows.get("records")))
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"expected audited request array: {path}")
    return rows


def request_facts(rows):
    out = {"requests": len(rows), "success": 0, "new": 0, "repeat": 0,
           "new_reuse": 0, "hits": 0, "layers": {}, "hit_do0": 0,
           "hit_dispatched": 0, "hit_dispatch_unknown": 0,
           "hit_partial_mock_output_avoidance": 0, "avoided_mock_output_units": 0,
           "hit_observed_incomplete_output": 0, "observed_unemitted_mock_output_units": 0,
           "hit_explicit_cancel_partial_output": 0,
           "hit_local_cancel_requested_matched_incomplete_output": 0,
           "do_observed_requests": 0, "observed_do_calls": 0,
           "mock_terminal_count_observed_requests": 0, "observed_mock_terminal_count": 0,
           "semantic_answer_correctness": "UNKNOWN", "wrong_reuse": "UNKNOWN"}
    layers = defaultdict(Counter)
    costs = {name: {"observed_requests": 0, "sum": 0.0} for name in ("mock_queue_ms", "mock_prefill_ms", "mock_decode_ms", "mock_output_work_units")}
    for row in rows:
        if row.get("success") is not True:
            raise ValueError("failed/unknown request remains in completed dataset")
        out["success"] += 1
        cohort = str(row.get("cohort", "UNKNOWN")).upper()
        if cohort not in ("NEW", "REPEAT"):
            raise ValueError(f"unknown input cohort: {cohort}")
        out[cohort.lower()] += 1
        cached = row.get("cached")
        if not isinstance(cached, bool) or not isinstance(row.get("origin"), bool):
            raise ValueError("cached/origin attribution must be explicit booleans")
        calls = row.get("do_calls", row.get("upstream_do_calls"))
        observed = row.get("do_calls_observed", row.get("upstream_do_calls_observed")) is True
        if observed:
            calls = number(calls, "upstream_do_calls")
            if not calls.is_integer():
                raise ValueError("fractional upstream invocation count")
            out["do_observed_requests"] += 1
            out["observed_do_calls"] += int(calls)
        for key, facts in costs.items():
            if row.get(key) is not None:
                facts["observed_requests"] += 1
                facts["sum"] += number(row[key], key)
        if row.get("mock_terminal_count") is not None:
            count = number(row["mock_terminal_count"], "mock_terminal_count")
            if not count.is_integer():
                raise ValueError("fractional Mock terminal count")
            out["mock_terminal_count_observed_requests"] += 1
            out["observed_mock_terminal_count"] += int(count)
        if not cached:
            continue
        out["hits"] += 1
        out["new_reuse"] += cohort == "NEW"
        layer = str(row.get("cache_layer", "UNKNOWN")).upper()
        layer = layer if layer in ("L1", "L2", "L3") else "UNKNOWN"
        layers[layer]["hits"] += 1
        layers[layer][cohort.lower() + "_hits"] += 1
        matched = row.get("mock_terminal_matched") is True
        units = row.get("mock_output_work_units")
        incomplete = matched and units is not None and 0 <= number(units, "mock_output_work_units") < 128
        if incomplete:
            out["hit_observed_incomplete_output"] += 1
            out["observed_unemitted_mock_output_units"] += 128 - units
            layers[layer]["observed_incomplete_output"] += 1
        observation = row.get("gateway_observation")
        observation = observation if isinstance(observation, dict) else {}
        requested = observation.get("semantic_overlap_cancel_requested_elapsed_ns")
        local_cancel = (observation.get("request_execution_selected_outcome") == "cache"
                        and not isinstance(requested, bool) and isinstance(requested, (int, float))
                        and math.isfinite(requested) and requested >= 0)
        terminal = str(row.get("mock_terminal_status", "")).lower()
        explicit_cancel = row.get("mock_terminal_canceled") is True or terminal in ("canceled", "cancelled", "client_canceled", "client_cancelled", "context_canceled")
        mixed_with_local_request = terminal == "cancelled_or_incomplete" and local_cancel and row.get("mock_terminal_count") == 1
        for key in costs:
            if row.get(key) is not None:
                layers[layer][key + "_observed_requests"] += 1
                layers[layer][key + "_observed_sum"] += row[key]
        if observed and calls == 0:
            out["hit_do0"] += 1
            layers[layer]["do0"] += 1
        elif observed and calls >= 1:
            out["hit_dispatched"] += 1
            if calls == 1 and incomplete and (explicit_cancel or mixed_with_local_request):
                out["hit_partial_mock_output_avoidance"] += 1
                out["avoided_mock_output_units"] += 128 - units
                layers[layer]["partial_mock_output_avoidance"] += 1
                if explicit_cancel:
                    out["hit_explicit_cancel_partial_output"] += 1
                else:
                    out["hit_local_cancel_requested_matched_incomplete_output"] += 1
        else:
            out["hit_dispatch_unknown"] += 1
    for layer in ("L1", "L2", "L3", "UNKNOWN"):
        facts = dict(layers[layer])
        facts.setdefault("hits", 0)
        facts["all_request_hit_rate"] = facts["hits"] / out["success"] if out["success"] else None
        facts["repeat_hit_rate"] = facts.get("repeat_hits", 0) / out["repeat"] if out["repeat"] else None
        facts["new_hit_rate"] = facts.get("new_hits", 0) / out["new"] if out["new"] else None
        out["layers"][layer] = facts
    out["cost_observations"] = costs
    for facts in costs.values():
        facts["observed_sum_per_1000_completed_partial_if_incomplete"] = 1000 * facts["sum"] / out["success"] if out["success"] else None
    out["do_calls_per_1000_completed"] = 1000 * out["observed_do_calls"] / out["success"] if out["do_observed_requests"] == out["success"] else None
    out["origin_avoidance_evidence"] = out["hit_do0"] + out["hit_partial_mock_output_avoidance"] > 0
    out["work_evidence_class_counts"] = {
        "no_dispatch_observed": out["hit_do0"],
        "explicit_cancel_matched_partial_mock_output": out["hit_explicit_cancel_partial_output"],
        "local_cancel_request_cache_winner_and_matched_incomplete_terminal": out["hit_local_cancel_requested_matched_incomplete_output"],
        "observed_incomplete_output_independent_of_cancel_attribution": out["hit_observed_incomplete_output"],
        "dispatch_unobserved": out["hit_dispatch_unknown"],
    }
    out["remote_cancel_causality"] = "UNKNOWN"
    out["remote_physical_stop_ack"] = "UNKNOWN"
    out["work_evidence_classes_overlap"] = True
    return out


def pooled(windows):
    rows = [row for window in windows for row in window["_rows"]]
    facts = request_facts(rows)
    ttft = [number(row.get("raw_ttft_ms"), "raw wire ttft_ms") for row in rows]
    native_row_ttft = [number(row.get("ttft_ms"), "native row ttft_ms") for row in rows]
    tpot = [number(row.get("tpot_ms"), "tpot_ms") for row in rows]
    origin_tpot = [number(row.get("tpot_ms"), "origin tpot_ms") for row in rows if row["origin"]]
    elapsed = sum(window["native_request_count"] / window["rps"] for window in windows)
    native_n = sum(window["native_request_count"] for window in windows)
    return {
        "quantile_method": "nearest_rank", "requests": len(rows),
        "ttft_mean": statistics.mean(ttft),
        **{f"ttft_p{p}": quantile(ttft, p / 100) for p in (99, 95, 55)},
        "linear_quantile_sensitivity": {f"ttft_p{p}": quantile(ttft, p / 100, "linear") for p in (99, 95, 55)},
        "native_request_ttft_nr_descriptive_separate": {f"ttft_p{p}": quantile(native_row_ttft, p / 100) for p in (99, 95, 55)},
        "tpot_all": statistics.mean(tpot),
        "tpot_origin": statistics.mean(origin_tpot) if origin_tpot else None,
        "native_request_count": native_n, "native_elapsed_seconds_sum": elapsed,
        "rps": native_n / elapsed, "success_rps": facts["success"] / elapsed,
        "reuse_and_cost": facts,
    }


def cell_analysis(windows):
    windows = sorted(windows, key=lambda w: (("ABBA", "BAAB").index(w["block"]), w["order"]))
    paired = defaultdict(dict)
    for window in windows:
        pair = f"{window['block']}_P{1 if window['order'] <= 2 else 2}"
        if window["arm"] in paired[pair]:
            raise ValueError("duplicate arm in an adjacent pair")
        paired[pair][window["arm"]] = window
    pair_ids = ["ABBA_P1", "ABBA_P2", "BAAB_P1", "BAAB_P2"]
    if set(paired) != set(pair_ids) or any(set(pair) != {"A", "B"} for pair in paired.values()):
        raise ValueError("incomplete adjacent A/B pairing")
    metric_results = {}
    for name, direction in METRICS.items():
        metric_results[name] = paired_result(
            [paired[key]["A"][name] for key in pair_ids],
            [paired[key]["B"][name] for key in pair_ids], direction)
    native_results = {}
    for name in NATIVE:
        if all(window.get(name) is not None for window in windows):
            native_results[name] = paired_result([paired[key]["A"][name] for key in pair_ids], [paired[key]["B"][name] for key in pair_ids], "lower")
        else:
            native_results[name] = {"status": "NOT_AVAILABLE", "reason": "native percentile not exported; never substitute NR percentile"}
    pool = {arm: pooled([w for w in windows if w["arm"] == arm]) for arm in ("A", "B")}
    if any(value["reuse_and_cost"]["new_reuse"] for value in pool.values()):
        raise ValueError("observed NEW cache reuse fails quality gate")
    blocks = {}
    for block in ("ABBA", "BAAB"):
        group = [w for w in windows if w["block"] == block]
        blocks[block] = {}
        for metric in METRICS:
            av = [w[metric] for w in group if w["arm"] == "A"]
            bv = [w[metric] for w in group if w["arm"] == "B"]
            blocks[block][metric] = {"a_mean_of_windows": statistics.mean(av), "b_mean_of_windows": statistics.mean(bv), "mean_window_metric_gain_percent": percent_gain(statistics.mean(av), statistics.mean(bv), METRICS[metric]), "a_first_to_last_change_percent": 100 * (av[-1] - av[0]) / av[0]}
    drift = {metric: 100 * (blocks["BAAB"][metric]["a_mean_of_windows"] - blocks["ABBA"][metric]["a_mean_of_windows"]) / blocks["ABBA"][metric]["a_mean_of_windows"] for metric in METRICS}
    reuse = pool["B"]["reuse_and_cost"]
    if pool["A"]["reuse_and_cost"]["hits"]:
        raise ValueError("cache-disabled A contains a cached HIT")
    # Client performance and backend-work attribution are separate questions.
    # ISO deliberately disables gateway logs; unknown Do/cancel evidence is not
    # a zero client benefit and must not change the predeclared statistical gate.
    state = performance_status(metric_results, reuse["hits"] > 0)
    work_evidence = "UNKNOWN"
    if reuse["hit_do0"]:
        work_evidence = "OBSERVED_UNDISPATCHED_CACHE_HITS"
    elif reuse["hit_partial_mock_output_avoidance"]:
        work_evidence = "OBSERVED_PARTIAL_MOCK_OUTPUT_WITH_CANCEL_EVIDENCE"
    elif reuse["hit_observed_incomplete_output"]:
        work_evidence = "OBSERVED_INCOMPLETE_MOCK_OUTPUT_CAUSE_UNKNOWN"
    elif not reuse["hits"]:
        work_evidence = "NO_CACHE_HITS"
    sensitivity = {}
    for primary, native in (("ttft_p99", "native_ttft_p99"), ("ttft_p95", "native_ttft_p95")):
        nr, exported = metric_results[primary], native_results[native]
        if "mean_paired_gain_percent" not in exported:
            sensitivity[primary] = {"status": "NATIVE_UNAVAILABLE"}
            continue
        nr_mean, native_mean = nr["mean_paired_gain_percent"], exported["mean_paired_gain_percent"]
        opposite = (nr_mean > 0 and native_mean < 0) or (nr_mean < 0 and native_mean > 0)
        decisive = (nr["status"] in ("STABLE_GAIN", "REGRESSION") or exported["status"] in ("STABLE_GAIN", "REGRESSION")) and nr["status"] != exported["status"]
        sensitivity[primary] = {"status": "BASIS_SENSITIVE_NOT_DEMONSTRATED" if opposite or decisive else "CONCORDANT", "nr_status": nr["status"], "native_status": exported["status"], "nr_mean_gain_percent": nr_mean, "native_mean_gain_percent": native_mean}
    basis_sensitive = any(facts["status"] != "CONCORDANT" for facts in sensitivity.values())
    if basis_sensitive and state in ("PASS_MOCK_PERFORMANCE_STABILITY", "P99_ONLY_SUPPORTED"):
        state = "NOT_DEMONSTRATED"
    if state == "REGRESSION" and sensitivity["ttft_p99"]["status"] != "CONCORDANT" and all(metric_results[key]["status"] != "REGRESSION" for key in ("tpot_all", "rps")):
        state = "NOT_DEMONSTRATED"
    a_cost, b_cost = pool["A"]["reuse_and_cost"], reuse
    return {
        "concurrency": windows[0]["concurrency"], "scenario": windows[0]["scenario"],
        "pair_ids": pair_ids, "paired_nr_metrics": metric_results,
        "paired_native_metrics_separate": native_results,
        "nr_native_sensitivity": sensitivity,
        "block_means_of_window_metrics_not_pooled_quantiles": blocks,
        "baseline_A_block2_vs_block1_change_percent": drift,
        "pooled_from_raw_requests": pool,
        "pooled_descriptive_gain_percent": {metric: percent_gain(pool["A"][metric], pool["B"][metric], direction) for metric, direction in METRICS.items()},
        "performance_stability_status": state,
        "performance_claim_scope": "fixed Mock client performance only; not net resource savings",
        "work_avoidance_evidence_status": work_evidence,
        "net_resource_gain_status": "UNKNOWN",
        "B_minus_A_do_calls_per_1000_completed": b_cost["do_calls_per_1000_completed"] - a_cost["do_calls_per_1000_completed"] if b_cost["do_calls_per_1000_completed"] is not None and a_cost["do_calls_per_1000_completed"] is not None else None,
        "semantic_answer_correctness": "UNKNOWN", "wrong_reuse": "UNKNOWN",
        "small_n": True,
    }


def validate_design(windows):
    if len(windows) != 32:
        raise ValueError(f"expected 32 windows, found {len(windows)}")
    ids = [w["id"] for w in windows]
    if len(set(ids)) != 32:
        raise ValueError("duplicate window IDs")
    actual_order = [(w["concurrency"], w["scenario"], w["block"], w["order"], w["arm"]) for w in windows]
    expected_order = [(c, s, block, order, arm) for c in (32, 128) for s in ("ISO", "FULL") for block in ("ABBA", "BAAB") for order, arm in enumerate(block, 1)]
    if actual_order != expected_order:
        raise ValueError("global window order differs from frozen C32 then C128 protocol")
    for concurrency in (32, 128):
        for scenario in ("ISO", "FULL"):
            cell = [w for w in windows if w["concurrency"] == concurrency and w["scenario"] == scenario]
            if len(cell) != 8:
                raise ValueError(f"incomplete cell C{concurrency}_{scenario}")
            for block in ("ABBA", "BAAB"):
                ordered = sorted([w for w in cell if w["block"] == block], key=lambda w: w["order"])
                if [w["order"] for w in ordered] != [1, 2, 3, 4] or "".join(w["arm"] for w in ordered) != block:
                    raise ValueError("window sequence differs from frozen block design")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--completion-receipt", type=Path)
    args = parser.parse_args()
    root, out = args.root.resolve(), Path(__file__).resolve().parent
    if root != out.parent:
        raise ValueError("script may analyze only its own run root")
    output_names = ("analysis.json", "paired-metrics.csv", "pooled-metrics.csv", "analysis-complete.json", "analysis-complete.pending.json")
    if any((out / name).exists() for name in output_names):
        raise ValueError("preserve existing analysis outputs; a new attempt requires an explicit mapping")
    receipt_path = inside(root, args.completion_receipt or root / "statistics-ready.json")
    receipt = load_json(receipt_path)  # Check final closure BEFORE touching result windows.
    if receipt.get("status") != "COMPLETE" or receipt.get("groups") != 32 or receipt.get("closed") is not True or receipt.get("all_audits_pass") is not True:
        raise ValueError("runner has no complete immutable statistics receipt")
    for key in ("errors", "new_reuse", "payload_mismatch", "origin_mock_echo_mismatch"):
        if receipt.get(key) != 0:
            raise ValueError(f"run integrity gate failed/unknown: {key}")
    protocol = load_json(out / "protocol.json")
    candidate = next((receipt.get(key) for key in ("candidate_binary_sha256", "candidate_sha256", "gateway_sha256", "bin_sha256", "binary_sha256") if isinstance(receipt.get(key), str)), None)
    if candidate != protocol["candidate_sha256"]:
        raise ValueError("final receipt does not bind the frozen candidate binary")
    for filename, key in (("manifest.json", "manifest_sha256"), ("windows.json", "windows_sha256"), ("summary.json", "summary_sha256")):
        if hashlib.sha256((root / filename).read_bytes()).hexdigest() != receipt.get(key):
            raise ValueError(f"completed file digest changed: {filename}")
    raw_windows = load_json(root / "windows.json")
    windows = raw_windows if isinstance(raw_windows, list) else raw_windows.get("windows")
    if not isinstance(windows, list):
        raise ValueError("windows.json must contain the complete flat window array")
    validate_design(windows)
    input_hashes = {str(receipt_path.relative_to(root)): hashlib.sha256(receipt_path.read_bytes()).hexdigest(), **{filename: receipt[key] for filename, key in (("manifest.json", "manifest_sha256"), ("windows.json", "windows_sha256"), ("summary.json", "summary_sha256"))}}
    for window in windows:
        window["rps"] = number(window.get("native_request_rps", window.get("rps")), "native rps", True)
        for metric in METRICS:
            window[metric] = number(window.get(metric), metric, True)
        for metric in NATIVE:
            if window.get(metric) is not None:
                window[metric] = number(window[metric], metric, True)
        path = inside(root, window["request_file"])
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if receipt.get("request_sha256", {}).get(window["id"]) != digest:
            raise ValueError(f"audited request digest changed: {window['id']}")
        rows = read_rows(path)
        n = window.get("native_request_count")
        if not isinstance(n, int) or isinstance(n, bool) or n != len(rows) or n != window.get("request_count"):
            raise ValueError(f"native/audited count mismatch: {window['id']}")
        facts = request_facts(rows)
        if window.get("success_request_count") != facts["success"]:
            raise ValueError("success-count mismatch")
        for p in (99, 95, 55):
            actual = quantile([number(row.get("raw_ttft_ms"), "raw wire ttft_ms") for row in rows], p / 100)
            if not math.isclose(actual, window[f"ttft_p{p}"], rel_tol=1e-9, abs_tol=1e-6):
                raise ValueError(f"wire NR percentile differs from windows.json: {window['id']} p{p}")
        window["_rows"] = rows
        window["reuse_and_cost"] = facts
        input_hashes[str(path.relative_to(root))] = digest
    cells = [cell_analysis([w for w in windows if w["concurrency"] == c and w["scenario"] == s]) for c in (32, 128) for s in ("ISO", "FULL")]
    statuses = [cell["performance_stability_status"] for cell in cells]
    global_status = "PASS_MOCK_PERFORMANCE_STABILITY" if all(s == "PASS_MOCK_PERFORMANCE_STABILITY" for s in statuses) else "REGRESSION" if "REGRESSION" in statuses else "NOT_DEMONSTRATED"
    result = {"schema": "cache-stability-analysis-v1", "scope": protocol["scope"], "candidate_sha256": candidate, "performance_stability_status": global_status, "cell_statuses": statuses, "cells": cells, "windows": [{key: value for key, value in window.items() if key != "_rows"} for window in windows], "input_sha256": input_hashes, "protocol_sha256": hashlib.sha256((out / "protocol.json").read_bytes()).hexdigest(), "limitations": protocol["limitations"], "semantic_answer_correctness": "UNKNOWN", "wrong_reuse": "UNKNOWN", "next_step_gate": "Only all four PASS cells support considering further Mock scheduling experiments; no real-business/real-GPU or formal qualification claim."}
    result["performance_claim_scope"] = "client performance under the frozen fixed Mock workload only; resource net gain, real-model quality and formal qualification are not established"
    (out / "analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "paired-metrics.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["concurrency", "scenario", "basis", "metric", "pair", "A", "B", "gain_percent", "mean_paired_gain_percent", "ci95_low", "ci95_high", "status", "small_n"])
        for cell in cells:
            for basis, key in (("nearest_rank", "paired_nr_metrics"), ("native_separate", "paired_native_metrics_separate")):
                for metric, facts in cell[key].items():
                    if "paired_gain_percent" not in facts:
                        continue
                    for i, pair in enumerate(cell["pair_ids"]):
                        writer.writerow([cell["concurrency"], cell["scenario"], basis, metric, pair, facts["a"][i], facts["b"][i], facts["paired_gain_percent"][i], facts["mean_paired_gain_percent"], *facts["ci95_percent"], facts["status"], True])
    with (out / "pooled-metrics.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["concurrency", "scenario", "arm", "basis", "requests", "ttft_mean", "ttft_p99", "ttft_p95", "ttft_p55", "tpot_all", "tpot_origin", "native_request_count", "native_elapsed_seconds_sum", "rps", "success_rps"])
        for cell in cells:
            for arm, facts in cell["pooled_from_raw_requests"].items():
                writer.writerow([cell["concurrency"], cell["scenario"], arm, "raw_wire_nearest_rank", *[facts[key] for key in ("requests", "ttft_mean", "ttft_p99", "ttft_p95", "ttft_p55", "tpot_all", "tpot_origin", "native_request_count", "native_elapsed_seconds_sum", "rps", "success_rps")]])
    completion = {
        "schema": "cache-stability-analysis-completion-v1", "status": "COMPLETE",
        "completed_at": datetime.now().astimezone().isoformat(), "groups": 32, "cells": 4,
        "performance_stability_status": global_status,
        "analysis_sha256": hashlib.sha256((out / "analysis.json").read_bytes()).hexdigest(),
        "paired_metrics_sha256": hashlib.sha256((out / "paired-metrics.csv").read_bytes()).hexdigest(),
        "pooled_metrics_sha256": hashlib.sha256((out / "pooled-metrics.csv").read_bytes()).hexdigest(),
        "protocol_sha256": result["protocol_sha256"],
        "statistics_ready_sha256": input_hashes[str(receipt_path.relative_to(root))],
        "analysis_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "semantic_answer_correctness": "UNKNOWN", "wrong_reuse": "UNKNOWN",
    }
    pending = out / "analysis-complete.pending.json"
    if pending.exists():
        raise ValueError("preserve incomplete completion receipt from a prior attempt")
    pending.write_text(json.dumps(completion, indent=2), encoding="utf-8")
    os.replace(pending, out / "analysis-complete.json")  # Publish the completion gate last.
    print(json.dumps({"status": global_status, "cells": dict(zip((f"C{c['concurrency']}_{c['scenario']}" for c in cells), statuses)), "output": str(out / "analysis.json")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
