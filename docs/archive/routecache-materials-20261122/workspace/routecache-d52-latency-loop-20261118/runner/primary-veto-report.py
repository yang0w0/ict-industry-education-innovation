"""Summarize the resident C64 veto pilot from its private native arm evidence."""

from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path

from cpu_chain_report import BACKENDS, PORTS, describe, is_hash, is_time
from long_stage_detail import _case_indexes, _event_groups, _make_rows
from long_window_summary import dataset_order, jsonlines, numeric, span


ARMS = ("A-D", "A-G", "B-D", "B-G")
TTFT, HQ, TPOT = ("client_audited_ttft_ms", "http_engine_handoff_to_Q_ms", "client_origin_delivery_tpot_ms")
ISSUE_H, ISSUE_Q = ("client_issue_to_engine_handoff_ms", "client_issue_to_engine_enqueue_ms")
HANDOFF_STAGES = {"handoff_to_enqueue_ms": HQ, "issue_to_handoff_ms": ISSUE_H, "issue_to_enqueue_ms": ISSUE_Q}
REUSED = {"HIT", "MERGED"}
ROUTE_FLAGS = ("eligible", "shadow_reserve_ok", "original_reserved", "alternate_reserved", "selected", "rejected", "fallback")
ROUTE_COUNTERS = ("original_inflight", "alternate_inflight", "original_pre_first", "alternate_pre_first",
                  "original_decode", "alternate_decode")
MODE = {"A-G": "observe", "B-G": "enforce"}
OUTCOMES = {"out_of_scope", "no_candidate", "inactive_primary", "native_slots", "higher_inflight",
            "small_pending_gap", "missing_signal", "original_reserve_rejected", "alternate_reserve_rejected",
            "observed", "redirected"}


def _read(path):
    return json.loads(path.read_bytes())


def _sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _amount(value):
    return numeric(value) and value >= 0


def _dist(rows, metric):
    values = [row["stages_ms"][metric] for row in rows if _amount(row["stages_ms"].get(metric))]
    return describe(values, len(rows))


def _above(row, threshold):
    value = row["stages_ms"].get(TTFT)
    return threshold is not None and _amount(value) and value > threshold


def _ok(row):
    return row["quality"].get("ok") is True


def _truth(rows):
    return {"correct": sum(row["quality"].get("oracle_ok") is True for row in rows),
            "wrong": sum(row["quality"].get("oracle_ok") is False for row in rows),
            "unmeasured": sum(row["quality"].get("oracle_ok") is None for row in rows)}


def _estimate(rows, threshold, expected_seconds):
    successful = [row for row in rows if _ok(row)]
    origins = [row for row in successful if row["group"] == "origin"]
    reused = [row for row in successful if row["group"] in REUSED]
    thresholds = [row for row in successful if _above(row, threshold)]
    origin_thresholds = [row for row in thresholds if row["group"] == "origin"]
    samples = [dict(start_ns=row["wall_ns"].get("audited_issue"), end_ns=row["wall_ns"].get("audited_terminal"),
                    ok=_ok(row)) for row in rows]
    # Time comes from the cohort's own native audit. RPS uses the whole cohort
    # horizon for both origin and cache delivery, including failures and drain.
    _, timing = span(samples, expected_seconds)
    elapsed = timing["last_terminal_minus_first_issue_seconds"]
    audited_ttft = _dist(successful, TTFT)
    ttft_values = [row["stages_ms"][TTFT] for row in successful if _amount(row["stages_ms"].get(TTFT))]
    p99 = audited_ttft["p99"]
    ttft_300 = dict(threshold_ms=300, request_denominator=len(rows), successful_requests=len(successful),
                    measured=len(ttft_values), missing=len(rows)-len(ttft_values),
                    below=sum(value < 300 for value in ttft_values), equal=sum(value == 300 for value in ttft_values),
                    above=sum(value > 300 for value in ttft_values), observed_p99_ms=p99,
                    observed_p99_strictly_below_300ms=(p99 < 300 if p99 is not None else None))
    out = dict(requests=len(rows), successful=len(successful), failed=sum(row["quality"].get("ok") is False for row in rows),
               transport_unmeasured=sum(row["quality"].get("ok") is None for row in rows),
               labels=dict(Counter(row["group"] for row in rows)),
               ttft_ms=audited_ttft, ttft_300ms=ttft_300, origin_ttft_ms=_dist(origins, TTFT),
               origin_handoff_to_enqueue_ms=_dist(origins, HQ), origin_tpot_ms=_dist(origins, TPOT),
               origin_hq_above_ttft_line_ms=_dist(origin_thresholds, HQ),
               threshold_ttft_ms=threshold, above_ttft_line=len(thresholds) if threshold is not None else None,
               above_ttft_line_origin=len(origin_thresholds) if threshold is not None else None,
               above_ttft_line_origin_hq_over_100_ms=(sum(row["stages_ms"].get(HQ, 0) > 100 for row in origin_thresholds)
                                                     if threshold is not None else None),
               oracle=_truth(successful), origin_oracle=_truth(origins),
               truncated=sum(row["quality"].get("truncated") is True for row in rows),
               reuse=dict(requests=len(reused), **_truth(reused),
                          hits_by_layer=dict(Counter(row.get("cache_layer", "missing") for row in reused
                                                     if row["group"] == "HIT")),
                          hits=sum(row["group"] == "HIT" for row in reused),
                          merged=sum(row["group"] == "MERGED" for row in reused),
                          new=sum(row.get("input_kind") == "new" for row in reused)),
               timing=timing,
               origin_rps_including_drain=(len(origins) / elapsed if elapsed is not None and elapsed > 0 else None))
    return out


