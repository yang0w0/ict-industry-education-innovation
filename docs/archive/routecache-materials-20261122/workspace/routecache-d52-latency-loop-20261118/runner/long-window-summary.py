"""Aggregate a private native D or G arm without exporting request-level data."""

from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from statistics import mean


SECOND = 1_000_000_000
MINUTE = 60 * SECOND
REUSED = {"HIT", "MERGED"}
EXACT_LAYERS = ("L1", "L2")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def jsonlines(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def numeric(value):
    return type(value) in (int, float) and math.isfinite(value)


def distribution(values):
    values = sorted(value for value in values if numeric(value))
    if not values:
        return {"n": 0, "mean": None, "p99": None, "min": None, "max": None}
    position = (len(values) - 1) * 99 / 100
    low, high = math.floor(position), math.ceil(position)
    p99 = values[low] + (values[high] - values[low]) * (position - low)
    return {"n": len(values), "mean": mean(values), "p99": p99,
            "min": values[0], "max": values[-1]}


def slice_metrics(rows):
    successful = [row for row in rows if row.get("ok") is True]
    generation = [row for row in successful if row.get("cache_status") not in REUSED]
    reused = [row for row in successful if row.get("cache_status") in REUSED]
    reuse_quality = Counter(row.get("oracle_ok") for row in reused)
    oracle = Counter(row.get("oracle_ok") for row in successful)
    ttft = distribution(row.get("ttft_ms") for row in successful)
    tpot = distribution(row.get("delivery_tpot_ms") for row in generation)
    new_misuse = [row for row in rows if row.get("kind") == "new"
                  and row.get("cache_status") in REUSED]
    return {
        "requests": len(rows), "successful": len(successful),
        "failed": len(rows) - len(successful),
        "semantic_requests": sum(row.get("kind") == "semantic" for row in rows),
        "new_requests": sum(row.get("kind") == "new" for row in rows),
        "unknown_kind": sum(row.get("kind") not in {"semantic", "new"} for row in rows),
        "semantic_hits": sum(row.get("kind") == "semantic" and row.get("cache_status") == "HIT"
                             for row in successful),
        "semantic_l3_hits": sum(row.get("kind") == "semantic" and row.get("cache_status") == "HIT"
                                and row.get("cache_layer") == "L3" for row in successful),
        "ttft_ms": ttft, "ttft_missing": len(successful) - ttft["n"],
        "origin_delivery_tpot_ms": tpot, "origin_successful": len(generation),
        "origin_tpot_missing": len(generation) - tpot["n"],
        "truncated": sum(row.get("truncated") is True for row in rows),
        "measurement_error_requests": sum(bool(row.get("measurement_errors")) for row in rows),
        "oracle": {"correct": oracle[True], "wrong": oracle[False], "unmeasured": oracle[None]},
        "reuse_quality": {
            "reused": len(reused),
            "hits": sum(row.get("cache_status") == "HIT" for row in reused),
            "merged": sum(row.get("cache_status") == "MERGED" for row in reused),
            "correct": reuse_quality[True], "wrong": reuse_quality[False],
            "unmeasured": reuse_quality[None],
            "new_reused": sum(row.get("ok") is True for row in new_misuse),
            "new_reused_including_failed": len(new_misuse),
        },
    }


def span(rows, expected_seconds):
    starts, ends, points = [], [], []
    terminal_times_missing = invalid_intervals = zero_intervals = 0
    for row in rows:
        start, end = row.get("start_ns"), row.get("end_ns")
        if type(start) is int and start > 0:
            starts.append(start)
        else:
            start = None
        if type(end) is int and end > 0:
            ends.append(end)
        else:
            terminal_times_missing += 1
            end = None
        if start is not None and end is not None:
            if end > start:
                points.extend(((start, 1), (end, -1)))
            elif end == start:
                zero_intervals += 1
            else:
                invalid_intervals += 1
    first = min(starts, default=None)
    last_issue = max(starts, default=None)
    last_terminal = max(ends, default=None)
    active = peak = 0
    for _, delta in sorted(points):
        active += delta
        peak = max(peak, active)
    elapsed = (last_terminal - first) / SECOND if first is not None and last_terminal is not None else None
    actual_issue = (last_issue - first) / SECOND if first is not None else None
    actual_drain = ((last_terminal - last_issue) / SECOND
                    if last_issue is not None and last_terminal is not None else None)
    rps_clock_complete = bool(rows) and len(rows) == len(starts) == len(ends) and invalid_intervals == 0
    return first, {
        "expected_issue_seconds": expected_seconds,
        "issue_last_minus_first_seconds": actual_issue,
        "last_terminal_minus_last_issue_seconds": actual_drain,
        "last_terminal_minus_first_issue_seconds": elapsed,
        "terminal_after_nominal_issue_window_seconds": (max(0, elapsed - expected_seconds)
                                                         if elapsed is not None else None),
        "success_rps_including_drain": (sum(row.get("ok") is True for row in rows) / elapsed
                                        if rps_clock_complete and elapsed is not None and elapsed > 0 else None),
        "including_drain_rps_clock_complete": rps_clock_complete,
        "peak_client_concurrency": peak if points else None,
        "missing_issue_times": len(rows) - len(starts),
        "missing_terminal_times": terminal_times_missing,
        "zero_intervals": zero_intervals, "reversed_intervals": invalid_intervals,
        "failure_terminal_recovered_from_http_trace": sum(
            row.get("terminal_time_source") == "native_http_trace" for row in rows),
    }


def payload_hash(row):
    value = row.get("payload_sha256")
    if isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value):
        return value
    return None


