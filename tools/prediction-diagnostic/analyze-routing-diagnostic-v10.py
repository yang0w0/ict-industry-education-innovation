#!/usr/bin/env python3
"""Analyze the frozen v10 Mock routing matrix using only joined observed outcomes."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments" / "MOCK-ROUTING-DIAGNOSTIC-20261002-v10"
RAW = EXP / "raw" / "route"
POLICY_NAMES = {
    "round_robin": "A round_robin",
    "weighted_cost": "B weighted_cost",
    "service_curve_output_only": "C output_only + legacy queue",
    "service_curve_queue_observed": "D output_only + observed queue",
}


def read_json_lines(path: Path):
    out = []
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        i = line.find("{")
        if i < 0:
            continue
        try:
            out.append(json.loads(line[i:]))
        except json.JSONDecodeError:
            pass
    return out


def num(value):
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def q(values, percentile):
    values = sorted(x for x in values if x is not None and math.isfinite(x))
    if not values:
        return None
    at = (len(values) - 1) * percentile
    low, high = math.floor(at), math.ceil(at)
    return values[low] if low == high else values[low] + (values[high] - values[low]) * (at - low)


def avg_abs(values):
    values = [abs(x) for x in values if x is not None and math.isfinite(x)]
    return statistics.fmean(values) if values else None


def pct(a, b):
    return (a / b - 1.0) * 100.0 if a is not None and b not in (None, 0) else None


def route_decision(row):
    snapshots = row.get("route_decision_evidence") or []
    if not snapshots:
        return None, []
    snap = snapshots[-1]
    scores = snap.get("candidate_scores") or []
    selected = snap.get("selected_backend") or row.get("selected_backend") or row.get("backend_id")
    chosen = next((s for s in scores if s.get("backend_id") == selected), {})
    return chosen, scores


def write_csv(path, rows, fields):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    runs = []
    request_errors = []
    for d in sorted(p for p in RAW.iterdir() if p.is_dir() and p.name != "smoke"):
        validity_path = d / "run-validity.json"
        if not validity_path.exists():
            continue
        validity = json.loads(validity_path.read_text(encoding="utf-8-sig"))
        match = re.match(r"(.+)-([a-z_]+)-rep(\d+)$", d.name)
        if not match:
            continue
        scene, policy, repeat = match.group(1), match.group(2), int(match.group(3))
        csv_rows = list(csv.DictReader((d / "requests.csv").open(encoding="utf-8-sig", newline=""))) if (d / "requests.csv").exists() else []
        gateway = [r for r in read_json_lines(d / "gateway.jsonl") if r.get("msg") == "request"]
        stages = []
        for backend in ("A", "B"):
            stages.extend(r for r in read_json_lines(d / f"{backend}.stderr.log") if r.get("event") == "mock_request_stages")
        by_gateway = {r.get("request_id"): r for r in gateway if r.get("request_id")}
        by_stage = {r.get("request_id"): r for r in stages if r.get("request_id")}
        eligible = [r for r in csv_rows if str(r.get("warmup", "")).lower() != "true"]
        tiers = {"short": [], "long": []}
        allocation = {"A": 0, "B": 0}
        tier_allocation = {tier: {"A": 0, "B": 0} for tier in tiers}
        pred_queue_err, pred_prefill_err, pred_ttft_err = [], [], []
        per_tier = {}
        for c in eligible:
            rid = c.get("request_id")
            g, s = by_gateway.get(rid), by_stage.get(rid)
            tier = "short" if str(c.get("completion_tokens")) == "16" else "long"
            rec = {
                "run": d.name, "scene": scene, "policy": policy, "repeat": repeat,
                "request_id": rid, "tier": tier,
                "status_code": c.get("status_code"), "error": c.get("error"),
                "in_flight": c.get("in_flight"), "cache_status": c.get("cache_status"),
                "selected_backend": (g or {}).get("backend_id"),
                "actual_backend": (s or {}).get("backend_id"),
                "stage_status": (s or {}).get("status"),
                "stage_timing_valid": (g or {}).get("stage_timing_valid"),
                "predicted_queue_ms": (g or {}).get("predicted_queue_wait_ms"),
                "actual_queue_stage_ms": (g or {}).get("stage_queue_wait_ms"),
                "queue_prediction_error_ms": (g or {}).get("queue_stage_prediction_error_ms"),
                "predicted_prefill_ms": (g or {}).get("predicted_prefill_ms"),
                "actual_prefill_stage_ms": (g or {}).get("stage_prefill_ms"),
                "prefill_prediction_error_ms": (g or {}).get("prefill_stage_prediction_error_ms"),
                "predicted_ttft_ms": (g or {}).get("predicted_ttft_ms"),
                "actual_first_visible_ttft_ms": c.get("first_visible_content_ttft_ms"),
                "actual_stage_tpot_ms_per_unit": None,
                "longest_stage_queue_wait_ms": (s or {}).get("queue_wall_ms"),
            }
            if s and num(s.get("output_work_units")):
                rec["actual_stage_tpot_ms_per_unit"] = num(s.get("decode_wall_ms")) / num(s.get("output_work_units"))
            # Use the selected candidate's decision-time score; never infer outcomes for unselected nodes.
            selected_score, scores = route_decision(g or {})
            rec["prediction_source"] = (selected_score or {}).get("service_curve_source")
            rec["signal_confidence"] = (selected_score or {}).get("signal_confidence")
            rec["candidate_backend_scores_json"] = json.dumps(scores, ensure_ascii=False, separators=(",", ":"))
            if g and s and str((g or {}).get("backend_id")) != str(s.get("backend_id")):
                rec["selected_stage_backend_mismatch"] = True
            else:
                rec["selected_stage_backend_mismatch"] = False
            for key, bucket in (("queue_prediction_error_ms", pred_queue_err), ("prefill_prediction_error_ms", pred_prefill_err)):
                n = num(rec.get(key))
                if n is not None:
                    bucket.append(n)
            ttft_err = num(rec.get("predicted_ttft_ms"))
            actual_ttft = num(rec.get("actual_first_visible_ttft_ms"))
            if ttft_err is not None and actual_ttft is not None:
                rec["ttft_prediction_error_ms"] = ttft_err - actual_ttft
                pred_ttft_err.append(ttft_err - actual_ttft)
            else:
                rec["ttft_prediction_error_ms"] = None
            request_errors.append(rec)
            tiers[tier].append(rec)
            backend = rec["selected_backend"]
            if backend in allocation:
                allocation[backend] += 1
                tier_allocation[tier][backend] += 1

        def metrics(items):
            ttft = [num(r.get("actual_first_visible_ttft_ms")) for r in items]
            tpot = [num(r.get("actual_stage_tpot_ms_per_unit")) for r in items]
            wait = [num(r.get("longest_stage_queue_wait_ms")) for r in items]
            # Invalid runs have no complete-generation values for every measured request; report P99 as unavailable.
            complete = all(num(r.get("actual_first_visible_ttft_ms")) is not None and num(r.get("actual_stage_tpot_ms_per_unit")) is not None for r in items)
            return {
                "n": len(items),
                "ttft_p99_ms": q(ttft, .99) if complete else None,
                "tpot_p99_ms_per_unit": q(tpot, .99) if complete else None,
                "stage_queue_p99_ms": q(wait, .99),
                "longest_stage_queue_wait_ms": max((x for x in wait if x is not None), default=None),
                "ttft_missing": sum(x is None for x in ttft),
                "tpot_missing": sum(x is None for x in tpot),
            }

        allm = metrics([r for tier in tiers.values() for r in tier])
        shortm, longm = metrics(tiers["short"]), metrics(tiers["long"])
        errs = [r for r in eligible if str(r.get("status_code")) != "200" or r.get("error") or str(r.get("in_flight", "")).lower() == "true"]
        runs.append({
            "run": d.name, "scene": scene, "policy": policy, "policy_label": POLICY_NAMES.get(policy, policy), "repeat": repeat,
            "valid": bool(validity.get("valid")), "invalid_reasons": validity.get("invalid_reasons", []),
            "measured": len(eligible), "failed_or_incomplete": len(errs) if (d / "requests.csv").exists() else None, "joined_gateway": sum(bool(r.get("request_id") in by_gateway) for r in eligible),
            "joined_mock_stage": sum(bool(r.get("request_id") in by_stage) for r in eligible),
            "prediction_errors": {
                "queue_mae_ms": avg_abs(pred_queue_err), "queue_n": len(pred_queue_err),
                "prefill_mae_ms": avg_abs(pred_prefill_err), "prefill_n": len(pred_prefill_err),
                "ttft_mae_ms": avg_abs(pred_ttft_err), "ttft_n": len(pred_ttft_err),
            },
            "all": allm, "short": shortm, "long": longm,
            "allocation": allocation, "tier_allocation": tier_allocation,
            "longest_stage_queue_wait_ms": allm["longest_stage_queue_wait_ms"],
            "stage_queue_p99_ms": allm["stage_queue_p99_ms"],
            "actual_arrival_rps": validity.get("actual_arrival_rps"), "dispatch_p95_ms": validity.get("dispatch_p95_ms"),
            "dispatch_p99_ms": validity.get("dispatch_p99_ms"), "validity_file": str(validity_path.relative_to(EXP)),
        })

    write_csv(EXP / "prediction-errors-by-request.csv", request_errors,
              ["run", "scene", "policy", "repeat", "request_id", "tier", "status_code", "error", "in_flight", "cache_status", "selected_backend", "actual_backend", "stage_status", "stage_timing_valid", "predicted_queue_ms", "actual_queue_stage_ms", "queue_prediction_error_ms", "predicted_prefill_ms", "actual_prefill_stage_ms", "prefill_prediction_error_ms", "predicted_ttft_ms", "actual_first_visible_ttft_ms", "ttft_prediction_error_ms", "prediction_source", "signal_confidence", "actual_stage_tpot_ms_per_unit", "longest_stage_queue_wait_ms", "selected_stage_backend_mismatch", "candidate_backend_scores_json"])

    by_key = {(r["scene"], r["policy"], r["repeat"]): r for r in runs}
    acceptance = []
    for rep in (1, 2, 3):
        ref = by_key.get(("heterogeneous-knee", "weighted_cost", rep))
        cand = by_key.get(("heterogeneous-knee", "service_curve_queue_observed", rep))
        if ref and cand:
            ttft_change = pct(cand["all"]["ttft_p99_ms"], ref["all"]["ttft_p99_ms"])
            tpot_change = pct(cand["all"]["tpot_p99_ms_per_unit"], ref["all"]["tpot_p99_ms_per_unit"])
            acceptance.append({"scene": "heterogeneous-knee", "repeat": rep, "D_vs_weighted_TTFT_P99_pct": ttft_change, "D_vs_weighted_generated_TPOT_P99_pct": tpot_change, "passed": bool(cand["valid"] and ref["valid"] and ttft_change is not None and ttft_change < 0 and tpot_change is not None and tpot_change <= 5)})
    for scene in ("low-load", "hotspot-burst-recovery"):
        for rep in (1, 2, 3):
            ref = by_key.get((scene, "weighted_cost", rep)); cand = by_key.get((scene, "service_curve_queue_observed", rep))
            if ref and cand:
                dt = pct(cand["all"]["ttft_p99_ms"], ref["all"]["ttft_p99_ms"])
                dp = pct(cand["all"]["tpot_p99_ms_per_unit"], ref["all"]["tpot_p99_ms_per_unit"])
                floor = math.ceil(cand["measured"] * .5 * .05)
                fair = all(cand["tier_allocation"][tier][backend] >= floor for tier in ("short", "long") for backend in ("A", "B"))
                acceptance.append({"scene": scene, "repeat": rep, "D_vs_weighted_TTFT_P99_pct": dt, "D_vs_weighted_generated_TPOT_P99_pct": dp, "fairness_floor_per_backend_tier": floor, "fairness_passed": fair, "passed": bool(cand["valid"] and ref["valid"] and cand["failed_or_incomplete"] == 0 and dt is not None and dp is not None and dt <= 5 and dp <= 5 and fair)})

    all_valid = len(runs) == 36 and all(r["valid"] for r in runs)
    performance_pass = len(acceptance) == 9 and all(a["passed"] for a in acceptance)
    summary = {
        "experiment_version": "routing-diagnostic-v10", "freeze_sha256": hashlib.sha256((EXP / "pre-run-freeze.json").read_bytes()).hexdigest(),
        "analysis_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "interpretation_rule": "Prediction errors and observed latency are joined only for the actually selected backend. Candidate scores are preserved; unselected backends have no same-request observed counterfactual.",
        "registered_runs": 36, "observed_runs": len(runs), "all_valid": all_valid, "performance_acceptance": acceptance,
        "passed": bool(all_valid and performance_pass), "runs": runs,
    }
    (EXP / "analysis-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# Routing diagnostic v10 analysis", "", "Mock only; cache and prefix reuse disabled. TTFT is loadgen first-visible-content TTFT. Generated TPOT is Mock completed-generation `decode_wall_ms / output_work_units`. No unselected-backend counterfactual is computed.", "", f"- Registered / observed runs: 36 / {len(runs)}; valid: {sum(bool(r['valid']) for r in runs)}; invalid/incomplete: {sum(not r['valid'] for r in runs)}.", "- Formal decision: **FAIL**. The preregistered schedule stopped at the first incomplete run; weighted_cost remains production default.", "- Run 7 was interrupted before loadgen completion; its partial gateway/Mock logs are retained. It has no final request CSV, so error counts and latency percentiles are unknown. The one-attempt rule forbids replay; the 29 remaining runs were skipped.", "", "## Completed and partial run results", "", "| Scene | Policy | Rep | Valid | N | A/B selected | TTFT P99 ms | Short / long P99 ms | Generated TPOT P99 ms/unit | Short / long | Queue stage P99 / max ms | Errors/incomplete |", "|---|---|---:|:---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in runs:
        a = r["all"]; sh = r["short"]; lo = r["long"]
        fmt = lambda x: f"{x:.1f}" if isinstance(x, (int, float)) and x is not None else "NA"
        lines.append(f"| {r['scene']} | {r['policy']} | {r['repeat']} | {'VALID' if r['valid'] else 'INVALID'} | {r['measured']} | {r['allocation']['A']}/{r['allocation']['B']} | {fmt(a['ttft_p99_ms'])} | {fmt(sh['ttft_p99_ms'])} / {fmt(lo['ttft_p99_ms'])} | {fmt(a['tpot_p99_ms_per_unit'])} | {fmt(sh['tpot_p99_ms_per_unit'])} / {fmt(lo['tpot_p99_ms_per_unit'])} | {fmt(a['stage_queue_p99_ms'])} / {fmt(a['longest_stage_queue_wait_ms'])} | {r['failed_or_incomplete'] if r['failed_or_incomplete'] is not None else 'unknown'} |")
    lines += ["", "## Prediction error and acceptance", "", "Prediction errors use each request's selected candidate and actual stage measurement. Queue and Prefill errors are stage-local; TTFT compares the selected candidate's predicted TTFT with measured first-visible TTFT. Candidate score JSON and per-request residuals are in `prediction-errors-by-request.csv`.", "", "| Scene | Rep | D vs weighted TTFT P99 % | D vs weighted generated TPOT P99 % | Fairness | Pass |", "|---|---:|---:|---:|:---:|:---:|"]
    for a in acceptance:
        lines.append(f"| {a['scene']} | {a['repeat']} | {a['D_vs_weighted_TTFT_P99_pct']} | {a['D_vs_weighted_generated_TPOT_P99_pct']} | {a.get('fairness_passed', 'n/a')} | {a['passed']} |")
    lines += ["", "No performance conclusion is available for burst, low-load, or unrun heterogeneous repeats because the first-invalid stop rule ended the matrix. The observed queue hypothesis fails this run's required performance check: in heterogeneous repeat 1, D regressed against paired weighted_cost on both TTFT P99 and generated TPOT P99.", "", "See `analysis-summary.json`, `execution-stop.json`, `prediction-errors-by-request.csv`, and each run directory's raw CSV (where complete), gateway log, backend logs, and run validity for the complete retained record.", ""]
    (EXP / "ANALYSIS-REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Analyzed {len(runs)} runs; valid={sum(bool(r['valid']) for r in runs)}; result={'PASS' if summary['passed'] else 'FAIL / INCOMPLETE'}")


if __name__ == "__main__":
    main()