def _port(value):
    if type(value) is int:
        return value if value in PORTS else None
    return BACKENDS.get(value) if isinstance(value, str) else None


def _proposal_rows(path, audit):
    """Attach a scoped access-record proposal to the exact native session."""
    request_ids = defaultdict(list)
    for row in audit:
        key, session = row.get("request_id"), row.get("session_num")
        if isinstance(key, str) and key and type(session) is int:
            request_ids[key].append(session)
    out, seen, duplicates, malformed = {}, set(), set(), 0
    if not path.is_file():
        return out, dict(log_present=False, matched_access=0, ambiguous_access=0)
    with path.open("rb") as stream:
        for line in stream:
            try:
                access = json.loads(line)
            except ValueError:
                continue
            if not isinstance(access, dict) or access.get("msg") != "request":
                continue
            key = access.get("request_id")
            if not isinstance(key, str) or len(request_ids.get(key, ())) != 1:
                continue
            session = request_ids[key][0]
            if session in seen:
                duplicates.add(session)
                out.pop(session, None)
                continue
            seen.add(session)
            if "primary_veto_decisions" not in access:
                continue
            proposals = access["primary_veto_decisions"]
            if not isinstance(proposals, list) or any(not isinstance(item, dict) for item in proposals):
                malformed += 1
                continue
            out[session] = [_proposal_values(proposal) for proposal in proposals]
    return out, dict(log_present=True, matched_access=len(seen)-len(duplicates),
                     ambiguous_access=len(duplicates)+sum(len(items) > 1 for items in request_ids.values()),
                     malformed_proposal_access=malformed)


def _proposal_values(proposal):
    mode = proposal.get("mode")
    out = {"mode": mode} if mode in ("observe", "enforce") else {}
    out.update({key: proposal[key] for key in ROUTE_FLAGS if type(proposal.get(key)) is bool})
    out.update({key: proposal[key] for key in ROUTE_COUNTERS if type(proposal.get(key)) is int and proposal[key] >= 0})
    for key, source in (("candidate_port", "alternate"), ("original_port", "original")):
        value = _port(proposal.get(source))
        if value:
            out[key] = value
    outcome = proposal.get("outcome")
    if isinstance(outcome, str) and outcome in OUTCOMES:
        out["outcome"] = outcome
        out["selected"] = outcome == "redirected"
        out["rejected"] = outcome in {"original_reserve_rejected", "alternate_reserve_rejected"}
        out["fallback"] = outcome == "alternate_reserve_rejected" and out.get("original_reserved") is True
    return out