def cache_hit_gaps(pairs, ttl_seconds):
    issue_gaps = []
    terminal_gaps = []
    terminal_after_repeat = 0
    prior_answer_matches = prior_answer_comparisons = 0
    for prior, current in pairs:
        start = current.get("start_ns")
        prior_start = prior.get("start_ns")
        prior_end = prior.get("end_ns")
        if type(start) is int and type(prior_start) is int and start >= prior_start > 0:
            issue_gaps.append((start - prior_start) / SECOND)
        if type(start) is int and type(prior_end) is int and min(start, prior_end) > 0:
            if start >= prior_end:
                terminal_gaps.append((start - prior_end) / SECOND)
            else:
                terminal_after_repeat += 1
        if prior.get("ok") is True and prior.get("answer_sha256") and current.get("answer_sha256"):
            prior_answer_comparisons += 1
            prior_answer_matches += prior["answer_sha256"] == current["answer_sha256"]
    return {"requests": len(pairs), "new": sum(row.get("kind") == "new" for _, row in pairs),
            "semantic": sum(row.get("kind") == "semantic" for _, row in pairs),
            "oracle_correct": sum(row.get("oracle_ok") is True for _, row in pairs),
            "oracle_wrong": sum(row.get("oracle_ok") is False for _, row in pairs),
            "oracle_unmeasured": sum(row.get("oracle_ok") is None for _, row in pairs),
            "prior_successful_answer_hash_comparisons": prior_answer_comparisons,
            "prior_successful_answer_hash_matches": prior_answer_matches,
            "prior_issue_to_repeat_issue_seconds": distribution(issue_gaps),
            "prior_terminal_to_repeat_issue_seconds": distribution(terminal_gaps),
            "prior_terminal_after_repeat_issue": terminal_after_repeat,
            "configured_ttl_seconds": ttl_seconds,
            "terminal_gap_observations_over_configured_ttl": (sum(gap > ttl_seconds for gap in terminal_gaps)
                                                               if ttl_seconds is not None else None)}


