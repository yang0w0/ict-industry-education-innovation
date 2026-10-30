#!/usr/bin/env python3
"""Compact one round's raw logs down to the records needed to recompute the metrics.

The gateway access log repeats a full per-candidate routing decision dump on
every request (~32 kB per request), and the Mock stage log repeats the whole
stage record.  Neither is needed twice: every field the reports and the audit
use is preserved, and the bulky derived dumps are reduced to the scalars the
analysis actually reads.  Failed requests are kept exactly like successful
ones - nothing is dropped, only redundant detail is folded.

Both logs are rewritten in place, so no duplicate copy is created.
"""
from __future__ import annotations

import json
from pathlib import Path

# Every top-level scalar of the access log is kept; nested structures are
# reduced to the ones below.
GATEWAY_NESTED_KEEP = ("phase_segments", "decode_observation")

# Per candidate: the scalars that decide the routing outcome and that the
# scheduling-key discrimination check reads.
CANDIDATE_KEEP = (
    "backend_id", "backend_identity_generation", "cost", "cost_unit", "contributions",
    "conservative_ttft_ms", "output_class", "predicted_prefill_ms", "predicted_queue_wait_ms",
    "predicted_tpot_ms", "predicted_ttft_ms", "projected_active_streams", "projected_decode_load",
    "queue_model_confidence", "queue_model_knee_pressure", "queue_model_samples",
    "queue_model_slope_ms_per_pressure", "queue_model_valid", "selected_by_scheduler",
    "selection_strategy", "signal_confidence", "ttft_near_best", "ttft_residual_samples",
    "ttft_residual_source", "ttft_signal_age_ms", "ttft_signal_valid", "ttft_stale_penalty_ms",
    "ttft_uncertainty_ms", "violation_reason",
)

# Per decision: the candidates, the choice and the fallback facts.
DECISION_KEEP = (
    "candidate_backend_ids", "decision_backend_matches_scheduler_choice", "decision_timestamp",
    "fallback_used", "prediction_guard_mode", "prediction_guard_selection_reason",
    "rejected_candidates", "request_id", "selected_backend", "snapshot_timestamp",
    "telemetry_provenance_class", "trace_index",
)

MOCK_KEEP = (
    "event", "status", "request_id", "backend_id", "stream", "output_unit",
    "first_content_elapsed_ms", "decode_start_elapsed_ms", "decode_wall_ms",
    "decode_sleep_sum_ms", "generation_done_elapsed_ms", "queue_end_elapsed_ms",
    "prefill_start_elapsed_ms", "prefill_end_elapsed_ms", "output_work_units",
    "queue_threshold", "queue_slope_ms", "max_queue_delay_ms",
    "batch_profile", "batch_threshold", "batch_slope", "batch_max_multiple",
)


def dumps(record: dict) -> str:
    """Compact separators keep the `{"msg":"request"}` / `{"event":...}` markers intact.

    The log parsers look for those exact substrings, so the rewritten lines must
    stay in the same shape as the lines they replace.
    """
    return json.dumps(record, ensure_ascii=False, separators=(",", ":"))


def compact_candidate(candidate: dict) -> dict:
    return {key: candidate[key] for key in CANDIDATE_KEEP if key in candidate}


def compact_decision(decision: dict) -> dict:
    result = {key: decision[key] for key in DECISION_KEEP if key in decision}
    candidates = decision.get("candidate_scores") or []
    selected = decision.get("selected_backend")
    compacted = []
    for candidate in candidates:
        if candidate.get("backend_id") == selected:
            compacted.append(compact_candidate(candidate))
        else:
            compacted.append({key: candidate.get(key) for key in
                              ("backend_id", "cost", "cost_unit", "selection_strategy",
                               "selected_by_scheduler", "conservative_ttft_ms",
                               "ttft_signal_age_ms", "ttft_signal_valid", "ttft_near_best")})
    result["candidate_scores"] = compacted
    return result


def compact_record(record: dict) -> dict:
    result = {}
    for key, value in record.items():
        if key == "route_decision_evidence":
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            result[key] = value
        elif key in GATEWAY_NESTED_KEEP and isinstance(value, dict):
            result[key] = value
    evidence = record.get("route_decision_evidence")
    if isinstance(evidence, list) and evidence:
        result["route_decision_evidence"] = [compact_decision(item) for item in evidence
                                             if isinstance(item, dict)]
    elif evidence is not None:
        result["route_decision_evidence"] = evidence
    return result


def compact_gateway_log(path: Path) -> dict:
    if not path.exists():
        return {"skipped": "missing"}
    before = path.stat().st_size
    lines, kept, other = [], 0, 0
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            record = None
            start = line.find("{")
            if start >= 0:
                try:
                    parsed = json.loads(line[start:])
                except json.JSONDecodeError:
                    parsed = None
                if isinstance(parsed, dict):
                    record = parsed
            if record is None or record.get("msg") != "request":
                other += 1
                lines.append(line.rstrip("\n"))
                continue
            lines.append(dumps(compact_record(record)))
            kept += 1
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    after = path.stat().st_size
    return {"file": path.name, "requests": kept, "other_lines": other,
            "bytes_before": before, "bytes_after": after}


def compact_mock_log(path: Path) -> dict:
    before = path.stat().st_size
    lines, kept = [], 0
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            record = None
            start = line.find("{")
            if start >= 0:
                try:
                    parsed = json.loads(line[start:])
                except json.JSONDecodeError:
                    parsed = None
                if isinstance(parsed, dict):
                    record = parsed
            if record is None or record.get("event") != "mock_request_stages":
                lines.append(line.rstrip("\n"))
                continue
            lines.append(dumps({key: record[key] for key in MOCK_KEEP if key in record}))
            kept += 1
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"file": path.name, "records": kept, "bytes_before": before, "bytes_after": path.stat().st_size}


def compact_folder(folder: Path) -> dict:
    result = {"gateway": compact_gateway_log(folder / "gateway.log"), "mocks": []}
    for path in sorted(folder.glob("mock-*.log")):
        result["mocks"].append(compact_mock_log(path))
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(compact_folder(args.folder.resolve()), ensure_ascii=False, indent=2))
