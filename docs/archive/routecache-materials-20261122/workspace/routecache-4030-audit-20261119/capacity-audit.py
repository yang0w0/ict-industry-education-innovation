"""Reconcile client residency and engine work for all four D52 diagnostic tiers."""

import argparse
import json
from math import isclose, isfinite
from pathlib import Path
from statistics import mean

from replay import ARCHIVE, sha256


PORTS = {str(port) for port in range(19011, 19015)}
NS_PER_S = 1_000_000_000


def clipped_seconds(start, end, lo, hi):
    return max(0, min(end, hi) - max(start, lo)) / NS_PER_S


def occupancy(rows, lo, hi):
    elapsed = (hi - lo) / NS_PER_S
    if elapsed <= 0:
        raise ValueError("Client residency interval must be nonempty")
    phase = dict(origin_pre_first=0., origin_post_first=0., cache_hit=0., failed=0.)
    completions = dict(origin=0, cache_hit=0, failed=0)
    total = 0.
    for row in rows:
        start, end = row["start_ns"], row["end_ns"]
        if type(start) is not int or type(end) is not int or start >= end:
            raise ValueError("Request does not have an ordered start and terminal stamp")
        residence = clipped_seconds(start, end, lo, hi)
        total += residence
        if row["ok"] is not True:
            phase["failed"] += residence
            completions["failed"] += lo < end <= hi
        elif row["cache_status"] == "HIT":
            phase["cache_hit"] += residence
            completions["cache_hit"] += lo < end <= hi
        else:
            first = start + round(row["ttft_ms"] * 1e6)
            if not start <= first <= end:
                raise ValueError("Origin first-visible stamp is outside its client interval")
            phase["origin_pre_first"] += clipped_seconds(start, first, lo, hi)
            phase["origin_post_first"] += clipped_seconds(first, end, lo, hi)
            completions["origin"] += lo < end <= hi
    if not isclose(sum(phase.values()), total, abs_tol=1e-7):
        raise ValueError("Client residence phases do not partition observed time")
    return dict(window_s=elapsed, client_slot_seconds=phase, mean_inflight={k: v / elapsed for k, v in phase.items()},
                mean_total_inflight=total / elapsed, completions=completions,
                origin_completions_per_s=completions["origin"] / elapsed,
                cache_completion_share=completions["cache_hit"] / max(1, completions["cache_hit"] + completions["origin"]),
                cache_residency_share=phase["cache_hit"] / total if total else 0.)


def engine_load(counters, origins, seconds):
    if not PORTS.issubset(counters):
        raise ValueError("No exhaustive four-port native metrics")

    def delta(name):
        per_port = [[record["delta"] for key, record in counters[p].items() if key.split("{", 1)[0] == f"vllm:{name}"]
                    for p in PORTS]
        if any(len(values) != 1 or not isfinite(values[0]) or values[0] < 0 for values in per_port):
            raise ValueError(f"Native counter unavailable or decreasing: {name}")
        return sum(values[0] for values in per_port)

    stages = {}
    for name in ("request_queue_time_seconds", "request_prefill_time_seconds", "request_decode_time_seconds",
                 "inter_token_latency_seconds", "time_to_first_token_seconds", "e2e_request_latency_seconds"):
        count, total = delta(f"{name}_count"), delta(f"{name}_sum")
        if count == 0:
            raise ValueError(f"Zero denominator for {name}")
        stages[name] = dict(count=count, total_seconds=total, mean_ms=total * 1000 / count)
    for name in stages.keys() - {"inter_token_latency_seconds"}:
        if stages[name]["count"] != origins:
            raise ValueError(f"Client origins and native counts disagree: {name}")
    drafts = delta("spec_decode_num_drafts_total")
    drafted = delta("spec_decode_num_draft_tokens_total")
    accepted = delta("spec_decode_num_accepted_tokens_total")
    if drafts != stages["inter_token_latency_seconds"]["count"] or drafted != 3 * drafts or not 0 <= accepted <= drafted:
        raise ValueError("Native interval and MTP3 counters disagree")
    generated = delta("generation_tokens_total")
    return dict(stages=stages, generated_tokens=generated, generated_tokens_per_drain_second=generated / seconds,
                drafts=drafts, drafted_tokens=drafted, accepted_tokens=accepted, approximate_tokens_per_verification=1 + accepted / drafts)