def dataset_order(rows, input_labels, cache_ttl_seconds=None):
    label_rows = list(jsonlines(input_labels)) if input_labels.is_file() else []
    label_hashes = [payload_hash(label) for label in label_rows]
    labels_valid = (bool(label_rows) and None not in label_hashes
                    and len(set(label_hashes)) == len(label_hashes)
                    and all(label.get("index") == index for index, label in enumerate(label_rows)))
    session_counts = Counter(row.get("session_num") for row in rows
                             if type(row.get("session_num")) is int and row["session_num"] >= 0)
    ordered = sorted((row for row in rows if type(row.get("session_num")) is int
                      and session_counts[row["session_num"]] == 1), key=lambda row: row["session_num"])
    duplicate_sessions = sum(count for count in session_counts.values() if count > 1)
    input_size = len(label_rows)
    missing_hashes = sum(payload_hash(row) is None for row in rows)
    seen = set()
    first_seen, repeated, first_traversal, wrapped = [], [], [], []
    mismatched = unverified_order = 0
    cycles = Counter()
    verified_by_session = {}
    replay_pairs = []
    for row in ordered:
        value = payload_hash(row)
        if value is None:
            unverified_order += 1
            continue
        (repeated if value in seen else first_seen).append(row)
        seen.add(value)
        if not labels_valid:
            unverified_order += 1
            continue
        cycle, slot = divmod(row["session_num"], input_size)
        if value != label_hashes[slot]:
            mismatched += 1
            continue
        session = row["session_num"]
        verified_by_session[session] = row
        if cycle and session - input_size in verified_by_session:
            replay_pairs.append((verified_by_session[session - input_size], row))
        cycles[cycle] += 1
        (wrapped if cycle else first_traversal).append(row)
    gaps = max(session_counts, default=-1) + 1 - len(session_counts)
    first_pass_misuse = [row for row in first_traversal if row.get("kind") == "new"
                         and row.get("cache_status") in REUSED]
    successful_replays = [pair for pair in replay_pairs if pair[1].get("ok") is True]
    exact_repeat_hits = [pair for pair in successful_replays if pair[1].get("cache_status") == "HIT"
                         and pair[1].get("cache_layer") in EXACT_LAYERS]
    ttl = cache_ttl_seconds or {}
    attribution = {
        "first_pass_new_requests": sum(row.get("kind") == "new" for row in first_traversal),
        "first_pass_new_misuse": sum(row.get("ok") is True for row in first_pass_misuse),
        "first_pass_new_misuse_including_failed": len(first_pass_misuse),
        "first_pass_new_misuse_hit": sum(row.get("ok") is True and row.get("cache_status") == "HIT"
                                        for row in first_pass_misuse),
        "first_pass_new_misuse_merged": sum(row.get("ok") is True and row.get("cache_status") == "MERGED"
                                           for row in first_pass_misuse),
        "verified_previous_cycle_same_payload": len(replay_pairs),
        "verified_previous_cycle_same_payload_successful": len(successful_replays),
        "wrapped_without_previous_cycle_match": len(wrapped) - len(replay_pairs),
        "exact_l1_l2_hits": len(exact_repeat_hits),
        "semantic_l3_hits": sum(row.get("cache_status") == "HIT" and row.get("cache_layer") == "L3"
                                 for _, row in successful_replays),
        "other_hit_layer": sum(row.get("cache_status") == "HIT" and row.get("cache_layer") not in {"L1", "L2", "L3"}
                               for _, row in successful_replays),
        "merged": sum(row.get("cache_status") == "MERGED" for _, row in successful_replays),
        "origin": sum(row.get("cache_status") not in REUSED for _, row in successful_replays),
        "exact_repeat_hits_by_layer": {
            layer: cache_hit_gaps([pair for pair in exact_repeat_hits if pair[1]["cache_layer"] == layer], ttl.get(layer))
            for layer in EXACT_LAYERS},
        "ttl_gap_basis": "previous-cycle observed response terminal to repeat issue. Cache insertion, promotion and expiry timestamps are unavailable.",
    }
    def offset(population, field, select):
        stamps = [r[field] for r in population if type(r.get(field)) is int and r[field] > 0]
        first = min((r["start_ns"] for r in rows
                     if type(r.get("start_ns")) is int and r["start_ns"] > 0), default=None)
        return (select(stamps) - first) / SECOND if first is not None and stamps else None

    return {
        "label_rows": input_size, "label_sequence_valid": labels_valid,
        "missing_payload_hashes": missing_hashes, "missing_or_invalid_sessions": len(rows) - sum(session_counts.values()),
        "ambiguous_session_rows": duplicate_sessions, "zero_based_session_gaps": gaps,
        "unique_observed_payloads_in_unambiguous_session_order": len(seen),
        "payload_session_slot_mismatches": mismatched, "unverified_payload_session_slot_rows": unverified_order,
        "sequence_verified": (bool(rows) and labels_valid and not gaps and len(ordered) == len(rows)
                              and mismatched == 0 and unverified_order == 0),
        "first_traversal_complete": labels_valid and cycles[0] == input_size,
        "first_traversal_last_issue_offset_seconds": offset(first_traversal, "start_ns", max),
        "first_traversal_last_terminal_offset_seconds": offset(first_traversal, "end_ns", max),
        "first_wrap_issue_offset_seconds": offset(wrapped, "start_ns", min),
        "verified_cycle_counts": [{"cycle_index": cycle, "requests": count} for cycle, count in sorted(cycles.items())
                                  if count],
        "first_traversal": slice_metrics(first_traversal), "wrapped_traversal": slice_metrics(wrapped),
        "first_observed_payloads": slice_metrics(first_seen), "repeated_payloads": slice_metrics(repeated),
        "reuse_attribution": attribution,
    }


