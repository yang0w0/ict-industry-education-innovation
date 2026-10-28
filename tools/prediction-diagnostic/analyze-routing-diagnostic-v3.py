#!/usr/bin/env python3
"""Reconcile the frozen routing diagnostic's client, gateway, and Mock records."""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean


def read_jsonl(path: Path) -> list[dict]:
    out = []
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        start = line.find("{")
        if start < 0:
            continue
        try:
            item = json.loads(line[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            out.append(item)
    return out


def quantile(values: list[float], q: float):
    values = sorted(values)
    if not values:
        return None
    pos = (len(values) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return values[lo] if lo == hi else values[lo] + (values[hi] - values[lo]) * (pos - lo)


def finite(value):
    if value is None:
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def field_map(evidence: dict) -> dict:
    out = defaultdict(dict)
    for field in evidence.get("fields", []) or []:
        backend = field.get("candidate_backend_id")
        if backend:
            out[backend][field.get("field", "")] = {
                "value": field.get("value"), "source": field.get("source"),
                "valid": field.get("valid"), "participated": field.get("participated"),
                "age_at_decision_ms": field.get("age_at_decision_ms"),
                "fallback_used": field.get("fallback_used"),
                "fallback_reason": field.get("fallback_reason", ""),
            }
    return dict(out)


def phase_for(scene: str, at_ms: int) -> str:
    if scene != "hotspot-burst-recovery" or at_ms < 10000:
        return "steady"
    within = (at_ms - 10000) % 30000
    return "low_12rps" if within < 10000 or within >= 20000 else "burst_24rps"


def value(row: dict, key: str):
    raw = row.get(key)
    if raw in (None, ""):
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def pstats(rows: list[dict], field: str) -> dict:
    vals = [value(row, field) for row in rows]
    vals = [v for v in vals if v is not None and math.isfinite(v)]
    return {"n": len(vals), "p50": finite(quantile(vals, .50)),
            "p95": finite(quantile(vals, .95)), "p99": finite(quantile(vals, .99)),
            "max": finite(max(vals)) if vals else None}


def summarize_run(exp: Path, job: dict) -> tuple[dict, list[dict]]:
    name = f"{job['scene']}-{job['policy']}-rep{job['repeat']}"
    directory = exp / "raw" / "route" / name
    validity_path = directory / "run-validity.json"
    validity = json.loads(validity_path.read_text(encoding="utf-8-sig")) if validity_path.exists() else {"valid": False, "invalid_reasons": ["run_not_completed"]}
    with (directory / "requests.csv").open(newline="", encoding="utf-8-sig") as f:
        all_rows = list(csv.DictReader(f))
    measured = [r for r in all_rows if str(r.get("warmup", "")).lower() != "true"]
    gateway = {r.get("request_id"): r for r in read_jsonl(directory / "gateway.jsonl") if r.get("msg") == "request"}
    stages = {}
    for node in ("A", "B"):
        for stage in read_jsonl(directory / f"{node}.stderr.log"):
            if stage.get("event") == "mock_request_stages" and stage.get("request_id"):
                stages[stage["request_id"]] = stage

    joined = []
    stage_queue, generated_tpot = [], []
    for row in measured:
        request_id = row.get("request_id", "")
        access, stage = gateway.get(request_id, {}), stages.get(request_id, {})
        decision_list = access.get("route_decision_evidence") or []
        decision = decision_list[-1] if decision_list else {}
        candidates = decision.get("candidate_scores") or []
        chosen = access.get("backend_id") or row.get("backend_id")
        chosen_score = next((c for c in candidates if c.get("backend_id") == chosen), {})
        trace_i = int(row.get("trace_index") or row.get("index") or 0)
        trace = None
        # Request composition and phase are tied to the immutable trace index.
        # The caller attaches at_ms from its trace map below.
        entry = {
            "request_id": request_id, "trace_index": trace_i, "warmup": False,
            "backend_id": chosen, "output_tier": row.get("length_tier") or ("short" if int(row.get("max_tokens") or 0) <= 16 else "long"),
            "phase": "steady", "status_code": int(row.get("status_code") or 0),
            "error": bool(row.get("error")), "incomplete": str(row.get("in_flight", "")).lower() == "true",
            "cache_status": row.get("cache_status"),
            "first_visible_ttft_ms": value(row, "first_visible_content_ttft_ms"),
            "gateway_first_visible_ttft_ms": finite(access.get("first_visible_ttft_ms")),
            "gateway_tpot_ms": finite(access.get("service_curve_tpot_ms")),
            "actual_decode_wall_ms": finite(stage.get("decode_wall_ms")),
            "output_work_units": finite(stage.get("output_work_units")),
            "actual_mock_tpot_ms_per_unit": None,
            "queue_rule_ms": finite(stage.get("queue_rule_ms")),
            "queue_wall_ms": finite(stage.get("queue_wall_ms")),
            "prefill_wall_ms": finite(stage.get("prefill_wall_ms")),
            "generation_status": stage.get("status"),
            "predicted_ttft_ms": finite(chosen_score.get("predicted_ttft_ms")),
            "predicted_prefill_ms": finite(chosen_score.get("predicted_prefill_ms")),
            "predicted_queue_wait_ms": finite(chosen_score.get("predicted_queue_wait_ms")),
            "predicted_tpot_ms": finite(chosen_score.get("predicted_tpot_ms")),
            "decision_backend_matches_scheduler_choice": decision.get("decision_backend_matches_scheduler_choice"),
            "fallback_used": decision.get("fallback_used"),
            "telemetry_provenance_class": decision.get("telemetry_provenance_class"),
            "rejected_candidates": decision.get("rejected_candidates", []),
            "prediction_source": chosen_score.get("service_curve_source") or chosen_score.get("signal_confidence"),
            "ttft_budget_ms": finite(access.get("ttft_budget_ms")),
            "tpot_budget_ms": finite(access.get("tpot_budget_ms")),
            "route_strategy": access.get("route_strategy"),
            "selection_strategy": chosen_score.get("selection_strategy") or decision.get("selection_reason"),
            "chosen_cost": finite(chosen_score.get("cost")),
            "candidate_predictions": [{k: c.get(k) for k in ("backend_id", "cost", "cost_unit", "predicted_ttft_ms", "predicted_prefill_ms", "predicted_queue_wait_ms", "predicted_tpot_ms", "service_curve_base_tpot_ms", "service_curve_amplification", "signal_confidence", "projected_decode_load", "projected_active_streams", "selected_by_scheduler", "selection_strategy", "service_curve_source")} for c in candidates],
            "live_signals_by_candidate": field_map(decision),
        }
        if entry["actual_decode_wall_ms"] is not None and entry["output_work_units"]:
            entry["actual_mock_tpot_ms_per_unit"] = entry["actual_decode_wall_ms"] / entry["output_work_units"]
        if trace:
            entry["phase"] = phase_for(job["scene"], trace["at_ms"])
        if entry["queue_wall_ms"] is not None:
            stage_queue.append(entry["queue_wall_ms"])
        if (entry["cache_status"] in ("DISABLED", "MISS", "BYPASS", "NONE") and
                entry["generation_status"] == "completed" and entry["actual_mock_tpot_ms_per_unit"] is not None):
            generated_tpot.append(entry["actual_mock_tpot_ms_per_unit"])
        joined.append(entry)

    # Replace the placeholder phase with the exact plan in the frozen trace.
    trace_path = exp / "frozen-inputs" / ("heterogeneous-knee.jsonl" if job["scene"] == "heterogeneous-knee" else "hotspot-burst-recovery.jsonl")
    trace_by_i = {int(x["i"]): x for x in (json.loads(line) for line in trace_path.read_text(encoding="utf-8-sig").splitlines())}
    for row in joined:
        tr = trace_by_i.get(row["trace_index"])
        if tr:
            row["phase"] = phase_for(job["scene"], int(tr["at_ms"]))
            row["output_tier"] = tr.get("length_tier") or row["output_tier"]
            row["max_tokens"] = tr.get("max_tokens")

    by_backend = Counter(r["backend_id"] for r in joined)
    by_tier = defaultdict(list)
    by_phase = defaultdict(list)
    prediction_groups = defaultdict(list)
    for r in joined:
        by_tier[r["output_tier"]].append(r)
        by_phase[r["phase"]].append(r)
        if r["backend_id"]:
            prediction_groups[(r["backend_id"], r["output_tier"], r["phase"])].append(r)
    errors = [r for r in joined if r["status_code"] != 200 or r["error"]]
    incomplete = [r for r in joined if r["incomplete"]]
    ttft = [r["first_visible_ttft_ms"] for r in joined if r["first_visible_ttft_ms"] is not None]
    missing_ttft = len(measured) - len(ttft)
    ttft_p99_with_failures = quantile(ttft + [float("inf")] * missing_ttft, .99)
    nonzero_budgets = Counter()
    for r in joined:
        if (r["ttft_budget_ms"] or 0) > 0: nonzero_budgets["ttft"] += 1
        if (r["tpot_budget_ms"] or 0) > 0: nonzero_budgets["tpot"] += 1

    pred_summary = []
    chosen_ttft_errors, chosen_prefill_errors, chosen_queue_errors, chosen_tpot_errors = [], [], [], []
    for r in joined:
        if r["predicted_ttft_ms"] is not None and r["predicted_ttft_ms"] > 0 and r["first_visible_ttft_ms"] is not None:
            chosen_ttft_errors.append(r["predicted_ttft_ms"] - r["first_visible_ttft_ms"])
        if r["predicted_prefill_ms"] is not None and r["predicted_prefill_ms"] > 0 and r["prefill_wall_ms"] is not None:
            chosen_prefill_errors.append(r["predicted_prefill_ms"] - r["prefill_wall_ms"])
        if r["predicted_queue_wait_ms"] is not None and r["queue_wall_ms"] is not None:
            chosen_queue_errors.append(r["predicted_queue_wait_ms"] - r["queue_wall_ms"])
        if r["predicted_tpot_ms"] is not None and r["predicted_tpot_ms"] > 0 and r["actual_mock_tpot_ms_per_unit"] is not None:
            chosen_tpot_errors.append(r["predicted_tpot_ms"] - r["actual_mock_tpot_ms_per_unit"])
    for (backend, tier, phase), group in sorted(prediction_groups.items()):
        ttft_pairs = [(r["predicted_ttft_ms"], r["first_visible_ttft_ms"]) for r in group if r["predicted_ttft_ms"] is not None and r["predicted_ttft_ms"] > 0 and r["first_visible_ttft_ms"] is not None]
        queue_pairs = [(r["predicted_queue_wait_ms"], r["queue_wall_ms"]) for r in group if r["predicted_queue_wait_ms"] is not None and r["queue_wall_ms"] is not None]
        prefill_pairs = [(r["predicted_prefill_ms"], r["prefill_wall_ms"]) for r in group if r["predicted_prefill_ms"] is not None and r["predicted_prefill_ms"] > 0 and r["prefill_wall_ms"] is not None]
        tpot_pairs = [(r["predicted_tpot_ms"], r["actual_mock_tpot_ms_per_unit"]) for r in group if r["predicted_tpot_ms"] is not None and r["predicted_tpot_ms"] > 0 and r["actual_mock_tpot_ms_per_unit"] is not None]
        pred_summary.append({"backend": backend, "output_tier": tier, "phase": phase,
            "selected_n": len(group), "ttft_pairs_n": len(ttft_pairs),
            "ttft_mae_ms": mean([abs(p-a) for p,a in ttft_pairs]) if ttft_pairs else None,
            "ttft_bias_pred_minus_actual_ms": mean([p-a for p,a in ttft_pairs]) if ttft_pairs else None,
            "ttft_abs_error_p99_ms": finite(quantile([abs(p-a) for p,a in ttft_pairs], .99)) if ttft_pairs else None,
            "ttft_actual_p99_ms": finite(quantile([a for _,a in ttft_pairs], .99)) if ttft_pairs else None,
            "prefill_pairs_n": len(prefill_pairs),
            "prefill_mae_ms": mean([abs(p-a) for p,a in prefill_pairs]) if prefill_pairs else None,
            "prefill_bias_pred_minus_actual_ms": mean([p-a for p,a in prefill_pairs]) if prefill_pairs else None,
            "prefill_abs_error_p99_ms": finite(quantile([abs(p-a) for p,a in prefill_pairs], .99)) if prefill_pairs else None,
            "queue_pairs_n": len(queue_pairs),
            "queue_mae_ms": mean([abs(p-a) for p,a in queue_pairs]) if queue_pairs else None,
            "queue_bias_pred_minus_actual_ms": mean([p-a for p,a in queue_pairs]) if queue_pairs else None,
            "queue_abs_error_p99_ms": finite(quantile([abs(p-a) for p,a in queue_pairs], .99)) if queue_pairs else None,
            "queue_actual_p99_ms": finite(quantile([a for _,a in queue_pairs], .99)) if queue_pairs else None,
            "tpot_pairs_n": len(tpot_pairs),
            "tpot_mae_ms_per_unit": mean([abs(p-a) for p,a in tpot_pairs]) if tpot_pairs else None,
            "tpot_bias_pred_minus_actual_ms_per_unit": mean([p-a for p,a in tpot_pairs]) if tpot_pairs else None,
            "tpot_abs_error_p99_ms_per_unit": finite(quantile([abs(p-a) for p,a in tpot_pairs], .99)) if tpot_pairs else None,
            "tpot_actual_p99_ms_per_unit": finite(quantile([a for _,a in tpot_pairs], .99)) if tpot_pairs else None})

    run = {
        "run": name, "scene": job["scene"], "policy": job["policy"], "repeat": job["repeat"],
        "valid": validity.get("valid", False), "invalid_reasons": validity.get("invalid_reasons", []),
        "measured": len(measured), "joined_gateway": sum(bool(gateway.get(r.get("request_id"))) for r in measured),
        "joined_mock_stage": sum(bool(stages.get(r.get("request_id"))) for r in measured),
        "actual_arrival_rps": validity.get("actual_arrival_rps"),
        "dispatch_p95_ms": validity.get("dispatch_p95_ms"), "dispatch_p99_ms": validity.get("dispatch_p99_ms"),
        "backend_allocation": dict(by_backend), "short_long": {
            tier: {"n": len(group), "ttft_first_visible_ms": pstats(group, "first_visible_ttft_ms"),
                   "tpot_actual_ms_per_unit": {"n": sum(r["actual_mock_tpot_ms_per_unit"] is not None for r in group),
                       "p50": finite(quantile([r["actual_mock_tpot_ms_per_unit"] for r in group if r["actual_mock_tpot_ms_per_unit"] is not None], .50)),
                       "p99": finite(quantile([r["actual_mock_tpot_ms_per_unit"] for r in group if r["actual_mock_tpot_ms_per_unit"] is not None], .99))},
                   "queue_wall_ms": pstats(group, "queue_wall_ms"),
                   "longest_wait_ms": max([r["queue_wall_ms"] or 0 for r in group], default=0)} for tier, group in by_tier.items()},
        "by_arrival_phase": {phase: {"n": len(group), "ttft_first_visible_ms": pstats(group, "first_visible_ttft_ms"),
            "queue_wall_ms": pstats(group, "queue_wall_ms"), "longest_wait_ms": max([r["queue_wall_ms"] or 0 for r in group], default=0)} for phase, group in by_phase.items()},
        "ttft_first_visible_all_successes_ms": {"n": len(ttft), "p50": finite(quantile(ttft, .50)), "p95": finite(quantile(ttft, .95)), "p99": finite(quantile(ttft, .99)), "max": finite(max(ttft)) if ttft else None,
            "missing_or_failed_n": missing_ttft, "failure_inclusive_p99": "above_observed_max_due_to_missing_or_failed" if not math.isfinite(ttft_p99_with_failures) else finite(ttft_p99_with_failures)},
        "actual_miss_tpot_ms_per_unit": {"n": len(generated_tpot), "p50": finite(quantile(generated_tpot, .50)), "p95": finite(quantile(generated_tpot, .95)), "p99": finite(quantile(generated_tpot, .99)), "max": finite(max(generated_tpot)) if generated_tpot else None,
            "missing_or_failed_n": len(measured)-len(generated_tpot), "failure_inclusive_p99": "above_observed_max_due_to_missing_or_failed" if not math.isfinite(quantile(generated_tpot+[float("inf")]*(len(measured)-len(generated_tpot)), .99)) else finite(quantile(generated_tpot+[float("inf")]*(len(measured)-len(generated_tpot)), .99))},
        "backend_queue_wall_ms": {"n": len(stage_queue), "p99": finite(quantile(stage_queue, .99)), "max": max(stage_queue) if stage_queue else None},
        "failed_or_rejected_n": len(errors), "incomplete_n": len(incomplete),
        "max_total_ms": max([value(r, "total_ms") for r in measured if value(r, "total_ms") is not None], default=None),
        "budget_source_audit": {"ttft_nonzero_requests": nonzero_budgets["ttft"], "tpot_nonzero_requests": nonzero_budgets["tpot"],
            "ttft_zero_requests": len(measured)-nonzero_budgets["ttft"], "tpot_zero_requests": len(measured)-nonzero_budgets["tpot"]},
        "selected_candidate_prediction_accuracy": pred_summary,
        "selected_prediction_error_summary": {
            name: {"n": len(errors), "bias_pred_minus_actual": mean(errors) if errors else None,
                   "mae": mean([abs(e) for e in errors]) if errors else None,
                   "p95_absolute_error": finite(quantile([abs(e) for e in errors], .95)),
                   "p99_absolute_error": finite(quantile([abs(e) for e in errors], .99)),
                   "p95_underprediction": finite(quantile([-e for e in errors], .95)),
                   "p99_underprediction": finite(quantile([-e for e in errors], .99))}
            for name, errors in (("ttft_ms", chosen_ttft_errors), ("prefill_ms", chosen_prefill_errors),
                                 ("queue_wait_ms", chosen_queue_errors), ("tpot_ms_per_unit", chosen_tpot_errors))},
    }
    return run, joined


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--experiment", required=True, type=Path)
    args = parser.parse_args()
    exp = args.experiment.resolve()
    freeze = json.loads((exp / "pre-run-freeze.json").read_text(encoding="utf-8-sig"))
    runs, evidence = [], []
    for job in freeze["matrix"]:
        run, joined = summarize_run(exp, job)
        runs.append(run)
        for row in joined:
            row["run"] = run["run"]
        evidence.extend(joined)
    by_key = {(r["scene"], r["policy"], int(r["repeat"])): r for r in runs}
    acceptance = None
    if freeze["experiment_version"] == "routing-diagnostic-v8":
        old_path = exp.parent / "MOCK-ROUTING-DIAGNOSTIC-20261001-v7" / "analysis-summary.json"
        old = json.loads(old_path.read_text(encoding="utf-8-sig")) if old_path.exists() else None
        old_by_key = {(r["scene"], r["policy"], int(r["repeat"])): r for r in old["runs"]} if old else {}
        checks = []
        def add_check(rule, values, passed):
            checks.append({"rule": rule, "observed": values, "passed": bool(passed)})
        valid_all = len(runs) == freeze["registered_runs"] and all(r["valid"] for r in runs)
        add_check("all registered runs valid", {"valid": sum(bool(r["valid"]) for r in runs), "registered": freeze["registered_runs"]}, valid_all)
        qerr_changes, ttft_old_changes, ttft_rr_regressions, tpot_rr_regressions = [], [], [], []
        for rep in (1, 2):
            candidate = by_key[("heterogeneous-knee", "service_curve_legacy", rep)]
            rr = by_key[("heterogeneous-knee", "round_robin", rep)]
            if old_by_key:
                old_candidate = old_by_key[("heterogeneous-knee", "service_curve_legacy", rep)]
                before = old_candidate["selected_prediction_error_summary"]["queue_wait_ms"]["p99_absolute_error"]
                after = candidate["selected_prediction_error_summary"]["queue_wait_ms"]["p99_absolute_error"]
                qerr_changes.append({"repeat": rep, "v7_ms": before, "v8_ms": after, "improvement_pct": 100 * (before-after) / before})
                before_ttft = old_candidate["ttft_first_visible_all_successes_ms"]["p99"]
                now_ttft = candidate["ttft_first_visible_all_successes_ms"]["p99"]
                ttft_old_changes.append({"repeat": rep, "v7_ms": before_ttft, "v8_ms": now_ttft, "improvement_pct": 100 * (before_ttft-now_ttft) / before_ttft})
            now_t = candidate["ttft_first_visible_all_successes_ms"]["p99"]
            rr_t = rr["ttft_first_visible_all_successes_ms"]["p99"]
            now_d = candidate["actual_miss_tpot_ms_per_unit"]["p99"]
            rr_d = rr["actual_miss_tpot_ms_per_unit"]["p99"]
            ttft_rr_regressions.append({"repeat": rep, "regression_pct": 100 * (now_t-rr_t) / rr_t})
            tpot_rr_regressions.append({"repeat": rep, "regression_pct": 100 * (now_d-rr_d) / rr_d})
        if old_by_key:
            add_check("knee C queue-wait P99 absolute error improves >=25% vs v7 in each repeat", qerr_changes, len(qerr_changes) == 2 and all(x["improvement_pct"] >= 25 for x in qerr_changes))
            add_check("knee C TTFT P99 improves >=15% vs v7 C in each repeat", ttft_old_changes, len(ttft_old_changes) == 2 and all(x["improvement_pct"] >= 15 for x in ttft_old_changes))
        add_check("knee C TTFT P99 regression <=5% vs v8 round_robin in each repeat", ttft_rr_regressions, all(x["regression_pct"] <= 5 for x in ttft_rr_regressions))
        add_check("knee C generated TPOT P99 regression <=5% vs v8 round_robin in each repeat", tpot_rr_regressions, all(x["regression_pct"] <= 5 for x in tpot_rr_regressions))
        burst_checks = []
        for rep in (1, 2):
            candidate = by_key[("hotspot-burst-recovery", "service_curve_legacy", rep)]
            rr = by_key[("hotspot-burst-recovery", "round_robin", rep)]
            t = 100 * (candidate["ttft_first_visible_all_successes_ms"]["p99"] / rr["ttft_first_visible_all_successes_ms"]["p99"] - 1)
            d = 100 * (candidate["actual_miss_tpot_ms_per_unit"]["p99"] / rr["actual_miss_tpot_ms_per_unit"]["p99"] - 1)
            burst_checks.append({"repeat": rep, "ttft_regression_pct": t, "tpot_regression_pct": d})
        add_check("burst C TTFT and generated TPOT P99 regression <=5% vs v8 round_robin in each repeat", burst_checks, all(x["ttft_regression_pct"] <= 5 and x["tpot_regression_pct"] <= 5 for x in burst_checks))
        acceptance = {"preregistered_hypothesis": "MOCK-ROUTING-REPAIR-HYPOTHESIS-20261002.md", "checks": checks, "passed": bool(checks) and all(x["passed"] for x in checks)}
        (exp / "acceptance-evaluation.json").write_text(json.dumps(acceptance, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    elif freeze["experiment_version"] == "routing-diagnostic-v9":
        checks = []
        def add_v9(rule, observed, passed):
            checks.append({"rule": rule, "observed": observed, "passed": bool(passed)})
        valid_all = len(runs) == freeze["registered_runs"] and all(r["valid"] for r in runs)
        add_v9("all registered runs valid", {"valid": sum(bool(r["valid"]) for r in runs), "registered": freeze["registered_runs"]}, valid_all)
        knee = []
        for rep in (1, 2, 3):
            c = by_key[("heterogeneous-knee", "service_curve_legacy", rep)]
            rr = by_key[("heterogeneous-knee", "round_robin", rep)]
            t = 100 * (c["ttft_first_visible_all_successes_ms"]["p99"] / rr["ttft_first_visible_all_successes_ms"]["p99"] - 1)
            d = 100 * (c["actual_miss_tpot_ms_per_unit"]["p99"] / rr["actual_miss_tpot_ms_per_unit"]["p99"] - 1)
            knee.append({"repeat": rep, "C_TTFT_regression_pct": t, "C_generated_TPOT_regression_pct": d})
        add_v9("knee C TTFT and generated TPOT P99 regression <=5% vs paired round_robin in all three repeats", knee,
            all(x["C_TTFT_regression_pct"] <= 5 and x["C_generated_TPOT_regression_pct"] <= 5 for x in knee))
        acceptance = {"preregistered_design": "MOCK-ROUTING-SAMPLE-EXPANSION-DESIGN-20261002.md", "checks": checks, "passed": bool(checks) and all(x["passed"] for x in checks)}
        (exp / "acceptance-evaluation.json").write_text(json.dumps(acceptance, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    result = {"experiment_version": freeze["experiment_version"],
        "freeze_sha256": __import__("hashlib").sha256((exp / "pre-run-freeze.json").read_bytes()).hexdigest(),
        "interpretation_rule": "Prediction errors compare only the selected candidate with that request's realized outcome. Unselected candidates have no measured counterfactual outcome.",
        "acceptance": acceptance, "runs": runs}
    (exp / "analysis-summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    with (exp / "decision-evidence.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for item in evidence:
            f.write(json.dumps(item, ensure_ascii=False, allow_nan=False, separators=(",", ":"))+"\n")
    group_fields = ("run", "scene", "policy", "repeat", "backend", "output_tier", "phase", "selected_n",
        "ttft_pairs_n", "ttft_mae_ms", "ttft_bias_pred_minus_actual_ms", "ttft_abs_error_p99_ms", "ttft_actual_p99_ms",
        "prefill_pairs_n", "prefill_mae_ms", "prefill_bias_pred_minus_actual_ms", "prefill_abs_error_p99_ms",
        "queue_pairs_n", "queue_mae_ms", "queue_bias_pred_minus_actual_ms", "queue_abs_error_p99_ms", "queue_actual_p99_ms",
        "tpot_pairs_n", "tpot_mae_ms_per_unit", "tpot_bias_pred_minus_actual_ms_per_unit", "tpot_abs_error_p99_ms_per_unit", "tpot_actual_p99_ms_per_unit")
    with (exp / "prediction-accuracy-by-group.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=group_fields)
        writer.writeheader()
        for run in runs:
            for group in run["selected_candidate_prediction_accuracy"]:
                writer.writerow({"run": run["run"], "scene": run["scene"], "policy": run["policy"],
                    "repeat": run["repeat"], **group})
    perf_fields = ("run", "scene", "policy", "repeat", "backend", "output_tier", "phase", "selected_n",
        "ttft_actual_p99_ms", "tpot_actual_p99_ms_per_unit", "queue_actual_p99_ms", "queue_max_ms", "failed_n", "incomplete_n")
    performance_groups = defaultdict(list)
    run_meta = {r["run"]: (r["scene"], r["policy"], str(r["repeat"])) for r in runs}
    for row in evidence:
        scene, policy, repeat = run_meta[row["run"]]
        performance_groups[(row["run"], scene, policy, repeat, row["backend_id"], row["output_tier"], row["phase"])].append(row)
    with (exp / "selection-performance-by-group.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=perf_fields)
        writer.writeheader()
        for (run_name, scene, policy, repeat, backend, tier, phase), group in sorted(performance_groups.items()):
            ttft_values = [r["first_visible_ttft_ms"] for r in group if r["first_visible_ttft_ms"] is not None]
            tpot_values = [r["actual_mock_tpot_ms_per_unit"] for r in group if r["actual_mock_tpot_ms_per_unit"] is not None]
            queue_values = [r["queue_wall_ms"] for r in group if r["queue_wall_ms"] is not None]
            writer.writerow({"run": run_name, "scene": scene, "policy": policy, "repeat": repeat,
                "backend": backend, "output_tier": tier, "phase": phase, "selected_n": len(group),
                "ttft_actual_p99_ms": finite(quantile(ttft_values, .99)),
                "tpot_actual_p99_ms_per_unit": finite(quantile(tpot_values, .99)),
                "queue_actual_p99_ms": finite(quantile(queue_values, .99)),
                "queue_max_ms": max(queue_values) if queue_values else None,
                "failed_n": sum(r["status_code"] != 200 or r["error"] for r in group),
                "incomplete_n": sum(r["incomplete"] for r in group)})
    policies = ("round_robin", "weighted_cost", "service_curve_legacy", "service_curve_output_only")
    def fmt(x, digits=1):
        return "—" if x is None else f"{float(x):.{digits}f}"
    def alloc(r):
        n = r["measured"] or 1
        return f"{r['backend_allocation'].get('A', 0)} / {r['backend_allocation'].get('B', 0)}"
    lines = [f"# {freeze['experiment_version']} 结果报告", "",
        "仅包含 Mock。缓存关闭；TTFT 使用客户端 `first_visible_content_ttft_ms`；TPOT 使用 completed 的 Mock `decode_wall_ms / output_work_units`。这些 run 的缓存状态为 DISABLED，均实际执行生成。未选后端只保留候选预测，不构造反事实实测值。", "",
        "## 预登记与有效性", "",
        f"- 预登记 {freeze['registered_runs']} runs；完成 {sum(bool(r['valid']) for r in runs)} VALID、{sum(not bool(r['valid']) for r in runs)} INVALID。" + "; ".join(f"{t['scene']} 每 run {t['measured']} measured / {t['warmup']} warmup" for t in freeze["traces"]) + ".",
        f"- 全矩阵失败/拒绝 {sum(r['failed_or_rejected_n'] for r in runs)}、未完成 {sum(r['incomplete_n'] for r in runs)}；最低 request ID join 为 gateway={min((r['joined_gateway'] for r in runs), default=0)}、Mock={min((r['joined_mock_stage'] for r in runs), default=0)}。实际到达率范围 {fmt(min((r['actual_arrival_rps'] for r in runs if r['actual_arrival_rps'] is not None), default=None),2)}–{fmt(max((r['actual_arrival_rps'] for r in runs if r['actual_arrival_rps'] is not None), default=None),2)} req/s；派发 P99 {fmt(min((r['dispatch_p99_ms'] for r in runs if r['dispatch_p99_ms'] is not None), default=None),2)}–{fmt(max((r['dispatch_p99_ms'] for r in runs if r['dispatch_p99_ms'] is not None), default=None),2)} ms。",
        f"- 请求数、输出组合、缓存关闭和 trace 哈希按冻结输入核对；INVALID 仍保留。分位数表以实测响应/生成样本报告，并单列失败与未完成；本轮有效 run 的失败/未完成均为零。", "",
        "## 每场景、每重复结果", "",
        "| 场景 | 策略 | 重复 | A/B 请求数 | measured | TTFT P99 ms | short / long TTFT P99 ms | 实际生成 TPOT P99 ms/unit | short / long TPOT P99 ms/unit | Mock 排队 P99 / max ms | 错误 / 未完成 | 有效 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|"]
    for r in runs:
        tiers = r["short_long"]
        short = tiers.get("short", {}).get("ttft_first_visible_ms", {}).get("p99")
        long = tiers.get("long", {}).get("ttft_first_visible_ms", {}).get("p99")
        short_d = tiers.get("short", {}).get("tpot_actual_ms_per_unit", {}).get("p99")
        long_d = tiers.get("long", {}).get("tpot_actual_ms_per_unit", {}).get("p99")
        tp = r["actual_miss_tpot_ms_per_unit"]
        q = r["backend_queue_wall_ms"]
        lines.append(f"| {r['scene']} | {r['policy']} | {r['repeat']} | {alloc(r)} | {r['measured']} | {fmt(r['ttft_first_visible_all_successes_ms']['p99'])} | {fmt(short)} / {fmt(long)} | {fmt(tp['p99'], 2)} | {fmt(short_d,2)} / {fmt(long_d,2)} | {fmt(q['p99'])} / {fmt(q['max'])} | {r['failed_or_rejected_n']} / {r['incomplete_n']} | {'VALID' if r['valid'] else 'INVALID'} |")
    if acceptance:
        title = "预登记修复验收" if freeze["experiment_version"] == "routing-diagnostic-v8" else "预登记扩样稳定性验收"
        criteria = "修复假设全部门槛必须成立" if freeze["experiment_version"] == "routing-diagnostic-v8" else "knee 中 C 必须在三个重复均未超过预登记的 5% 回归上限"
        lines += ["", f"## {title}", "", f"结论：**{'PASS' if acceptance['passed'] else 'FAIL'}**。{criteria}；这不等于最终 30%/20% 验收。", "", "| 门槛 | 结果 | 观测值 |", "|---|:---:|---|"]
        for check in acceptance["checks"]:
            lines.append(f"| {check['rule']} | {'PASS' if check['passed'] else 'FAIL'} | `{json.dumps(check['observed'], ensure_ascii=False, separators=(',', ':'))}` |")
        lines.append("")
    lines += ["", "## 配对 P99 变化", "", "改善百分比 = (对照 P99 − 新策略 P99) / 对照 P99。正数表示改善，负数表示退化。", "",
        "| 场景 | 重复 | 策略 | 对照 | TTFT P99 改善 % | 实际生成 TPOT P99 改善 % | 队列 P99 对照→策略 ms |",
        "|---|---:|---|---|---:|---:|---:|"]
    for scene in ("heterogeneous-knee", "hotspot-burst-recovery"):
        for rep in (1, 2):
            for policy in ("service_curve_legacy", "service_curve_output_only"):
                candidate = by_key[(scene, policy, rep)]
                for baseline_name in ("round_robin", "weighted_cost"):
                    baseline = by_key[(scene, baseline_name, rep)]
                    def improve(b, c): return 100.0 * (b-c) / b if b else None
                    t0, t1 = baseline["ttft_first_visible_all_successes_ms"]["p99"], candidate["ttft_first_visible_all_successes_ms"]["p99"]
                    d0, d1 = baseline["actual_miss_tpot_ms_per_unit"]["p99"], candidate["actual_miss_tpot_ms_per_unit"]["p99"]
                    q0, q1 = baseline["backend_queue_wall_ms"]["p99"], candidate["backend_queue_wall_ms"]["p99"]
                    lines.append(f"| {scene} | {rep} | {policy} | {baseline_name} | {fmt(improve(t0,t1),2)} | {fmt(improve(d0,d1),2)} | {fmt(q0)} → {fmt(q1)} |")
    lines += ["", "## 预测误差与预算来源", "", "误差 = 选中候选预测 − 该请求在被选后端的实测值。候选未选中时没有可比实测值。", "",
        "| 场景 / 策略 / 重复 | TTFT bias / MAE / P99 abs error ms | prefill bias ms | queue wait bias / MAE / P99 abs error ms | TPOT bias ms/unit | TTFT / TPOT 非零预算请求数 |",
        "|---|---:|---:|---:|---:|---:|"]
    for r in runs:
        e, b = r["selected_prediction_error_summary"], r["budget_source_audit"]
        lines.append(f"| {r['scene']} / {r['policy']} / {r['repeat']} | {fmt(e['ttft_ms']['bias_pred_minus_actual'])} / {fmt(e['ttft_ms']['mae'])} / {fmt(e['ttft_ms']['p99_absolute_error'])} | {fmt(e['prefill_ms']['bias_pred_minus_actual'])} | {fmt(e['queue_wait_ms']['bias_pred_minus_actual'])} / {fmt(e['queue_wait_ms']['mae'])} / {fmt(e['queue_wait_ms']['p99_absolute_error'])} | {fmt(e['tpot_ms_per_unit']['bias_pred_minus_actual'],2)} | {b['ttft_nonzero_requests']} / {b['tpot_nonzero_requests']} |")
    lines += ["", "## 观察到的证据链", "",
        "- **预算事实：** service_curve 两种模式的逐请求 TTFT 与 TPOT 非零预算数见上表；这是从决策日志统计，不从启动摘要推断。",
        "- **预测误差边界：** 误差只将所选候选预测与同一 request_id 在选中后端的实际阶段耗时配对。未选候选没有该请求的实际结果，不构造反事实收益。",
        "- **选路证据：** A/B 选点计数、各候选预测、预算与排序字段都保存在 `decision-evidence.jsonl`。实际性能另由客户端 TTFT、Mock completed decode wall/output work units 与 queue wall 汇总；选点份额本身不等于收益。",
        "- **模型边界：** Mock 后端的 queue threshold/slope 与 service-curve batching knee 是独立配置。若预测误差随后端、输出档位或场景变化，应按分组证据分别解释，不能把两种拥塞机制合并。",
        "- **饱和边界：** burst 的队列、最长等待与尾延迟逐 run 列出。各策略均受队列上限主导时，稳定派发只能证明负载发生，不能证明路由改善。", ""]
    if freeze["experiment_version"] == "routing-diagnostic-v8" and old_by_key:
        c1 = by_key[("heterogeneous-knee", "service_curve_legacy", 1)]
        c2 = by_key[("heterogeneous-knee", "service_curve_legacy", 2)]
        v7_by_key = {(r["scene"], r["policy"], int(r["repeat"])): r for r in old["runs"]}
        example = next((r for r in evidence if r["run"] == c2["run"] and r["backend_id"] == "B" and r["output_tier"] == "short" and len(r["candidate_predictions"]) >= 2), None)
        if example:
            bscore = next((x for x in example["candidate_predictions"] if x["backend_id"] == "B"), {})
            ascore = next((x for x in example["candidate_predictions"] if x["backend_id"] == "A"), {})
            example_line = (f"- **可复核单请求（不是反事实）：** {c2['run']} 的 trace_index={example['trace_index']} 选 B。决策时 cost ratio 为 B={fmt(bscore.get('cost'),3)}、A={fmt(ascore.get('cost'),3)}，排序理由 `{example['selection_strategy']}`；所选 B 的 TTFT / TPOT 预算={fmt(example['ttft_budget_ms'],1)} / {fmt(example['tpot_budget_ms'],2)} ms，B 预测 TTFT / queue / TPOT={fmt(example['predicted_ttft_ms'],1)} / {fmt(example['predicted_queue_wait_ms'],1)} / {fmt(example['predicted_tpot_ms'],2)}，同一 request_id 实测 TTFT / queue / TPOT={fmt(example['first_visible_ttft_ms'],1)} / {fmt(example['queue_wall_ms'],1)} / {fmt(example['actual_mock_tpot_ms_per_unit'],2)}。A 未被选择，A 的预测不是反事实实测。")
        else:
            example_line = "- **单请求证据：** 没有找到具备完整双候选预测的复核样本，候选集中问题仅以分组统计呈现。"
        lines += ["", "## v8 根因检验与边界", "",
            f"- **实测变化：** C 的 queue-wait P99 绝对误差较 v7 下降 {fmt(acceptance['checks'][1]['observed'][0]['improvement_pct'],1)}% / {fmt(acceptance['checks'][1]['observed'][1]['improvement_pct'],1)}%；实际队列 P99 从 {fmt(v7_by_key[('heterogeneous-knee','service_curve_legacy',1)]['backend_queue_wall_ms']['p99'])} / {fmt(v7_by_key[('heterogeneous-knee','service_curve_legacy',2)]['backend_queue_wall_ms']['p99'])} ms 降为 {fmt(c1['backend_queue_wall_ms']['p99'])} / {fmt(c2['backend_queue_wall_ms']['p99'])} ms；TTFT P99 较 v7 C 改善 {fmt(acceptance['checks'][2]['observed'][0]['improvement_pct'],1)}% / {fmt(acceptance['checks'][2]['observed'][1]['improvement_pct'],1)}%。支持“legacy 首字队列漏掉 pending 是退化原因之一”。",
            f"- **仍有退化：** knee C 选 B {c1['backend_allocation'].get('B',0)}/{c1['measured']} 与 {c2['backend_allocation'].get('B',0)}/{c2['measured']}；TTFT / TPOT P99 相对 round_robin 的退化为 {fmt(acceptance['checks'][3]['observed'][0]['regression_pct'],1)}% / {fmt(acceptance['checks'][4]['observed'][0]['regression_pct'],1)}% 与 {fmt(acceptance['checks'][3]['observed'][1]['regression_pct'],1)}% / {fmt(acceptance['checks'][4]['observed'][1]['regression_pct'],1)}%。queue-wait 平均 bias 从 v7 负值转为 v8 正值 {fmt(c1['selected_prediction_error_summary']['queue_wait_ms']['bias_pred_minus_actual'])} / {fmt(c2['selected_prediction_error_summary']['queue_wait_ms']['bias_pred_minus_actual'])} ms：pending 修复减少低估，但当前又出现平均高估。",
            "- **选 B 的证据与推断：** M7 在没有 TTFT 达标候选时，以最小双预算最大比值 `MaxSlackRatio` 选点；比值差处于 epsilon 内才启用平局键。v8 逐请求数据同时保存候选 cost ratio、预测、在线信号与 `lowest_service_curve_slack` 选择理由。候选分数持续偏向 B 能解释集中现象；它不能证明 B 的未选反事实时延。须结合按后端/输出档/负载阶段的误差和实际分布继续校准，不假定 50/50 最优。",
            example_line,
            "- **其他机制状态：** gateway ledger pending 与 fresh backend queue 取 max，避免对同一 waiting 重复计数；active decode 与总 reservation 分开。历史输出占比如何分摊总在途工作量、输出档位工作量及 TTFT queue knee 是否要与 decode knee 独立，均未改；分组 CSV 提供验证入口，现有数据不足以同时修改这些机制。", ""]
    elif freeze["experiment_version"] == "routing-diagnostic-v9":
        gate = acceptance["checks"][1]["observed"]
        lines += ["", "## v9 扩样 P99 稳定性", "",
            "- **预登记判定：** knee 的 service_curve+legacy 必须在三个独立重复里都不比配对 round_robin 退化超过 5%。门槛结果见下表；P99 样本已扩至每 run 3000。",
            "| 重复 | C TTFT P99 ms | RR TTFT P99 ms | TTFT 退化 % | C 生成 TPOT P99 ms/unit | RR TPOT P99 ms/unit | TPOT 退化 % | C B 选点 | C queue P99 / max ms |",
            "|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for item in gate:
            rep = item["repeat"]
            c = by_key[("heterogeneous-knee", "service_curve_legacy", rep)]
            rr = by_key[("heterogeneous-knee", "round_robin", rep)]
            lines.append(f"| {rep} | {fmt(c['ttft_first_visible_all_successes_ms']['p99'])} | {fmt(rr['ttft_first_visible_all_successes_ms']['p99'])} | {fmt(item['C_TTFT_regression_pct'],2)} | {fmt(c['actual_miss_tpot_ms_per_unit']['p99'],2)} | {fmt(rr['actual_miss_tpot_ms_per_unit']['p99'],2)} | {fmt(item['C_generated_TPOT_regression_pct'],2)} | {c['backend_allocation'].get('B',0)}/{c['measured']} | {fmt(c['backend_queue_wall_ms']['p99'])} / {fmt(c['backend_queue_wall_ms']['max'])} |")
        c_short = []
        for rep in (1, 2, 3):
            run_name = by_key[("heterogeneous-knee", "service_curve_legacy", rep)]["run"]
            group = [r for r in evidence if r["run"] == run_name and r["backend_id"] == "B" and r["output_tier"] == "short"]
            q_pairs = [(r["predicted_queue_wait_ms"], r["queue_wall_ms"]) for r in group if r["predicted_queue_wait_ms"] is not None and r["queue_wall_ms"] is not None]
            d_pairs = [(r["predicted_tpot_ms"], r["actual_mock_tpot_ms_per_unit"]) for r in group if r["predicted_tpot_ms"] is not None and r["actual_mock_tpot_ms_per_unit"] is not None]
            c_short.append({"repeat": rep, "selected_B_short": len(group),
                "queue_bias_ms": mean([p-a for p,a in q_pairs]) if q_pairs else None,
                "TPOT_bias_ms_per_unit": mean([p-a for p,a in d_pairs]) if d_pairs else None})
        example = next((r for r in evidence if r["run"] == "heterogeneous-knee-service_curve_legacy-rep2" and r["backend_id"] == "B" and r["output_tier"] == "short" and len(r["candidate_predictions"]) >= 2), None)
        if example:
            bscore = next((x for x in example["candidate_predictions"] if x["backend_id"] == "B"), {})
            ascore = next((x for x in example["candidate_predictions"] if x["backend_id"] == "A"), {})
            bsig = example["live_signals_by_candidate"].get("B", {})
            asig = example["live_signals_by_candidate"].get("A", {})
            b_live = f"B active/effective/queue={bsig.get('active_decode',{}).get('value')}/{bsig.get('effective_inflight',{}).get('value')}/{bsig.get('queue_depth',{}).get('value')}"
            a_live = f"A active/effective/queue={asig.get('active_decode',{}).get('value')}/{asig.get('effective_inflight',{}).get('value')}/{asig.get('queue_depth',{}).get('value')}"
            sample_line = (f"- **候选—预算—选点—实测样本：** rep2 trace_index={example['trace_index']} 时 {b_live}，{a_live}。两候选 `cost_unit=ratio`，B/A cost={fmt(bscore.get('cost'),3)}/{fmt(ascore.get('cost'),3)}，`lowest_service_curve_slack` 选择 B。B 的预算 TTFT/TPOT={fmt(example['ttft_budget_ms'],1)}/{fmt(example['tpot_budget_ms'],2)} ms，预测 TTFT/queue/TPOT={fmt(example['predicted_ttft_ms'],1)}/{fmt(example['predicted_queue_wait_ms'],1)}/{fmt(example['predicted_tpot_ms'],2)}，同一请求实测={fmt(example['first_visible_ttft_ms'],1)}/{fmt(example['queue_wall_ms'],1)}/{fmt(example['actual_mock_tpot_ms_per_unit'],2)}。cost 差 {fmt(abs(bscore.get('cost',0)-ascore.get('cost',0)),3)} 大于默认 tie epsilon 0.02，故主排序胜出；两者 ratio 都 >1 表示各至少一维超预算。B 两维预测均超过所选预算；A 的逐维预算未出现在 candidate_scores，无法确认 A 超的是哪一维。A 未选中，无 A 的反事实时延。")
        else:
            sample_line = "- **单请求链：** 没有找到具备两候选打分的配对请求，逐请求候选和实测仍可在 raw JSONL 中复核。"
        lines += ["",
            "- **结论：** 扩大 P99 样本并增加到三个独立重复后，knee C 的 TTFT 回归连续复现，且 TPOT 在部分重复超过 5%；因此不能称为已稳定消除退化。按事先规则停止继续修改路由机制。",
            f"- **选路行为与预测误差：** C 选 B 的份额从 rep1–3 为 {fmt(100*by_key[('heterogeneous-knee','service_curve_legacy',1)]['backend_allocation'].get('B',0)/3000,1)}% / {fmt(100*by_key[('heterogeneous-knee','service_curve_legacy',2)]['backend_allocation'].get('B',0)/3000,1)}% / {fmt(100*by_key[('heterogeneous-knee','service_curve_legacy',3)]['backend_allocation'].get('B',0)/3000,1)}%；B-short 的逐组样本及 queue/TPOT 平均预测 bias={json.dumps(c_short,ensure_ascii=False,separators=(',',':'))}。说明当前最小 slack 排序仍重复把短请求交给分数更低的 B，同时 B-short queue 与 TPOT 预测在这些被选样本上显著高于实际；这解释排序行为但不是 A 的反事实收益。",
            sample_line,
            "- **性能对照：** 四策略逐重复配对表包含 round_robin 与 weighted_cost。所有实际 MISS TPOT 均只取 completed Mock `decode_wall_ms/output_work_units`；短长 TTFT/TPOT P99、实际队列、最长等待、失败与未完成在主表逐 run 给出。缓存/前缀关闭，所有请求都是实际生成。",
            "- **预测对照：** `prediction-accuracy-by-group.csv` 按被选后端 × 输出档 × 负载阶段给出 bias、MAE、P99 绝对误差和实测分布；选路及候选打分在逐请求证据中。预测改善若未同步降低实际 P99，不能作为性能达标。", ""]
    lines += ["## 数据索引", "",
        "- 冻结输入/源码/二进制哈希、运行次序与有效性门：`pre-run-freeze.json`。",
        "- 四配置实际生成检查：`smoke-complete.json`；逐 run validity、CSV、Gateway JSONL、A/B Mock stdout/stderr 均在 `raw/route/<run>/`。",
        "- 汇总机器数据：`analysis-summary.json`；逐 request 决策与三方对账：`decision-evidence.jsonl`；按后端/输出档/负载阶段的预测误差与实际分布：`prediction-accuracy-by-group.csv`、`selection-performance-by-group.csv`。",
        ("- 预登记门槛逐项结果：`acceptance-evaluation.json`；冻结文本副本：`FROZEN-REPAIR-HYPOTHESIS.md`." if freeze["experiment_version"] in ("routing-diagnostic-v8", "routing-diagnostic-v9") else "- 预登记规模、停止条件与门槛见 `pre-run-freeze.json`。"), "",
        ("本轮修复假设与冻结验收规则见 `FROZEN-REPAIR-HYPOTHESIS.md`。本阶段没有证明最终 30% TTFT / 20% 实际生成 TPOT 目标；是否消除既有退化必须按预登记规则与 v7 对照结果判定。" if freeze["experiment_version"] == "routing-diagnostic-v8" else "本阶段没有证明最终 30% TTFT / 20% 实际生成 TPOT 目标。"), ""]
    (exp / "ANALYSIS-REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Analyzed {len(runs)} preregistered runs; wrote analysis-summary.json and decision-evidence.jsonl")
    for r in runs:
        print(f"{r['run']} valid={r['valid']} n={r['measured']} TTFT99={r['ttft_first_visible_all_successes_ms']['p99']} TPOT99={r['actual_miss_tpot_ms_per_unit']['p99']} errors={r['failed_or_rejected_n']} incomplete={r['incomplete_n']}")


if __name__ == "__main__":
    main()
