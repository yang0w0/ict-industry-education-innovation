"""Run calibrated open-loop comparison, rate sweep, and qualified long confirmation."""
import csv
from pathlib import Path
import runpy
import time

import measure
import native

ROOT = native.ROOT


def valid(result):
    counts = result["counts"]
    return bool(result["timing_valid"] and not counts.get("integrity_errors")
                and not counts.get("missing_gateway_trace") and result["native_complete"])


def timed_out(result):
    total = result["counts"].get("timeouts", 0)
    for error in result["native_error_summary"] or []:
        if "timeout" in str(error).lower() or "timed out" in str(error).lower():
            total = max(total, int(error.get("count",1)))
    return total


def overload_reasons(result, completion_floor=.98):
    reasons = []
    cap = result["arrival_target_rps"]
    if result["queue_growth"]:
        reasons.append("in_flight_growth")
    if result["ttft_growth"]:
        reasons.append("ttft_growth")
    if timed_out(result):
        reasons.append("request_timeout")
    if result.get("healthy_ejections",0):
        reasons.append("healthy_replica_ejected")
    busy = result["semantic"].get("l3_busy",0)
    if busy >= max(3,0.01*result["semantic"].get("lookups",0)):
        reasons.append("semantic_query_pool_busy")
    if result["completion_rps_in_window"] < completion_floor*cap and (result["queue_growth"] or result["http_sse_errors"]):
        reasons.append("completion_deficit_under_load")
    return reasons


def rerank_timeout_rate(result):
    status = result["semantic"].get("request_observations", {}).get("rerank", {}).get("status", {})
    timeouts = sum(n for key, n in status.items() if "timeout" in key or "deadline" in key)
    return timeouts / max(1, sum(status.values()), result["semantic"]["stages"].get("rerank", 0))


def cache_violations(result):
    counts = result["counts"]
    return {key: counts.get(key,0) for key in
            ("hard_false_positive","cache_hit_replay_violations","bypass_policy_violations","new_cache_hits")
            if counts.get(key,0)}


def qualification(result, direct_closed_p99, same_rate_direct_p99):
    counters = result["counts"]
    sem = result["semantic"]
    timeout = sem["l3_timeouts"]/max(1,sem["lookups"])
    rerank_rate = rerank_timeout_rate(result)
    p99 = result["native_ttft_ms"]["p99"]
    no_drift = not result["queue_growth"] and not result["ttft_growth"]
    completion = result["completion_rps_in_window"]/result["arrival_target_rps"] if result["arrival_target_rps"] else 0
    overload = overload_reasons(result, completion_floor=.96) if valid(result) else []
    criteria = {
        "valid_dispatch":valid(result),
        "zero_httpsse_errors":result["http_sse_errors"] == 0,
        "no_healthy_replica_ejections":result["healthy_ejections"] == 0,
        "zero_hard_false_positives":counters["hard_false_positive"] == 0,
        "all_l3_hits_correct":counters["l3_hits"] == counters["l3_hits_correct"],
        "all_cache_replays_exact_and_factual":counters["cache_hits"] == counters["cache_hits_replay_exact"]
            == counters["cache_hits_fact_correct"],
        "no_unexpected_new_replays":counters["new_cache_hits"] == 0,
        "all_bypass_compliant":counters["bypass_compliant"] == counters["bypass_total"],
        "steady_completion_ge_96pct":completion >= .96,
        "no_sustained_drift":no_drift,
        "p99_within_direct_c64":p99 is not None and direct_closed_p99 is not None and p99 <= direct_closed_p99,
        "l3_rerank_timeouts_lt_1pct":timeout < .01 and rerank_rate < .01,
        "no_overload":not overload,
    }
    return {"qualified":all(criteria.values()),"criteria":criteria,"overload_reasons":overload,
            "l3_timeout_pct":100*timeout,"rerank_timeout_pct":100*rerank_rate,
            "completion_pct":100*completion, "ttft_within_1000":p99 is not None and p99 <= 1000,
            "ttft_within_2x_direct":p99 is not None and same_rate_direct_p99 is not None and p99 <= 2*same_rate_direct_p99}


def reconcile(folder):
    result = runpy.run_path(str(ROOT / "verify_arm.py"))["analyze"](folder)
    measure.archive(folder)
    return result


