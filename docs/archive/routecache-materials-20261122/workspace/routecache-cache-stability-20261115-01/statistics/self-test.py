"""Synthetic-only checks. Never reads run results or starts services."""
import json
import math
from pathlib import Path
import analyze_stability as analysis


def row(ttft=10, cached=False, **extra):
    return {"raw_ttft_ms": ttft, "ttft_ms": ttft + 100, "tpot_ms": 1,
            "cohort": "REPEAT" if cached else "NEW", "cached": cached,
            "origin": not cached, "success": True, "cache_layer": "L3" if cached else "", **extra}


def all_gain():
    return {metric: analysis.paired_result([100] * 4, [110 if direction == "higher" else 90] * 4, direction)
            for metric, direction in analysis.METRICS.items()}


checks = []


def check(name, operation):
    operation()
    checks.append(name)


def quantiles_and_pooling():
    assert analysis.quantile([0, 10], .55) == 10
    assert analysis.quantile([0, 10], .55, "linear") == 5.5
    assert analysis.quantile(list(range(1, 1641)), .55) == 902
    for size in (20, 100, 1640):
        values = list(range(1, size + 1))
        for percentile in (50, 55, 95, 99):
            assert analysis.quantile(values, percentile / 100) == (size * percentile + 99) // 100
    windows = [
        {"_rows": [row(0) for _ in range(99)] + [row(100)], "native_request_count": 100, "rps": 10},
        {"_rows": [row(10)], "native_request_count": 1, "rps": 1},
    ]
    pool = analysis.pooled(windows)
    assert pool["ttft_p99"] == 10  # Mean window p99 is 5, not the pooled p99.
    assert math.isclose(pool["rps"], 101 / 11)
    assert not math.isclose(pool["rps"], (10 + 1) / 2)
    assert pool["native_request_ttft_nr_descriptive_separate"]["ttft_p99"] == 110


def interval_and_status():
    gains = all_gain()
    assert analysis.performance_status(gains, True) == "PASS_MOCK_PERFORMANCE_STABILITY"
    assert analysis.performance_status(gains, False) == "NO_REUSE_EVIDENCE"
    assert analysis.paired_result([100] * 4, [100] * 4, "lower")["status"] == "NOT_DEMONSTRATED"
    uncertain = analysis.paired_result([100] * 4, [80, 120, 80, 120], "lower")
    assert uncertain["ci95_percent"][0] < 0 < uncertain["ci95_percent"][1]
    gains["rps"] = uncertain
    assert analysis.performance_status(gains, True) == "P99_ONLY_SUPPORTED"
    gains["rps"] = analysis.paired_result([100] * 4, [90] * 4, "higher")
    assert analysis.performance_status(gains, True) == "REGRESSION"
    gains = all_gain()
    gains["ttft_p55"] = analysis.paired_result([100] * 4, [110] * 4, "lower")
    assert analysis.performance_status(gains, True) == "TRADEOFF_NOT_OVERALL_STABLE"
    try:
        analysis.paired_result([1] * 5, [2] * 5, "higher")
    except ValueError:
        pass
    else:
        raise AssertionError("request/sample-count inflation accepted")