def _proposal_estimate(rows, proposals):
    by_request = [proposals[row["session_number"]] for row in rows if row["session_number"] in proposals]
    decisions = [item for batch in by_request for item in batch]
    by_mode = dict(Counter(item.get("mode", "missing") for item in decisions))
    return dict(requests=len(rows), origin_requests=sum(row["group"] == "origin" for row in rows),
                requests_with_proposal_array=len(by_request), requests_with_decisions=sum(bool(batch) for batch in by_request),
                requests_missing_proposal_array=len(rows)-len(by_request), decisions=len(decisions), by_mode=by_mode,
                by_outcome=dict(Counter(item.get("outcome", "missing") for item in decisions)),
                by_candidate_port=dict(Counter(item["candidate_port"] for item in decisions if "candidate_port" in item)),
                counter_distributions={key: describe([item[key] for item in decisions if key in item], len(decisions))
                                       for key in ROUTE_COUNTERS},
                fields={key: dict(observed=sum(key in item for item in decisions),
                                  true=sum(item.get(key) is True for item in decisions),
                                  requests_true=sum(any(item.get(key) is True for item in batch) for batch in by_request))
                        for key in ROUTE_FLAGS})


def _strict_alternate(proposal, actual_port):
    return (proposal.get("mode") == "observe"
            and proposal.get("alternate_reserved") is not True
            and all(proposal.get(key) is True for key in ("eligible", "shadow_reserve_ok", "original_reserved"))
            and proposal.get("candidate_port") in PORTS and proposal.get("original_port") in PORTS
            and proposal["candidate_port"] != proposal["original_port"] == actual_port)


def _native_handoff(rows, indexes, collected, role, *, client_clock=None):
    # H itself carries both salted identities. Neither SSE emission nor a
    # frontend/client clock comparison is needed after binding the native ID.
    per_session = defaultdict(list)
    raw, duplicate_keys = indexes["raw"]
    for key, result in raw.items():
        if key not in duplicate_keys:
            per_session[key[0]].append(result)
    engine_rows, counts = collected[0][0], Counter()
    handoffs = collected[1][4]
    handoff_ports = defaultdict(set)
    handoff_internals = Counter()
    for (port, external), logged in handoffs.items():
        for event in logged:
            if event["event"] == "engine_handoff":
                handoff_ports[external].add(port)
                handoff_internals[port, event["internal"]] += 1
    candidates = Counter(raw["external"] for row in rows if row["group"] not in REUSED
                         for raw in per_session[row["session_number"]] if raw["external"])
    for row in rows:
        stages = row["stages_ms"]
        if client_clock is not None:
            stages.pop(ISSUE_Q, None)
        if row["group"] != "origin" or (client_clock is not None and not _ok(row)):
            continue
        stages.pop(HQ, None)
        port = row.get("engine_port")
        source = per_session[row["session_number"]]
        if port not in PORTS or (role == "G" and row.get("gateway", {}).get("retries") != 0):
            counts["unknown_backend_or_reroute"] += 1
            continue
        if len(source) != 1 or not source[0]["external"] or candidates[source[0]["external"]] != 1:
            counts["missing_or_ambiguous_native_external"] += 1
            continue
        external = source[0]["external"]
        h = [event for event in handoffs.get((port, external), ()) if event["event"] == "engine_handoff"]
        if len(h) != 1 or len(handoff_ports[external]) != 1:
            counts["missing_or_ambiguous_handoff"] += 1
            continue
        if client_clock is not None and handoff_internals[port, h[0]["internal"]] != 1:
            counts["ambiguous_handoff_internal"] += 1
            continue
        q = [event for _, event in engine_rows.get((port, h[0]["internal"]), ()) if event["event"] == "enqueue"]
        if len(q) != 1:
            counts["missing_or_ambiguous_enqueue"] += 1
            continue
        if h[0]["at"] > q[0]["at"]:
            counts["invalid_handoff_enqueue_order"] += 1
            continue
        stages[HQ] = (q[0]["at"] - h[0]["at"]) / 1e6
        counts["complete"] += 1
        if client_clock is True:
            times = source[0]["timings"]
            issue, first = times.get("issue"), times.get("client_first")
            if not (is_time(issue) and is_time(first) and issue <= h[0]["at"] <= q[0]["at"] <= first):
                counts["invalid_issue_handoff_enqueue_order"] += 1
                continue
            stages[ISSUE_H] = (h[0]["at"] - issue) / 1e6
            stages[ISSUE_Q] = (q[0]["at"] - issue) / 1e6
    return dict(counts)


