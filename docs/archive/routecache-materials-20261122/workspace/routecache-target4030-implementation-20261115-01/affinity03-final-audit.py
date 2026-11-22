"""Read-only final audit of the closed four-window affinity03 diagnostic.

Writes only new audit/handoff artifacts beside this file, then declares this
agent's private writes frozen. No service, subprocess, Set or benchmark API.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ARTIFACT = Path(__file__).resolve().parent
ROOT = ARTIFACT.parent / "rc4030-perf" / "affinity03"
EVIDENCE = {}
ROLES = {"qdrant", "embedding", "reranker", "gateway", "aiperf", "mock-1", "mock-2", "mock-3", "mock-4"}
SEMANTIC = {"qdrant", "embedding", "reranker"}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def raw(path):
    path = Path(path)
    before = path.stat()
    data = path.read_bytes()
    after = path.stat()
    assert (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns), str(path)
    EVIDENCE[str(path)] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    return data


def read(path):
    return json.loads(raw(path).decode("utf-8-sig"))


def lines(path):
    return [json.loads(line) for line in raw(path).decode("utf-8-sig").splitlines() if line.strip()]


def nr(values, percentile):
    values = sorted(values)
    return values[(percentile * len(values) + 99) // 100 - 1] if values else None


def mean(values):
    return sum(values) / len(values) if values else None


def metrics(rows, analyses):
    good = [row for row in rows if row["success"]]
    origin = [row for row in good if row["origin"]]
    cached = [row for row in good if row["cached"]]
    seconds = sum(item["native_benchmark_seconds"] for item in analyses)
    native_n = sum(item["native_request_count"] for item in analyses)
    return {"requests": len(rows), "successes": len(good), "errors": len(rows) - len(good),
            "cancelled": sum(bool(row["cancelled"]) for row in rows),
            "cohorts": dict(Counter(row["cohort"] for row in rows)),
            "cache_hits": len(cached), "cache_hits_by_cohort": dict(Counter(row["cohort"] for row in cached)),
            "new_reuse": sum(row["cohort"] == "NEW" for row in cached),
            "ttft_p99_ms": nr([row["raw_ttft_ms"] for row in good], 99),
            "ttft_p95_ms": nr([row["raw_ttft_ms"] for row in good], 95),
            "ttft_p55_ms": nr([row["raw_ttft_ms"] for row in good], 55),
            "tpot_all_mean_ms_per_mock_unit": mean([row["tpot_ms"] for row in good]),
            "tpot_origin_mean_ms_per_mock_unit": mean([row["tpot_ms"] for row in origin]),
            "origin_tpot_n": len(origin), "cached_tpot_n": len(cached),
            "native_requests": native_n, "native_benchmark_seconds": seconds,
            "rps": native_n / seconds if seconds else None}


def expected_mask(manifest, profile, role):
    group = "A" if role in SEMANTIC or profile == "shared" else "B"
    return manifest["affinity_plan"]["groups"][group]["mask"]


def audit_window(manifest, arm):
    folder = ROOT / "runs" / arm["name"]
    receipt = read(folder / "receipt.json")
    assert receipt["state"] == "complete" and receipt.get("measurement_admitted") is True
    guard = read(folder / "startup-affinity-guard.json")
    analysis = read(folder / "analysis.json")
    rows = read(folder / "requests-audited.json")
    processes, closures = read(folder / "processes.json"), read(folder / "closures.json")
    bindings = lines(folder / "affinity-receipts.jsonl")
    attempts = lines(folder / "affinity-startup-attempts.jsonl")
    samples = lines(folder / "affinity-samples.jsonl")
    profile = arm["cpu_affinity_profile"]
    proc_by_role = {item["name"]: item for item in processes}
    closed_pairs = Counter((item["name"], item["pid"]) for item in closures)
    process_pairs = Counter((item["name"], item["pid"]) for item in processes)
    final_by_role = {item["role"]: item for item in bindings if item.get("status") == "SUCCESS"}
    binding_checks, binding_members = [], []
    for item in bindings:
        role = item["role"]
        expected = expected_mask(manifest, profile, role)
        binding_checks.append(item.get("status") == "SUCCESS" and item["dry_run"] is False and item["profile"] == profile)
        binding_checks.append(item["root"]["pid"] == proc_by_role[role]["pid"])
        binding_checks.append(item["plan_sha256"] == manifest["affinity_plan_sha256"] and item["tool_sha256"] == manifest["affinity_tool_sha256"])
        binding_checks.append(item["set_calls"] == len(item["members"]))
        for member in item["members"]:
            valid = member["target_mask"] == expected and member["actual_after_mask"] == expected
            binding_checks.append(valid)
            binding_members.append({"role": role, "pid": member["pid"], "created_filetime_100ns": member["created_filetime_100ns"],
                                    "parent_pid": member["parent_pid"], "expected_mask": expected,
                                    "actual_after_mask": member["actual_after_mask"], "match": valid})
    coverage = {role: Counter() for role in sorted(ROLES)}
    instances, unknowns, disagreements = {}, [], []
    member_count = exact_count = within_count = subset_count = outside_count = 0
    for sample in samples:
        assert sample["profile"] == profile and sample["plan_sha256"] == manifest["affinity_plan_sha256"]
        seen = set()
        actual_sample_outside = False
        for record in sample["records"]:
            role = record["role"]
            assert role in ROLES and role not in seen
            seen.add(role)
            coverage[role]["records"] += 1
            if record["status"] != "OBSERVED":
                coverage[role]["unknown"] += 1
                unknowns.append({"at_utc": sample["at_utc"], "role": role, "root_pid": record.get("root_pid"),
                                 "status": record["status"], "error": record.get("error"), "failure_evidence": record.get("failure_evidence")})
                continue
            coverage[role]["observed"] += 1
            expected = expected_mask(manifest, profile, role)
            root_seen = False
            for member in record["members"]:
                pid, created, actual = member["pid"], member["created_filetime_100ns"], member["sampled_actual_mask"]
                exact, within = actual == expected, not (actual & ~expected)
                identity = f"{pid}:{created}"
                kind = "root" if pid == proc_by_role[role]["pid"] else "child"
                root_seen |= kind == "root"
                item = instances.setdefault(identity, {"pid": pid, "created_filetime_100ns": created, "role": role,
                    "kind": kind, "parent_pid": member["parent_pid"], "observations": 0, "masks": []})
                assert item["role"] == role
                item["observations"] += 1
                if actual not in item["masks"]:
                    item["masks"].append(actual)
                member_count += 1
                exact_count += exact
                within_count += within
                subset_count += within and not exact
                outside_count += not within
                actual_sample_outside |= not within
                if member["expected_mask"] != expected or member["exact_full_group"] != exact or member["within_planned_group"] != within:
                    disagreements.append({"role": role, "pid": pid, "created_filetime_100ns": created})
            assert root_seen
        assert seen == ROLES
        assert bool(sample["any_observed_outside_planned_group"]) == bool(actual_sample_outside)
    all_events = [event for attempt in attempts for event in attempt["set_rollback_events"]]
    retried = [attempt for attempt in attempts if attempt.get("retry")]
    rollback_events = [event for event in all_events if event["phase"] == "rollback"]
    attempt_checks = [attempt["attempt"] <= 5 and attempt["startup_elapsed_seconds"] < 2 for attempt in attempts]
    for attempt in retried:
        attempt_checks.append(attempt["exact_tree_change_reason"] in {
            "owned descendants changed; recapture exact identities before binding",
            "descendant set changed during binding; window is not admitted"})
        attempt_checks.append(attempt["rollback_status"] in ("NOT_NEEDED_NO_SET", "VERIFIED_RESTORED"))
    for event in rollback_events:
        attempt_checks.append(event["status"] == "SUCCESS" and event["actual_restored_mask"] == event["original_mask"])
    aiperf = final_by_role["aiperf"]
    first = min(row["start_ns"] for row in rows)
    independent_guard = first >= aiperf["binding_complete_wall_ns"]
    every_binding_before_first = all(item["binding_complete_wall_ns"] <= first for item in bindings)
    every_set_before_first = all(event.get("completed_wall_ns", event["at_wall_ns"]) <= first for event in all_events)
    original_checks = {}
    for name, proof in guard["originals"].items():
        original_checks[name] = hashlib.sha256(raw(folder / proof["preserved_as"])).hexdigest() == proof["sha256"]
    raw_hash = hashlib.sha256(raw(folder / "aiperf" / "profile_export_raw.jsonl")).hexdigest()
    native_hash = hashlib.sha256(raw(folder / "aiperf" / "profile_export.jsonl")).hexdigest()
    read(folder / "aiperf" / "profile_export_aiperf.json")
    checks = {"receipt_complete_and_admitted": True,
              "startup_gate_all_pass": guard["status"] == "PASS" and guard["measurement_admitted"] and all(guard["checks"].values()),
              "first_request_independently_matches_gate": independent_guard and first == guard["first_request_start_ns"] and aiperf["binding_complete_wall_ns"] == guard["last_aiperf_binding_complete_wall_ns"],
              "all_bindings_and_sets_before_first_request": every_binding_before_first and every_set_before_first,
              "all_9_roles_have_one_actual_binding": len(bindings) == 9 and set(final_by_role) == ROLES,
              "binding_masks_pid_hashes_and_readbacks_match": all(binding_checks),
              "startup_attempt_and_rollback_limits_match": all(attempt_checks),
              "no_observed_mask_outside_profile": outside_count == 0,
              "sample_flags_match_actual_values": not disagreements,
              "processes_closures_pair_exactly": process_pairs == closed_pairs and len(processes) == 9 and len(proc_by_role) == 9,
              "all_tracked_popen_exit_codes_observed": all(item.get("exit_code") is not None for item in closures),
              "no_forced_kill": all(item.get("forced") is False for item in closures),
              "window_ports_all_free": set(receipt["ports_free"]) == set(read(ROOT / "runtime-ended.json")["ports_free"]),
              "preserved_pre_gate_evidence_hashes_match": all(original_checks.values()),
              "native_and_raw_export_hashes_match": raw_hash == analysis["raw_sha256"] and native_hash == analysis["native_sha256"],
              "request_counts_match_native_analysis_guard": len(rows) == analysis["requests"] == analysis["native_request_count"] == guard["requests"],
              "request_quality_pass": analysis["status"] == "PASS" and analysis["errors"] == 0 and analysis["cancelled"] == 0}
    result = {"name": arm["name"], "profile": profile, "sequence": arm["sequence_global"], "pair_id": arm["pair_id"],
              "checks": checks, "metrics": metrics(rows, [analysis]),
              "startup_guard": {"status": guard["status"], "first_request_start_ns": first, "aiperf_last_binding_complete_wall_ns": aiperf["binding_complete_wall_ns"],
                                "all_tool_sets_precede_first_request": every_set_before_first},
              "actual_binding": {"roles": 9, "members": binding_members, "final_successful_forward_set_calls": sum(item["set_calls"] for item in bindings),
                                 "startup_attempts": len(attempts), "retried_attempts": len(retried), "retry_details": retried,
                                 "all_set_and_rollback_call_attempts": len(all_events), "successful_call_events": sum(event["status"] == "SUCCESS" for event in all_events),
                                 "rollback_call_events": len(rollback_events)},
              "mask_sampling": {"snapshots": len(samples), "role_record_opportunities": len(samples) * 9,
                                "role_records_observed": sum(item["observed"] for item in coverage.values()),
                                "role_records_unknown": len(unknowns), "per_role": {role: dict(counts) for role, counts in coverage.items()},
                                "member_mask_observations": member_count, "exact_full_group_observations": exact_count,
                                "within_group_observations": within_count, "subset_group_observations": subset_count,
                                "outside_group_observations": outside_count, "flag_disagreements": disagreements,
                                "unique_process_instances_observed": len(instances), "process_instances": list(instances.values()), "unknown_records": unknowns,
                                "coverage_scope": "sampled role/process observations only; no 100% lifetime or thread-mask coverage claim"},
              "process_closure": {"tracked_roots": len(processes), "closures": closures, "pairs_match": process_pairs == closed_pairs,
                                  "unlisted_child_physical_exit": "UNKNOWN_NOT_PROVEN_BY_ROOT_CLOSURE_LEDGER", "window_ports_free": receipt["ports_free"]},
              "cache_origin_started_despite_hit": analysis["audit"].get("cache_upstream_started"),
              "window_timings_seconds": analysis["timings"]}
    return result, rows, analysis


def markdown(report):
    lines = ["# affinity03 最终只读审计", "", "**4/4闭合；启动准入硬门4/4 PASS。仅为C128 CPU竞争诊断，两个配对不称稳定。最新C64 40/30目标未在本轮验证。**", "",
             "| 窗口 | profile | 请求/错误 | HIT | TTFT P99/P95 ms | TPOT全部/回源 ms/模拟单位 | RPS |", "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for window in report["windows"]:
        m = window["metrics"]
        lines.append(f"| W{window['sequence']} | {window['profile']} | {m['requests']}/{m['errors']} | {m['cache_hits']} | {m['ttft_p99_ms']:.3f}/{m['ttft_p95_ms']:.3f} | {m['tpot_all_mean_ms_per_mock_unit']:.3f}/{m['tpot_origin_mean_ms_per_mock_unit']:.3f} | {m['rps']:.3f} |")
    lines.extend(["", "| pooled profile | 请求 | HIT | P99/P95 ms | TPOT全部/回源 | RPS |", "| --- | ---: | ---: | ---: | ---: | ---: |"])
    for profile, m in report["profiles"].items():
        lines.append(f"| {profile} | {m['requests']} | {m['cache_hits']} | {m['ttft_p99_ms']:.3f}/{m['ttft_p95_ms']:.3f} | {m['tpot_all_mean_ms_per_mock_unit']:.3f}/{m['tpot_origin_mean_ms_per_mock_unit']:.3f} | {m['rps']:.3f} |")
    lines.extend(["", "分位数从成功请求原始raw TTFT合并后按精确nearest-rank重算；不平均窗口P99。TPOT是逐请求均值，全部口径包含缓存回放零值；RPS为请求数之和除native benchmark耗时之和。", "",
                  "| 描述性相邻对（shared→disjoint） | P99降低 | P95降低 | TPOT全部降低 | TPOT回源降低 | RPS提高 |", "| --- | ---: | ---: | ---: | ---: | ---: |"])
    for pair in report["descriptive_pairs"]:
        g = pair["improvement_percent"]
        lines.append(f"| {pair['shared_window']} → {pair['disjoint_window']} | {g['ttft_p99_ms']:.2f}% | {g['ttft_p95_ms']:.2f}% | {g['tpot_all_mean_ms_per_mock_unit']:.2f}% | {g['tpot_origin_mean_ms_per_mock_unit']:.2f}% | {g['rps']:.2f}% |")
    s = report["sampling_totals"]
    lines.extend(["", "两对只描述本次shared/disjoint差异，不给稳定达标结论，也不把historical unaffinitized当因果对照。实际HIT总数为6（W3 disjoint 6，其余0），不能写成全HIT0，也不能将HIT次数等同免掉后端生成次数。", "",
                  f"实际绑定36个role-root，最终成功Set读回全部匹配各profile；采样{s['snapshots']}次、role机会{s['role_record_opportunities']}，OBSERVED {s['role_records_observed']}、UNKNOWN {s['role_records_unknown']}。进程mask观察{s['member_mask_observations']}次，精确全组{s['exact_full_group_observations']}、子集{s['subset_group_observations']}、越组{s['outside_group_observations']}。UNKNOWN明细保留在JSON，不能称全生命周期100%证明。", "",
                  "A/B来自真实Windows物理核/SMT/EfficiencyClass拓扑；每组10个物理核、14逻辑处理器，类别配比一致。shared两角色均A；disjoint语义角色A、网关/Mock/AIPerf角色B。完整plan及每个实例实际mask保留在JSON。", "",
                  "四窗所有已记录工具Set/rollback均在首个AIPerf请求之前；缺证时没有填0。启动重捕获仅在既有Popen内，未重启窗口。各role/process实例mask、启动attempt/readback与来源SHA均在JSON。", "",
                  "processes/closures逐窗9/9配对，共36个登记Popen，均有exit code且无forced kill。Qdrant/embedding/reranker的非0控制退出码如实保留，未写成全部exit0。结束receipt全部端口free，当前OS无实验端口Listen，global/local lock均不存在。未登记child的完整物理退出不由root closure账推定。", "",
                  "纯CPU计算耗时、未采样child/thread完整生命周期、真实后端物理远端终态仍UNKNOWN；模型后端是Mock，不是真实生成模型性能。host CPU没有独占保证。源/旧冻结/原input不变，本审计不生成新方案、不继续调参。", "",
                  "本代理写入在handoff marker生成后冻结；最新C64目标仅作为交接上下文，不能用本C128结果宣称C64达标。"])
    return "\n".join(lines) + "\n"


def main():
    manifest, protocol = read(ROOT / "manifest.json"), read(ROOT / "protocol.json")
    ended, closed, ledger = read(ROOT / "runtime-ended.json"), read(ROOT / "closed.json"), read(ROOT / "ledger.json")
    os_state = read(ARTIFACT / "affinity03-final-os-state.json")
    frozen = {path: sha(path) == expected for path, expected in manifest["artifacts"].items()}
    input_checks = {key: sha(manifest[key]) == manifest[expected] for key, expected in
                    (("inputs_path", "inputs_sha256"), ("labels_path", "labels_sha256"), ("primes_path", "prime_sha256"))}
    configs = {name: sha(ROOT / "configs" / (name + ".json")) == expected for name, expected in manifest["config_sha256"].items()}
    windows, by_profile_rows, by_profile_analyses = [], defaultdict(list), defaultdict(list)
    for arm in manifest["arms"]:
        window, rows, analysis = audit_window(manifest, arm)
        windows.append(window)
        by_profile_rows[window["profile"]].extend(rows)
        by_profile_analyses[window["profile"]].append(analysis)
    profiles = {profile: metrics(by_profile_rows[profile], by_profile_analyses[profile]) for profile in ("shared", "disjoint")}
    pairs = []
    for a_index, b_index in ((0, 1), (3, 2)):
        a, b = windows[a_index], windows[b_index]
        keys = ("ttft_p99_ms", "ttft_p95_ms", "tpot_all_mean_ms_per_mock_unit", "tpot_origin_mean_ms_per_mock_unit", "rps")
        gain = {key: 100 * ((b["metrics"][key] - a["metrics"][key]) if key == "rps" else (a["metrics"][key] - b["metrics"][key])) / a["metrics"][key] for key in keys}
        pairs.append({"shared_window": "W" + str(a["sequence"]), "disjoint_window": "W" + str(b["sequence"]), "improvement_percent": gain, "inference": "descriptive only; two pairs, no stability certification"})
    sampling_keys = ("snapshots", "role_record_opportunities", "role_records_observed", "role_records_unknown", "member_mask_observations", "exact_full_group_observations", "subset_group_observations", "outside_group_observations")
    totals = {key: sum(window["mask_sampling"][key] for window in windows) for key in sampling_keys}
    top_checks = {"four_windows_complete": ended["complete"] and closed["windows"] == 4 and ledger["completed"] == ledger["planned"] == 4,
                  "ledger_quality_pass": ledger["quality"] == "PASS", "all_window_checks_pass": all(all(w["checks"].values()) for w in windows),
                  "all_frozen_artifacts_unchanged": all(frozen.values()), "all_inputs_labels_primes_unchanged": all(input_checks.values()),
                  "all_configs_unchanged": all(configs.values()), "protocol_hash_matches": sha(ROOT / "protocol.json") == manifest["protocol_sha256"],
                  "closed_ports_free": closed["all_ports_free"] is True,
                  "observed_OS_ports_no_listeners": os_state["listeners"] == [],
                  "global_local_locks_released": not (ROOT.parent.parent / "routecache-performance-runtime.lock.json").exists() and not (ROOT / "runtime.lock.json").exists()}
    assert all(top_checks.values()), top_checks
    report = {"schema": "target4030-affinity03-final-audit-v1", "at_utc": datetime.now(timezone.utc).isoformat(),
              "status": "PASS_CLOSED_WITH_REPORTED_COVERAGE_UNKNOWNS", "campaign": str(ROOT), "checks": top_checks,
              "total_requests": sum(window["metrics"]["requests"] for window in windows),
              "total_errors": sum(window["metrics"]["errors"] for window in windows),
              "total_cache_hits": sum(window["metrics"]["cache_hits"] for window in windows),
              "windows": windows, "profiles": profiles, "descriptive_pairs": pairs, "sampling_totals": totals,
              "affinity_plan": manifest["affinity_plan"],
              "runtime_elapsed_seconds": ended["elapsed_seconds"], "current_OS_close_observation": os_state,
              "frozen_artifacts_check": frozen, "input_hash_check": input_checks, "config_hash_check": configs,
              "unknowns": ["pure model CPU compute time", "unsampled child/thread lifetimes/masks", "unlisted descendants' physical terminal state", "real remote generation physical completion", "exclusive-host isolation", "C64 target achievement"],
              "performance_scope": "new shared/disjoint C128 FULL diagnostic only; no historical unaffinitized causal control; two pairs descriptive, not stable",
              "latest_user_target_context": {"concurrency": 64, "ttft_p99_reduction_percent": 40, "mean_tpot_reduction_percent": 30, "status": "NOT_EVALUATED_HERE"},
              "source_evidence": EVIDENCE, "audit_script_sha256": sha(__file__), "new_runtime_or_load_started_by_audit": False}
    json_path, md_path = ARTIFACT / "affinity03-final-audit.json", ARTIFACT / "affinity03-final-audit.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(markdown(report), encoding="utf-8")
    marker = {"schema": "target4030-affinity03-handoff-freeze-v1", "at_utc": datetime.now(timezone.utc).isoformat(),
              "private_writes_frozen_for_this_agent": True, "freeze_after_this_marker": True,
              "latest_user_target_context": report["latest_user_target_context"],
              "campaign_manifest_sha256": sha(ROOT / "manifest.json"), "campaign_protocol_sha256": sha(ROOT / "protocol.json"),
              "runtime_ended_sha256": sha(ROOT / "runtime-ended.json"),
              "files": {str(path): sha(path) for path in (Path(__file__), json_path, md_path, ARTIFACT / "affinity03-final-os-state.json",
                         Path(manifest["affinity_wrapper_path"]), Path(manifest["affinity_tool_path"]),
                         Path(manifest["affinity_v2_tool_path"]), Path(manifest["affinity_base_tool_path"]))},
              "handoff_boundary": "root coordinator alone handles the unique successor; this agent starts no C64 work and performs no further private writes",
              "closed_windows": 4, "startup_gates_pass": 4, "requests": report["total_requests"],
              "sample_unknown_records": totals["role_records_unknown"], "sample_outside_group_records": totals["outside_group_observations"],
              "exclusive_host_claim": False, "source_input_prior_freezes_mutated": False}
    (ARTIFACT / "affinity03-handoff-marker.json").write_text(json.dumps(marker, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "requests": report["total_requests"], "hits": report["total_cache_hits"],
                      "sampling": totals, "audit_sha256": sha(json_path), "marker_sha256": sha(ARTIFACT / "affinity03-handoff-marker.json")}))


if __name__ == "__main__":
    main()