def cost_and_unknowns():
    rows = [
        row(cached=True, do_calls=0, do_calls_observed=True),
        row(cached=True, do_calls=1, do_calls_observed=True,
            mock_terminal_matched=True, mock_terminal_status="canceled",
            mock_output_work_units=0, mock_queue_ms=350, mock_prefill_ms=120),
        row(cached=True, do_calls=None, do_calls_observed=False),
    ]
    facts = analysis.request_facts(rows)
    assert facts["hit_do0"] == 1
    assert facts["hit_dispatched"] == 1
    assert facts["hit_dispatch_unknown"] == 1
    assert facts["hit_partial_mock_output_avoidance"] == 1
    assert facts["avoided_mock_output_units"] == 128
    assert facts["cost_observations"]["mock_queue_ms"]["sum"] == 350
    assert facts["cost_observations"]["mock_prefill_ms"]["sum"] == 120
    assert facts["do_calls_per_1000_completed"] is None
    assert facts["wrong_reuse"] == "UNKNOWN"
    assert facts["layers"]["L3"]["repeat_hit_rate"] == 1
    assert not analysis.request_facts([row()])["origin_avoidance_evidence"]
    mixed = row(cached=True, do_calls=1, do_calls_observed=True,
                mock_terminal_matched=True, mock_terminal_count=1,
                mock_terminal_status="cancelled_or_incomplete", mock_output_work_units=0)
    unknown = analysis.request_facts([mixed])
    assert unknown["hit_observed_incomplete_output"] == 1
    assert not unknown["origin_avoidance_evidence"]
    mixed["gateway_observation"] = {"request_execution_selected_outcome": "cache", "semantic_overlap_cancel_requested_elapsed_ns": 100}
    corroborated = analysis.request_facts([mixed])
    assert corroborated["hit_local_cancel_requested_matched_incomplete_output"] == 1
    assert corroborated["remote_cancel_causality"] == "UNKNOWN"
    assert corroborated["remote_physical_stop_ack"] == "UNKNOWN"


def ordered_pairs():
    windows = []
    for c in (32, 128):
        for s in ("ISO", "FULL"):
            for block in ("ABBA", "BAAB"):
                for order, arm in enumerate(block, 1):
                    values = {key: (100 if arm == "A" else (110 if direction == "higher" else 90)) for key, direction in analysis.METRICS.items()}
                    reqs = [row(100)] if arm == "A" else [row(90, True, do_calls=0, do_calls_observed=True)]
                    windows.append({"id": f"C{c}_{s}_{block}_W{order}_{arm}", "concurrency": c, "scenario": s, "block": block, "order": order, "arm": arm, "native_request_count": 1, "_rows": reqs, "native_ttft_p99": values["ttft_p99"], "native_ttft_p95": values["ttft_p95"], **values})
    analysis.validate_design(windows)
    cell = analysis.cell_analysis(windows[:8])
    assert cell["pair_ids"] == ["ABBA_P1", "ABBA_P2", "BAAB_P1", "BAAB_P2"]
    assert cell["performance_stability_status"] == "PASS_MOCK_PERFORMANCE_STABILITY"
    assert cell["paired_native_metrics_separate"]["native_ttft_p55"]["status"] == "NOT_AVAILABLE"
    for window in windows[:8]:
        if window["arm"] == "B":
            hit = window["_rows"][0]
            hit.pop("do_calls")
            hit.pop("do_calls_observed")
            hit.update(mock_terminal_matched=True, mock_terminal_count=1,
                       mock_terminal_status="cancelled_or_incomplete", mock_output_work_units=0)
    incomplete_evidence = analysis.cell_analysis(windows[:8])
    assert incomplete_evidence["performance_stability_status"] == "PASS_MOCK_PERFORMANCE_STABILITY"
    assert incomplete_evidence["work_avoidance_evidence_status"] == "OBSERVED_INCOMPLETE_MOCK_OUTPUT_CAUSE_UNKNOWN"
    assert incomplete_evidence["net_resource_gain_status"] == "UNKNOWN"
    for window in windows[:8]:
        if window["arm"] == "B":
            window["native_ttft_p99"] = 101
    assert analysis.cell_analysis(windows[:8])["performance_stability_status"] == "NOT_DEMONSTRATED"
    bad = list(windows)
    bad[0], bad[1] = bad[1], bad[0]
    try:
        analysis.validate_design(bad)
    except ValueError:
        pass
    else:
        raise AssertionError("altered window order accepted")


for name, operation in [("raw NR versus native basis and correct pooled RPS", quantiles_and_pooling),
                        ("four-window uncertainty and multimetric decisions", interval_and_status),
                        ("Do zero / canceled output / unknown cost evidence", cost_and_unknowns),
                        ("ABBA BAAB adjacent pairs and native missingness", ordered_pairs)]:
    check(name, operation)
result = {"status": "PASS", "checks": checks, "run_results_read": False,
          "services_started": False, "real_benchmark_status": "NOT_RUN"}
(Path(__file__).resolve().parent / "self-test-result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result))