def _arm(spec, label, labels, expected_seconds, *, handoff_count=None, count_limited=True):
    case = Path(spec["case"])
    role = label[-1]
    manifest = _read(case / "manifest.json")
    command_path = case / "native" / "command.json"
    command = _read(command_path) if command_path.is_file() else {}
    native_path = case / "native-result.json"
    native = _read(native_path) if native_path.is_file() else {}
    analysis = _read(case / "analysis.json")
    audit = list(jsonlines(case / "requests-audited.jsonl"))
    order = dataset_order(audit, labels)
    clock = spec["expected_clock"]
    clock_valid = (clock.get("aiperf_mono_confirmed") is True and bool(clock.get("boot"))
                   and bool(clock.get("time_ns_id")) and type(clock.get("perf_bracket_ns")) is int
                   and clock["perf_bracket_ns"] >= 0)
    events = list(spec.get("events", ()))
    secret = spec["secret"]
    if len(bytes.fromhex(secret)) < 16:
        raise ValueError("Invalid diagnostic secret")
    grouped = _event_groups(events, clock)
    indexes, coverage, source_hashes = _case_indexes(case, secret)
    rows, _, source_hashes["gateway"] = _make_rows(indexes, role, case, secret, grouped, clock_valid)
    hq = _native_handoff(rows, indexes, grouped, role,
                         client_clock=clock_valid if handoff_count is not None else None)
    source_hashes.update(manifest=_sha(case / "manifest.json"), command=_sha(command_path) if command else None,
                         collector=grouped[-1])
    keyed = sorted((row for row in rows if "issue" in row["monotonic_ns"]),
                   key=lambda row: row["monotonic_ns"]["issue"])
    for rank, row in enumerate(keyed, 1):
        row["issue_rank"] = rank
    count_sets = [set(table) for table, _ in indexes.values()]
    archive_counts = analysis.get("counts", {})
    inputs = manifest.get("input_sha256")
    summary = analysis.get("native_summary", {})
    census = (bool(rows) and len(audit) == len(keyed) == len(rows) == archive_counts.get("requests")
              and all(keys == count_sets[0] for keys in count_sets)
              and all(source["files"] and not any(source.get(key) for key in
                          ("duplicate_keys", "unkeyed", "unknown_phase_rows", "invalid_object")) for source in coverage.values()))
    checks = dict(
        manifest=manifest.get("role") == role and manifest.get("concurrency") == 64
                 and manifest.get("issue_seconds") == expected_seconds and is_hash(inputs),
        duration_command=command.get("resolved", {}).get("duration") == expected_seconds,
        input_command=command.get("input_sha256") == inputs,
        native_complete=(summary.get("is_complete") is True and summary.get("was_cancelled") is not True
                         and type(native.get("returncode")) is int and native["returncode"] == 0 and not native.get("error")),
        native_census=census,
        input_order=order["sequence_verified"],
        opening_covered=len(keyed) >= 64,
    )
    proposals, route_coverage = ({}, {})
    if role == "G":
        proposals, route_coverage = _proposal_rows(case / "gateway.log", audit)
    seed_path = case / "cache-seeds.json"
    seeds = _read(seed_path) if role == "G" and seed_path.is_file() else None
    seed_proof = (dict(requests=len(seeds), correct=sum(row.get("oracle_ok") is True for row in seeds))
                  if isinstance(seeds, list) else None)
    safe_seq = {key: order[key] for key in ("sequence_verified", "label_rows", "payload_session_slot_mismatches",
                                           "verified_cycle_counts", "first_traversal_complete")}
    throughput = {key: analysis[key] for key in ("completion_rps_issue_window", "success_rps_issue_cohort",
                                                "success_rps_including_drain", "dispatch_span_seconds", "drain_seconds")
                  if _amount(analysis.get(key))}
    evidence = dict(checks=checks, inputs_sha256=inputs if is_hash(inputs) else None,
                    source_sha256=source_hashes, native_sources=coverage, input_order=safe_seq,
                    collector_event_counts=grouped[-2], client_monotonic_corroborated=clock_valid,
                    engine_handoff_coverage=hq, native_throughput=throughput,
                    cache_seed_quality=seed_proof, route_access=route_coverage)
    arm = dict(rows=rows, evidence=evidence, proposals=proposals)
    if handoff_count is not None:
        non_reused = [row for row in audit if row.get("cache_status") not in REUSED]
        origins = [row for row in non_reused if row.get("backend")]
        successful = [row for row in origins if row.get("ok") is True]
        _, timing = span(audit, expected_seconds)
        native_window = (timing["peak_client_concurrency"] == 64
                         and command.get("resolved") == dict(concurrency=64, duration=expected_seconds,
                                                             requests=handoff_count, grace=240,
                                                             format="raw_payload", sampling="sequential"))
        if count_limited:
            checks["count_limited_c64"] = native_window and len(audit) == handoff_count
        else:
            dispatch = timing["issue_last_minus_first_seconds"]
            checks["duration_limited_c64"] = (native_window and expected_seconds == 60 and handoff_count == 20000
                                              and manifest.get("full_attempts_retained") is True
                                              and 0 < len(audit) <= handoff_count
                                              and numeric(dispatch) and 59 <= dispatch <= 61)
        arm["origin_requests"] = len(origins)
        arm["successful_origins"] = len(successful)
        arm["non_reused_without_backend"] = len(non_reused) - len(origins)
        arm["origin_sessions"] = {row["session_num"] for row in origins
                                  if type(row.get("session_num")) is int and 0 <= row["session_num"] < handoff_count}
        arm["successful_origin_sessions"] = {row["session_num"] for row in successful
                                             if type(row.get("session_num")) is int
                                             and row["session_num"] in arm["origin_sessions"]}
        checks["unique_origin_sessions"] = len(arm["origin_sessions"]) == len(origins)
        checks["successful_non_reused_backend_bound"] = all(row.get("backend") for row in non_reused
                                                           if row.get("ok") is True)
    return arm