def load_arm(archive, receipt, pair, role):
    job, name = receipt["job_id"], f"{pair['pair']}-{role}"
    root = archive / "results" / job
    sources = {}
    for filename in ("requests-audited.safe.jsonl", "analysis.json", "manifest.json"):
        relative = f"{name}/{filename}"
        source = root / name / filename
        actual = sha256(source)
        if actual != receipt["sha256"][relative]:
            raise ValueError(f"Archive hash mismatch: {source}")
        sources[filename] = actual
    arm = root / name
    analysis = json.loads((arm / "analysis.json").read_bytes())
    manifest = json.loads((arm / "manifest.json").read_bytes())
    with (arm / "requests-audited.safe.jsonl").open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    if len(rows) != analysis["counts"]["requests"] or analysis["issue_seconds"] != 60 or not manifest["full_attempts_retained"]:
        raise ValueError("Unexpected request coverage or window size")
    origins = [r for r in rows if r["ok"] is True and r["cache_status"] != "HIT"]
    hits = [r for r in rows if r["ok"] is True and r["cache_status"] == "HIT"]
    if (len(origins) != analysis["groups"]["generation"]["requests"] or len(hits) != analysis["groups"]["cache_hit"]["requests"]):
        raise ValueError("Cache cohorts disagree with native export")
    start_ns = min(r["start_ns"] for r in rows)
    end_ns = max(r["end_ns"] for r in rows)
    seconds = (end_ns - start_ns) / NS_PER_S
    flat = pair["arms"][role]["flat"]
    scalar_tpot = mean(r["delivery_tpot_ms"] for r in origins)
    if not (isclose(scalar_tpot, flat["origin_tpot_mean_ms"]) and isclose(len(origins + hits) / seconds, flat["rps"])):
        raise ValueError("Recomputed client metrics do not match pair")
    client_mean = dict(origin_post_first_ms=mean((r["end_ns"] - r["start_ns"]) / 1e6 - r["ttft_ms"] for r in origins),
                       origin_ttft_ms=mean(r["ttft_ms"] for r in origins),
                       cache_e2e_ms=mean((r["end_ns"] - r["start_ns"]) / 1e6 for r in hits) if hits else None)
    engine = engine_load(analysis["prometheus"], len(origins), seconds)
    native_first = engine["stages"]["time_to_first_token_seconds"]["mean_ms"]
    return dict(sources_sha256=sources, input_sha256=manifest["input_sha256"], full_client_s=seconds,
                full_client_metrics=flat, requests=len(rows), origin_requests=len(origins), cache_hits=len(hits),
                transport_or_completion_failures=len(rows) - len(origins + hits), client_phase_means=client_mean,
                client_minus_native_first_token_mean_ms=client_mean["origin_ttft_ms"] - native_first,
                full_origin_completion_rps=len(origins) / seconds,
                residency=occupancy(rows, start_ns, end_ns),
                steady_15_to_55s=occupancy(rows, start_ns + 15 * NS_PER_S, start_ns + 55 * NS_PER_S),
                engine=engine)


def audit(archive, c):
    job = f"c{c}-b216-mtp3-kv45-20261118-a" if c <= 64 else "mtp3-kv45-ka-20261118-a"
    receipt_path = archive / "acceptance" / f"{job}-diagnostic.json"
    receipt = json.loads(receipt_path.read_bytes())
    pair = receipt["tiers"][f"C{c}"]["pairs"][1]
    arms = {role: load_arm(archive, receipt, pair, role) for role in "DG"}
    direct, gateway = (arms[role] for role in "DG")
    if direct["input_sha256"] != gateway["input_sha256"]:
        raise ValueError("D/G arms use different inputs")
    target = .70 * direct["full_client_metrics"]["origin_tpot_mean_ms"]
    observed = gateway["full_client_metrics"]["origin_tpot_mean_ms"]
    efficient = gateway["engine"]["approximate_tokens_per_verification"]
    packet_ms = gateway["engine"]["stages"]["inter_token_latency_seconds"]["mean_ms"]
    ideal_tpot = observed * efficient / 4
    phase = gateway["client_phase_means"]
    native_stages = gateway["engine"]["stages"]
    half_clients_in_cache = None
    no_external_queue = None
    if phase["cache_e2e_ms"] is not None:
        post_first = phase["origin_post_first_ms"]
        # Under fixed class times, erase all origin pre-first residence and
        # solve for a 50% cached share of client time. This is a workload model,
        # with no claim about physical scheduler-slot times.
        half_clients_in_cache = post_first / (post_first + phase["cache_e2e_ms"])
        hit_ratio = gateway["steady_15_to_55s"]["cache_completion_share"]
        service_s = (1 - hit_ratio) * native_stages["e2e_request_latency_seconds"]["mean_ms"] / 1000
        service_s += hit_ratio * phase["cache_e2e_ms"] / 1000
        demand = c * (1 - hit_ratio) / service_s
        decode_only_supply = pair["native_slots"] * 1000 / native_stages["request_decode_time_seconds"]["mean_ms"]
        no_external_queue = dict(steady_hit_ratio=hit_ratio, hypothetical_origin_rps_at_native_latency=demand,
                                 decode_only_origin_capacity_upper_at_observed_duration=decode_only_supply,
                                 demand_to_capacity_ratio=demand / decode_only_supply)
    matched = None
    if c >= 128:
        path = archive / "analysis" / f"mtp3-kv45-ka-r2-C{c}-origin-pairs.json"
        comparable = json.loads(path.read_bytes())["equal_output_and_tokens_after_opening_second"]
        n = comparable["pairs"]
        if not (n > 0 and all(comparable[k]["origin_tpot_ms"]["n"] == n for k in ("direct", "gateway"))):
            raise ValueError("Matched-origin denominators disagree")
        matched = dict(source_sha256=sha256(path), n=n, direct_ms=comparable["direct"]["origin_tpot_ms"]["mean"],
                       gateway_ms=comparable["gateway"]["origin_tpot_ms"]["mean"])
    return dict(pair=pair["pair"], native_slots=pair["native_slots"], receipt_sha256=sha256(receipt_path),
                arms=arms, hypothetical_hit_ratio_for_half_client_time_with_zero_origin_ttft=half_clients_in_cache,
                conditional_closed_loop_without_external_queue=no_external_queue, matched_steady_tpot_equal_output=matched,
                tpot_30pct=dict(target_ms=target, observed_ms=observed, ideal_at_perfect_mtp_and_fixed_step_ms=ideal_tpot,
                                required_native_interval_ms_at_current_yield=packet_ms * target / observed,
                                required_native_interval_ms_at_perfect_yield=packet_ms * target / ideal_tpot,
                                observed_mean_native_gap_ms=packet_ms))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, default=ARCHIVE)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    results = dict(scope="Observed client residency and drained native counter differences in each paired 60-second diagnostic.",
                   tiers={f"C{c}": audit(args.archive, c) for c in (32, 64, 128, 256)})
    args.out.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