GPU_FIELDS = ("utilization.gpu", "utilization.memory", "memory.used", "memory.free",
              "temperature.gpu", "power.draw", "clocks.sm", "clocks.mem")


def resource_summary(rows):
    devices = defaultdict(lambda: defaultdict(list))
    for row in rows:
        for gpu in row.get("gpus") or []:
            index = str(gpu.get("index", ""))
            if not index.isdecimal():
                continue
            for field in GPU_FIELDS:
                try:
                    devices[int(index)][field].append(float(gpu[field]))
                except (KeyError, TypeError, ValueError):
                    continue
    return {"samples": len(rows),
            "sampling_error_samples": sum(bool(row.get("sampling_error") or row.get("sampling_errors"))
                                          for row in rows),
            "host": {key: distribution(row.get(key) for row in rows)
                     for key in ("cpu_cores", "memory_bytes", "collection_seconds")},
            "gpus_by_nvidia_index": {str(index): {field: distribution(values) for field, values in stats.items()}
                                     for index, stats in sorted(devices.items())}}


def resource_drift(minutes):
    observed = defaultdict(list)
    for minute in minutes:
        if minute["after_nominal_window"]:
            continue
        resources = minute["resources"]
        for field, stats in resources["host"].items():
            if stats["n"]:
                observed[("host", field)].append((minute["minute"], stats["mean"]))
        for index, fields in resources["gpus_by_nvidia_index"].items():
            for field, stats in fields.items():
                if stats["n"]:
                    observed[(index, field)].append((minute["minute"], stats["mean"]))
    drift = {"host": {}, "gpus_by_nvidia_index": {}}
    for (source, field), stats in observed.items():
        if len(stats) < 2:
            continue
        first, last = stats[0], stats[-1]
        group = drift["host"] if source == "host" else drift["gpus_by_nvidia_index"].setdefault(source, {})
        group[field] = {"first_sampled_minute": first[0], "last_sampled_minute": last[0],
                        "first_mean": first[1], "last_mean": last[1], "last_minus_first_mean": last[1] - first[1]}
    return drift


def matches(observed, archive):
    if numeric(observed) and numeric(archive):
        return math.isclose(observed, archive, rel_tol=1e-12, abs_tol=1e-10)
    return None if observed is None and archive is None else False


def duration_evidence(case, native, timing, requests):
    command_path = case / "native" / "command.json"
    result_path = case / "native-result.json"
    command = (read(command_path).get("resolved") or {}) if command_path.is_file() else {}
    result = read(result_path) if result_path.is_file() else {}
    phases = (native.get("input_config") or {}).get("phases") or []
    phase = phases[0] if len(phases) == 1 else {}
    cap = command.get("requests")
    cap_reached = requests >= cap if type(cap) is int and cap > 0 else None
    duration = timing["expected_issue_seconds"]
    dispatch = timing["issue_last_minus_first_seconds"]
    complete = native.get("is_complete") is True and native.get("was_cancelled") is False
    echoed_policy_matches = (command.get("duration") == phase.get("duration") == duration
                             and type(cap) is int and cap == phase.get("requests")
                             and command.get("concurrency") == phase.get("concurrency") == 64
                             and command.get("sampling") == "sequential")
    stop_reasons = {source[key].strip().lower() for source in (native, result)
                    for key in ("stop_reason", "stopped_reason")
                    if isinstance(source.get(key), str) and source[key].strip()}
    known_stop_reasons = {"duration", "duration_limit", "request_count", "request_limit", "cancelled", "timeout"}
    reported_reason = next(iter(stop_reasons), None) if len(stop_reasons) <= 1 else "conflicting_reported_reasons"
    if len(stop_reasons) == 1 and reported_reason not in known_stop_reasons:
        reported_reason = "unrecognized_reported_reason"
    return {"comparison_basis": "native configured and echoed policy, measured request timestamps, process outcome",
            "configured_duration_seconds": command.get("duration"), "configured_request_cap": cap,
            "configured_grace_seconds": command.get("grace"),
            "sequential_sampling_configured": command.get("sampling") == "sequential",
            "native_phase_policy_matches": echoed_policy_matches, "observed_request_cap_reached": cap_reached,
            "native_benchmark_duration_seconds": (native.get("benchmark_duration") or {}).get("avg"),
            "native_process_elapsed_seconds": result.get("elapsed_seconds"),
            "native_process_returned_cleanly": result.get("returncode") == 0 and not result.get("error"),
            "native_stop_reason_available": bool(stop_reasons), "native_stop_reason": reported_reason,
            "duration_bound_consistent_with_observed_dispatch": (
                abs(dispatch - duration) <= 1.0 if dispatch is not None and complete and echoed_policy_matches
                and cap_reached is False else None),
            "dispatch_minus_configured_seconds": dispatch - duration if dispatch is not None else None}