def handoff_window(case, labels, events, *, secret, expected_clock, count, seconds, count_limited=True):
    from resident_reranker_position_trial import HANDOFF_LINE_MS, _threshold

    arm = _arm(dict(case=case, events=events, secret=secret, expected_clock=expected_clock), "G", labels, seconds,
               handoff_count=count, count_limited=count_limited)
    evidence, origins = arm["evidence"], arm["origin_sessions"]
    sessions = Counter(row["session_number"] for row in arm["rows"])
    times = {key: {} for key in arm["successful_origin_sessions"]}
    for row in arm["rows"]:
        key = row["session_number"]
        if row["group"] == "origin" and _ok(row) and key in times and sessions[key] == 1:
            times[key] = {metric: row["stages_ms"][stage] for metric, stage in HANDOFF_STAGES.items()
                          if _amount(row["stages_ms"].get(stage))}
    metrics = {metric: describe([row[metric] for row in times.values() if metric in row], arm["origin_requests"])
               for metric in HANDOFF_STAGES}
    eligible = all(evidence["checks"].values())
    handoff = metrics["handoff_to_enqueue_ms"]
    handoff["above_50ms"] = sum(row["handoff_to_enqueue_ms"] > HANDOFF_LINE_MS for row in times.values()
                               if "handoff_to_enqueue_ms" in row)
    summary = dict(evidence=evidence, audited_true_origins=arm["origin_requests"],
                   successful_true_origins=arm["successful_origins"],
                   failed_or_unverified_true_origins=arm["origin_requests"] - arm["successful_origins"],
                   non_reused_without_backend=arm["non_reused_without_backend"],
                   missing_handoff_for_successful_true_origins=arm["successful_origins"] - handoff["n"], **metrics,
                   handoff_to_enqueue_p99_le_50ms=_threshold(handoff, HANDOFF_LINE_MS, inclusive=True,
                                                             unknown=not eligible),
                   issue_path_complete=eligible and bool(arm["origin_requests"])
                   and all(metrics[metric]["missing"] == 0 for metric in ("issue_to_handoff_ms", "issue_to_enqueue_ms")))
    return summary, times, origins


def paired_handoff(a, b):
    arms = {"A": a, "B": b}
    evidence = [arm[0]["evidence"] for arm in arms.values()]
    inputs = {row["inputs_sha256"] for row in evidence}
    matched = all(row["checks"][key] for row in evidence
                  for key in ("native_census", "input_order", "count_limited_c64", "unique_origin_sessions"))
    if not matched or len(inputs) != 1 or None in inputs:
        return dict(input_comparison_available=False)
    common = a[2] & b[2]
    timings = {}
    for metric in HANDOFF_STAGES:
        left, right = [{key: row[metric] for key, row in arm[1].items() if key in common and metric in row}
                       for arm in arms.values()]
        timings[metric] = dict(A=describe(list(left.values()), len(common)),
                               B=describe(list(right.values()), len(common)),
                               B_minus_A=describe([right[key] - left[key] for key in left.keys() & right.keys()],
                                                  len(common)))
    return dict(input_comparison_available=True, common_audited_true_origins=len(common),
                common_successful_true_origins=len(common & a[1].keys() & b[1].keys()), **timings)


