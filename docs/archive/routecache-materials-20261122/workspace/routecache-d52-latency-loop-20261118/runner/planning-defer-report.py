"""Report the planning defer-rerank short A/B from matched private archives."""

from collections import Counter
from pathlib import Path

from cpu_chain_report import describe
from long_window_summary import jsonlines, read
from planning_policy_trial import (EVIDENCE_ENV, INPUT, LABELS, POLICY, POLICY_ENV, STAGES, access_rows,
                                   arm_report, pair_report, require, sha)
from resident_reranker_position_trial import RERANK_MODE, RERANK_STATUS, RERANK_TIMES, _common_callers, _threshold


DEFER_GATEWAY = "935ebf449f831a7e0d9921ee57759703687031553bd634096e55f07b00c623a9"
DEFER_ENV = "ROUTECACHE_PLANNING_DEFER_RERANK"
TIMING_ENV = "ROUTECACHE_RERANK_HTTP_TIMING"
NO_SPEC_ENV = "ROUTECACHE_RERANK_NO_SPECULATION"
CONTRACT_SHA = "029c6879f469011364f637ca120a72b5e530eba20a08f676482019887978fb49"
CONTRACT_FILE = Path(__file__).with_name("planning_defer_contract.safe.json")
NO_CALL_MODES = {"mixed_veto", "shortlist_veto"}
ORDINARY_MODES = {"direct", "new", "join", "memo"}
SOURCE_REASONS = {"verified_planning", "source_uncorroborated", "source_singleton", "source_evidence_changed", "answer_unproved"}
UBATCH_TIMING_MIN = 100


def load_contract():
    require(sha(CONTRACT_FILE) == CONTRACT_SHA, "Planning contract evidence digest differs")
    document = read(CONTRACT_FILE)
    count, _ = STAGES["short"]
    contract = document["recognized"]
    require(document["schema"] == "routecache.planning-defer.input-contract.v1" and
            (document["input_sha256"], document["input_labels_sha256"], document["policy_sha256"]) == (INPUT, LABELS, POLICY) and
            document["first_traversal_count"] == count and isinstance(contract, list) and
            len(contract) == count and all(type(value) is bool for value in contract),
            "Planning contract evidence does not bind to the short cohort")
    return contract


def caller_index(access):
    observed, no_call, unknown = {}, set(), set()
    for index, row in access.items():
        semantic = row.get("semantic_observation")
        rank = semantic.get("rerank") if isinstance(semantic, dict) else None
        if not isinstance(rank, dict):
            (unknown if row.get("semantic_query_observed") is True else no_call).add(index)
            continue
        mode, status = rank.get("mode"), rank.get("status")
        timing = {key: rank[key] for key in RERANK_TIMES if type(rank.get(key)) is int
                  and (key == "remaining_ns" or rank[key] >= 0)}
        starts = rank.get("rpc_started") is True or rank.get("rpc_done") is True
        if isinstance(mode, str) and mode in NO_CALL_MODES:
            (unknown if status or "caller_ns" in timing or starts else no_call).add(index)
            continue
        if not (mode or status or rank.get("caller_ns") is not None or starts):
            no_call.add(index)
            continue
        if isinstance(mode, str) and mode in RERANK_MODE:
            timing["mode"] = mode
        if isinstance(status, str) and status in RERANK_STATUS:
            timing["status"] = status
        observed[index] = {"rerank": timing, "caller_declared": True}
    return observed, no_call, unknown