def analyze_and_archive(folder):
    parser = ROOT / "verify_arm.py"
    mark = None
    deadline = time.monotonic()+360
    while time.monotonic() < deadline:
        try:
            revision = parser.stat().st_mtime_ns
            if revision != mark:
                mark = revision
                result = reconcile(folder)
                native.progress("arm_analyzed", arm=folder.name, requests=result["counts"]["records"],
                               success_rps=round(result["success_rps"],3), p99=result["native_ttft_ms"]["p99"],
                               correct=result["counts"]["deterministic_correct"], errors=result["http_sse_errors"],
                               valid=valid(result))
                return result
        except (ValueError, KeyError, OSError, TypeError, RuntimeError, AttributeError) as exc:
            native.progress("arm_analysis_pending_repair", arm=folder.name, reason=repr(exc))
        time.sleep(2)
    raise RuntimeError(f"Could not reconcile native evidence for {folder.name}")


def sweep_csv(rows):
    csv_path = ROOT/"ceiling-sweep.csv"
    fields = ("arm","target_rps","actual_arrival_rps","completed_rps","arrival_error_pct","dispatch_p99_ms",
              "in_flight_mean","in_flight_peak","ttft_avg_ms","ttft_p50_ms","ttft_p95_ms","ttft_p99_ms",
              "tpot_avg_ms","tpot_p99_ms","pure_origin_tpot_avg_ms","pure_origin_tpot_p99_ms","l3_hit_pct",
              "hard_false_positive","l3_timeout_pct","rerank_timeout_pct","errors","healthy_ejections",
              "correct_l3_hits","l3_hits","exact_l3_replays","origin_deterministic_correct",
              "origin_deterministic_strict_correct","origin_deterministic_complete",
              "qualified","within_direct_c64_p99","within_1000_ms","within_twice_direct_p99",
              "overload_reasons","sla_failed_criteria")
    with csv_path.open("w",newline="",encoding="utf8") as stream:
        out = csv.writer(stream)
        out.writerow(fields)
        for r in rows:
            c, q = r["counts"],r["qualification"]
            m, t = r["metrics"],r["native_ttft_ms"]
            out.writerow((r["name"],r["arrival_target_rps"],r["actual_arrival_rps"],r["completion_rps_in_window"],
                r["arrival_error_pct"],r["dispatch_ms"]["p99"],r["in_flight"]["avg"],r["in_flight"]["peak"],
                t["avg"],t["p50"],t["p95"],t["p99"],m["tpot"]["avg"],m["tpot"]["p99"],m["origin_tpot"]["avg"],
                m["origin_tpot"]["p99"],100*c["l3_hits"]/max(1,c["records"]),c["hard_false_positive"],q["l3_timeout_pct"],
                q["rerank_timeout_pct"],r["http_sse_errors"],r["healthy_ejections"],
                c["l3_hits_correct"],c["l3_hits"],c["l3_hits_replay_exact"],c["origin_deterministic_correct"],
                c["origin_deterministic_strict_correct"],c["origin_deterministic_complete"],
                q["qualified"],q["criteria"]["p99_within_direct_c64"],q["ttft_within_1000"],q["ttft_within_2x_direct"],
                "|".join(q["overload_reasons"]),"|".join(k for k,v in q["criteria"].items() if not v)))


