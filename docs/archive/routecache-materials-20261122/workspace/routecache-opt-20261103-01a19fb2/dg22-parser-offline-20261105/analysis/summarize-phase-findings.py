"""Compact offline focus tables and observed Mock boundary residuals."""
from collections import Counter
import argparse
import csv
import gzip
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("_phase_summary_helpers", HERE/"extract_phase_pairs.py")
core = importlib.util.module_from_spec(spec); spec.loader.exec_module(core)


def csv_gz(files, path):
    with gzip.open(files.track(path), "rt", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main-results", type=Path, required=True)
    parser.add_argument("--context-results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source, context, output = args.main_results.resolve(), args.context_results.resolve(), args.output.resolve()
    if output.exists() or any(not p.is_relative_to(HERE) for p in (source, context, output)):
        raise ValueError("Fresh derived output under analysis required")
    output.mkdir()
    files = core.Files(output, 2*1024**2)
    files.track(Path(__file__)); files.track(HERE/"extract_phase_pairs.py")
    summary = files.read(source/"SUMMARY.json")
    repeat = files.read(context/"repeat-direction-summary.json")
    selected = []
    for _, cell in files.lines(source/"group-statistics.jsonl.gz"):
        if cell["tail_subset"] != "ALL":
            continue
        group, node, phase = cell["comparison_group"], cell["node_direction"], cell["phase_stratum"]
        wanted = ((group == "ALL" and node == "ALL" and phase in ("ALL", "FIT_FIT", "CAL_CAL", "PHASE_TRANSITION", "ONE_SIDE_FITCAL"))
                  or (group in ("BOTH_MISS_SAME_NODE", "BOTH_MISS_SWITCH_NODE") and node != "ALL" and phase in ("ALL", "FIT_FIT", "CAL_CAL", "PHASE_TRANSITION"))
                  or (group == "LOST_HIT" and phase in ("ALL", "ONE_SIDE_FITCAL")))
        if not wanted:
            continue
        row = {"pair": cell["pair"], "group": group, "node_direction": node, "phase_stratum": phase, "requests": cell["requests"]}
        for metric in core.DELTA_METRICS:
            delta = cell["metrics"][metric]["P_minus_O"]
            for key in ("count", "missing_count", "mean", "median", "p95", "positive_count", "negative_count", "zero_count", "positive_fraction", "negative_fraction"):
                row["paired_delta_"+metric+"_"+key] = delta[key]
        # LOST_HIT has no O backend spans: retain P absolute coverage, never fill O=0.
        for side in ("O", "P"):
            for metric in ("gateway_pre_Do_ms", "backend_queue_wall_ms", "backend_prefill_wall_ms", "backend_after_prefill_to_first_content_ms"):
                value = cell["metrics"][metric][side]
                row[side+"_"+metric+"_observed"] = value["count"]
                row[side+"_"+metric+"_mean"] = value["mean"]
        selected.append(row)
    files.rows("focused-full-population-phase-statistics.csv.gz", selected)
    raw = csv_gz(files, source/"all-8738-request-phases.csv.gz")
    residuals, differences = [], []
    for row in raw:
        if row["actual_Do_calls"] != "1":
            continue
        take = lambda key: core.number(row[key])
        q_start, q_end = take("backend_queue_start_elapsed_ms"), take("backend_queue_end_elapsed_ms")
        p_start, p_end = take("backend_prefill_start_elapsed_ms"), take("backend_prefill_end_elapsed_ms")
        q_wall, p_wall = take("backend_queue_wall_ms"), take("backend_prefill_wall_ms")
        missing = [value is None for value in (q_start, q_end, p_start, p_end, q_wall, p_wall)]
        if any(missing):
            continue
        pieces = {"pre_queue_start_elapsed_ms": q_start,
                  "queue_end_minus_start_minus_queue_wall_ms": q_end-q_start-q_wall,
                  "prefill_start_minus_queue_end_ms": p_start-q_end,
                  "prefill_end_minus_start_minus_prefill_wall_ms": p_end-p_start-p_wall}
        measured = take("backend_three_segment_closure_residual_ms")
        closure = measured-sum(pieces.values())
        residuals.append({"arm": int(row["arm"]), "input_id": row["input_id"], "response_request_id": row["response_request_id"],
            "actual_backend_id": row["actual_backend_id"], "recorded_guard_phase": None if row["guard_phase"] == "null" else row["guard_phase"],
            **pieces, "original_three_segment_residual_ms": measured,
            "boundary_components_reconciliation_residual_ms": closure,
            "semantic_overlap_do_start_minus_adapter_dispatch_ms": core.minus(core.ms(take("semantic_overlap_do_start_elapsed_ns")), take("gateway_pre_Do_ms"))})
        assert abs(closure) < .000001
        if row["semantic_overlap_do_start_elapsed_ns"] != "null":
            difference = pieces.copy()
            value = residuals[-1]["semantic_overlap_do_start_minus_adapter_dispatch_ms"]
            if value is not None and abs(value) > .001:
                differences.append({"arm": int(row["arm"]), "input_id": row["input_id"], "response_request_id": row["response_request_id"], "difference_ms": value})
    files.rows("all-6236-Mock-boundary-residuals.csv.gz", residuals)
    boundary = {str(i): {"origins": sum(r["arm"] == i for r in residuals),
        "components": {key: core.statistics(r[key] for r in residuals if r["arm"] == i) for key in (
            "pre_queue_start_elapsed_ms", "queue_end_minus_start_minus_queue_wall_ms", "prefill_start_minus_queue_end_ms",
            "prefill_end_minus_start_minus_prefill_wall_ms", "original_three_segment_residual_ms", "boundary_components_reconciliation_residual_ms")}}
        for i in (1, 2, 3, 4)}
    files.write("Mock-boundary-accounting.json", {"arms": boundary, "Do_start_vs_adapter_dispatch_differences": differences,
        "scope": "Same Mock elapsed clock only. Separate queue/prefill wall measurements and inter-probe boundary offsets explain the three-span residual algebraically. These offsets are observed timing gaps/measurement boundaries; no new queue, network or fitting overhead is claimed.",
        "gateway_boundary_scope": "All gateway full first-body/firstflush chains close; the two separately observed Do-return vs phase-interval boundary differences remain diagnostic, not protocol failures."})
    contexts = csv_gz(files, context/"all-8738-prefix-amplification.csv.gz")
    context_values = {}
    for i in (1, 2, 3, 4):
        part = [r for r in contexts if int(r["arm"]) == i]
        context_values[str(i)] = {key: core.statistics(core.number(r[key]) for r in part)
            for key in ("prefix_hit_tokens", "prefix_saving_tokens", "service_curve_amplification")}
    files.write("compact-findings.json", {"primary_pairs": summary["pairs"], "repeat_direction": repeat["strata"],
        "raw_prefix_amplification_distributions": context_values,
        "findings": ["All4139 common inputs and their non-tail controls retained; primary common O-P99 line is descriptive only.",
          "Both-MISS switched-node directions remain separate: fit-fit/cal-cal a->b deltas all positive; b->a deltas all negative in both ordered pairs.",
          "Same-node repeated-input signs do not show a stable universal slowdown; pre-Do means reverse between pairs in both repeated fit/cal intersections.",
          "LOST_HIT exposes no O backend/guard intervals: O remains null and only P absolute origin spans are observed. No invented O=0 deltas.",
          "Guard phase/reason/redirect and node cell counters are observational; submitted is not an accepted sample count.",
          "Prefix/saving/amplification/exposure retained from raw logs; no unobserved state or causal fitting cost inferred."],
        "no_causal_or_significance_claim": True, "new_requests": 0})
    files.write("evidence-sha256.json", files.manifest)
    print(json.dumps({"output": str(output), "encoded_bytes": files.spent, "focused_cells": len(selected), "Mock_origins": len(residuals), "Do_start_boundary_differences": len(differences)}))


if __name__ == "__main__":
    main()