def caller_summary(index, no_call, unknown, count, complete):
    calls = [row["rerank"] for row in index.values()]
    statuses = Counter(call.get("status", "unmeasured") for call in calls)
    phases = {key[:-3]: describe([row[key] / 1e6 for row in calls if key in row], len(calls))
              for key in RERANK_TIMES}
    speculative = [call for call in calls if call.get("mode") == "speculative"]
    coverage_missing = count - len(index) - len(no_call)
    return dict(declared_callers=len(index), observed_no_caller=len(no_call), caller_scope_unknown=coverage_missing,
                malformed_or_unobserved_lookup=len(unknown), statuses=dict(statuses),
                modes=dict(Counter(call.get("mode", "unmeasured") for call in calls)),
                timeout_count=statuses["deadline"], phases_ms=phases,
                speculative_apply_ms=describe([call["caller_ns"] / 1e6 for call in speculative if "caller_ns" in call],
                                              len(speculative)),
                caller_p99_lt_50ms=_threshold(phases["caller"], 50, inclusive=False,
                                               unknown=coverage_missing + statuses["unmeasured"] + int(not complete)))


def outcomes(access, callers, hits, planning, contract, count):
    reasons = Counter(row.get("semantic_reason") for row in access.values() if isinstance(row.get("semantic_reason"), str)
                      and row["semantic_reason"] in SOURCE_REASONS)
    ordinary = {key: item["rerank"] for key, item in callers.items()
                if item["rerank"].get("mode") in ORDINARY_MODES}
    subsets = dict(all=set(range(count)), planning_contract={idx for idx, valid in enumerate(contract) if valid},
                   outside_planning_contract={idx for idx, valid in enumerate(contract) if not valid})
    by_input = {}
    for name, keys in subsets.items():
        fallback = [ordinary[key] for key in keys.intersection(ordinary) - planning]
        unknown_mode = [callers[key]["rerank"] for key in keys.intersection(callers) - planning
                        if "mode" not in callers[key]["rerank"]]
        by_input[name] = dict(requests=len(keys), observed_planning_hits=len(keys & planning),
                              correct_l3=len(keys & hits), observed_ordinary_callers_without_planning_hit=len(fallback),
                              ordinary_deadlines=sum(rank.get("status") == "deadline" for rank in fallback),
                              unclassified_callers_without_planning_hit=len(unknown_mode),
                              unclassified_deadlines=sum(rank.get("status") == "deadline" for rank in unknown_mode),
                              ordinary_caller_ms=describe([rank["caller_ns"] / 1e6 for rank in fallback if "caller_ns" in rank],
                                                          len(fallback)),
                              ordinary_remaining_budget_ms=describe([rank["remaining_ns"] / 1e6 for rank in fallback
                                                                      if "remaining_ns" in rank], len(fallback)),
                              observed_speculative_callers=sum(callers[idx]["rerank"].get("mode") == "speculative"
                                                               for idx in keys.intersection(callers)))
    return dict(verified_planning_reason=len(planning), verified_planning_without_correct_l3=len(planning - hits),
                source_rejection_reasons={key: n for key, n in reasons.items() if key != "verified_planning"},
                strict_source_proof=None, by_contract=by_input)


def _worker_times(access, callers):
    workers = {}
    for idx, call in callers.items():
        rank = call["rerank"]
        if rank.get("mode") in ("new", "direct") and rank.get("status") == "completed" and "work_ns" in rank:
            raw = access[idx]["semantic_observation"]["rerank"]
            if raw.get("rpc_started") is True and raw.get("rpc_done") is True:
                workers[idx] = rank["work_ns"] / 1e6
    return workers


def _paired_arm(arm, index, workers, *, observe_http):
    http = arm["rerank_http_attempts"] or {}
    total, lookup, background = (http.get(key) for key in ("attempts", "lookup", "background"))
    http_complete = (http.get("status") == "observed" and http.get("same_gateway_process") is True and
                     http.get("memo_idle_at_both_cuts") is True and
                     all(type(n) is int and n >= 0 for n in (total, lookup, background)) and
                     total == lookup + background and lookup >= len(workers))
    durations = describe(list(workers.values()), lookup if http_complete else len(workers))
    if not http_complete:
        durations["missing"] = None
    durations["at_or_above_50ms"] = sum(value >= 50 for value in workers.values())
    arm["rerank_worker_ms"] = durations
    caller = arm["rerank_caller"]
    caller["at_or_above_50ms"] = sum(call["rerank"].get("caller_ns", -1) >= 50_000_000 for call in index.values())
    caller_complete = (caller["caller_p99_lt_50ms"]["complete"] and
                       caller["statuses"] == {"completed": caller["declared_callers"]} and
                       caller["phases_ms"]["caller"]["n"] >= UBATCH_TIMING_MIN)
    return caller_complete and (observe_http or (http_complete and durations["n"] >= UBATCH_TIMING_MIN))


