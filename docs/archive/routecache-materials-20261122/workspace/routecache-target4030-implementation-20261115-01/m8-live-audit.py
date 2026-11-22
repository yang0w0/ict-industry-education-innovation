"""Read-only M8 diagnostics over receipt.state=complete B windows only."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
MEMOS = ("embedding", "profile_embedding", "rerank")
GAUGES = ("entries", "flights", "waiters")


def read_stable(path, evidence):
    before = path.stat()
    raw = path.read_bytes()
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise RuntimeError(f"closed evidence changed while reading: {path}")
    evidence[str(path)] = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    return raw


def read_json(path, evidence):
    return json.loads(read_stable(path, evidence).decode("utf-8-sig"))


def delta_map(before, after):
    result = {key: value - before.get(key, 0) for key, value in after.items()}
    if any(value < 0 for value in result.values()):
        raise RuntimeError("unexpected counter regression in an independent process window")
    return result


def percent(numerator, denominator):
    return 100 * numerator / denominator if denominator else None


def nr(values, numerator, denominator=100):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[(numerator * len(ordered) + denominator - 1) // denominator - 1]


def find_margin(value):
    if isinstance(value, dict):
        if value.get("stage") == "margin_audit":
            yield value
        for child in value.values():
            yield from find_margin(child)
    elif isinstance(value, list):
        for child in value:
            yield from find_margin(child)


def analyze_window(folder, receipt, evidence):
    before = read_json(folder / "cache-before.json", evidence)["body"]["semantic_l3"]
    after = read_json(folder / "cache-after.json", evidence)["body"]["semantic_l3"]
    analysis = read_json(folder / "analysis.json", evidence)
    requests = read_json(folder / "requests-audited.json", evidence)
    read_json(folder / "closures.json", evidence)
    config = read_json(folder.parent.parent / "configs" / (folder.name + ".json"), evidence)
    l3 = config.get("cache", {}).get("l3", {})
    config_witness = {key: l3.get(key) for key in ("mode", "sync_budget_ms", "profile_queue_capacity", "canonical_rerank_order", "coalesce_profiles")}
    config_witness["score"] = l3.get("score")
    observations = sum(isinstance(row.get("gateway_observation"), dict) for row in requests)
    reasons_by_cohort = {}
    for cohort in ("REPEAT", "NEW"):
        reasons_by_cohort[cohort] = dict(Counter((row.get("gateway_observation") or {}).get("semantic_reason", "UNOBSERVED")
                                               for row in requests if row["cohort"] == cohort))
    margins = list(find_margin(requests))
    structured_logs, log_errors = [], 0
    for line in read_stable(folder / "gateway.log", evidence).decode("utf-8-sig", errors="replace").splitlines():
        if not line.startswith("{"):
            continue
        try:
            structured_logs.append(json.loads(line))
        except json.JSONDecodeError:
            log_errors += 1
    margins.extend(find_margin(structured_logs))
    rejections = delta_map(before["rejections"], after["rejections"])
    skips = delta_map(before["skips"], after["skips"])
    scalars = {key: after[key] - before[key] for key in ("lookups", "hits", "stores", "dropped_profiles", "coalesced_profiles", "failures", "timeouts")}
    memos = {}
    for name in MEMOS:
        left, right = before["computation_memo"][name], after["computation_memo"][name]
        counters = delta_map({k: v for k, v in left.items() if k not in GAUGES},
                             {k: v for k, v in right.items() if k not in GAUGES})
        memos[name] = {"counter_delta": counters, "gauge_before": {key: left[key] for key in GAUGES},
                       "gauge_after": {key: right[key] for key in GAUGES}}
    rpc = {lane: delta_map(before["rpc"][lane], after["rpc"][lane]) for lane in ("lookup", "background")}
    profile = memos["profile_embedding"]["counter_delta"]
    completed = memos["embedding"]["counter_delta"]
    rank = memos["rerank"]["counter_delta"]
    profile_probes = profile["hits"] + profile["misses"]
    background_completed_hits = profile["misses"] - rpc["background"]["embedding"]
    foreground_hits = completed["hits"] - background_completed_hits
    foreground_misses = completed["misses"] - profile["misses"]
    derived = {"profile_embedding_probe_denominator": profile_probes,
               "profile_embedding_hit_percent": percent(profile["hits"], profile_probes),
               "background_completed_embedding_hits_derived": background_completed_hits,
               "foreground_completed_embedding_hits_derived": foreground_hits,
               "foreground_completed_embedding_misses_derived": foreground_misses,
               "foreground_completed_embedding_probe_denominator_derived": foreground_hits + foreground_misses,
               "foreground_completed_embedding_hit_percent_derived": percent(foreground_hits, foreground_hits + foreground_misses),
               "foreground_memo_miss_minus_embedding_rpc": foreground_misses - rpc["lookup"]["embedding"],
               "background_to_foreground_embedding_rpc_ratio": rpc["background"]["embedding"] / rpc["lookup"]["embedding"] if rpc["lookup"]["embedding"] else None,
               "rerank_memo_probe_denominator": rank["hits"] + rank["misses"],
               "rerank_memo_hit_percent": percent(rank["hits"], rank["hits"] + rank["misses"]),
               "rerank_memo_miss_minus_rpc": rank["misses"] - rpc["lookup"]["rerank"] - rpc["background"]["rerank"],
               "rerank_rpc_minus_store_minus_last_waiter_cancels": rpc["lookup"]["rerank"] + rpc["background"]["rerank"] - rank["stores"] - rank["last_waiter_cancels"]}
    # These are algebraic deductions from published M8 counters: a profile
    # probes its FIFO first, then the completed memo, then makes one model RPC.
    # They do not attribute individual RPCs to requests or prove remote receipt.
    checks = {"lookups_match_primary_requests": scalars["lookups"] == len(requests),
              "terminal_partition": scalars["hits"] + sum(rejections.values()) + sum(skips.values()) == scalars["lookups"],
              "background_completed_hits_nonnegative": background_completed_hits >= 0,
              "foreground_hits_and_misses_nonnegative": foreground_hits >= 0 and foreground_misses >= 0,
              "semantic_stores_match_profile_embedding_probes_in_this_window": scalars["stores"] == profile_probes,
              "all_after_joinable_flights_and_waiters_zero": all(memos[name]["gauge_after"][key] == 0 for name in MEMOS for key in ("flights", "waiters")),
              "threshold_092_margin_008": l3.get("score", {}).get("threshold") == .92 and l3.get("score", {}).get("margin") == .08}
    cohorts, cached = Counter(row["cohort"] for row in requests), Counter(row["cohort"] for row in requests if row.get("cached"))
    metrics = {"requests": len(requests), "cohort_counts": dict(cohorts), "cache_hits_by_cohort": dict(cached),
               "hit_repeat_percent": percent(cached.get("REPEAT", 0), cohorts.get("REPEAT", 0)),
               "hit_all_percent": percent(sum(cached.values()), len(requests)),
               "ttft_p99_ms": nr([row["ttft_ms"] for row in requests], 99),
               "mean_tpot_ms_per_mock_output_unit_including_cached_zero": sum(row["tpot_ms"] for row in requests) / len(requests),
               "native_rps": analysis["native_request_rps"], "errors": analysis["errors"],
               "new_reuse": analysis["audit"]["new_reused"]}
    result = {"window": folder.name, "concurrency": receipt["concurrency"], "scenario": receipt["scenario"],
              "receipt_state": "complete", "receipt_semantic_flags": receipt.get("semantic_flags"),
              "configuration_witness": config_witness, "metrics": metrics, "semantic_counter_delta": scalars,
              "rejections": rejections, "skips": skips, "rpc_delta": rpc, "computation_memo": memos,
              "derived_denominators": derived, "checks": checks,
              "component_snapshot_p95_ms": {key: after["stage"].get(key) for key in ("embed_p95_ms", "vector_p95_ms", "rerank_p95_ms")},
              "margin_observation": {"primary_requests": len(requests), "gateway_observer_records": observations,
                                     "gateway_semantic_reason_by_cohort": reasons_by_cohort,
                                     "nested_semantic_observation_log_records": sum(isinstance(item.get("semantic_observation"), dict) for item in structured_logs),
                                     "margin_audit_records": len(margins), "events": margins,
                                     "top2_status": "OBSERVED" if margins else "UNKNOWN_NOT_CAPTURED",
                                     "same_answer_false_competition": "UNKNOWN", "candidate_crowding": "UNKNOWN",
                                     "business_answer_truth": "UNKNOWN_NOT_ESTABLISHED_BY_MODEL_SCORE"},
              "gateway_json_parse_errors": log_errors,
              "cache_origin_accounting": {key: analysis.get("audit", {}).get(key) for key in ("cache_upstream_started", "cache_upstream_completed")}}
    return result, requests


def render(report):
    lines = ["# M8 当前闭合 B 窗口诊断", "", "**仅为闭合 B 窗口描述性诊断，不是缓存稳定性或 40/30 目标验收。**",
             "", f"已读取 {report['closed_b_windows']} 个 closed B；共 {report['pooled_descriptive']['requests']} 请求。只读取 receipt.state=complete 的目录；所有原始证据只读并记录 SHA-256。", "",
             "| 窗口 | 请求 | REPEAT缓存命中 | low_margin（全请求） | timeout（全请求） | busy | 后台/前台 embedding RPC | rerank memo H/M/J |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for row in report["windows"]:
        met, reject, memo = row["metrics"], row["rejections"], row["computation_memo"]
        rank = memo["rerank"]["counter_delta"]
        lines.append(f"| {row['window']} | {met['requests']} | {met['cache_hits_by_cohort'].get('REPEAT',0)}/{met['cohort_counts'].get('REPEAT',0)} | {reject.get('low_margin',0)} | {row['semantic_counter_delta']['timeouts']} | {row['skips'].get('busy',0)} | {row['rpc_delta']['background']['embedding']}/{row['rpc_delta']['lookup']['embedding']} | {rank['hits']}/{rank['misses']}/{rank['joins']} |")
    lines.extend(["", "## low_margin 与候选", "",
                  "当前主窗口未采到 margin_audit 时，top2、实际首个不同答案、同答案漏识别/挤占均为 UNKNOWN。C128 FULL 的 gateway访问记录可按request ID给出 semantic_reason/队列群组；C32 ISO 未开启这些访问记录，不能仅由其汇总计数把 low_margin 或 timeout 分配给 REPEAT。普通gateway字段不等于完整Diagnostic或嵌套semantic_observation。模型高分不证明业务答案正确，NEW复用为0也不等于语义误命中率为0。", "",
                  "## embedding 与 memo 分母", "",
                  "profile_embedding 是既有前台→画像 FIFO，分母为自己的 hits+misses；embedding 是另一套 completed/flight memo，其 misses 同时含前台探测及后台 FIFO 未命中后的二次探测。两者分母不能相加当业务请求数。", "",
                  "后台 completed 命中按 profile_embedding.misses−background.embedding RPC 逐窗代数推导；前台 completed hits/misses 再扣除后台部分。RPC是实际 client 调用尝试，不是远端成功收到次数。画像、索引维护和可选投机与前台请求数不一一对应。", "",
                  "| 窗口 | profile FIFO H/M | 后台completed推导命中 | 前台completed推导 H/M | embedding last-waiter cancel | rerank last-waiter cancel |", "| --- | ---: | ---: | ---: | ---: | ---: |"])
    for row in report["windows"]:
        m, d = row["computation_memo"], row["derived_denominators"]
        p = m["profile_embedding"]["counter_delta"]
        lines.append(f"| {row['window']} | {p['hits']}/{p['misses']} | {d['background_completed_embedding_hits_derived']} | {d['foreground_completed_embedding_hits_derived']}/{d['foreground_completed_embedding_misses_derived']} | {m['embedding']['counter_delta']['last_waiter_cancels']} | {m['rerank']['counter_delta']['last_waiter_cancels']} |")
    lines.extend(["", "## 取消和未知边界", "",
                  "last_waiter_cancels 证明本地最后等待者离开时发出取消；不等于请求 timeout，不证明远端物理结束。cache-after 中 flights/waiters 为0仅指可共享表，无权推断远端残余工作为0。memo miss与RPC的差值可能发生于准入/发起前取消，缺少逐任务证据时归因 UNKNOWN。", "",
                  "组件 P95 是现有环形采样快照，可能含prime/取消/预算截断，不能当作仅成功计算调用的P95。前后计数区间包含原before/after之间后台工作，cache-after不是已验证清空画像积压的最终停机快照。", "",
                  "本轮新可选开关以每窗receipt/config为准；开关关闭的B窗口不能证明该开关收益。未与历史窗口做因果比较，未调低0.92/0.08。业务正确性、真实top2/候选挤占、新知识可见延迟、远端物理取消、各项稳定性能收益仍待独立证据。", "",
                  "完整逐窗数值、验证式和原证据SHA见同名JSON。"])
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=Path, required=True)
    parser.add_argument("--out-prefix", type=Path, required=True)
    args = parser.parse_args()
    evidence, windows, pooled, excluded, cells = {}, [], [], [], {}
    for folder in sorted(args.runs.iterdir()):
        if not folder.is_dir():
            continue
        path = folder / "receipt.json"
        if not path.exists():
            excluded.append({"window": folder.name, "reason": "receipt_unavailable_no_body_read"})
            continue
        raw = path.read_bytes()
        try:
            receipt = json.loads(raw.decode("utf-8-sig"))
        except json.JSONDecodeError:
            excluded.append({"window": folder.name, "reason": "receipt_incomplete_no_body_read"})
            continue
        if receipt.get("state") != "complete" or receipt.get("arm") != "B":
            excluded.append({"window": folder.name, "state": receipt.get("state"), "arm": receipt.get("arm"), "reason": "not_complete_B_no_body_read"})
            continue
        read_json(path, evidence)
        result, rows = analyze_window(folder, receipt, evidence)
        if path.read_bytes() != raw:
            raise RuntimeError("receipt changed during closed-window analysis")
        windows.append(result)
        pooled.extend(rows)
        cells.setdefault((receipt["concurrency"], receipt["scenario"]), []).extend(rows)
    if not pooled:
        raise RuntimeError("no closed B windows are available")
    counts = Counter(row["cohort"] for row in pooled)
    hits = Counter(row["cohort"] for row in pooled if row.get("cached"))
    report = {"schema": "routecache-m8-closed-B-diagnostic-v1", "at_utc": datetime.now(timezone.utc).isoformat(),
              "runs_root": str(args.runs.resolve()), "scope": "closed B descriptive diagnostics only; no stability or target claim",
              "closed_b_windows": len(windows), "planned_primary_windows": 16, "planned_primary_B_windows": 8,
              "partial_B_coverage": len(windows) < 8, "excluded_without_body_read": excluded,
              "pooled_descriptive": {"requests": len(pooled), "cohorts": dict(counts), "cache_hits_by_cohort": dict(hits),
                                     "repeat_hit_percent": percent(hits.get("REPEAT",0), counts.get("REPEAT",0)),
                                     "latency_pooling_across_concurrencies": "NOT_PERFORMED"},
              "descriptive_by_cell": [{"concurrency": key[0], "scenario": key[1], "requests": len(rows),
                                       "ttft_p99_ms": nr([row["ttft_ms"] for row in rows], 99),
                                       "mean_tpot_ms_per_mock_output_unit_including_cached_zero": sum(row["tpot_ms"] for row in rows) / len(rows)}
                                      for key, rows in sorted(cells.items())],
              "windows": windows, "source_evidence": evidence,
              "safety_threshold_changed": False, "independent_business_answer_truth": "UNKNOWN",
              "stable_performance_conclusion": "NOT_EVALUATED", "analysis_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    args.out_prefix.with_suffix(".json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.out_prefix.with_suffix(".md").write_text(render(report), encoding="utf-8")
    print(json.dumps({"closed_B": len(windows), "requests": len(pooled), "checks_all_pass": all(all(row["checks"].values()) for row in windows),
                      "margin_events": sum(row["margin_observation"]["margin_audit_records"] for row in windows)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
