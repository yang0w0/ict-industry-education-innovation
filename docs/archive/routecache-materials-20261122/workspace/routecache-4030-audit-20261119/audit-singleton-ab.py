"""Verify isolated singleton-rerank A/B windows against complete native records."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re

from audit_opening_singleton import costs, opening, stage
from audit_source_wait import compare_direct
from mock_joint_ab import HARNESS, load
from replay import distribution, sha256


def skipped(entry):
    rank = stage(entry, "rerank")
    return rank.get("status") == "not_executed" and rank.get("reason") == "source_singleton"


def first_five(rows):
    stamp = min(entry["client_sse_perf_ns"]["request_start"] for entry in rows.values())
    return {idx for idx, entry in rows.items() if entry["client_sse_perf_ns"]["request_start"] - stamp < 5_000_000_000}


def point_path(entry):
    point_read = stage(entry, "planning_points")
    if point_read:
        return "point_hit" if point_read.get("proved") else "point_fallback"
    if entry["gateway"]["semantic_reason"] == "verified_planning" and stage(entry, "qdrant").get("status") == "completed":
        return "planning_hit_after_vector"
    if entry["gateway"]["semantic_reason"] == "verified_planning":
        return "unresolved_planning_hit"
    return "no_point_read_recorded"


def dependency_failures(rows):
    start = min(entry["client_sse_perf_ns"]["request_start"] for entry in rows)
    counts, seconds, breaker_seconds = Counter(), [], []
    for entry in rows:
        gateway = entry["gateway"]
        when = (entry["client_sse_perf_ns"]["request_start"] - start) / 1e9
        failures = [item for item in gateway["l3_stages"] if item.get("query_failure")]
        if failures:
            seconds.append(when)
        for item in failures:
            error = item["query_failure"]
            counts[item["stage"], error.get("stage"), error.get("kind"), error.get("errno", 0)] += 1
        if gateway["semantic_observation"].get("admission", {}).get("subgate") == "breaker_open":
            breaker_seconds.append(when)
    return {"failure_samples": [{"lookup_stage": stage_name, "transport_stage": transport, "kind": kind,
                                 "errno": errno, "n": n} for (stage_name, transport, kind, errno), n in counts.most_common()],
            "requests_with_failure_issue_second": distribution(seconds),
            "breaker_skip_issue_second": distribution(breaker_seconds)}


def measure(directory, labels, reporter, candidate, duration):
    rows, native = reporter.measure_face(directory, labels, None, duration)
    requests = list(rows.values())
    early = first_five(rows)
    cuts = [r for r in requests if skipped(r)]
    if bool(cuts) != candidate:
        raise ValueError(f"Unexpected singleton veto state in {directory}")
    for r in cuts:
        if (r["request"]["kind"] != "semantic" or not r["mock"] or stage(r, "qdrant").get("status") != "completed" or
                stage(r, "normal_shortlist").get("candidate_count") != 1 or
                stage(r, "candidate_validation").get("source_upper_bound") != 1 or stage(r, "source_selected")):
            raise ValueError(f"Singleton veto lacked a completed one-candidate search: {r['request']['request_id']}")
    points = Counter(point_path(r) for r in requests)
    semantic = [r for r in requests if r["request"]["kind"] == "semantic"]
    layers = Counter(r["request"]["cache_layer"] for r in requests if r["request"]["cache_layer"] == "L3")
    if sum(r["request"]["cache_layer"] == "L3" for r in semantic) != layers["L3"]:
        raise ValueError(f"New-input L3 reuse in {directory}")
    before, after = (json.loads((directory / file).read_bytes())["semantic_l3"]
                     for file in ("cache-before.json", "cache-after.json"))
    rpc = {key: value - before["rpc"]["lookup"][key] for key, value in after["rpc"]["lookup"].items()
           if type(value) is int}
    transport = {}
    if "qdrant_query_transport" in after:
        transport = {key: after["qdrant_query_transport"][key] - before["qdrant_query_transport"][key]
                     for key in ("dial_starts", "dial_errors", "fresh_assignments", "reused_assignments", "dropped_samples")}
    paths = ("gateway.log", "mock.jsonl", "command.json", "cache-before.json", "cache-after.json",
             "aiperf/profile_export_aiperf.json", "aiperf/profile_export_raw.jsonl", "aiperf/profile_export.jsonl")
    return {"native": native, "summary": reporter.summarize(requests), "opening": opening(requests),
            "first_5s": reporter.summarize([rows[k] for k in sorted(early)]), "point_paths": points,
            "all_correct_l3": layers["L3"], "semantic_denominator": len(semantic),
            "correct_l3_by_point_path": Counter(point_path(r) for r in semantic if r["request"]["cache_layer"] == "L3"),
            "shortcut": costs(cuts), "shortcut_first_5s": sum(skipped(rows[k]) for k in early),
            "rpc": rpc, "query_transport": transport,
            "rerank_speculation": {key: after["stage"][key] - before["stage"][key]
                                               for key in after["stage"] if key.startswith("speculation_")},
            "dependency_failures": dependency_failures(requests),
            "skips": {key: after["skips"][key] - before["skips"][key] for key in after["skips"]},
            "profile": {key: after[key] - before[key] for key in ("stores", "dropped_profiles", "failures", "timeouts")},
            "sha256": {name: sha256(directory / name) for name in paths}}, rows


def compare(before, after, reporter):
    ids = sorted(before.keys() & after.keys())
    if not ids or any(before[k]["request"]["payload_sha256"] != after[k]["request"]["payload_sha256"] for k in ids):
        raise ValueError("The paired native inputs disagree")
    origins = [k for k in ids if before[k]["mock"] and after[k]["mock"]]
    origin_keys = set(origins)
    early = first_five(before) & first_five(after)
    cut = [k for k in ids if skipped(after[k])]
    scopes = {"all": ids, "both_first_5s": sorted(early), "both_origin": origins,
              "same_node_both_origin": [k for k in origins if before[k]["mock"]["event"]["mock_node"] ==
                                        after[k]["mock"]["event"]["mock_node"]],
              "neither_point_hit": [k for k in ids if all(point_path(arm[k]) != "point_hit" for arm in (before, after))],
              "neither_point_read_recorded": [k for k in ids if all(point_path(arm[k]) not in ("point_hit", "point_fallback", "unresolved_planning_hit")
                                                                    for arm in (before, after))],
              "both_point_fallback": [k for k in ids if all(point_path(arm[k]) == "point_fallback" for arm in (before, after))],
              "shortcut_on_candidate_both_origin": [k for k in cut if k in origin_keys],
              "both_l3": [k for k in ids if all(arm[k]["request"]["cache_layer"] == "L3" for arm in (before, after))]}
    scores = {}
    for scope, keys in scopes.items():
        windows = {name: reporter.summarize([arm[k] for k in keys]) for name, arm in (("reference", before), ("candidate", after))}
        deltas = [after[k]["request"]["ttft_ms"] - before[k]["request"]["ttft_ms"] for k in keys]
        scores[scope] = {"metrics": windows, "ttft_delta_ms": distribution(deltas),
                         "ttft_slowdown_over_5ms": sum(value > 5 for value in deltas),
                         "ttft_at_least_300_ms": {name: sum(arm[k]["request"]["ttft_ms"] >= 300 for k in keys)
                                                 for name, arm in (("reference", before), ("candidate", after))}}
    return {"n": len(ids), "scores": scores,
            "matched_shortcut_reference_path": Counter(before[k]["gateway"]["semantic_reason"] for k in cut),
            "matched_semantic_l3_transitions": Counter(
                ("hit" if before[k]["request"]["cache_layer"] == "L3" else "origin") + "_to_" +
                ("hit" if after[k]["request"]["cache_layer"] == "L3" else "origin")
                for k in ids if before[k]["request"]["kind"] == "semantic")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    plan_path = root / "plan.json"
    plan = json.loads(plan_path.read_bytes())
    for path, expected in plan["hashes"].items():
        if sha256(Path(path)) != expected:
            raise ValueError(f"Frozen native input or binary changed: {path}")
    load("run", HARNESS / "run.py")
    reporter = load("singleton_reporter", HARNESS / "report.py")
    labels = list(reporter.json_rows(root / "labels.jsonl"))
    controls = root.parent / "mock-routing"
    if any(sha256(root / name) != sha256(controls / name) for name in ("inputs.jsonl", "labels.jsonl")):
        raise ValueError("Archived direct inputs disagree with current plan")
    direct, _ = reporter.measure_face(controls / "direct/baseline", labels, None, plan["seconds"])
    outcomes, pairs, direct_stamps, configs = {}, {}, {}, set()
    for i in (1, 2):
        measured = {}
        for role, label in (("reference", "reference"), ("candidate", "wait")):
            arm = f"steady-on-{label}-{i}"
            directory = root / arm / "gateway"
            outcome, rows = measure(directory, labels, reporter, role == "candidate", plan["seconds"])
            outcomes[f"{role}-{i}"], measured[role] = outcome, rows
            direct_stamps[f"{role}-{i}"] = compare_direct(direct, rows, reporter)
            text = (directory / "gateway.yaml").read_text("utf-8")
            configs.add(re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1:PORT", text))
        pairs[str(i)] = compare(measured["reference"], measured["candidate"], reporter)
    if len(configs) != 1:
        raise ValueError("The benchmark arm configurations differ")
    held_path = root / "held-config.json"
    if held_path.is_file():
        held = json.loads(held_path.read_bytes())
        driver = Path(__file__).with_name("mock_singleton_reuse_ab.py")
        if (held["plan_sha256"] != sha256(plan_path) or held["driver_sha256"] != sha256(driver) or
                held["common_env"] != {"ROUTECACHE_AUDIT_QDRANT_QUERY_REUSE": "true"}):
            raise ValueError("Held transport identity differs from the experiment")
        for window in outcomes.values():
            probe = window["query_transport"]
            if not probe or probe["dropped_samples"] or probe["fresh_assignments"] * 10 > probe["reused_assignments"]:
                raise ValueError("This arm lacks a complete and demonstrably persistent connection pool")
    out = root / "singleton-audit.json"
    with out.open("x", encoding="utf-8") as dest:
        json.dump({"windows": outcomes, "paired": pairs, "matched_archived_direct": direct_stamps,
                   "plan_sha256": sha256(plan_path)}, dest, indent=2, allow_nan=False)
        dest.write("\n")
    print(out)


if __name__ == "__main__":
    main()
