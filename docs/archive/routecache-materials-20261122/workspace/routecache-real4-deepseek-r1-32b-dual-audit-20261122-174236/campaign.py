"""Enforce the closed-loop acceptance gate before the open-loop stages."""
import measure
import native
import open_campaign as opening

ROOT = native.ROOT

def run(owned, stack, receipt):
    summary = {"preflight": {"passed": sum(receipt["checks"].values()), "total": len(receipt["checks"])},
               "sealed_build": native.read(ROOT / "selected-build.json"),
               "runs": {}, "direct_rate_trials": [], "sweep": [], "status": "running"}
    runs = summary["runs"]

    def checkpoint():
        native.save(ROOT / "summary.json", summary)
        opening.sweep_csv(summary["sweep"])

    checkpoint()
    direct_folder = measure.arm(owned, stack, "1A-direct-c64", measure.ARCHIVED, 600, False)
    direct = opening.analyze_and_archive(direct_folder)
    runs["closed_direct"] = direct
    if not opening.valid(direct) or direct["success_rps"] <= 0:
        summary["status"] = "c64_direct_failed"
        checkpoint()
        native.progress("c64_gate_failed", arm="1A-direct-c64", reason="invalid_or_failed_control")
        return
    checkpoint()

    folder = measure.arm(owned, stack, "1B-gateway-c64", measure.ARCHIVED, 600, True)
    live = native.read(folder / "c64-live-evidence.json")
    if live["stop_reason"] and not (folder / "aiperf/profile_export_raw.jsonl").is_file():
        measure.archive(folder)
        summary["status"], summary["c64_live_evidence"] = "c64_aborted", live
        checkpoint()
        return
    if live["stop_reason"]:
        try:
            gateway = opening.reconcile(folder)
        except (ValueError, KeyError, OSError, TypeError, RuntimeError) as exc:
            measure.archive(folder)
            summary["status"], summary["c64_live_evidence"] = "c64_aborted", live
            summary["c64_analysis_error"] = repr(exc)
            checkpoint()
            return
    else:
        gateway = opening.analyze_and_archive(folder)
    runs["closed_gateway"] = gateway
    error_rate = gateway["http_sse_errors"] / max(1, gateway["counts"]["records"])
    rerank_rate = opening.rerank_timeout_rate(gateway)
    healthy_ejections = sum(event["breaker"] == "open" and event["previous"] != "open" and event["healthy"]
                            for event in live["breaker_transitions"])
    ttft_a, ttft_b = [r["native_ttft_ms"]["p99"] for r in (direct, gateway)]
    # A five-percent relative difference in each requested performance metric
    # is the prespecified practical threshold for the phrase "materially better".
    criteria = {
        "native_evidence_valid": opening.valid(gateway),
        "gateway_http_sse_error_rate_lt_0_5pct": error_rate < .005,
        "no_healthy_replica_ejections": healthy_ejections == 0,
        "no_hard_negative_false_hits": gateway["counts"]["hard_false_positive"] == 0,
        "cache_hits_match_verified_anchors": gateway["counts"]["cache_hits"] == gateway["counts"]["cache_hits_replay_exact"]
            == gateway["counts"]["cache_hits_fact_correct"],
        "all_bypass_compliant": gateway["counts"]["bypass_compliant"] == gateway["counts"]["bypass_total"],
        "rerank_timeout_rate_lt_1pct": rerank_rate < .01,
        "success_rps_at_least_5pct_better": gateway["success_rps"] >= 1.05 * direct["success_rps"],
        "ttft_p99_at_least_5pct_better": ttft_a is not None and ttft_b is not None and ttft_b <= .95 * ttft_a,
        "no_early_stop": live["stop_reason"] is None,
    }
    summary["c64_gate"] = {"passed": all(criteria.values()), "criteria": criteria,
        "error_pct": error_rate * 100, "rerank_timeout_pct": rerank_rate * 100,
        "healthy_replica_ejections": healthy_ejections,
        "threshold_for_practical_improvement_pct": 5}
    summary["c64_live_evidence"] = live
    checkpoint()
    if not all(criteria.values()):
        summary["status"] = "c64_gate_failed"
        checkpoint()
        native.progress("c64_gate_failed", arm=folder.name, failed=[key for key, ok in criteria.items() if not ok],
                        error_pct=round(error_rate*100, 3), rerank_timeout_pct=round(rerank_rate*100, 3))
        return
    native.progress("c64_gate_passed", success_rps=gateway["success_rps"], ttft_p99=ttft_b)
    opening.run(owned, stack, summary)
