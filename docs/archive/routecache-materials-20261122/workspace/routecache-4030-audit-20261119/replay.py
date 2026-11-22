"""Recompute latency budgets from the hashed D52 600-second trace exports."""

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import gzip
from hashlib import file_digest
import json
from math import ceil, floor, isfinite
from pathlib import Path
from statistics import mean


ARCHIVE = Path(__file__).resolve().parent.parent / "routecache-d52-latency-loop-20261118"
LONG = "c64-pair600-b216-mtp3-20261118-a"
KEYS = {
    "ttft": "client_audited_ttft_ms",
    "tpot": "client_origin_delivery_tpot_ms",
    "semantic": "gateway_phase_cache_semantic_ms",
    "enqueue": "client_issue_to_engine_enqueue_ms",
    "handoff": "http_engine_handoff_to_Q_ms",
    "scheduler": "engine_enqueue_to_schedule_ms",
    "step": "engine_schedule_to_core_first_ms",
    "result": "engine_step_accepted_worker_return_to_step_return_ms",
    "actual_decode": "engine_core_first_to_last_output_ms",
}


def quantile(sorted_values, fraction):
    if not sorted_values:
        return None
    index = (len(sorted_values) - 1) * fraction
    lo, hi = floor(index), ceil(index)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (index - lo)


