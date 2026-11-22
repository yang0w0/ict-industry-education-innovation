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


def overload_reasons(result):
    reasons = []
    cap = result["arrival_target_rps"]
    if result["queue_growth"]:
        reasons.append("in_flight_growth")
    if result["ttft_growth"]:
        reasons.append("ttft_growth")
    if timed_out(result):
        reasons.append("request_timeout")
    busy = result["semantic"].get("l3_busy",0)
    if busy >= max(3,0.01*result["semantic"].get("lookups",0)):
        reasons.append("semantic_query_pool_busy")
    if result["completion_rps_in_window"] < .98*cap and (result["queue_growth"] or result["http_sse_errors"]):
        reasons.append("completion_deficit_under_load")
    return reasons


def qualification(result, direct_p99):
    counters = result["counts"]
    sem = result["semantic"]
    rerank = sem.get("request_observations",{}).get("rerank",{}).get("status",{})
    rerank_timeout = sum(n for key,n in rerank.items() if "timeout" in key or "deadline" in key)
    timeout = sem["l3_timeouts"]/max(1,sem["lookups"])
    rerank_timeout_rate = rerank_timeout/max(1,sem["stages"].get("rerank",0))
    threshold = result["native_ttft_ms"]["p99"]
    criteria = {
        "valid_dispatch":valid(result),
        "zero_httpsse_errors":result["http_sse_errors"] == 0,
        "deterministic_correct":counters["deterministic_correct"] == counters["deterministic"],
        "hot_output_valid":counters["hot_valid"] == counters["hot"],
        "zero_hard_false_positives":counters["hard_false_positive"] == 0,
        "all_new_requests_origin":counters["new_cache_hits"] == 0 and counters["new_confirmed_origin"] == counters["requested_to_origin"],
        "all_bypass_compliant":counters["bypass_compliant"] == counters["bypass_total"],
        "no_drift":not result["queue_growth"] and not result["ttft_growth"],
        "completion_ge_98pct":result["completion_rps_in_window"] >= .98*result["arrival_target_rps"],
        "p99_within_1000_ms":threshold is not None and threshold <= 1000,
        "l3_rerank_timeouts_lt_1pct":timeout < .01 and rerank_timeout_rate < .01,
    }
    overload = overload_reasons(result) if valid(result) else []
    if overload:
        criteria["no_overload"] = False
    return {"qualified":all(criteria.values()),"criteria":criteria,"overload_reasons":overload,
            "l3_timeout_pct":100*timeout,"rerank_timeout_pct":100*rerank_timeout_rate,
            "ttft_within_2x_direct":threshold is not None and direct_p99 is not None and threshold <= 2*direct_p99}


def analyze_and_archive(folder):
    parser = ROOT / "verify_arm.py"
    mark = None
    deadline = time.monotonic()+360
    while time.monotonic() < deadline:
        try:
            revision = parser.stat().st_mtime_ns
            if revision != mark:
                mark = revision
                result = runpy.run_path(str(parser))["analyze"](folder)
                measure.archive(folder)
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
              "hard_false_positive","l3_timeout_pct","rerank_timeout_pct","errors","qualified","within_twice_direct_p99",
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
                q["rerank_timeout_pct"],r["http_sse_errors"],q["qualified"],q["ttft_within_2x_direct"],
                "|".join(q["overload_reasons"]),"|".join(k for k,v in q["criteria"].items() if not v)))


