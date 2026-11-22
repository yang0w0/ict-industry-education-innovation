"""Recompute the full TS2 decode stages for the slowest C64 rerank attempts."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys


PROJECT = Path(__file__).resolve().parents[1]
ARCHIVE = PROJECT / "results/c64-reranker-four-ts2"
sys.path[:0] = [str(path) for path in (ARCHIVE, PROJECT / "candidate/reranker-cupti", PROJECT / "runner")]

import four_timestamp_report as ts


def replay():
    case = ARCHIVE / "latency-loop-ts2-capture"
    scope_bytes = (case / "scope.json").read_bytes()
    scope = json.loads(scope_bytes, object_pairs_hook=ts._unique_object)
    sealed = json.loads((ARCHIVE / "ts1-timestamps.safe.json").read_bytes())
    if not all(sealed["checks"].values()) or sha256(scope_bytes).hexdigest() != sealed["sha256"]["scope"]:
        raise ValueError("The original TS2 report or scope failed")
    server, server_errors, server_hash, server_size = ts.read_ledger(
        ARCHIVE / "ts1-server.jsonl", ts.SERVER_EVENTS, ts.CAP_SERVER)
    cuda, cuda_errors, cuda_hash, cuda_size = ts.read_ledger(
        ARCHIVE / "ts1-cupti.jsonl", ts.CUPTI_EVENTS, ts.CAP_CUPTI)
    if ((server_hash, cuda_hash) != (sealed["sha256"]["server"], sealed["sha256"]["cupti"])
            or not ts.server_trace_integrity(server, server_errors, server_size, scope, require_diagnostics=True)
            or not ts.cupti_trace_integrity(cuda, cuda_errors, cuda_size, scope, require_diagnostics=True)):
        raise ValueError("The original TS2 ledgers failed integrity checks")
    _, _, batches, _, unpaired = ts.server_index(server, scope, server_errors)
    if unpaired or server_errors or not ts.cuda_structure(cuda, batches, cuda_errors):
        raise ValueError("The TS2 decode and device structure is unbound")
    phase_ok, phases = ts.host_phase_index(cuda, batches, scope, Counter())
    if not phase_ok:
        raise ValueError("The original TS2 host phase ledger is unbound")
    split, gaps = ts.cuda_index(cuda, batches, scope, host_phases=phases)
    if any(gaps.get(key) for key in ("malformed_batch_wrapper", "malformed_api_interval", "malformed_kernel_interval",
                                    "unbound_kernel_rows")):
        raise ValueError("The TS2 decode or CUDA join is incomplete")

    attempts = sealed["requests"]
    expected = sealed["http"]["expected_actual_attempts"]
    if len(attempts) != expected or any(row.get("first_kernel_submitted_ns") is None for row in attempts):
        raise ValueError("The first-kernel submission population changed")
    rows = []
    for attempt in sorted(attempts, key=lambda row: row["http_elapsed_ns"], reverse=True):
        if attempt["http_elapsed_ns"] < 100_000_000:
            break
        ident = attempt["first_batch_id"]
        batch = batches[ident]
        measured = split[ident]
        first_host_phase = min(phases[ident], key=lambda item: item["start_ns"])
        rows.append({
            "lane": attempt["lane"], "ordinal": attempt["ordinal"], "http_ms": attempt["http_elapsed_ns"] / 1e6,
            "batch": ident, "batch_tokens": batch["tokens"],
            "body_to_enqueue_ms": attempt["body_to_enqueue_ns"] / 1e6,
            "enqueue_to_batch_ms": attempt["enqueue_to_first_batch_ns"] / 1e6,
            "first_host_phase": first_host_phase["phase"],
            "batch_to_first_host_phase_ms": (first_host_phase["start_ns"] - batch["start_ns"]) / 1e6,
            "batch_to_first_kernel_submission_ms": (attempt["first_kernel_submitted_ns"] - batch["start_ns"]) / 1e6,
            "first_kernel_submission_to_start_us": attempt["first_kernel_submitted_to_start_ns"] / 1e3,
            "decode_wall_ms": measured["wall_ns"] / 1e6,
            "thread_cpu_ms": measured["thread_cpu_ns"] / 1e6,
            "unclassified_thread_cpu_ms": measured["unclassified_thread_cpu_ns"] / 1e6,
            "host_phases": measured["host_phases_observed"], "host_and_cuda_union": measured["cuda_and_host_union"],
            "cuda_launch": measured["cuda_launch_api_observed"], "cuda_sync": measured["cuda_sync_observed"],
        })
    return {
        "schema": "routecache.reranker-ts2.own-decode-tail.v1", "formal_acceptance": False,
        "source_sha256": sealed["sha256"], "http": sealed["http"]["http_ms_observed"],
        "coverage": sealed["coverage"],
        "batch_to_first_kernel_submission_ms": ts.describe([
            (row["first_kernel_submitted_ns"] - row["batch_start_ns"]) / 1e6 for row in attempts], expected),
        "attempts_at_or_above_100ms": rows,
        "observed_blocking_batches": len(sealed["blocking_batches"]),
        "longest_observed_blocking_batch_ms": max((row["end_ns"] - row["start_ns"]) / 1e6
                                                 for row in sealed["blocking_batches"].values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = replay()
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(result, out, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
