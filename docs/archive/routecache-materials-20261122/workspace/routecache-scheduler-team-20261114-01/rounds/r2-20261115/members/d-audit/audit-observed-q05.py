"""File-only Q05 WIRE/STORE/PREDICT/USE audit; no native/HTTP/Go/replay."""

import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from q05_functional import load_plan, prefix136, finite_pressure, wave_evidence
from mechanism_controller_v2 import parse_sse, read, save, sha, wire_target

HERE = Path(__file__).resolve().parent
FOLDER = HERE / "q05-functional-runs/Q05-20261115-01/Q_TIMING_ON"


def close(a, b):
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isfinite(a) and math.isfinite(b) and abs(a - b) <= 1e-9


def main():
    plan, bindings, _ = load_plan()
    prefix = prefix136(Path(plan["files"]["inputs"]["path"]), Path(plan["files"]["labels"]["path"]))
    lineage = read(FOLDER / "lineage.json")
    gateway, nonrequest_events = defaultdict(list), []
    for line in (FOLDER / "gateway.log").read_text(encoding="utf-8-sig").splitlines():
        brace = line.find("{")
        if brace < 0:
            continue
        row = json.loads(line[brace:])
        if row.get("msg") == "request":
            gateway[row["request_id"]].append(row)
        else:
            nonrequest_events.append({"msg": row.get("msg"), "ts": row.get("ts")})
    issues, requests, intervals = list(lineage["issues"]), [], []
    raw_records = []
    elapsed = read(FOLDER.parent / "result.json")["elapsed_seconds"]
    for index, joined in enumerate(lineage["rows"]):
        raw = read(FOLDER / "raw" / (str(index).zfill(2) + ".json"))
        raw_records.append(raw)
        rid = joined["actual_RID"]
        facts = parse_sse(raw["packets"])
        target = wire_target(facts, True)
        g = gateway[rid][0] if len(gateway[rid]) == 1 else {}
        decisions = g.get("route_decision_evidence", [])
        decision = decisions[0] if len(decisions) == 1 else {}
        scores = decision.get("candidate_scores", [])
        chosen = [s for s in scores if s.get("selected_by_scheduler")]
        selected = chosen[0] if len(chosen) == 1 else {}
        origin = joined["origin_stages"][0] if len(joined["origin_stages"]) == 1 else {}
        encoded = json.dumps(prefix[index]["payload"], ensure_ascii=False, separators=(",", ":")).encode()
        ok = (raw["state"] == "COMPLETE" and raw["status"] == 200 and raw["Do_calls_client"] == 1 and raw["sequence"] == index
              and raw["payload_sha256"] == hashlib.sha256(encoded).hexdigest() and raw["headers"]["x-request-id"] == rid
              and target["valid"] and target["count"] == 128 and g.get("status") == 200 and g.get("expected_output_tokens") == 128
              and g.get("completion_tokens") == 128 and g.get("service_curve_tpot_valid") is True
              and g.get("service_curve_tpot_source") == target["source"] and g.get("service_curve_tpot_unit") == target["unit"]
              and finite_pressure(g.get("queue_pressure_at_decision")) and g.get("stage_timing_valid") is True
              and close(g.get("stage_queue_wait_ms"), origin.get("queue_wall_ms"))
              and close(g.get("service_curve_tpot_ms"), target["DMS"]) and close(origin.get("decode_wall_ms", 0) / 128, target["DMS"]))
        ok = ok and selected.get("backend_id") == origin.get("backend_id") == decision.get("selected_backend") and selected.get("output_class") == g.get("output_class")
        if not ok:
            issues.append("wire_route_lineage:" + str(index))
        intervals += [(raw["start_perf_ns"], 1), (raw["end_perf_ns"], -1)]
        requests.append({"sequence": index, "actual_RID": rid, "wire_origin_gateway_match": ok, "target": target,
                         "expected_output_tokens_actual_gateway": g.get("expected_output_tokens"), "output_class_actual_gateway": g.get("output_class"),
                         "backend": origin.get("backend_id"), "route_strategy": g.get("route_strategy"), "selected": selected,
                         "selected_scalar": g.get("queue_pressure_at_decision"), "measured_queue_wait_ms": origin.get("queue_wall_ms"),
                         "independent_candidate_prediction_x": "UNKNOWN_NOT_PROJECTED_NO_EQUALITY_PASS",
                         "all_candidate_scores": scores, "any_candidate_fallback": decision.get("fallback_used"),
                         "raw_path": str(FOLDER / "raw" / (str(index).zfill(2) + ".json"))})
    if len(requests) != 136 or len(gateway) != 136:
        issues.append("complete136_RID_bijection")
    snapshots, store = {}, {}
    for name, n in (("before0", 0), ("after128fullydrained", 128), ("after136fullydrained", 136)):
        snapshot = read(FOLDER / (name + ".json"))
        snapshots[name] = snapshot
        cells = snapshot["explain"]["service_curve"]["cells"]
        targets = defaultdict(list)
        for r in requests[:n]:
            targets[r["backend"] + "|" + r["output_class_actual_gateway"]].append(r["target"]["DMS"])
        checked = {}
        if snapshot["completed_business"] != n or any(s["inflight"] != 0 for s in snapshot["mock_status"].values()) or set(cells) != set(targets):
            issues.append("snapshot_count_drain_cells:" + name)
        for key, values in targets.items():
            c = cells.get(key, {})
            mean = sum(values) / len(values)
            full_window_known = len(values) <= 64 and elapsed < 60
            match = (c.get("samples") == c.get("tpot_samples") == len(values) and close(c.get("pure_decode_tpot_ms"), mean) and c.get("backend", "") + "|" + c.get("class", "") == key) if full_window_known else None
            checked[key] = {"callback_n": len(values), "target_mean_ms_per_mock_work_unit_all_callbacks": mean, "M7_cell": c, "count_and_target_mean_match": match,
                            "retention_admission": "FULL_CALLBACK_WINDOW_VERIFIED" if full_window_known else "UNKNOWN_CUMULATIVE_GT64_OR_TTL_NO_TOTAL_EQUALS_WINDOW"}
            if match is False:
                issues.append("M7_cell_source_mismatch:" + name + ":" + key)
        store[name] = checked
    early = snapshots["after128fullydrained"]["explain"]["service_curve"]["cells"]
    later, ratio_errors = [], []
    for r in requests[128:]:
        candidates = []
        for c in r["all_candidate_scores"]:
            key = c["backend_id"] + "|" + c["output_class"]
            cell = early.get(key)
            finite = all(isinstance(c.get(k), (int, float)) and math.isfinite(c[k]) and c[k] > 0 for k in ("predicted_ttft_ms", "predicted_tpot_ms", "ttft_budget_ms", "tpot_budget_ms"))
            ratio = max(c["predicted_ttft_ms"] / c["ttft_budget_ms"], c["predicted_tpot_ms"] / c["tpot_budget_ms"]) if finite else None
            arithmetic = finite and c["cost_unit"] == "ratio" and close(c["cost"], ratio) and close(c["cost"], c["max_slack_ratio"])
            source_match = cell is not None and c["service_curve_source"] == "service_cell" and close(c["service_curve_base_tpot_ms"], cell["baseline_pure_decode_tpot_ms"])
            if not arithmetic:
                issues.append("actual_ratio_arithmetic:" + str(r["sequence"]) + ":" + key)
            ratio_errors.append(abs(c["cost"] - ratio) if finite else None)
            candidates.append({"cell_key_observed": key, "source": c["service_curve_source"], "confidence_at_actual_pick": c["signal_confidence"],
                               "samples_in_after32_M7_cell": cell.get("samples") if cell else None, "M7_baseline_source_matches": source_match,
                               "ratio_formula_matches": arithmetic, "calibration_qualification": "OBSERVED_HIGH_CELL" if source_match and c["signal_confidence"] == "high" else "HOLD_LOW_OR_MISSING_OR_FALLBACK",
                               "queue_model_qualification": "OBSERVED_QUEUE_MODEL" if c.get("queue_model_valid") else "HOLD_LEGACY_OR_MISSING_QUEUE_MODEL",
                               "actual_candidate": c})
        later.append({"sequence": r["sequence"], "actual_RID": r["actual_RID"], "actual_request_expected_output": r["expected_output_tokens_actual_gateway"],
                      "selected_backend": r["backend"], "strategy": r["route_strategy"], "selected_confidence": r["selected"]["signal_confidence"], "candidates": candidates})
    active = peak = 0
    for _, delta in sorted(intervals):
        active += delta
        peak = max(peak, active)
    if peak > 128 or active:
        issues.append("client_C128_drain")
    selected_levels = Counter(r["selected"]["signal_confidence"] for r in requests[128:])
    runtime_descriptions = {name: s["explain"]["service_curve"]["description"] for name, s in snapshots.items()}
    audit = {"status": "WIRE_STORE_PROVEN_REAL_PREDICT_USE_PARTIAL_HOLD" if not issues else "AUDIT_FAILURE_OR_UNKNOWN", "issues": issues,
             "source_result_sha256": sha(FOLDER.parent / "result.json"), "lineage_sha256": sha(FOLDER / "lineage.json"), "gateway_log_sha256": sha(FOLDER / "gateway.log"),
             "all15_bindings_match": len(bindings) == 15, "business_n": len(requests), "actual_peak_client_C": peak,
             "WIRE": {"all136_target_origin_gateway_match": all(r["wire_origin_gateway_match"] for r in requests), "unit": "ms/mock_output_work_unit", "real_token_or_semantic_GT": "NOT_ESTABLISHED"},
             "STORE": store, "STORE_source": "Only full service_curve.cells samples/tpot_samples and arithmetic target mean;no M4/guard sample counters used",
             "PREDICT_USE_last8": later, "ratio_formula": "max(predicted_ttft_ms/ttft_budget_ms,predicted_tpot_ms/tpot_budget_ms)==cost==max_slack_ratio;cost_unit=ratio",
             "ratio_max_abs_error": max(x for x in ratio_errors if x is not None), "last8_selected_confidence": dict(selected_levels),
             "last8_candidate_queue_model_sources": dict(Counter(c["queue_prediction_source"] for r in requests[128:] for c in r["all_candidate_scores"])),
             "observed_classes": dict(Counter(r["output_class_actual_gateway"] for r in requests)), "runtime_curve_descriptions": runtime_descriptions,
             "TTL": {"frozen_plan_claim_seconds": plan["cell_TTL_seconds"], "observed_description": "ttl=60000ms", "semantics_and_expiry_qualification": "DEFAULTS_PROVEN_RUNTIME_EXPIRY_NOT_TESTED"},
             "startup_default_evidence": read(FOLDER.parent / "result.json")["runtime_defaults"],
             "warmup32": "Setting unchanged;post32actualPicks recorded. Parameter-freeze event not inferred from M4/guard counters.",
             "nonrequest_log_events": nonrequest_events, "all_four_cells_ready": "NO_ALLCELLREADY_CLAIM_SEE_ACTUAL_STORE_COUNTS", "C128_performance": "NOT_RUN_NO_SCORE", "real_GPU": "NOT_RUN",
             "all136_requests": requests}
    waves = wave_evidence(raw_records)
    if not waves["first128"]["complete"] or not waves["last8"]["complete"] or not waves["barrier_no_overlap"]:
        issues.append("actual128_then8_wave_quality")
    training = {}
    for key, cell in early.items():
        observed = [r["measured_queue_wait_ms"] for r in requests[:128] if r["backend"] + "|" + r["output_class_actual_gateway"] == key]
        zero, positive = sum(v == 0 for v in observed), sum(v > 0 for v in observed)
        eligible = zero > 0 and positive > 0 and cell.get("queue_model_samples", 0) >= 8 and cell.get("queue_hinge_valid") is True
        training[key] = {"actual_zero_n": zero, "actual_positive_n": positive, "queue_model_samples": cell.get("queue_model_samples"),
                         "queue_hinge_valid": cell.get("queue_hinge_valid"), "actual_two_sides_min8_model": eligible}
    selected_USE = []
    for r in requests[128:]:
        c = r["selected"]; key = c["backend_id"] + "|" + c["output_class"]
        used = c.get("queue_prediction_source") == "observed_hinge" and c.get("queue_model_valid") is True and c.get("queue_model_samples", 0) >= 8 and training.get(key, {}).get("actual_two_sides_min8_model") is True
        selected_USE.append({"sequence": r["sequence"], "actual_RID": r["actual_RID"], "cell_key": key, "selected_observed_hinge_used": used,
                             "predicted_queue_wait_ms": c.get("predicted_queue_wait_ms"), "selected_source": c.get("queue_prediction_source")})
    used_n = sum(r["selected_observed_hinge_used"] for r in selected_USE)
    audit.update(wave_quality=waves, actual_queue_training=training, actual_selected_last8_USE=selected_USE, selected_observed_hinge_n=used_n,
                 independent_candidate_pressure_equation="UNKNOWN_NOT_IN_HAND_BUILT_SCORE_MAPS_NO_EQUALITY_PASS",
                 actual_high_pressure_prediction_accuracy="NOT_TESTED_LAST8_MAY_ONLY_EXERCISE_ZERO_BRANCH",
                 source_Go_proof="Root qualified1077tests/staticmapping;separate fromruntime scalar availability and nonobservable xidentity")
    audit["status"] = "PARTIAL_FUNCTIONAL_SOURCE_USE" if not issues and used_n >= 1 else "HOLD_OR_FAIL_REQUIRED_SOURCE_USE_NOT_PROVEN"
    save(HERE / "Q05-provenance-audit.json", audit)
    print(json.dumps({"status": audit["status"], "issues": issues, "wire136": audit["WIRE"]["all136_target_origin_gateway_match"], "C": peak,
                      "selected_confidence_last8": dict(selected_levels), "ratio_max_error": audit["ratio_max_abs_error"], "classes": audit["observed_classes"], "audit_sha256": sha(HERE / "Q05-provenance-audit.json")}))


if __name__ == "__main__":
    main()
