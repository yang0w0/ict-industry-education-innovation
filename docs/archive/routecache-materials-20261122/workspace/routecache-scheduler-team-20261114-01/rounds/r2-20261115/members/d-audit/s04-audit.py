"""File-only C128 wire/origin audit; no subprocess, socket or old-report imports."""

import json
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

from mechanism_controller_v2 import wire_target


def rows(path):
    with Path(path).open(encoding="utf-8-sig") as stream:
        for line in stream:
            yield json.loads(line)


def nearest(values, numerator, denominator=100):
    values = sorted(values)
    return values[(len(values) * numerator + denominator - 1) // denominator - 1]


def compare(rr, candidate):
    r99, c99 = (Fraction(x["p99_ns"], 1000000) if "p99_ns" in x else Fraction(str(x["p99_ms"])) for x in (rr, candidate))
    r50, c50 = (Fraction(x["p50_ns"], 1000000) if "p50_ns" in x else Fraction(str(x["p50_ms"])) for x in (rr, candidate))
    return {"p99_improvement_percent": float(100 * (r99 - c99) / r99),
            "p99_30pct_pass": 10 * c99 <= 7 * r99, "p50_pass": c50 <= r50,
            "joint_pass": 10 * c99 <= 7 * r99 and c50 <= r50,
            "stable_acceptance": "NOT_ESTABLISHED_ONE_PAIR_PER_CANDIDATE", "FINAL": "NOT_RUN"}


def stream_facts(raw):
    times, text, usage, stop, done, diagnostics = [], [], [], 0, 0, 0
    diagnostic = None
    for response in raw.get("responses", []):
        for packet in response.get("packets", []):
            value = packet["value"]
            if value == "[DONE]":
                done += 1
                continue
            if done:
                raise ValueError("packet_after_DONE")
            value = json.loads(value)
            if "error" in value:
                raise ValueError("wire_error")
            if "mock_diagnostic" in value:
                diagnostics += 1
                diagnostic = value["mock_diagnostic"]
            if "usage" in value:
                usage.append(value["usage"]["completion_tokens"])
            for choice in value.get("choices", []):
                if choice.get("index", 0) != 0:
                    raise ValueError("choice_index")
                content = choice.get("delta", {}).get("content")
                if isinstance(content, str) and content:
                    if stop:
                        raise ValueError("content_after_stop")
                    text.append(content)
                    times.append(response["perf_ns"])
                if choice.get("finish_reason") is not None:
                    if choice["finish_reason"] != "stop":
                        raise ValueError("finish_reason")
                    stop += 1
    if done != 1 or stop != 1 or usage != [128] or not text or diagnostics != 1:
        raise ValueError("incomplete_output128_or_missing_ON_diagnostic")
    target = wire_target({"diagnostic": diagnostic, "diagnostic_events": diagnostics, "parse_errors": [], "done": done, "stop": stop, "units": usage[0], "content_events": len(times)}, True)
    if not target["valid"]:
        raise ValueError("invalid_ON_measured_work_unit_target")
    return {"wire_target": target, "ttft_ns": times[0] - raw["start_perf_ns"], "ttft_ms": (times[0] - raw["start_perf_ns"]) / 1e6,
            "tpot_work_unit_ms": (times[-1] - times[0]) / 1e6 / 127,
            "block_interval_ms": (times[-1] - times[0]) / 1e6 / (len(times) - 1) if len(times) > 1 else None,
            "content_events": len(times), "content": "".join(text)}


def verify_echo_ttft(facts, payload, native_ttft_ms):
    marker = "针对「" + payload["messages"][0]["content"][:40] + "」的回答："
    if marker not in facts["content"]:
        raise ValueError("frozen_prompt_Mock_echo_mismatch")
    difference = abs(Fraction(facts["ttft_ns"], 1000000) - Fraction(str(native_ttft_ms)))
    if difference > Fraction(1, 20):
        raise ValueError("raw_first_content_vs_native_TTFT_over0.05ms")
    return float(difference)


def interval_diagnostic(events):
    active = peak = 0
    previous = None
    overlaps = []
    for stamp, change in sorted(events):
        if previous is not None and active > 128 and stamp > previous:
            overlaps.append({"start_ns": previous, "end_ns": stamp, "active_n": active, "duration_ns": stamp - previous})
        active += change
        peak = max(peak, active)
        previous = stamp
    return {"peak": peak, "active_at_end": active, "over128_segments": overlaps,
            "over128_total_ns": sum(x["duration_ns"] for x in overlaps)}


def audit_arm(folder, inputs, labels, prime_receipts):
    """Every row retained; errors disqualify before the next arm starts."""
    folder = Path(folder)
    native = list(rows(folder / "aiperf/profile_export.jsonl"))
    raw = list(rows(folder / "aiperf/profile_export_raw.jsonl"))
    export = json.loads((folder / "aiperf/profile_export_aiperf.json").read_text(encoding="utf-8-sig"))
    issues, records, by_client, origins = [], [], {}, defaultdict(list)
    if export.get("is_complete") is not True or not 128 <= len(raw) <= 65536 or len(native) != len(raw):
        issues.append("export_complete_or_row_count")
    if export.get("aiperf_version") != "0.13.0" or export.get("was_cancelled") is not False or export.get("error_summary") != [] or export.get("request_error_rate", {}).get("avg") != 0 or export.get("completed_request_count", {}).get("avg") != len(raw) or export.get("request_count", {}).get("avg") != len(raw):
        issues.append("native_version_cancellation_error_or_count")
    for row in native:
        client = row.get("metadata", {}).get("x_request_id")
        if not client or client in by_client:
            issues.append("duplicate_or_missing_native_client_RID")
        by_client[client] = row
    for path in sorted(folder.glob("mock-*.log")):
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            brace = line.find("{")
            if brace < 0:
                continue
            value = json.loads(line[brace:])
            if value.get("event") == "mock_request_stages":
                origins[value["request_id"]].append(value)
    expected = {item["session_id"]: (i, item["payload"]) for i, item in enumerate(inputs)}
    sequences, actual_rids, clients, intervals = [], set(), set(), []
    wire_intervals = []
    # Intake every raw row before protocol filtering; bad/empty rows still fail.
    for index, wire in enumerate(raw):
        for kind, target in (("raw_IO", wire_intervals), ("metadata_epoch", intervals)):
            try:
                if kind == "raw_IO":
                    start, end = wire["start_perf_ns"], max(x["perf_ns"] for x in wire["responses"])
                else:
                    start, end = wire["metadata"]["request_start_ns"], wire["metadata"]["request_end_ns"]
                if type(start) is not int or type(end) is not int or end <= start:
                    raise ValueError("invalid_interval")
                target += [(start, 1), (end, -1)]
            except (KeyError, ValueError, TypeError):
                issues.append(kind + "_interval_row:" + str(index))
    for index, wire in enumerate(raw):
        record = {"raw_index": index, "state": "FAILED", "issues": []}
        records.append(record)
        try:
            metadata = wire["metadata"]
            client, session = metadata["x_request_id"], metadata["conversation_id"]
            measured = by_client[client]
            for row in (wire, measured):
                meta = row["metadata"]
                if row.get("error") or meta.get("was_cancelled") or meta.get("context_overflow_skip") or meta.get("benchmark_phase") != "profiling" or meta["conversation_id"] != session:
                    raise ValueError("error_cancel_skip_phase_or_join")
            if client in clients:
                raise ValueError("duplicate_raw_client_RID")
            clients.add(client)
            sequence, payload = expected[session]
            record.update(client_RID=client, session_id=session, sequence=sequence, cohort=labels[sequence]["cohort"])
            sequences.append(sequence)
            if wire.get("status") != 200 or wire.get("payload") != payload:
                raise ValueError("HTTP_or_frozen_payload")
            trace = measured["trace_data"]
            headers = {k.lower(): v for k, v in trace["response_headers"].items()}
            rid, backend = headers["x-request-id"], headers["x-backend-id"]
            record.update(actual_RID=rid, backend=backend)
            if rid in actual_rids or trace.get("response_status_code") != 200 or headers.get("x-cache-status") != "DISABLED" or headers.get("x-cache-layer", "").upper() in ("L1", "L2", "L3") or not headers.get("x-mock-stage-timing"):
                raise ValueError("RID_HTTP_cache_or_diagnostic_header")
            actual_rids.add(rid)
            stages = origins.get(rid, [])
            if len(stages) != 1:
                raise ValueError("one_origin_not_proved")
            origin = stages[0]
            if origin.get("status") != "completed" or origin.get("backend_id") != backend or origin.get("output_work_units") != 128 or origin.get("output_unit") != "mock_output_work_unit" or origin.get("batch_profile") != "legacy":
                raise ValueError("origin_completion_assignment_units_or_profile")
            facts = stream_facts(wire)
            if abs(facts["wire_target"]["DMS"] - origin["decode_wall_ms"] / 128) > 1e-9:
                raise ValueError("ON_wire_target_origin_D_N_mismatch")
            if not facts["content"].startswith("[mock:" + backend + "]"):
                raise ValueError("response_backend_marker")
            ttft_difference = verify_echo_ttft(facts, payload, measured["metrics"]["time_to_first_token"]["value"])
            facts.pop("content")
            if facts["ttft_ms"] <= 0 or origin.get("decode_wall_ms", 0) <= 0:
                raise ValueError("invalid_measured_window")
            start, end = metadata["request_start_ns"], metadata["request_end_ns"]
            if end <= start:
                raise ValueError("request_interval")
            record.update(state="COMPLETE", **facts, origin=origin,
                          raw_vs_native_TTFT_abs_difference_ms=ttft_difference,
                          origin_decode_D_over_N_ms=origin["decode_wall_ms"] / 128,
                          native_TPOT_ms=measured["metrics"]["inter_token_latency"]["value"],
                          native_TTFT_ms=measured["metrics"]["time_to_first_token"]["value"])
        except (KeyError, ValueError, TypeError, IndexError) as error:
            record["issues"].append(type(error).__name__ + ":" + str(error))
            issues.append("raw_row:" + str(index))
    if sorted(sequences) != list(range(len(raw))) or clients != set(by_client):
        issues.append("full_natural_prefix_or_raw_native_bijection")
    prime_ids = [p.get("headers", {}).get("x-request-id") for p in prime_receipts]
    if len(prime_ids) != 4 or len(set(prime_ids)) != 4 or set(prime_ids) & actual_rids or set(origins) != actual_rids | set(prime_ids) or any(len(x) != 1 for x in origins.values()):
        issues.append("extra_missing_duplicate_origins_or_prime_count")
    if any(row.get("status") != "completed" or row.get("output_work_units") != 128 for group in origins.values() for row in group):
        issues.append("origin_or_prime_not_completed128")
    wire_concurrency = interval_diagnostic(wire_intervals)
    metadata_concurrency = interval_diagnostic(intervals)
    peak = wire_concurrency["peak"]
    if peak != 128 or wire_concurrency["active_at_end"] or len(wire_intervals) != 2 * len(raw):
        issues.append("actual_C128_not_proved")
    complete = [r for r in records if r["state"] == "COMPLETE"]
    summary = {"status": "PASS_PROTOCOL_ONLY" if not issues else "FAIL_OR_UNKNOWN", "issues": issues,
               "raw_n": len(raw), "native_n": len(native), "complete_n": len(complete), "actual_peak_C": peak,
               "actual_C_definition": "original_analyze.py_raw_IO[start_perf_ns,max(response.perf_ns))_all_raw_rows",
               "raw_IO_interval_rows": len(wire_intervals) // 2, "raw_IO_concurrency": wire_concurrency,
               "metadata_epoch_concurrency_diagnostic_only": metadata_concurrency,
               "semantic_ground_truth": "NOT_ESTABLISHED_BY_MOCK_PROTOCOL_SHAPE",
               "gateway_exact_Do_calls": "UNKNOWN_NOT_EXPOSED_WITH_ORIGINAL_LOGGING_OFF",
               "SF": "cache_disabled_and_exactly_one_observed_origin_per_actual_RID",
               "native_export_request_throughput": export.get("request_throughput"),
               "native_export_benchmark_duration": export.get("benchmark_duration"), "N60_RPS": len(raw) / 60}
    if complete:
        values = [r["ttft_ms"] for r in complete]
        ns = [r["ttft_ns"] for r in complete]
        blocks = [r["block_interval_ms"] for r in complete if r["block_interval_ms"] is not None]
        starts = [x[0] for x in intervals if x[1] == 1]
        ends = [x[0] for x in intervals if x[1] == -1]
        summary.update(p50_ms=nearest(values, 50), p99_ms=nearest(values, 99), p50_ns=nearest(ns, 50), p99_ns=nearest(ns, 99),
                       receive_span_RPS=len(raw) / ((max(ends) - min(starts)) / 1e9),
                       TPOT_work_unit_mean_ms=sum(r["tpot_work_unit_ms"] for r in complete) / len(complete),
                       origin_decode_D_over_N_mean_ms=sum(r["origin_decode_D_over_N_ms"] for r in complete) / len(complete),
                       native_TPOT_mean_ms=sum(r["native_TPOT_ms"] for r in complete) / len(complete),
                       block_interval_mean_ms=sum(blocks) / len(blocks) if blocks else None,
                       backend_assignment=dict(Counter(r["backend"] for r in complete)))
    return {"summary": summary, "records": records}