def _report(off_case, on_case, labels, http_attempts, *, paired=False, binary_sha=DEFER_GATEWAY,
            observe_http=False, no_speculation=False):
    count, seconds = STAGES["short"]
    contract = load_contract()
    arms = [arm_report(case, labels, count, seconds, POLICY) for case in (off_case, on_case)]
    combined = pair_report(*arms, binary_sha=binary_sha)
    combined["checks"].pop("observed_planning_gain")
    combined.pop("target_4000_correct_l3")
    callers, workers = [], []
    flags = ("1", "1") if paired else ("0", "1")
    timing_env = {TIMING_ENV: "1"} if observe_http else {}
    for side, flag, case, (arm, hits, planning, _) in zip(("off", "on"), flags, (off_case, on_case), arms, strict=True):
        audited = {row["session_num"]: row for row in jsonlines(case / "requests-audited.jsonl")
                   if type(row["session_num"]) is int and 0 <= row["session_num"] < count}
        access, _ = access_rows(case / "gateway.log", audited)
        index, none, unknown = caller_index(access)
        complete = all(arm["checks"][key] for key in ("count_limited_c64", "same_first_traversal",
                                                      "complete_native", "gateway_access_complete"))
        env = read(case / "planning-residents.json").get("gateway_env")
        expected_env = {DEFER_ENV: flag, POLICY_ENV: POLICY, EVIDENCE_ENV: None, **timing_env}
        if no_speculation:
            expected_env[NO_SPEC_ENV] = "1" if side == "on" else "0"
        arm["checks"]["gateway_env_verified"] = env == expected_env
        combined["checks"][f"{side}_arm_quality"] = all(arm["checks"].values())
        arm["rerank_caller"] = caller_summary(index, none, unknown, count, complete and arm["checks"]["gateway_env_verified"])
        arm["observed_source_and_fallback"] = outcomes(access, index, hits, planning, contract, count)
        arm["rerank_http_attempts"] = http_attempts.get(side)
        callers.append(index)
        if paired:
            work = _worker_times(access, index)
            coverage = "rerank_caller_coverage_verified" if observe_http else "rerank_timing_coverage_verified"
            arm[coverage] = _paired_arm(arm, index, work, observe_http=observe_http)
            workers.append(work)
    input_match = combined["checks"]["matched_fixed_scope"] and all(
        arm[0]["checks"]["same_first_traversal"] and arm[0]["checks"]["gateway_env_verified"] for arm in arms)
    combined["common_callers"] = (_common_callers(*callers, set(range(count))) if input_match else None)
    if not input_match:
        combined["common_origin_tpot_ms"] = None
    totals = [(http_attempts.get(name) or {}).get("attempts") for name in ("off", "on")]
    combined["rerank_http_attempts_change"] = (totals[1] - totals[0] if input_match and
                                               all(type(total) is int and total >= 0 for total in totals) else None)
    combined["population_notes"] = {
        "caller": "Observed lookup caller envelope. No caller and missing durations are excluded from quantiles. "
                  "Speculative apply starts after the overlapping worker and does not measure the earlier RPC.",
        "http": "Gateway native HTTP attempt counter over the measured window including drain.",
        "common_callers": "A is defer off and B is defer on. Both arms have an observed caller on matched input sessions.",
        "source": "Observed planning reason and independent answer oracle. No live dual-source timeline is measured here.",
        "fallback": "Observed ordinary shortlist callers without a planning hit. The offline parsed contract does not explain the runtime source decision.",
    }
    combined["input_contract_sha256"] = CONTRACT_SHA
    if paired:
        combined["common_worker_sessions"] = len(workers[0].keys() & workers[1].keys()) if input_match else None
    return combined