def run(owned, stack, summary):
    runs = summary["runs"]
    def checkpoint():
        native.save(ROOT/"summary.json",summary)
        sweep_csv(summary["sweep"])
    direct = runs["closed_direct"]
    baseline = direct["success_rps"]
    r0 = max(20,20*round(.85*baseline*600/20))/600
    sequence = 12

    def pick_duration(rate,low,high,preferred):
        # The trace generator makes exact-mix groups of 20. Choose a
        # permitted duration so the resulting arrival rate stays within 1%.
        return min(range(low,high+1), key=lambda d: (
            abs(20*round(d*rate/20)/d-rate)/rate,abs(d-preferred)))
    for index in range(1,5):
        name = f"2A-calibration-{index:02}"
        seconds = pick_duration(r0,60,90,85)
        trace = measure.workload(name,seconds,r0,sequence)
        sequence += 1
        trial = analyze_and_archive(measure.arm(owned,stack,name,trace,seconds,False))
        summary["direct_rate_trials"].append(trial)
        checkpoint()
        if valid(trial) and trial["http_sse_errors"] == 0 and not overload_reasons(trial):
            break
        r0 = max(20,20*round(.90*r0*600/20))/600
    else:
        raise RuntimeError("No stable Direct rate was found at the calibration trials")

    r0 = trial["arrival_target_rps"]
    summary["r0_rps"] = r0
    trace = measure.workload("2A-fair",600,r0,sequence)
    sequence += 1
    for tag, is_gateway in (("direct",False),("gateway",True)):
        result = analyze_and_archive(measure.arm(owned,stack,"2A-"+tag,trace,600,is_gateway))
        runs["open_"+tag] = result
        checkpoint()
        if not valid(result):
            summary["status"] = "open_comparison_invalid"
            checkpoint()
            return
    gateway = runs["open_gateway"]
    if cache_violations(gateway):
        summary["status"] = "open_comparison_gate_failed"
        checkpoint()
        return
    direct_p99 = runs["open_direct"]["native_ttft_ms"]["p99"]
    closed_p99 = direct["native_ttft_ms"]["p99"]
    summary["sla"] = {"max_ttft_p99_ms":closed_p99, "benchmark":"DeepSeek Direct C64",
                      "reference_same_rate_direct_p99_ms":direct_p99,"completion_floor_pct":96}
    def evaluate(r):
        return qualification(r,closed_p99,direct_p99)

    gateway["qualification"] = evaluate(gateway)
    qualified = [gateway] if gateway["qualification"]["qualified"] else []
    lower_steady = r0 if not gateway["qualification"]["overload_reasons"] else None
    upper_break = None
    refinements = 0
    tested = []

    def step(rate, name):
        nonlocal sequence
        seconds = pick_duration(rate,145,165,150)
        trace = measure.workload(name,seconds,rate,sequence)
        sequence += 1
        row = analyze_and_archive(measure.arm(owned,stack,name,trace,seconds,True))
        row["qualification"] = evaluate(row)
        summary["sweep"].append(row)
        checkpoint()
        if not valid(row):
            raise RuntimeError(f"Dispatch/evidence outside bounds for {name}; no ceiling inferred")
        if violations := cache_violations(row):
            summary.update(status="open_sweep_safety_failed", cache_violations=violations)
            checkpoint()
            raise RuntimeError(f"Observed cache-policy violations in {name}: {violations}")
        tested.append(row)
        if row["qualification"]["qualified"]:
            qualified.append(row)
        return row

    for multiplier in (1,1.3,1.6,1.8,2,2.2,2.5,2.8,3,3.5,4,5,6,8):
        rate = baseline*multiplier
        row = step(rate,f"2B-step-{len(tested)+1:02}")
        if row["qualification"]["overload_reasons"]:
            upper_break = rate
            summary["r_break_first_observed_rps"] = rate
            summary["r_break_first_arm"] = row["name"]
            checkpoint()
            break
        lower_steady = rate

    if not qualified or lower_steady is None:
        for factor in (.75, .50):
            rate = r0 * factor
            if rate < 1:
                break
            row = step(rate, f"2B-sla-backoff-{len(tested)+1:02}")
            if lower_steady is None and not row["qualification"]["overload_reasons"]:
                lower_steady = rate
            if qualified and lower_steady is not None:
                break

    if upper_break is not None and lower_steady is not None:
        while refinements < 2 and (refinements == 0 or upper_break-lower_steady > 1):
            rate = (lower_steady+upper_break)/2
            row = step(rate,f"2B-break-refine-{refinements+1:02}")
            refinements += 1
            if row["qualification"]["overload_reasons"]:
                upper_break = rate
            else:
                lower_steady = rate
            summary["r_break_bracket"] = {"lower_no_detected_overload_rps":lower_steady,
                                          "upper_observed_overload_rps":upper_break,
                                          "binary_refinements":refinements}
            checkpoint()

    while refinements < 2 and qualified and upper_break is not None:
        low = max(row["arrival_target_rps"] for row in qualified)
        higher = [row["arrival_target_rps"] for row in [gateway,*tested]
                  if row["arrival_target_rps"]>low and not row["qualification"]["qualified"]]
        if not higher or min(higher)-low <= .5:
            break
        step((low+min(higher))/2,f"2B-sla-refine-{refinements+1:02}")
        refinements += 1

    summary["binary_refinements"] = refinements
    summary["r_break_rps"] = upper_break
    summary["last_non_overload_rps"] = lower_steady
    summary["r_sla_max_rps"] = max((row["arrival_target_rps"] for row in qualified),default=None)
    summary["relative_ceiling_to_direct_c64"] = summary["r_sla_max_rps"]/baseline if qualified else None
    checkpoint()
    if not qualified:
        summary["status"] = "no_qualified_sla_point"
        summary["confirmation_blocked"] = "No measured rate met the SLA during scouting"
        checkpoint()
        return
    rate = summary["r_sla_max_rps"]
    if upper_break is not None and rate >= .95*upper_break:
        rate = 20*round(.95*rate*600/20)/600
    summary["confirmation_target_rps"] = rate
    summary["confirmation_multiple_of_direct_c64"] = rate/baseline
    checkpoint()
    trace = measure.workload("2C-confirm",600,rate,sequence)
    confirmation = analyze_and_archive(measure.arm(owned,stack,"2C-confirm",trace,600,True))
    confirmation["qualification"] = evaluate(confirmation)
    runs["ceiling_confirmation"] = confirmation
    summary["status"] = "long_confirmation_pass" if confirmation["qualification"]["qualified"] else "long_confirmation_failed"
    checkpoint()