def _phase_rows(rows, phase):
    if phase == "all":
        return rows
    if phase == "opening":
        return [row for row in rows if 0 < row.get("issue_rank", 0) <= 64]
    return [row for row in rows if row.get("issue_rank", 0) > 64]


def _single_arm(arm, threshold, expected_seconds, label):
    rows = arm["rows"]
    totals = {}
    for scope in ("all", "opening", "later"):
        subset = _phase_rows(rows, scope)
        totals[scope] = _estimate(subset, threshold, expected_seconds)
        if label in MODE:
            totals[scope]["proposal"] = _proposal_estimate(subset, arm["proposals"])
    evidence = arm["evidence"]
    evidence["unindexable_issue_count"] = sum("issue_rank" not in row for row in rows)
    return dict(evidence=evidence, cohorts=totals)


def _session_maps(arms, labels):
    if not all(arms[label]["evidence"]["checks"][key] for label in labels for key in ("native_census", "input_order")):
        return None
    hashes = {arms[label]["evidence"]["inputs_sha256"] for label in labels}
    if len(hashes) != 1 or None in hashes:
        return None
    return {label: {row["session_number"]: row for row in arms[label]["rows"]} for label in labels}


def _comparison(arms, labels, threshold, expected_seconds):
    indexed = _session_maps(arms, labels)
    if indexed is None:
        return dict(input_comparison_available=False, arms=list(labels))
    reference = labels[-1]
    common = set.intersection(*(set(rows) for rows in indexed.values()))
    common_ids = sorted(common, key=lambda key: (indexed[reference][key].get("issue_rank", math.inf), key))
    sides = {label: len(rows)-len(common) for label, rows in indexed.items()}
    by_open = {key: {label for label in labels if 0 < indexed[label][key].get("issue_rank", 0) <= 64}
               for key in common_ids}
    subsets = dict(all=common_ids, opening=[key for key in common_ids if reference in by_open[key]],
                   later=[key for key in common_ids if indexed[reference][key].get("issue_rank", 0) > 64])
    result = {}
    for phase, keys in subsets.items():
        origin = [key for key in keys if all(indexed[label][key]["group"] == "origin" and _ok(indexed[label][key])
                                             for label in labels)]
        result[phase] = dict(
            same_input_requests=len(keys), common_successful_origin=len(origin),
            opening_discordance=sum(bool(by_open[key]) and len(by_open[key]) != len(labels) for key in keys),
            same_input={label: _estimate([indexed[label][key] for key in keys], threshold, expected_seconds) for label in labels},
            common_origin={label: _estimate([indexed[label][key] for key in origin], threshold, expected_seconds) for label in labels},
            proposals={label: _proposal_estimate([indexed[label][key] for key in keys], arms[label]["proposals"])
                       for label in labels if label in MODE},
        )
    return dict(input_comparison_available=True, arms=list(labels), opening_reference=reference,
                unmatched_requests=sides, cohorts=result)


def _quality_check(out, label):
    evidence, cohort = out["evidence"], out["cohorts"]["all"]
    reuse = cohort["reuse"]
    checks = dict(evidence["checks"])
    checks.update(all_transport_success=(cohort["requests"] > 0 and cohort["successful"] == cohort["requests"]),
                  ttft_complete=cohort["ttft_ms"]["n"] == cohort["successful"],
                  origin_hq_complete=(cohort["labels"].get("origin", 0) > 0 and
                                      cohort["origin_handoff_to_enqueue_ms"]["n"] == cohort["labels"].get("origin")),
                  no_unmeasured_oracle=cohort["oracle"]["unmeasured"] == 0,
                  cache_reuse_correct=(reuse["wrong"] == reuse["unmeasured"] == reuse["new"] == 0))
    if label in MODE:
        route = evidence["route_access"]
        seeds = evidence["cache_seed_quality"]
        by_mode = cohort["proposal"]["by_mode"]
        checks.update(gateway_access_complete=route.get("matched_access") == cohort["requests"] and
                      route.get("ambiguous_access") == 0 and route.get("malformed_proposal_access") == 0,
                      proposal_mode_verified=by_mode.get(MODE[label], 0) > 0 and not (by_mode.keys()-{MODE[label]}),
                      supplied_seeds_correct=seeds is None or seeds["correct"] == seeds["requests"])
    return checks


