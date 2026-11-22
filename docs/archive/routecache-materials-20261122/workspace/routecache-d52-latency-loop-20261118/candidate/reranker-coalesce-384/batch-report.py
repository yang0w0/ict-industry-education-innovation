"""Reconcile the isolated GPU1 prompt coalescing short pair."""

import planning_policy_trial as planning
from planning_defer_report import DEFER_ENV, NO_SPEC_ENV, TIMING_ENV
from planning_defer_trial import NO_SPEC_SHA
from rerank_http_timing_report import summarize


COALESCING_TARGET = {"A": None, "B": 384}
GATEWAY_ENV = {
    planning.POLICY_ENV: planning.POLICY,
    planning.EVIDENCE_ENV: None,
    DEFER_ENV: "1",
    TIMING_ENV: "1",
    NO_SPEC_ENV: "0",
}


def report(a_case, b_case, labels, *, execution_verified, probe_verified, domain_verified=None):
    native = [planning.arm_report(case, labels, *planning.STAGES["short"], planning.POLICY)
              for case in (a_case, b_case)]
    shared = planning.pair_report(*native, binary_sha=NO_SPEC_SHA)
    checks = dict(matched_fixed_scope=a_case.resolve() != b_case.resolve() and shared["checks"]["matched_fixed_scope"],
                  execution_verified=execution_verified is True, probe_verified=probe_verified is True)
    preconditions = checks["execution_verified"] and checks["probe_verified"]
    arms = {}
    for side, case, native_key in zip(COALESCING_TARGET, (a_case, b_case), ("off", "on"), strict=True):
        observed = shared[native_key]
        rerank = summarize(case, NO_SPEC_SHA)
        env_ok = planning.read(case / "planning-residents.json").get("gateway_env") == GATEWAY_ENV
        native_ok = shared["checks"][f"{native_key}_arm_quality"] and env_ok
        domain_ok = isinstance(domain_verified, dict) and domain_verified.get(side) is True
        goal = rerank["full_http_p99_lt_50ms"].copy()
        checks[f"{side}_native_and_env_verified"] = native_ok
        checks[f"{side}_measured_input_domain_verified"] = domain_ok
        checks[f"{side}_full_http_sample_eligible"] = rerank["full_attempt_coverage"] and goal["eligible"]
        if not (native_ok and domain_ok and preconditions):
            goal.update(eligible=False, passed=None, p99_ms=None)
        arms[side] = dict(expected_native_batch=dict(n_batch=512, n_ubatch=512),
                          prompt_coalescing_target_tokens=COALESCING_TARGET[side], native=observed,
                          gateway_env_verified=env_ok, rerank_http=rerank, full_http_p99_lt_50ms=goal)

    eligible = all(checks.values())
    paired = None
    if eligible:
        a, b = (arms[side]["native"] for side in COALESCING_TARGET)
        a_http, b_http = (arms[side]["rerank_http"] for side in COALESCING_TARGET)
        a_goal, b_goal = (arms[side]["full_http_p99_lt_50ms"] for side in COALESCING_TARGET)
        paired = dict(
            deltas_b_minus_a=dict(
                ttft_p99_ms=b["ttft_ms"]["p99"] - a["ttft_ms"]["p99"],
                origin_tpot_mean_ms=b["origin_tpot_ms"]["mean"] - a["origin_tpot_ms"]["mean"],
                success_rps_including_drain=b["window_timing"]["success_rps_including_drain"] -
                a["window_timing"]["success_rps_including_drain"],
                http_p99_ms=b_goal["p99_ms"] - a_goal["p99_ms"],
                http_attempts_at_or_above_50ms=b_http["http_ms_observed"]["at_or_above_50ms"] -
                a_http["http_ms_observed"]["at_or_above_50ms"],
            ),
            common_origin_tpot_ms={"A": shared["common_origin_tpot_ms"]["off"],
                                  "B": shared["common_origin_tpot_ms"]["on"]},
            correct_l3={key: shared[key] for key in ("retained", "added", "regressed", "net")},
            crossed_http_p99_lt_50ms=a_goal["passed"] is False and b_goal["passed"] is True,
        )
    return dict(schema="routecache.reranker-coalesce-384.short-pair.v1", gateway_sha256=NO_SPEC_SHA,
                checks=checks, comparison_eligible=eligible, **arms, paired=paired, formal_acceptance=False)