def distribution(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return {"n": 0}
    return dict(n=len(values), min=values[0], mean=mean(values),
                p50=quantile(values, .50), p95=quantile(values, .95),
                p99=quantile(values, .99), max=values[-1])


def stage(row, key):
    return row["stages_ms"].get(KEYS.get(key, key))


def sha256(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def load_trace(folder, role, source_hashes, first_pass_size):
    path = folder / f"{role}-requests.safe.jsonl.gz"
    digest = sha256(path)
    if digest != source_hashes[path.name]:
        raise ValueError(f"Hash differs: {path.name}")
    first_pass, seen, counts, all_ttft, wrap_ttft = [], set(), Counter(), [], []
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for ordinal, line in enumerate(stream):
            row = json.loads(line)
            if row["issue_rank"] != ordinal + 1 or row["role"] != role:
                raise ValueError(f"Unexpected role or issue rank at {path.name}:{ordinal + 1}")
            session = row["session_number"]
            if type(session) is not int or session < 0 or session in seen:
                raise ValueError(f"Invalid or duplicate session at {path.name}:{ordinal + 1}")
            seen.add(session)
            ttft = stage(row, "ttft")
            if ttft is None or not isfinite(ttft) or ttft < 0:
                raise ValueError(f"Missing or invalid TTFT at {path.name}:{ordinal + 1}")
            counts["requests"] += 1
            counts["transport_success"] += row["http_status"] == 200 and row["quality"]["done"] is True
            counts["truncated"] += row["quality"]["truncated"] is True
            all_ttft.append(ttft)
            if session < first_pass_size:
                first_pass.append(row)
            else:
                counts["wrap_exact"] += row.get("cache_layer") in {"L1", "L2"}
                counts["wrap_wrong"] += row["quality"]["oracle_ok"] is False
                wrap_ttft.append(ttft)
    if seen != set(range(len(seen))):
        raise ValueError(f"Non-contiguous session sequence in {path.name}")
    return first_pass, dict(counts), distribution(all_ttft), distribution(wrap_ttft)


def tpot_summary(rows):
    client, engine_proxy, difference, tokens, formula_error = [], [], [], [], []
    for row in rows:
        value, count = stage(row, "tpot"), row.get("native_output_token_count")
        if value is None or not isinstance(count, int) or count < 2:
            continue
        client.append(value)
        tokens.append(count)
        visible = stage(row, "client_visible_decode_ms")
        if visible is not None:
            formula_error.append(abs(value - visible / (count - 1)))
        decode = stage(row, "actual_decode")
        if decode is not None:
            proxy = decode / (count - 1)
            engine_proxy.append(proxy)
            difference.append(value - proxy)
    return dict(total=len(rows), client=distribution(client), engine_proxy=distribution(engine_proxy),
                delivery_minus_engine_proxy=distribution(difference), output_tokens=distribution(tokens),
                client_formula_absolute_error=distribution(formula_error))


def engine_intervals(rows, gpu_by_port):
    events = defaultdict(Counter)
    ready = []
    for row in rows:
        stamps = row.get("engine", {}).get("monotonic_ns", {})
        start, end = stamps.get("core_first"), stamps.get("last_core_output")
        port, tpot = row.get("engine_port"), stage(row, "tpot")
        if not (isinstance(start, int) and isinstance(end, int) and end > start
                and port in gpu_by_port and tpot is not None):
            continue
        gpu = gpu_by_port[port]
        for key in (("replica", port), ("gpu", gpu)):
            events[key][start] += 1
            events[key][end] -= 1
        ready.append((row, port, gpu, start, end, tpot))

    def integral_series(delta):
        timestamps = sorted(delta)
        areas, counts, active, area = [], [], 0, 0
        last = timestamps[0]
        for stamp in timestamps:
            area += (stamp - last) * active
            active += delta[stamp]
            areas.append(area)
            counts.append(active)
            last = stamp
        if active != 0 or min(counts) < 0:
            raise ValueError("Unbalanced engine coverage intervals")
        return timestamps, areas, counts

    integrals = {key: integral_series(delta) for key, delta in events.items()}

    def area_at(key, stamp):
        times, areas, counts = integrals[key]
        index = bisect_right(times, stamp) - 1
        return 0 if index < 0 else areas[index] + (stamp - times[index]) * counts[index]

    result = {}
    for row, port, gpu, start, end, tpot in ready:
        total = (area_at(("gpu", gpu), end) - area_at(("gpu", gpu), start)) / (end - start)
        local = (area_at(("replica", port), end) - area_at(("replica", port), start)) / (end - start)
        result[row["session_number"]] = (total, total - local, tpot)
    return result


def pressure_summary(samples):
    buckets = defaultdict(list)
    for total, sibling, tpot in samples.values():
        buckets[int(total // 8) * 8].append((sibling, tpot))
    return {f"{key}-{key + 8}": dict(tpot=distribution(t for _, t in values),
                                     sibling=distribution(s for s, _ in values))
            for key, values in sorted(buckets.items())}


def source_spans(row):
    ttft = stage(row, "ttft")
    semantic = stage(row, "semantic") or 0
    if row["group"] != "origin":
        if not 0 <= semantic <= ttft:
            raise ValueError("Hit semantic stage extends beyond TTFT")
        return ttft, semantic, 0, 0, 0, 0, 0
    if row["coverage"]["engine_status"] != "complete_chain":
        raise ValueError("Origin lacks a complete client/engine chain")
    enqueue, handoff, scheduler, step = (stage(row, key) for key in ("enqueue", "handoff", "scheduler", "step"))
    stages = row["stages_ms"]
    result = stage(row, "result")
    if not (0 <= semantic <= enqueue - handoff and 0 <= handoff <= enqueue
            and 0 <= scheduler and 0 <= step and all(isfinite(v) for v in (enqueue, handoff, scheduler, step))):
        raise ValueError("Source spans do not fit the serial origin chain")
    post = stages["engine_core_first_to_sse_first_ms"] + stages["engine_sse_first_to_client_visible_ms"]
    if abs(ttft - enqueue - scheduler - step - post) > .001:
        raise ValueError("Visible first-token chain does not close")
    if result is not None and not 0 <= result <= step:
        raise ValueError("Worker-return envelope is outside S→E")
    return ttft, semantic, enqueue, handoff, scheduler, step, result or 0


def replay(rows, gates):
    spans = list(map(source_spans, rows))
    scenarios = defaultdict(list)
    for row, (ttft, sem, intake, hq, wait, step, result) in zip(rows, spans):
        scenarios["measured"].append(ttft)
        scenarios["zero_first64_only"].append(0 if row["issue_rank"] <= 64 else ttft)
        scenarios["zero_l3"].append(ttft - sem)
        scenarios["cap_handoff_50"].append(ttft - max(0, hq - 50))
        scenarios["zero_l3_and_cap_handoff_50"].append(ttft - sem - max(0, hq - 50))
        scenarios["zero_intake_or_hit_l3"].append(ttft - (intake if intake else sem))
        scenarios["zero_intake_queue_or_hit_l3"].append(ttft - (intake + wait if intake else sem))
        scenarios["zero_l3_handoff50_worker_return_to_step_return"].append(ttft - sem - max(0, hq - 50) - result)
        scenarios["zero_l3_handoff50_step"].append(ttft - sem - max(0, hq - 50) - step)
    output = {}
    tail = len(rows) - ceil(.99 * len(rows))
    group = ["origin_" + r["input_kind"] if r["group"] == "origin" else r["group"] for r in rows]
    for name, values in scenarios.items():
        output[name] = dict(ttft=distribution(values), nearest_rank_tail_budget=tail,
                            at_or_above={gate: dict(Counter(g for g, v in zip(group, values) if v >= target))
                                         for gate, target in gates.items()})

    def required_step_reduction(base, target):
        def p99(retained):
            return quantile(sorted(value - (1 - retained) * span[5] for value, span in zip(base, spans)), .99)
        if p99(1) <= target:
            return 0
        if p99(0) > target:
            return None
        low, high = 0.0, 1.0
        for _ in range(26):
            middle = (low + high) / 2
            if p99(middle) <= target:
                low = middle
            else:
                high = middle
        return 1 - low

    reductions = {name: {gate: required_step_reduction(scenarios[name], target) for gate, target in gates.items()}
                  for name in ("measured", "zero_l3_and_cap_handoff_50", "zero_intake_queue_or_hit_l3")}
    return output, reductions


def stage_profile(rows):
    keys = (*KEYS, "client_wall_issue_to_gateway_handler_ms", "gateway_phase_gateway_auth_ms",
            "gateway_phase_gateway_parse_ms", "gateway_phase_cache_exact_ms", "gateway_handler_to_last_dispatch_ms",
            "gateway_route_decision_ms", "gateway_phase_batch_wait_ms", "gateway_phase_upstream_headers_ms",
            "gateway_phase_first_token_ms", "gateway_upstream_visible_to_downstream_flush_ms",
            "semantic_admission_wait_ms", "semantic_embedding_caller_ms", "semantic_vector_caller_ms",
            "semantic_rerank_caller_ms", "http_I_to_http_body_ms", "http_body_to_engine_handoff_ms",
            "engine_core_first_to_sse_first_ms", "engine_sse_first_to_client_visible_ms",
            "engine_step_first_submit_to_first_worker_enter_ms", "engine_step_accepted_worker_enter_to_return_ms")
    return dict(total=len(rows), metrics={key: distribution(stage(row, key) for row in rows) for key in keys})


def long_window(archive):
    folder = archive / "results" / LONG
    hashes = {}
    for line in (folder / "SHA256SUMS.txt").read_text(encoding="utf-8-sig").splitlines():
        digest, name = line.split(maxsplit=1)
        hashes[name] = digest
    for name in ("D-native-command.safe.json", "G-native-command.safe.json", "resident-services.safe.json", "summary.json"):
        if sha256(folder / name) != hashes[name]:
            raise ValueError(f"Hash differs: {name}")
    commands = {role: json.loads((folder / f"{role}-native-command.safe.json").read_bytes()) for role in "DG"}
    plan = json.loads((folder / "summary.json").read_bytes())["plan"]
    if not (commands["D"]["input_sha256"] == commands["G"]["input_sha256"] == plan["input_sha256"]):
        raise ValueError("Different input streams")
    services = json.loads((folder / "resident-services.safe.json").read_bytes())["services"].values()
    gpu_by_port = {svc["port"]: int(svc["gpu_index"]) for svc in services if "configured_native_slots" in svc}
    first_pass_size = plan["input_rows"]
    d, d_counts, d_full, _ = load_trace(folder, "D", hashes, first_pass_size)
    g, g_counts, g_full, wrap = load_trace(folder, "G", hashes, first_pass_size)
    by_session = {r["session_number"]: r for r in g}
    common = [by_session[r["session_number"]] for r in d]
    if len(g) != first_pass_size or any(a["input_kind"] != b["input_kind"] for a, b in zip(d, common)):
        raise ValueError("The common input prefix cannot be aligned by session number")
    d_origin = [r for r in d if r["group"] == "origin"]
    g_origin = [r for r in g if r["group"] == "origin"]
    pairs = [(a, b) for a, b in zip(d, common) if a["group"] == b["group"] == "origin"]
    good_equal_pairs = [(a, b) for a, b in pairs if a["quality"]["oracle_ok"] is True
                        and b["quality"]["oracle_ok"] is True
                        and a["native_output_token_count"] == b["native_output_token_count"]]
    baseline_p99 = d_full["p99"]
    gates = {"40pct": .60 * baseline_p99, "30pct": .70 * baseline_p99, "absolute_300": 300}
    scenarios, reductions = replay(common, gates)
    cohorts = dict(D=d, G_first=g, G_common=common, G_origin=g_origin,
                   G_l3_hit=[r for r in g if r.get("cache_layer") == "L3"],
                   G_open_origin=[r for r in g[:64] if r["group"] == "origin"],
                   G_steady_origin=[r for r in g_origin if r["nominal_minute"] >= 2],
                   G_common_tail=sorted(common, key=lambda r: stage(r, "ttft"), reverse=True)[:ceil(.01 * len(common))])
    cohort_counts = {k: {"paths": dict(Counter(r["group"] + "_" + r["input_kind"] for r in v)),
                         "ports": dict(Counter(r["engine_port"] for r in v if r.get("engine_port"))),
                         "wrong": sum(r["quality"]["oracle_ok"] is False for r in v)} for k, v in cohorts.items()}
    d_pressure = engine_intervals(d_origin, gpu_by_port)
    g_pressure = engine_intervals(g_origin, gpu_by_port)
    pressures = {}
    for level, select in (("all", pairs), ("correct_equal_token_count", good_equal_pairs)):
        buckets = defaultdict(list)
        for a, b in select:
            da, gb = d_pressure.get(a["session_number"]), g_pressure.get(b["session_number"])
            if da is None or gb is None:
                continue
            delta = gb[0] - da[0]
            key = "at_least_8_fewer" if delta <= -8 else "at_least_8_more" if delta >= 8 else "within_8"
            buckets[key].append((delta, da[2] - gb[2]))
        pressures[level] = {k: dict(load_delta=distribution(d for d, _ in v),
                                    tpot_saved=distribution(t for _, t in v)) for k, v in buckets.items()}
    wanted = ("G_open_origin", "G_common_tail")
    step_diagnostics = {}
    for cohort in wanted:
        grouped = defaultdict(list)
        for row in cohorts[cohort]:
            counts = row.get("engine", {}).get("step_counts", {})
            if "accepted_step_prefill_rows" in counts:
                grouped[(row["engine_port"], counts["accepted_step_decode_rows"] > 0)].append(row)
        step_diagnostics[cohort] = {f"{port}:{'mixed' if mixed else 'no_decode_rows'}": {
            "request_prefill_rows": distribution(r["engine"]["step_counts"]["planned_request_prefill_rows"] for r in v),
            "request_prefill_rows_total": sum(r["engine"]["step_counts"]["planned_request_prefill_rows"] for r in v),
            "schedule_to_core_first": distribution(stage(r, "step") for r in v),
            "worker_return_to_step_return": distribution(stage(r, "result") for r in v),
        } for (port, mixed), v in grouped.items()}
    return dict(input_sha256=plan["input_sha256"], source_hashes=hashes, ports_to_gpu=gpu_by_port,
                long_counts=dict(D=d_counts, G=g_counts), observed_ttft=dict(D=d_full, G=g_full, G_wrap=wrap),
                ttft_gates_ms=gates, profiles={k: stage_profile(v) for k, v in cohorts.items()},
                cohort_counts=cohort_counts, step_diagnostics=step_diagnostics, fixed_trace=scenarios,
                uniform_engine_step_reduction_required=reductions,
                tpot=dict(D_all=tpot_summary(d_origin), G_first=tpot_summary(g_origin),
                          D_common_origins=tpot_summary([a for a, _ in pairs]),
                          G_common_origins=tpot_summary([b for _, b in pairs]),
                          D_correct_equal_tokens=tpot_summary([a for a, _ in good_equal_pairs]),
                          G_correct_equal_tokens=tpot_summary([b for _, b in good_equal_pairs])),
                observed_decode_residency=dict(D=pressure_summary(d_pressure), G=pressure_summary(g_pressure),
                                               same_input_pairs=pressures))


def short_windows(archive):
    names = ("ctl-20261118-a", "c32-b216-mtp3-kv45-20261118-a", "c64-b216-mtp3-kv45-20261118-a",
             "mtp3-kv45-ka-20261118-a", "steady-20261118-a", "humming-corroboration-close-20261118-b",
             "prefill2048-20261118-a")
    results = []
    for name in names:
        path = archive / "acceptance" / f"{name}-diagnostic.json"
        receipt = json.loads(path.read_bytes())
        jit_path = archive / "analysis" / f"{name}-jit.json"
        jit_windows = json.loads(jit_path.read_bytes())["windows"] if jit_path.is_file() else {}
        item = dict(job=name, receipt_sha256=sha256(path), formal=receipt["formal_acceptance"],
                    candidate_sha256=receipt["candidate_sha256"], pairs=[])
        for tier in receipt["tiers"].values():
            for pair in tier["pairs"]:
                baseline, gateway = (pair["arms"][arm]["flat"] for arm in "DG")
                false_checks = [k for k, v in pair["checks"].items() if v is not True]
                jit_counts = {}
                for arm in "DG":
                    window = jit_windows.get(f"{pair['pair']}-{arm}")
                    jit_counts[arm] = None if window is None else sum(
                        timestamp >= 0 for port in window.values()
                        for timestamp in port["first_warning_seconds_from_issue"].values())
                item["pairs"].append(dict(id=pair["pair"], status=pair["status"], false_checks=false_checks,
                                          D=baseline, G=gateway, jit_first_warnings_after_issue=jit_counts))
        results.append(item)
    return results


def short_c64_original(archive):
    trial = "c64-b216-mtp3-kv45-20261118-a"
    root = archive / "results" / trial
    receipt = json.loads((archive / "acceptance" / f"{trial}-diagnostic.json").read_bytes())
    definitions = {"drafts": "vllm:spec_decode_num_drafts_total",
                   "draft_tokens": "vllm:spec_decode_num_draft_tokens_total",
                   "accepted": "vllm:spec_decode_num_accepted_tokens_total"}
    results = {}
    for role in "DG":
        name = f"C64-{trial}-r2-{role}"
        paths = [root / name / filename for filename in ("requests-audited.safe.jsonl", "analysis.json")]
        for path in paths:
            if sha256(path) != receipt["sha256"][path.relative_to(root).as_posix()]:
                raise ValueError(f"60-second source hash differs: {path.name}")
        with paths[0].open(encoding="utf-8") as source:
            rows = [json.loads(line) for line in source]
        official = receipt["tiers"]["C64"]["pairs"][1]["arms"][role]["flat"]
        ttft = distribution(row["ttft_ms"] for row in rows if row["ok"])
        tpot = distribution(row["delivery_tpot_ms"] for row in rows if row["ok"] and row["cache_status"] != "HIT")
        if abs(ttft["p99"] - official["ttft_p99_ms"]) > 1e-7 or abs(tpot["mean"] - official["origin_tpot_mean_ms"]) > 1e-7:
            raise ValueError("60-second raw requests and receipt disagree")
        start = min(row["start_ns"] for row in rows)
        open_ttft = [row["ttft_ms"] for row in rows if row["ok"] and row["start_ns"] - start < 1_000_000_000]
        steady_ttft = [row["ttft_ms"] for row in rows if row["ok"] and row["start_ns"] - start >= 1_000_000_000]
        prometheus = json.loads(paths[1].read_bytes())["prometheus"]
        metrics = {key: sum(value["delta"] for port in prometheus.values() for metric, value in port.items()
                            if metric.split("{", 1)[0] == name) for key, name in definitions.items()}
        if metrics["drafts"] <= 0 or not 0 <= metrics["accepted"] <= metrics["draft_tokens"] <= 3 * metrics["drafts"]:
            raise ValueError("Unexpected MTP3 counters")
        result_tokens_per_draft = 1 + metrics["accepted"] / metrics["drafts"]
        results[role] = dict(ttft=ttft, tpot=tpot, open_ttft=distribution(open_ttft),
                             steady_ttft=distribution(steady_ttft),
                             p99_with_first_second_zeroed_ms=distribution(steady_ttft + [0] * len(open_ttft))["p99"],
                             draft_counters=metrics, idealized_tokens_per_draft=result_tokens_per_draft,
                             tpot_at_perfect_acceptance_and_fixed_step_ms=tpot["mean"] * result_tokens_per_draft / 4,
                             counts_over_ttft_gate={
                                 k: {"first_second": sum(v > threshold for v in open_ttft),
                                     "after_first_second": sum(v > threshold for v in steady_ttft)}
                                 for k, threshold in (("40pct", .60 * receipt["tiers"]["C64"]["pairs"][1]["arms"]["D"]["flat"]["ttft_p99_ms"]),
                                                      ("absolute_300", 300))})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = dict(long_window=long_window(args.archive), short_windows=short_windows(args.archive),
                  short_c64_original=short_c64_original(args.archive))
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