def run(owned, stack, receipt, direct_folder, gateway_folder):
    summary = {"preflight": {"passed":sum(receipt["checks"].values()),"total":len(receipt["checks"])},
               "sealed_build":native.read(ROOT/"selected-build.json"),"runs":{},
               "direct_rate_trials":[],"sweep":[],"status":"running"}
    runs = summary["runs"]
    def checkpoint():
        native.save(ROOT/"summary.json",summary)
        sweep_csv(summary["sweep"])
    checkpoint()

    direct = analyze_and_archive(direct_folder)
    gateway = analyze_and_archive(gateway_folder)
    runs["closed_direct"],runs["closed_gateway"] = direct,gateway
    checkpoint()
    if not valid(direct) or not valid(gateway) or direct["success_rps"] <= 0:
        raise RuntimeError("Closed-loop traffic failed native evidence reconciliation")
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
        runs["open_"+tag] = analyze_and_archive(measure.arm(owned,stack,"2A-"+tag,trace,600,is_gateway))
        checkpoint()
    if not all(valid(runs["open_"+tag]) for tag in ("direct","gateway")):
        raise RuntimeError("Fair open-loop arm failed schedule/evidence requirements")
    direct_p99 = runs["open_direct"]["native_ttft_ms"]["p99"]
    runs["open_gateway"]["qualification"] = qualification(runs["open_gateway"],direct_p99)
    summary["r_break_rps"] = None
    summary["r_sla_max_rps"] = None
    qualified = [runs["open_gateway"]] if runs["open_gateway"]["qualification"]["qualified"] else []
    lower_steady = r0 if not overload_reasons(runs["open_gateway"]) else None
    upper_break = None
    tested = []
    def step(rate, name):
        nonlocal sequence
        seconds = pick_duration(rate,145,165,150)
        trace = measure.workload(name,seconds,rate,sequence)
        sequence += 1
        r = analyze_and_archive(measure.arm(owned,stack,name,trace,seconds,True))
        r["qualification"] = qualification(r,direct_p99)
        summary["sweep"].append(r)
        checkpoint()
        if not valid(r):
            raise RuntimeError(f"Dispatch/evidence outside bounds for {name}; no ceiling inferred")
        tested.append(r)
        if r["qualification"]["qualified"]:
            qualified.append(r)
        return r

    for multiplier in (1,1.3,1.6,1.8,2,2.3,2.6,3,3.5,4,5,6,8):
        rate = baseline*multiplier
        r = step(rate,f"2B-step-{len(tested)+1:02}")
        if r["qualification"]["overload_reasons"]:
            upper_break = rate
            break
        lower_steady = rate
    if upper_break is not None and lower_steady is not None:
        for _ in range(2):
            if upper_break-lower_steady <= 1:
                break
            rate = (lower_steady+upper_break)/2
            r = step(rate,f"2B-break-refine-{len(tested)+1:02}")
            if r["qualification"]["overload_reasons"]:
                upper_break = rate
            else:
                lower_steady = rate

    if not qualified:
        # Distinguish an intrinsic TTFT/answer floor from a capacity boundary.
        for factor in (.75,.50):
            rate = r0*factor
            if rate < 1:
                break
            step(rate,f"2B-sla-backoff-{len(tested)+1:02}")
            if qualified:
                break
    for _ in range(2):
        if not qualified:
            break
        low = max(r["arrival_target_rps"] for r in qualified)
        failed_above = [r["arrival_target_rps"] for r in [runs["open_gateway"],*tested]
                        if r["arrival_target_rps"]>low and not r["qualification"]["qualified"]]
        if not failed_above or min(failed_above)-low <= 1:
            break
        step((low+min(failed_above))/2,f"2B-sla-refine-{len(tested)+1:02}")

    summary["r_break_rps"] = upper_break
    summary["last_non_overload_rps"] = lower_steady
    summary["r_sla_max_rps"] = max((r["arrival_target_rps"] for r in qualified),default=None)
    summary["relative_ceiling_to_direct_c64"] = summary["r_sla_max_rps"]/baseline if qualified else None
    checkpoint()
    if qualified:
        rate = summary["r_sla_max_rps"]
        trace = measure.workload("2C-confirm",600,rate,sequence)
        confirmation = analyze_and_archive(measure.arm(owned,stack,"2C-confirm",trace,600,True))
        confirmation["qualification"] = qualification(confirmation,direct_p99)
        runs["ceiling_confirmation"] = confirmation
        summary["status"] = "long_confirmation_pass" if confirmation["qualification"]["qualified"] else "long_confirmation_failed"
    else:
        summary["status"] = "no_qualified_sla_point"
        summary["confirmation_blocked"] = "No measured rate met the SLA during scouting"
    checkpoint()
