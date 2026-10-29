#!/usr/bin/env python3
"""Analyze the frozen decode-load prediction and routing experiments."""

from __future__ import annotations

import csv
import json
import math
import statistics
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def json_lines(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        start = line.find("{")
        if start < 0:
            continue
        try:
            value = json.loads(line[start:])
            if isinstance(value, dict):
                rows.append(value)
        except json.JSONDecodeError:
            continue
    return rows


def csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def quantile(values: list[float], p: float) -> float | None:
    values = sorted(v for v in values if math.isfinite(v))
    if not values:
        return None
    pos = (len(values) - 1) * p
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return values[lo]
    return values[lo] + (values[hi] - values[lo]) * (pos - lo)


def as_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def candidate_for(log: dict[str, Any]) -> dict[str, Any] | None:
    for evidence in log.get("route_decision_evidence") or []:
        for candidate in evidence.get("candidate_scores") or []:
            if candidate.get("selected_by_scheduler"):
                return candidate
    return None


def collect_prediction(exp: Path) -> dict[str, Any]:
    strata: dict[tuple[str, str, int], list[dict[str, Any]]] = defaultdict(list)
    runs: list[dict[str, Any]] = []
    for validity_path in sorted((exp / "raw" / "prediction").glob("*/*run-validity.json")):
        run_dir = validity_path.parent
        validity = read_json(validity_path)
        runs.append({"run": validity.get("run"), "valid": validity.get("valid"), "reasons": validity.get("invalid_reasons", [])})
        if not validity.get("valid"):
            continue
        csv_map = {r.get("request_id"): r for r in csv_rows(run_dir / "requests.csv") if r.get("request_id") and r.get("warmup") != "true"}
        logs = {r.get("request_id"): r for r in json_lines(run_dir / "gateway.stdout.jsonl") if r.get("msg") == "request" and r.get("request_id")}
        stages = {r.get("request_id"): r for r in json_lines(run_dir / f"{validity['backend']}.stderr.log") if r.get("event") == "mock_request_stages" and r.get("request_id")}
        for request_id, row in csv_map.items():
            log, stage = logs.get(request_id), stages.get(request_id)
            if not log or not stage or stage.get("status") != "completed":
                continue
            units = as_float(stage.get("output_work_units"))
            wall = as_float(stage.get("decode_wall_ms"))
            if not units or units <= 0 or wall is None:
                continue
            candidate = candidate_for(log)
            comparison = candidate.get("decode_load_comparison") if candidate else None
            if not comparison:
                continue
            old = as_float(comparison.get("legacy_tpot_ms"))
            new = as_float(comparison.get("output_only_tpot_ms"))
            truth = wall / units
            if old is None or new is None or truth <= 0:
                continue
            output = int(float(row.get("max_tokens") or units))
            strata[(validity["backend"], validity["load"], output)].append({
                "request_id": request_id, "truth_ms_per_unit": truth,
                "legacy_prediction_ms_per_unit": old, "output_only_prediction_ms_per_unit": new,
                "legacy_abs_error": abs(old - truth), "output_only_abs_error": abs(new - truth),
                "service_curve_source": candidate.get("service_curve_source"),
                "decode_backlog_source": comparison.get("backlog_source"),
                "legacy_load": comparison.get("legacy_load"), "output_only_load": comparison.get("output_only_load"),
                "legacy_amplification": comparison.get("legacy_amplification"),
                "output_only_amplification": comparison.get("output_only_amplification"),
                "legacy_load": comparison.get("legacy_load"), "output_only_load": comparison.get("output_only_load"),
                "backlog_output_units": comparison.get("backlog_output_units"),
                "confidence": candidate.get("signal_confidence"),
            })

    gates = read_json(exp / "pre-run-freeze.json")["design"]["prediction_gate"]
    min_n = int(gates["minimum_samples_per_backend_load_output_stratum"])
    rows = []
    all_items: list[dict[str, Any]] = []
    gate_failures: list[str] = []
    for (backend, load, output), items in sorted(strata.items()):
        old_mae = statistics.fmean(i["legacy_abs_error"] for i in items)
        new_mae = statistics.fmean(i["output_only_abs_error"] for i in items)
        worsening = (new_mae - old_mae) / old_mae if old_mae > 1e-12 else (0.0 if new_mae <= 0.01 else math.inf)
        if len(items) < min_n:
            gate_failures.append(f"coverage {backend}/{load}/{output}: {len(items)} < {min_n}")
        if worsening > float(gates["maximum_stratum_mae_relative_worsening"]):
            gate_failures.append(f"stratum MAE worsened > gate {backend}/{load}/{output}: {worsening:.4f}")
        rows.append({
            "backend": backend, "load": load, "output_units": output, "n": len(items),
            "legacy_mae_ms_per_unit": old_mae, "output_only_mae_ms_per_unit": new_mae,
            "legacy_mape_pct": 100 * statistics.fmean(i["legacy_abs_error"] / i["truth_ms_per_unit"] for i in items),
            "output_only_mape_pct": 100 * statistics.fmean(i["output_only_abs_error"] / i["truth_ms_per_unit"] for i in items),
            "legacy_prediction_p50": quantile([i["legacy_prediction_ms_per_unit"] for i in items], .5),
            "output_only_prediction_p50": quantile([i["output_only_prediction_ms_per_unit"] for i in items], .5),
            "legacy_load_p50": quantile([i["legacy_load"] for i in items], .5),
            "output_only_load_p50": quantile([i["output_only_load"] for i in items], .5),
            "backlog_output_units_p50": quantile([i["backlog_output_units"] for i in items], .5),
            "truth_p50": quantile([i["truth_ms_per_unit"] for i in items], .5),
            "legacy_amplification_p50": quantile([i["legacy_amplification"] for i in items], .5),
            "output_only_amplification_p50": quantile([i["output_only_amplification"] for i in items], .5),
            "service_curve_sources": dict(sorted({str(i["service_curve_source"]): sum(1 for x in items if x["service_curve_source"] == i["service_curve_source"]) for i in items}.items())),
            "backlog_sources": dict(sorted({str(i["decode_backlog_source"]): sum(1 for x in items if x["decode_backlog_source"] == i["decode_backlog_source"]) for i in items}.items())),
        })
        all_items.extend(items)
    if not all_items:
        gate_failures.append("no paired prediction rows")
        old_mae = new_mae = 0.0
        reduction = 0.0
    else:
        old_mae = statistics.fmean(i["legacy_abs_error"] for i in all_items)
        new_mae = statistics.fmean(i["output_only_abs_error"] for i in all_items)
        reduction = (old_mae - new_mae) / old_mae if old_mae > 1e-12 else 0.0
        if reduction < float(gates["aggregate_mae_relative_reduction"]):
            gate_failures.append(f"aggregate MAE reduction {reduction:.4f} < {gates['aggregate_mae_relative_reduction']:.4f}")
    if len(runs) != 4 or not all(r["valid"] for r in runs):
        gate_failures.append("prediction run validity is not 4/4")
    result = {
        "gate_passed": not gate_failures,
        "gate_failures": gate_failures,
        "valid_prediction_runs": sum(bool(r["valid"]) for r in runs), "prediction_runs": runs,
        "paired_samples": len(all_items), "legacy_mae_ms_per_unit": old_mae,
        "output_only_mae_ms_per_unit": new_mae, "aggregate_mae_relative_reduction": reduction,
        "strata": rows,
    }
    (exp / "prediction-comparison.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# Paired decode-load prediction comparison", "", f"Prediction gate: **{'PASS' if result['gate_passed'] else 'FAIL'}**", "", f"Valid fixed-backend runs: {result['valid_prediction_runs']}/4; paired measured requests: {len(all_items)}.", f"Aggregate MAE: legacy {old_mae:.4f} → output-only {new_mae:.4f} ms/output-unit; relative reduction {reduction:.2%}.", "", "Truth is completed Mock stage `decode_wall_ms / output_work_units`. Legacy and output-only predictions are read from the same request's `shadow` comparison and candidate service-cell snapshot. This is Mock work-unit evidence only.", "", "| Backend | Load | Output units | n | Backlog p50 | Old/new load p50 | Old/new amp p50 | Truth p50 | Old/new final TPOT p50 | Old/new MAE |", "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for row in rows:
        lines.append(f"| {row['backend']} | {row['load']} | {row['output_units']} | {row['n']} | {row['backlog_output_units_p50']:.1f} | {row['legacy_load_p50']:.1f} / {row['output_only_load_p50']:.1f} | {row['legacy_amplification_p50']:.3f} / {row['output_only_amplification_p50']:.3f} | {row['truth_p50']:.3f} | {row['legacy_prediction_p50']:.3f} / {row['output_only_prediction_p50']:.3f} | {row['legacy_mae_ms_per_unit']:.3f} / {row['output_only_mae_ms_per_unit']:.3f} |")
    lines += ["", "## Frozen gate evaluation", ""] + ([f"- {failure}" for failure in gate_failures] if gate_failures else ["- Every backend × load × output stratum met minimum coverage.", "- Aggregate MAE improved by at least the frozen 10% threshold.", "- No stratum MAE worsened by more than the frozen 5% limit.", "- All four prediction runs passed their validity gates."])
    lines += ["", "Prediction improvement does not establish routing benefit or real-model accuracy.", ""]
    (exp / "PREDICTION-COMPARISON-REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    return result


def collect_route_ab(exp: Path) -> dict[str, Any]:
    aggregate: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    run_results = []
    for validity_path in sorted((exp / "raw" / "route-ab").glob("*/*run-validity.json")):
        run_dir = validity_path.parent
        validity = read_json(validity_path)
        run_results.append({"run": validity.get("run"), "valid": validity.get("valid"), "mode": validity.get("mode"), "load": validity.get("load"), "repeat": validity.get("repeat"), "reasons": validity.get("invalid_reasons", [])})
        rows = [r for r in csv_rows(run_dir / "requests.csv") if r.get("warmup") != "true"]
        logs = {r.get("request_id"): r for r in json_lines(run_dir / "gateway.stdout.jsonl") if r.get("msg") == "request" and r.get("request_id")}
        stage_map: dict[str, dict[str, Any]] = {}
        for backend in ("diag-a", "diag-b"):
            for stage in json_lines(run_dir / f"{backend}.stderr.log"):
                if stage.get("event") == "mock_request_stages" and stage.get("request_id"):
                    stage_map[stage["request_id"]] = stage
        key = (validity.get("mode", "unknown"), validity.get("load", "unknown"))
        for row in rows:
            rid = row.get("request_id")
            log, stage = logs.get(rid), stage_map.get(rid)
            ttft = as_float(row.get("first_visible_content_ttft_ms"))
            tpot = None
            if stage and stage.get("status") == "completed":
                wall, units = as_float(stage.get("decode_wall_ms")), as_float(stage.get("output_work_units"))
                if wall is not None and units and units > 0:
                    tpot = wall / units
            aggregate[key].append({
                "run": validity.get("run"),
                "backend": row.get("backend_id"), "ttft_ms": ttft, "tpot_ms": tpot,
                "queue_wall_ms": as_float(stage.get("queue_wall_ms")) if stage else None,
                "queue_rule_ms": as_float(stage.get("queue_rule_ms")) if stage else None,
                "status": int(row.get("status_code") or 0), "error": bool(row.get("error")),
                "in_flight": str(row.get("in_flight", "")).lower() == "true",
                "cache": row.get("cache_status"), "cache_outcome": row.get("cache_outcome"),
                "start": row.get("started_at"), "dispatch_ms": as_float(row.get("dispatch_lag_ms")),
                "prediction_valid": bool(log and log.get("signal_confidence") not in (None, "invalid") and as_float(log.get("predicted_tpot_ms")) is not None and as_float(log.get("predicted_tpot_ms")) > 0),
                "tpot_source": log.get("service_curve_tpot_source") if log else None,
            })

    strata = []
    for (mode, load), items in sorted(aggregate.items()):
        measured_ok = [i for i in items if i["status"] == 200 and not i["error"] and not i["in_flight"]]
        gen = [i for i in measured_ok if i["cache"] in ("MISS", "BYPASS", "DISABLED", "NONE") and i["tpot_ms"] is not None]
        # Repeats are independent runs. Do not include idle time between runs
        # in the arrival-rate denominator; combine each run's measured interval.
        arrivals = 0
        elapsed = 0.0
        arrival_rate_runs = []
        run_names = sorted({row["run"] for row in items})
        for run_name in run_names:
            run_starts = []
            for row in items:
                if row["run"] != run_name or not row["start"]:
                    continue
                try:
                    run_starts.append(datetime.fromisoformat(row["start"]))
                except (TypeError, ValueError):
                    pass
            run_elapsed = (max(run_starts)-min(run_starts)).total_seconds() if len(run_starts)>1 else 0.0
            run_arrivals = max(len(run_starts)-1, 0)
            arrivals += run_arrivals
            elapsed += run_elapsed
            arrival_rate_runs.append({"run":run_name,"started_samples":len(run_starts),"span_seconds":run_elapsed,"actual_arrival_rps":run_arrivals/run_elapsed if run_elapsed>0 else None})
        actual_arrival_rps = arrivals/elapsed if elapsed>0 else None
        backend_counts=defaultdict(int)
        for row in measured_ok: backend_counts[row["backend"]]+=1
        coverage=sum(1 for i in measured_ok if i["prediction_valid"])
        strata.append({
            "mode":mode,"load":load,"measured":len(items),"completed_ok":len(measured_ok),
            "backend_selection_pct":{b:100*n/max(len(measured_ok),1) for b,n in sorted(backend_counts.items())},
            "queue_wall_p50_ms":quantile([i["queue_wall_ms"] for i in measured_ok if i["queue_wall_ms"] is not None],.5),
            "queue_wall_p95_ms":quantile([i["queue_wall_ms"] for i in measured_ok if i["queue_wall_ms"] is not None],.95),
            "queue_wall_p99_ms":quantile([i["queue_wall_ms"] for i in measured_ok if i["queue_wall_ms"] is not None],.99),
            "queue_rule_p95_ms":quantile([i["queue_rule_ms"] for i in measured_ok if i["queue_rule_ms"] is not None],.95),
            "ttft_n":sum(i["ttft_ms"] is not None for i in measured_ok),
            "ttft_p50_ms":quantile([i["ttft_ms"] for i in measured_ok if i["ttft_ms"] is not None],.5),
            "ttft_p95_ms":quantile([i["ttft_ms"] for i in measured_ok if i["ttft_ms"] is not None],.95),
            "ttft_p99_ms":quantile([i["ttft_ms"] for i in measured_ok if i["ttft_ms"] is not None],.99),
            "miss_tpot_n":len(gen),"miss_tpot_p50_ms_per_unit":quantile([i["tpot_ms"] for i in gen],.5),
            "miss_tpot_p95_ms_per_unit":quantile([i["tpot_ms"] for i in gen],.95),
            "miss_tpot_p99_ms_per_unit":quantile([i["tpot_ms"] for i in gen],.99),
            "errors":sum(i["status"] != 200 or i["error"] for i in items),"incomplete":sum(i["in_flight"] for i in items),
            "actual_arrival_rps":actual_arrival_rps,
            "arrival_rate_by_run":arrival_rate_runs,
            "dispatch_p95_ms":quantile([i["dispatch_ms"] for i in measured_ok if i["dispatch_ms"] is not None],.95),
            "dispatch_p99_ms":quantile([i["dispatch_ms"] for i in measured_ok if i["dispatch_ms"] is not None],.99),
            "prediction_sample_coverage":f"{coverage}/{len(measured_ok)}" if measured_ok else "0/0",
            "decode_tpot_source_counts":dict(sorted({str(i["tpot_source"]):sum(1 for x in gen if x["tpot_source"]==i["tpot_source"]) for i in gen}.items())),
        })
    valid_runs=sum(bool(r["valid"]) for r in run_results)
    identity=read_json(exp / "post-run-identity.json")
    frozen=read_json(exp / "pre-run-freeze.json")
    identity_ok=identity.get("source_sha256")==frozen.get("source_sha256") and identity.get("binary_sha256")==frozen.get("binaries") and identity.get("frozen_input_sha256")==frozen.get("frozen_input_sha256")
    per_run=[]
    run_keys=sorted({item["run"] for values in aggregate.values() for item in values})
    for run in run_keys:
        items=[item for values in aggregate.values() for item in values if item["run"]==run]
        ttft=[i["ttft_ms"] for i in items if i["ttft_ms"] is not None and i["status"]==200 and not i["error"] and not i["in_flight"]]
        tpot=[i["tpot_ms"] for i in items if i["tpot_ms"] is not None and i["status"]==200 and not i["error"] and not i["in_flight"] and i["cache"] in ("MISS","BYPASS","DISABLED","NONE")]
        per_run.append({"run":run,"ttft_p95_ms":quantile(ttft,.95),"miss_tpot_p95_ms_per_unit":quantile(tpot,.95),"errors":sum(i["status"]!=200 or i["error"] for i in items),"incomplete":sum(i["in_flight"] for i in items)})
    run_metric_map={row["run"]:row for row in per_run}
    matched={}
    stable_by_load={}
    for load in ("low","near-knee"):
        repeat_results=[]
        for repeat in (1,2):
            legacy_name=f"legacy-{load}-rep{repeat}"; output_name=f"output_only-{load}-rep{repeat}"
            legacy=run_metric_map.get(legacy_name); output=run_metric_map.get(output_name)
            if not legacy or not output:
                repeat_results.append({"repeat":repeat,"valid_pair":False})
                continue
            def relative_change(old: float | None, new: float | None) -> float | None:
                return None if old is None or new is None or old == 0 else (new-old)/old
            ttft_change=relative_change(legacy["ttft_p95_ms"],output["ttft_p95_ms"])
            tpot_change=relative_change(legacy["miss_tpot_p95_ms_per_unit"],output["miss_tpot_p95_ms_per_unit"])
            repeat_results.append({"repeat":repeat,"valid_pair":True,"ttft_p95_relative_change":ttft_change,"miss_tpot_p95_relative_change":tpot_change,"legacy":legacy,"output_only":output})
        stable_metric = None
        for metric in ("ttft_p95_relative_change","miss_tpot_p95_relative_change"):
            vals=[r.get(metric) for r in repeat_results]
            if len(vals)==2 and all(v is not None and v <= -0.05 for v in vals):
                other="miss_tpot_p95_relative_change" if metric.startswith("ttft") else "ttft_p95_relative_change"
                if all(r.get(other) is not None and r[other] <= 0.05 for r in repeat_results):
                    stable_metric=metric
                    break
        stable_by_load[load]={"repeats":repeat_results,"stable_improvement":stable_metric is not None,"improved_metric":stable_metric}
    route_stable = valid_runs==8 and identity_ok and all(v["stable_improvement"] for v in stable_by_load.values()) and all(r["errors"]==0 and r["incomplete"]==0 for r in per_run)
    result={"route_ab_valid_runs":valid_runs,"route_ab_runs":run_results,"identity_ok":identity_ok,"stable_improvement":route_stable,"stable_by_load":stable_by_load,"per_run_metrics":per_run,"strata":strata}
    (exp/"route-ab-summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    lines=["# Decode-load routed A/B report","",f"Run validity: **{valid_runs}/8**; source/binary/input identity: **{'PASS' if identity_ok else 'FAIL'}**; stable routed improvement: **{'YES' if route_stable else 'NO / NOT ESTABLISHED'}**.","","TTFT is first-visible-content TTFT. MISS TPOT uses completed Mock stage decode wall divided by output work units; cache hits and merge waiters are excluded. Queue is Mock queue wall time. `actual_arrival_rps` combines each repeat’s first-to-last client-start span independently, excluding the idle gaps between runs; per-run values are listed in `arrival_rate_by_run`. Stable improvement requires both repeats of each load tier to improve the same P95 metric by at least 5%, while neither metric worsens by more than 5%, with 8/8 valid runs and zero errors/incomplete.","","| Formula | Load | Valid completion | diag-a / diag-b selection % | Queue wall p50/p95/p99 ms | TTFT p50/p95/p99 ms | MISS TPOT n, p50/p95/p99 ms/unit | Errors / incomplete | Actual RPS | Dispatch p95/p99 ms | Prediction coverage |","| --- | --- | ---: | --- | --- | --- | --- | --- | ---: | --- | --- |"]
    for r in strata:
        sel=r["backend_selection_pct"]
        lines.append(f"| {r['mode']} | {r['load']} | {r['completed_ok']}/{r['measured']} | {sel.get('diag-a',0):.1f}% / {sel.get('diag-b',0):.1f}% | {r['queue_wall_p50_ms']} / {r['queue_wall_p95_ms']} / {r['queue_wall_p99_ms']} | {r['ttft_p50_ms']} / {r['ttft_p95_ms']} / {r['ttft_p99_ms']} | {r['miss_tpot_n']}, {r['miss_tpot_p50_ms_per_unit']} / {r['miss_tpot_p95_ms_per_unit']} / {r['miss_tpot_p99_ms_per_unit']} | {r['errors']} / {r['incomplete']} | {r['actual_arrival_rps']} | {r['dispatch_p95_ms']} / {r['dispatch_p99_ms']} | {r['prediction_sample_coverage']} |")
    lines += ["","This table reports observed routing outcomes. It does not infer a stable win from prediction error alone. Mock backend results are not real-model performance evidence.",""]
    (exp/"ROUTE-AB-REPORT.md").write_text("\n".join(lines),encoding="utf-8")
    return result


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("prediction", "route-ab"):
        print("usage: analyze_decode_load_unit.py prediction|route-ab EXPERIMENT_DIR", file=sys.stderr)
        return 2
    exp=Path(sys.argv[2]).resolve()
    result=collect_prediction(exp) if sys.argv[1]=="prediction" else collect_route_ab(exp)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
