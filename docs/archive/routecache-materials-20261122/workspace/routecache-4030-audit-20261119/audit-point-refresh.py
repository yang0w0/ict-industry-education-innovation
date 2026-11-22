"""Reconcile point admission, actual reads, answer correctness, and paired latency."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

from audit_opening_singleton import stage
from audit_singleton_ab import first_five
from audit_source_wait import compare_direct
from mock_joint_ab import HARNESS, load
from mock_singleton_reuse_ab import SWITCH
from replay import distribution, sha256


def point_class(entry):
    gate = stage(entry, "planning_point_gate")
    if gate.get("verdict") == "point_hit":
        return "point_hit"
    return "point_fallback" if gate.get("initial_read_invoked") else "no_point_read"


def route_load(rows, reporter):
    opening = [rows[k] for k in first_five(rows)]
    tail = [r for r in opening if r["request"]["ttft_ms"] >= 300]
    per_node = defaultdict(list)
    first_node = Counter()
    for r in opening:
        if r["mock"]:
            first_node[r["mock"]["event"]["mock_node"]] += 1
    for row in rows.values():
        if row["mock"]:
            per_node[row["mock"]["event"]["mock_node"]].append(row["mock"])
    return {"opening": reporter.summarize(opening), "opening_late": len(tail),
            "opening_late_by_node": Counter(r["mock"]["event"]["mock_node"] if r["mock"] else "cache" for r in tail),
            "opening_late_by_reason": Counter(r["gateway"]["semantic_reason"] for r in tail), "opening_node_assignments": first_node,
            "nodes": {node: {"n": len(group), "peak": max(r["event"]["active_at_entry"] for r in group),
                             "preset_wait_positive": sum(r["event"]["configured_queue_ms"] > 0 for r in group),
                             "preset_wait_ms": distribution(r["event"]["configured_queue_ms"] for r in group)}
                      for node, group in sorted(per_node.items())}}


def sampled_routes(path):
    n = 0
    with path.open(encoding="utf-8") as file:
        for line in file:
            if '"msg":"request"' not in line or '"route_decision_evidence":[' not in line:
                continue
            yield from json.loads(line).get("route_decision_evidence", [])
            n += 1
            if n >= 256:
                break


def pending_slopes(path, expected):
    slopes = []
    for trace in sampled_routes(path):
        by_node = defaultdict(dict)
        for item in trace.get("fields", []):
            if (item["field"] in ("active_decode", "effective_inflight", "ewma_ttft_ms") and
                    item["valid"] and not item.get("fallback_used")):
                by_node[item["candidate_backend_id"]][item["field"]] = item["value"]
        for candidate in trace.get("candidate_scores", []):
            if candidate.get("cost_unit") != "ms":
                continue
            fields = by_node[candidate["backend_id"]]
            if len(fields) != 3 or fields["effective_inflight"] <= fields["active_decode"]:
                continue
            slopes.append((candidate["cost"] - fields["ewma_ttft_ms"]) /
                          (fields["effective_inflight"] - fields["active_decode"]))
    matches = sum(abs(coefficient - expected) < 1e-6 for coefficient in slopes)
    if not matches:
        raise ValueError("Raw score evidence did not exercise the configured pending-first-token coefficient")
    return {"expected_ms_per_pending_request": expected, "tested_candidate_scores": len(slopes),
            "matched_candidate_scores": matches, "observed_coefficients": distribution(slopes)}


def calibrated_scores(path, profile, enabled):
    models = Counter()
    for trace in sampled_routes(path):
        inflight = {item["candidate_backend_id"]: item["value"] for item in trace.get("fields", [])
                    if item["field"] == "effective_inflight" and item["valid"]}
        for score in trace.get("candidate_scores", []):
            if score.get("queue_prediction_source") != "mock_observed_queue_curve":
                continue
            backend = score["backend_id"]
            prefill = profile["backend_prefill_ms"][backend]
            wait = max(0, inflight[backend] + 1 - profile["queue_free_slots"]) * profile["ms_per_extra_slot"]
            if abs(score["predicted_prefill_ms"] - prefill) > 1e-6 or abs(score["predicted_queue_wait_ms"] - wait) > 1e-6:
                raise ValueError("The recorded estimate does not match the frozen queue profile")
            models[backend] += 1
    if bool(models) != enabled:
        raise ValueError("Measured decisions disagree with the queue calibration switch")
    return dict(models)


def check_queue_curve(rows, profile):
    samples = [r["mock"] for r in rows.values() if r["mock"]]
    errors = [max(0, r["event"]["active_at_entry"] - profile["queue_free_slots"]) * profile["ms_per_extra_slot"] -
              r["phase_ms"]["queue_ms"] for r in samples]
    return {"absolute_wait_error_ms_at_observed_entry": distribution(abs(error) for error in errors),
            "actual_entry_inflight": distribution(r["event"]["active_at_entry"] for r in samples)}


def point_contention(requests):
    first_busy = Counter()
    groups = defaultdict(list)
    for entry in requests:
        gate = stage(entry, "planning_point_gate")
        case = point_class(entry)
        busy = gate.get("first_profile_lock_busy", False)
        if busy:
            first_busy[case] += 1
        if not gate.get("initial_read_invoked"):
            continue
        confirmations = []
        for event in entry["gateway"]["l3_stages"]:
            if event is gate:
                break
            if event["stage"] == "source_confirmation":
                confirmations.append(event)
        key = ("busy_" if busy else "available_") + case
        groups[key].append((gate, confirmations))
    result = {}
    for key, entries in groups.items():
        confirmations = [event for _, group in entries for event in group]
        single_waits = [group[0]["profile_wait_ms"] for _, group in entries if len(group) == 1 and "profile_wait_ms" in group[0]]
        result[key] = {"n": len(entries), "point_total_ms": distribution(g["elapsed_ms"] for g, _ in entries),
                       "first_point_read_ms": distribution(g.get("first_read_ms") for g, _ in entries),
                       "final_lock_wait_ms": distribution(e.get("profile_wait_ms") for e in confirmations),
                       "single_final_wait_over_ms": {limit: sum(wait > limit for wait in single_waits) for limit in (1, 2, 4, 6)},
                       "final_outcomes": Counter(e["reason"] for e in confirmations)}
    return {"first_profile_lock_busy": first_busy, "attempt_details": result}


def measure(directory, labels, reporter, seconds):
    rows, native = reporter.measure_face(directory, labels, None, seconds)
    requests = list(rows.values())
    first = min(r["client_sse_perf_ns"]["request_start"] for r in requests)
    reasons = defaultdict(list)
    cases = defaultdict(list)
    for r in requests:
        gate = stage(r, "planning_point_gate")
        case = point_class(r)
        cases[case].append(r)
        if not gate:
            continue
        if not gate["verdict"] or gate["hints_checked"] != sum(gate[name] for name in
                                                               ("hints_missing", "hints_retired", "hints_ineligible", "hints_eligible")):
            raise ValueError(f"Incomplete point gate witness on {r['request']['request_id']}")
        if case == "point_hit" and (r["request"]["cache_layer"] != "L3" or r["mock"] or not gate["initial_read_invoked"] or
                                    gate["final_reads_invoked"] < 1 or not stage(r, "planning_points").get("proved")):
            raise ValueError("Actual point hit lacks its two authority reads or native replay proof")
        reasons[gate["verdict"]].append((r, gate))
    hits = [r for r in requests if r["request"]["cache_layer"] == "L3"]
    if any(r["request"]["kind"] != "semantic" for r in hits):
        raise ValueError("False L3 reuse for an unseen input")
    before, after = (json.loads((directory / name).read_bytes())["semantic_l3"] for name in ("cache-before.json", "cache-after.json"))
    snapshot_a, snapshot_b = (s["planning_point_probe"] for s in (before, after))
    hint_fields = ("hint_created", "uncertain_write", "entry_ineligible", "answer_too_large", "task_or_origin_mismatch",
                   "prompt_mismatch", "invalid_answer", "installed", "installation_blocked_during_refresh", "refresh_started", "refresh_finished")
    if "restored" in snapshot_b:
        hint_fields += ("restored",)
    counters = {key: snapshot_b[key] - snapshot_a[key] for key in hint_fields}
    hints = {"before": snapshot_a, "after": snapshot_b, "counter_deltas": counters}
    rpc = {key: after["rpc"]["lookup"][key] - before["rpc"]["lookup"][key] for key in ("embedding", "rerank", "vector_search", "vector_other")}
    query_transport = {key: after["qdrant_query_transport"][key] - before["qdrant_query_transport"][key]
                       for key in ("dial_starts", "dial_errors", "fresh_assignments", "reused_assignments", "dropped_samples")}
    profile_stats = {key: after[key] - before[key] for key in ("stores", "dropped_profiles", "coalesced_profiles", "failures", "timeouts")}
    observed_reads = sum(gate["initial_read_invoked"] + gate["final_reads_invoked"] for group in reasons.values() for _, gate in group)
    point_log, scroll = Counter(), 0
    with (directory / "qdrant.log").open(encoding="utf-8") as records:
        for line in records:
            point = '"POST /collections/local_r3_ab/points HTTP/1.1"'
            if point in line:
                point_log[line.split(point, 1)[1].split()[0]] += 1
            scroll += '"POST /collections/local_r3_ab/points/scroll HTTP/1.1"' in line
    gates = {}
    for reason, group in reasons.items():
        gates[reason] = {"n": len(group), "fence_candidates": distribution(g["stage1_candidates"] for _, g in group),
                         "time_from_first_issue_s": distribution((r["client_sse_perf_ns"]["request_start"] - first) / 1e9 for r, _ in group),
                         "latency_ms": distribution(g["elapsed_ms"] for _, g in group),
                         "hint_observations": {key: sum(g[key] for _, g in group) for key in
                                               ("hints_checked", "hints_missing", "hints_retired", "hints_ineligible", "hints_eligible")}}
    sources = ("cache-before.json", "cache-after.json", "gateway.log", "gateway.yaml", "mock.jsonl", "qdrant.log",
               "aiperf/profile_export_raw.jsonl", "aiperf/profile_export.jsonl", "aiperf/profile_export_aiperf.json")
    return {"native": native, "full": reporter.summarize(requests), "correct_l3": len(hits),
            "semantic_denominator": native["mix"]["semantic"], "point_gate_evaluated": sum(len(v) for v in reasons.values()),
            "gate_reasons": gates, "paths": {key: reporter.summarize(group) for key, group in cases.items()},
            "hints": hints, "lookup_rpcs": rpc, "point_gate_reads_invoked": observed_reads,
            "qdrant_point_status": point_log, "qdrant_scroll_calls": scroll, "query_transport": query_transport,
            "breaker_skips": after["skips"]["breaker_open"] - before["skips"]["breaker_open"],
            "point_contention": point_contention(requests), "profile_stats": profile_stats,
            "sha256": {f: sha256(directory / f) for f in sources}}, rows


def paired(before, after, reporter):
    ids = sorted(before.keys() & after.keys())
    if not ids or any(before[k]["request"]["payload_sha256"] != after[k]["request"]["payload_sha256"] for k in ids):
        raise ValueError("Paired native inputs disagree")
    paths = {k: (point_class(before[k]), point_class(after[k])) for k in ids}
    no_point = [k for k in ids if paths[k] == ("no_point_read", "no_point_read")]
    both_hits = [k for k in ids if before[k]["request"]["cache_layer"] == after[k]["request"]["cache_layer"] == "L3"]
    hit_set = set(both_hits)
    scopes = {"all": ids, "both_first_5s": sorted(first_five(before) & first_five(after)),
              "new_point_hit_both_correct_l3": [k for k in both_hits if paths[k][0] != "point_hit" and paths[k][1] == "point_hit"],
              "trial_busy_point_hit_both_correct_l3": [k for k in both_hits if paths[k][1] == "point_hit" and
                                                      stage(after[k], "planning_point_gate").get("first_profile_lock_busy")],
              "trial_point_fallback": [k for k in ids if paths[k][1] == "point_fallback"],
              "neither_point_read": no_point, "neither_point_read_both_correct_l3": [k for k in no_point if k in hit_set],
              "neither_point_read_same_origin": [k for k in no_point if before[k]["mock"] and after[k]["mock"] and
                                                 before[k]["mock"]["event"]["mock_node"] == after[k]["mock"]["event"]["mock_node"]]}
    result = {}
    for label, keys in scopes.items():
        delta = [after[k]["request"]["ttft_ms"] - before[k]["request"]["ttft_ms"] for k in keys]
        result[label] = {"baseline": reporter.summarize([before[k] for k in keys]),
                         "trial": reporter.summarize([after[k] for k in keys]), "ttft_delta_ms": distribution(delta),
                         "slower_over_5ms": sum(x > 5 for x in delta)}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    variations = parser.add_mutually_exclusive_group()
    variations.add_argument("--retention", action="store_true")
    variations.add_argument("--overlap", action="store_true")
    variations.add_argument("--penalty", action="store_true")
    variations.add_argument("--calibrated", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    plan_path = root / "plan.json"
    plan = json.loads(plan_path.read_bytes())
    for path, digest in plan["hashes"].items():
        if sha256(Path(path)) != digest:
            raise ValueError(f"Frozen input changed: {path}")
    variant = "calibrated" if args.calibrated else "penalty" if args.penalty else "overlap" if args.overlap else "retention" if args.retention else "refresh"
    manifest_path = root / f"{variant}-config.json"
    manifest = json.loads(manifest_path.read_bytes())
    driver = {"calibrated": "mock_first_token_calibrated_ab.py", "penalty": "mock_first_token_penalty_ab.py",
              "overlap": "mock_point_overlap_ab.py", "retention": "mock_point_hint_retention_ab.py",
              "refresh": "mock_point_refresh_ab.py"}[variant]
    expected_env = dict(SWITCH)
    if args.overlap or args.penalty or args.calibrated:
        expected_env["ROUTECACHE_AUDIT_POINT_HINT_RETENTION"] = "true"
    if args.penalty or args.calibrated:
        expected_env["ROUTECACHE_AUDIT_POINT_READ_DURING_WRITE"] = "true"
    if (manifest["plan_sha256"] != sha256(plan_path) or manifest["common_env"] != expected_env or
            manifest["driver_sha256"] != sha256(Path(__file__).with_name(driver)) or
            len(set(plan["arm_binaries"].values())) != 1):
        raise ValueError("The measured refresh comparison is not the frozen single-binary setup")
    profile = None
    if args.calibrated:
        record = manifest["calibration"]
        source = Path(record["path"])
        if sha256(source) != record["sha256"]:
            raise ValueError("The frozen queue calibration changed")
        profile = json.loads(source.read_bytes())["calibration"]
    load("run", HARNESS / "run.py")
    reporter = load("point_refresh_reporter", HARNESS / "report.py")
    labels = list(reporter.json_rows(root / "labels.jsonl"))
    baseline = root.parent / "mock-routing"
    if any(sha256(baseline / name) != sha256(root / name) for name in ("inputs.jsonl", "labels.jsonl")):
        raise ValueError("Archived direct input differs")
    direct, _ = reporter.measure_face(baseline / "direct/baseline", labels, None, plan["seconds"])
    cases, pairs, direct_pairs, config_shapes, settings = {}, {}, {}, set(), defaultdict(set)
    for i in (1, 2):
        by_arm = {}
        for role, label in (("baseline", "reference"), ("trial", "wait")):
            key = f"{role}-{i}"
            arm = f"steady-on-{label}-{i}"
            directory = root / arm / "gateway"
            config = directory / "gateway.yaml"
            declared = manifest["executed"][arm]
            shape, count = re.subn(r"(?m)(^\s*index_refresh_ms: )\d+$", r"\g<1>REFRESH", config.read_text("utf-8"))
            if sha256(config) != declared["gateway_config_sha256"] or count != 1:
                raise ValueError(f"Post-launch config was altered for {arm}")
            settings[role].add(declared["index_refresh_ms"])
            cases[key], by_arm[role] = measure(directory, labels, reporter, plan["seconds"])
            cases[key]["index_refresh_ms"] = declared["index_refresh_ms"]
            if args.retention and declared.get("retain_hints") != (role == "trial"):
                raise ValueError(f"Wrong hint retention switch for {arm}")
            if args.overlap and declared.get("first_read_overlap") != (role == "trial"):
                raise ValueError(f"Wrong first-read overlap switch for {arm}")
            if args.penalty:
                scale = declared["queue_normalize"]
                if scale != (16 if role == "baseline" else 80):
                    raise ValueError(f"Wrong queue normalization for {arm}")
                shape, changed = re.subn(rf"(?m)^(  queue_normalize: ){scale}$", r"\g<1>QUEUE_NORM", shape)
                if changed != 1:
                    raise ValueError(f"Queue normalization missing in the actual {arm} configuration")
                cases[key]["routing"] = route_load(by_arm[role], reporter) | {"queue_normalize": scale,
                    "scheduler_coefficient": pending_slopes(directory / "gateway.log", 750 / scale)}
            if args.calibrated:
                enabled = role == "trial"
                if declared["calibrated_queue"] != enabled:
                    raise ValueError(f"Wrong queue profile state for {arm}")
                cases[key]["routing"] = route_load(by_arm[role], reporter) | {
                    "calibrated_scores_by_node": calibrated_scores(directory / "gateway.log", profile, enabled),
                    "curve_validation": check_queue_curve(by_arm[role], profile)}
            config_shapes.add(re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1:PORT", shape))
            direct_pairs[key] = compare_direct(direct, by_arm[role], reporter)
        pairs[str(i)] = paired(by_arm["baseline"], by_arm["trial"], reporter)
    same_refresh = settings["trial"] == settings["baseline"]
    if len(config_shapes) != 1 or settings["baseline"] != {3000} or len(settings["trial"]) != 1 or same_refresh != (variant != "refresh"):
        raise ValueError("Observed configs do not isolate the intended refresh, retention or overlap setting")
    output = root / "point-refresh-audit.json"
    with output.open("x", encoding="utf-8") as stream:
        json.dump({"windows": cases, "paired": pairs, "matched_archived_direct": direct_pairs,
                   "plan_sha256": sha256(plan_path), "refresh_config_sha256": sha256(manifest_path)},
                  stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(output)


if __name__ == "__main__":
    main()