def _control(arms, single, baseline_threshold):
    checks = {label: _quality_check(single[label], label) for label in ARMS[:2]}
    a = _session_maps(arms, ARMS[:2])
    qualifying, eligible, slow = Counter(), Counter(), Counter()
    if a is not None:
        direct, gateway = a["A-D"], a["A-G"]
        for session, proposals in arms["A-G"]["proposals"].items():
            if session not in direct or session not in gateway:
                continue
            left, right = direct[session], gateway[session]
            if not (_ok(left) and _ok(right) and left["group"] == right["group"] == "origin"):
                continue
            if not any(_strict_alternate(proposal, right.get("engine_port")) for proposal in proposals):
                continue
            phase = "opening" if 0 < right.get("issue_rank", 0) <= 64 else "later"
            eligible[phase] += 1
            if _above(right, baseline_threshold):
                slow[phase] += 1
                if _amount(right["stages_ms"].get(HQ)):
                    qualifying[phase] += 1
    checks["paired"] = dict(same_input_proof=a is not None, fresh_threshold_observed=baseline_threshold is not None,
                            eligible_shadow_reserve_and_original_reserve_on_slow_observed_common_origin=bool(qualifying))
    fails = [label+"."+key for label, fields in checks.items() for key, status in fields.items() if not status]
    values = lambda items: {"all": sum(items.values()), "opening": items["opening"], "later": items["later"]}
    return dict(passed=not fails, checks=checks, failures=fails,
                on_common_successful_origin=values(eligible),
                above_fresh_threshold=values(slow), above_fresh_threshold_with_hq=values(qualifying))


def summarize(arms, *, input_labels, expected_seconds=60, threshold_ttft_ms=None):
    """Build a scoped A gate or complete A/B report using exact native input positions."""
    if set(arms) not in (set(ARMS[:2]), set(ARMS)):
        raise ValueError("Provide A-D/A-G or both complete D/G pairs")
    if type(expected_seconds) is not int or expected_seconds <= 0:
        raise ValueError("Expected a positive issue duration")
    if threshold_ttft_ms is not None and not _amount(threshold_ttft_ms):
        raise ValueError("Invalid TTFT threshold")
    labels = Path(input_labels)
    loaded = {label: _arm(arms[label], label, labels, expected_seconds) for label in ARMS if label in arms}
    d = loaded["A-D"]
    d_p99 = _dist([row for row in d["rows"] if _ok(row)], TTFT)["p99"]
    baseline = 0.6 * d_p99 if d_p99 is not None else None
    line = baseline if threshold_ttft_ms is None else threshold_ttft_ms
    single = {label: _single_arm(data, line, expected_seconds, label) for label, data in loaded.items()}
    comparisons = {"A_D_to_G": _comparison(loaded, ARMS[:2], line, expected_seconds)}
    if "B-D" in loaded:
        for name, subset in (("B_D_to_G", ARMS[2:]), ("D_A_to_B", ARMS[::2]), ("G_A_to_B", ARMS[1::2]),
                             ("all_four_arms", ARMS)):
            comparisons[name] = _comparison(loaded, subset, line, expected_seconds)
    return dict(schema="routecache.d52.primary-veto.report.v1", expected_issue_seconds=expected_seconds,
                formal_acceptance=False, input_label_file_sha256=_sha(labels) if labels.is_file() else None,
                fresh_a_d_ttft_p99_ms=d_p99, fresh_native_40pct_ttft_line_ms=baseline,
                displayed_threshold_ttft_ms=line, own_window_opening="First 64 by actual native issue order",
                paired_opening="Reference-arm issue order, using the same input positions in each other arm",
                hq_scope="Engine frontend handoff entry to scheduler add return on verified engine monotonic clocks",
                throughput_scope="Completed responses per cohort native issue-to-last-terminal horizon including drain",
                arms=single, comparisons=comparisons, control_gate=_control(loaded, single, baseline))