def report(off_case, on_case, labels, http_attempts):
    return _report(off_case, on_case, labels, http_attempts)


def ubatch_report(a_case, b_case, labels, http_attempts, *, execution_verified, binary_sha=DEFER_GATEWAY,
                  observe_http=False):
    result = _report(a_case, b_case, labels, http_attempts, paired=True, binary_sha=binary_sha,
                     observe_http=observe_http)
    result["arm_ubatch"] = {"A": 512, "B": 1024}
    result["population_notes"]["common_callers"] = (
        "A uses 512 and B uses 1024. Both arms have an observed caller on matched input sessions.")
    return _matched_pair_report(result, execution_verified=execution_verified, observe_http=observe_http)


def no_speculation_report(off_case, on_case, labels, http_attempts, *, binary_sha, execution_verified):
    result = _report(off_case, on_case, labels, http_attempts, paired=True, binary_sha=binary_sha,
                     observe_http=True, no_speculation=True)
    result["arm_no_speculation"] = {"A": False, "B": True}
    treated = result["on"]
    stage = (treated["rerank_http_attempts"] or {}).get("speculation_stage_delta", {})
    speculative = (stage.get(key) for key in ("speculation_started", "speculation_reused", "speculation_discarded"))
    result["checks"]["speculation_disabled"] = (
        treated["checks"]["gateway_env_verified"] and treated["checks"]["gateway_access_complete"]
        and all(type(value) is int and value == 0 for value in speculative)
        and treated["rerank_caller"]["modes"].get("speculative", 0) == 0)
    result["population_notes"]["common_callers"] = (
        "A permits speculation outside planning and B disables speculation. "
        "Both arms have an observed caller on matched input sessions.")
    return _matched_pair_report(result, execution_verified=execution_verified, observe_http=True)


def _matched_pair_report(result, *, execution_verified, observe_http):
    result["execution_verified"] = execution_verified is True
    result["A"], result["B"] = result.pop("off"), result.pop("on")
    checks = result["checks"]
    checks["A_arm_quality"], checks["B_arm_quality"] = checks.pop("off_arm_quality"), checks.pop("on_arm_quality")
    common_origin = result["common_origin_tpot_ms"]
    if common_origin is not None:
        common_origin["A"], common_origin["B"] = common_origin.pop("off"), common_origin.pop("on")
    arms = (result["A"], result["B"])
    coverage = "rerank_caller_coverage_verified" if observe_http else "rerank_timing_coverage_verified"
    eligible = (result["execution_verified"] and all(checks.values()) and
                all(arm[coverage] for arm in arms))
    limits = [arm["rerank_caller"]["caller_p99_lt_50ms"] for arm in arms]
    if not eligible:
        for limit in limits:
            limit.update(complete=False, passed=None)
    a_pass, b_pass = (limit["passed"] for limit in limits)
    minimum = "minimum_callers_per_arm" if observe_http else "minimum_callers_and_workers_per_arm"
    result["caller_50ms"] = {minimum: UBATCH_TIMING_MIN, "eligible": eligible,
                            "crossed": (not a_pass and b_pass) if eligible else None}
    result["population_notes"].update(
        caller="Lookup caller envelope. Speculative timing covers the apply interval and any wait after worker launch.",
        worker="Completed new or direct lookup with a witnessed RPC. Missing is lookup HTTP attempts without a "
               "qualifying worker duration, including hidden speculative work.",
        caller_50ms="Strict caller P99 threshold for this short A/B window.")
    return result