def summarize(case, *, input_labels=None, expected_seconds=600, cache_ttl_seconds=None):
    if type(expected_seconds) is not int or expected_seconds <= 0:
        raise ValueError("expected_seconds must be a positive integer")
    if cache_ttl_seconds is not None and any(layer not in EXACT_LAYERS or not numeric(value) or value <= 0
                                             for layer, value in cache_ttl_seconds.items()):
        raise ValueError("cache_ttl_seconds must contain positive configured L1 or L2 TTLs")
    case = Path(case)
    labels = (Path(input_labels) if input_labels is not None
              else case.parent / "inputs" / "main.labels.jsonl")
    analysis = read(case / "analysis.json")
    rows = list(jsonlines(case / "requests-audited.jsonl"))
    monitor_path = case / "resources.jsonl"
    samples = list(jsonlines(monitor_path)) if monitor_path.is_file() else []
    first, timing = span(rows, expected_seconds)
    requests_by_minute, resources_by_minute = defaultdict(list), defaultdict(list)
    completed_by_minute = Counter()
    resources_before = resources_after = resources_no_time = 0
    resources_in_window = []
    nominal_ns = expected_seconds * SECOND
    if first is not None:
        for row in rows:
            start = row.get("start_ns")
            if type(start) is int and start > 0:
                offset = start - first
                after = offset >= nominal_ns
                bin_start = nominal_ns if after else 0
                requests_by_minute[(after, (offset - bin_start) // MINUTE)].append(row)
            end = row.get("end_ns")
            if type(end) is int and first <= end < first + nominal_ns and row.get("ok") is True:
                completed_by_minute[(end - first) // MINUTE] += 1
        for row in samples:
            unix = row.get("unix")
            if not numeric(unix):
                resources_no_time += 1
                continue
            offset = round(unix * SECOND) - first
            if offset < 0:
                resources_before += 1
            elif offset >= nominal_ns:
                resources_after += 1
            else:
                resources_in_window.append(row)
                resources_by_minute[offset // MINUTE].append(row)
    else:
        resources_no_time = len(samples)
    nominal_minutes = (expected_seconds + 59) // 60
    bins = {(False, index) for index in range(nominal_minutes)} | requests_by_minute.keys()
    minutes = []
    for after, index in sorted(bins):
        start = expected_seconds + index * 60 if after else index * 60
        end = start + 60 if after else min(start + 60, expected_seconds)
        metrics = slice_metrics(requests_by_minute[(after, index)])
        minutes.append({"minute": index + 1 + (nominal_minutes if after else 0),
                        "start_offset_seconds": start, "end_offset_seconds_exclusive": end,
                        "after_nominal_window": after,
                        "issued_requests_per_nominal_second": metrics["requests"] / (end - start),
                        "successful_completions_in_clock_minute": None if after else completed_by_minute[index],
                        "successful_completion_rps": None if after else completed_by_minute[index] / (end - start),
                        **metrics, "resources": resource_summary([] if after else resources_by_minute[index])})
    totals = slice_metrics(rows)
    native = analysis.get("native_summary") or {}
    role = analysis.get("role")
    archived_counts = analysis.get("counts") or {}
    archived_ttft = analysis.get("metrics", {}).get("ttft_ms", {})
    archived_origin = analysis.get("groups", {}).get("generation", {}).get("delivery_tpot_ms", {})
    planned_minutes_with_ttft = [minute for minute in minutes if not minute["after_nominal_window"]
                                 and minute["ttft_ms"]["n"]]
    drift = None
    if len(planned_minutes_with_ttft) > 1:
        early, late = planned_minutes_with_ttft[0], planned_minutes_with_ttft[-1]
        drift = {"first_sampled_minute": early["minute"], "last_sampled_minute": late["minute"],
                 "ttft_p99_last_minus_first_ms": late["ttft_ms"]["p99"] - early["ttft_ms"]["p99"]}
        for metric in ("mean", "p99"):
            a, b = (minute["origin_delivery_tpot_ms"][metric] for minute in (early, late))
            drift[f"origin_tpot_{metric}_last_minus_first_ms"] = b - a if a is not None and b is not None else None
    seed_path = next((case / name for name in ("cache-seeds.json", "cache-seeds.safe.json")
                      if (case / name).is_file()), None)
    seeds = read(seed_path) if seed_path is not None else None
    if isinstance(seeds, list):
        totals["reuse_quality"].update(seed_count=len(seeds), seed_correct=sum(
            seed.get("oracle_ok") is True for seed in seeds))
    return {
        "diagnostic_only": True, "formal_acceptance": False,
        "role": role if role in {"D", "G"} else None,
        "role_is_gateway": role == "G", "concurrency_is_64": analysis.get("concurrency") == 64,
        "observed_issue_duration_in_analysis_matches": analysis.get("issue_seconds") == expected_seconds,
        "native_is_complete": native.get("is_complete"), "native_was_cancelled": native.get("was_cancelled"),
        "native_metric_records": archived_counts.get("native_metric_records"),
        "analysis_cross_checks": {
            "request_count": totals["requests"] == archived_counts.get("requests"),
            "success_count": totals["successful"] == archived_counts.get("successful"),
            "origin_tpot_population": totals["origin_delivery_tpot_ms"]["n"] == archived_origin.get("n"),
            "ttft_population": totals["ttft_ms"]["n"] == archived_ttft.get("n"),
            "ttft_p99": matches(totals["ttft_ms"]["p99"], archived_ttft.get("p99")),
            "origin_tpot_mean": matches(totals["origin_delivery_tpot_ms"]["mean"], archived_origin.get("mean")),
            "origin_tpot_p99": matches(totals["origin_delivery_tpot_ms"]["p99"], archived_origin.get("p99")),
            "success_rps_including_drain": matches(timing["success_rps_including_drain"],
                                                   analysis.get("success_rps_including_drain")),
            "observed_issue_span": matches(timing["issue_last_minus_first_seconds"], analysis.get("dispatch_span_seconds")),
            "peak_client_concurrency": timing["peak_client_concurrency"] == analysis.get("peak_observed_client_concurrency"),
        },
        "definition": {"p99": "linear interpolation at (n-1) * 0.99", "ttft_population": "successful responses",
                       "origin_tpot_population": "successful non-HIT and non-MERGED responses with client delivery TPOT",
                       "minutes": "native request start_ns relative to the first issue, including each request's terminal outcome",
                       "observed_peak": "valid positive-length request intervals, terminal before issue at equal timestamps",
                       "rps_including_drain": "all audited successful requests divided by the interval from first issue to last terminal",
                       "request_evidence": "frozen native audited rows. Gateway phase ring snapshots are not read."},
        "timing": timing, "totals": totals, "issue_minutes": minutes, "first_to_last_minute_drift": drift,
        "duration_policy": duration_evidence(case, native, timing, len(rows)),
        "resource_first_to_last_minute_drift": resource_drift(minutes),
        "resources_in_nominal_issue_window": {**resource_summary(resources_in_window),
                                               "monitor_file_present": monitor_path.is_file(),
                                               "samples_before": resources_before, "samples_after": resources_after,
                                               "samples_unaligned_or_missing_time": resources_no_time},
        "input_order": dataset_order(rows, labels, cache_ttl_seconds),
    }
