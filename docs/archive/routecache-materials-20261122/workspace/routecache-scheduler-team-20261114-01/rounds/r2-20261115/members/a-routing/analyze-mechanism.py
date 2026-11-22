"""Frozen-file analysis and finite candidate export; no Go, HTTP or parameter search."""

from __future__ import annotations

import copy
import ast
import difflib
import hashlib
import json
import math
import statistics
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ROUND = ROOT.parents[1]
EVIDENCE = ROUND.parents[2] / "routecache-module-ablation-c128-20261114-01"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, value):
    path = ROOT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def stats(values):
    xs = sorted(values)
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "mean": statistics.mean(xs), "p50": xs[math.ceil(.5 * len(xs))-1],
            "p99": xs[math.ceil(.99 * len(xs))-1], "max": xs[-1]}


manifest = load(ROUND / "reference/manifest.json")
summary = {a["name"]: a for a in load(ROUND / "reference/summary.json")["arms"]}
source_pins = {}
for rel in ["internal/routing/scheduler.go", "internal/routing/servicecurve.go", "internal/routing/first_token.go",
            "internal/routing/eta.go", "internal/routing/capacity.go", "internal/routing/prediction_guard.go"]:
    actual = sha(ROOT / "source" / rel)
    assert actual == manifest["source_sha256"][rel], rel
    source_pins[rel] = actual

historical_p50 = summary["B0"]["all"]["ttft_ms"]["p50"]
historical_p99_cap = summary["B0"]["all"]["ttft_ms"]["p99"] * .7
arms = {}
evidence_pins = {}
for arm in ["B0", "M7"]:
    run = EVIDENCE / "runs" / arm
    rows = load(run / "requests-audited.json")
    nodes = load(run / "nodes-before.json")
    profiles = sorted({(n["base_latency_ms"], n["tpot_effective_ms"]) for n in nodes})
    assert len(profiles) == 2
    profile_by_node = {n["node_id"]: profiles.index((n["base_latency_ms"], n["tpot_effective_ms"])) for n in nodes}
    begin = min(x["start_ns"] for x in rows) / 1e9
    end = max(x["end_ns"] for x in rows) / 1e9
    telemetry = {}
    telemetry_total_rows = 0
    with (run / "telemetry.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            sample = json.loads(line)
            telemetry_total_rows += 1
            if begin <= sample["unix"] <= end:
                for node in sample["nodes"]:
                    if isinstance(node, dict) and node.get("node_id") in profile_by_node:
                        telemetry.setdefault(node["node_id"], []).append(node)
    grouped = {}
    for index, profile in enumerate(profiles):
        group = [row for row in rows if profile_by_node[row["backend"]] == index]
        grouped[str(index)] = {
            "profile_from_node_status": {"base_latency_ms": profile[0], "configured_tpot_ms": profile[1]},
            "backends": [node for node, group_index in profile_by_node.items() if group_index == index],
            "n": len(group), "fraction": len(group) / len(rows),
            "ttft_ms": stats([row["ttft_ms"] for row in group]),
            "client_tpot_ms_per_mock_output_work_unit": stats([row["tpot_ms"] for row in group]),
            "queue_wall_ms": stats([row["stage"]["queue_wall_ms"] for row in group]),
            "prefill_wall_ms": stats([row["stage"]["prefill_wall_ms"] for row in group]),
            "first_content_after_queue_and_prefill_ms": stats([
                row["stage"]["first_content_elapsed_ms"] - row["stage"]["queue_wall_ms"] - row["stage"]["prefill_wall_ms"] for row in group]),
            "historical_P50_reference_success_count": sum(row["ttft_ms"] <= historical_p50 for row in group),
        }
    snapshots = {}
    for filename in ["instances-before.json", "instances-after.json"]:
        snapshots[filename] = {}
        body = load(run / filename)["body"]
        if "instances" not in body:
            snapshots[filename] = {"enabled": body.get("enabled"), "note": "registry diagnostics unavailable in this disabled arm"}
        for node in body.get("instances", []):
            sig = node["signals"]
            fields = ["ewma_ttft_ms", "ewma_tpot_valid", "backend_tpot_valid", "instant_tpot_valid", "instant_tpot_ms",
                      "prefill_valid", "metrics_scrape_success", "metrics_scrape_age_ms", "queue_depth_valid",
                      "backend_decode_queue_depth_valid", "backend_decoding_tokens_valid", "instant_sample_count"]
            snapshots[filename][node["id"]] = {key: sig.get(key) for key in fields}
    polls = {}
    for node, samples in telemetry.items():
        polls[node] = {
            "n": len(samples), "inflight": stats([s["inflight"] for s in samples]),
            "waiting": stats([s["waiting"] for s in samples]),
            "inflight_ge32_polls": sum(s["inflight"] >= 32 for s in samples),
            "waiting_ge16_polls": sum(s["waiting"] >= 16 for s in samples),
        }
    mock_launch = []
    for proc in load(run / "processes.json"):
        if proc["name"].startswith("mock-"):
            args = proc["args"]
            mock_launch.append({"name": proc["name"], "diagnostic_timings_flag": "-diagnostic-timings" in args,
                                "stage_timing_header_flag": "-stage-timing-header" in args})
    arms[arm] = {
        "requests": len(rows), "errors": sum(not row["success"] for row in rows),
        "all_output_units": sorted({row["output_units"] for row in rows}),
        "all_content_events": sorted({row["content_events"] for row in rows}),
        "ttft_ms": stats([row["ttft_ms"] for row in rows]),
        "groups_by_observed_configuration_only": grouped,
        "P50_reference_success_count": sum(row["ttft_ms"] <= historical_p50 for row in rows),
        "P50_reference_needed_count": math.ceil(len(rows)*.5),
        "P99_reference_exceed_count": sum(row["ttft_ms"] > historical_p99_cap for row in rows),
        "P99_reference_allowed_exceed_count": len(rows)-math.ceil(len(rows)*.99),
        "polls_first_business_start_through_last_response_including_startup_and_drain": polls,
        "telemetry_total_rows": telemetry_total_rows,
        "before_after_signals_only_not_per_pick_history": snapshots,
        "mock_launch_flags": mock_launch,
    }
    for filename in ["requests-audited.json", "telemetry.jsonl", "nodes-before.json", "instances-before.json", "instances-after.json", "processes.json"]:
        evidence_pins[f"runs/{arm}/{filename}"] = sha(run / filename)

base_path = EVIDENCE / "configs/M7.json"
base = load(base_path)
save("configs/m7-control.json", base)
candidate_defs = [
    ("a01-first-token", "/routing/strategy", "first_token", "READY_FOR_CONTROLLER_CONFIG_VALIDATION_ONLY",
     "Use existing observed first-content objective; it does not reward absolute low decode speed. Same hard filters, atomic reserve, lease and cancellation.",
     "Completed-response feedback remains delayed and low-latency candidates can still be overfilled; may equalize first-content latency while leaving P50 above RR."),
    ("a02-ttft-weight", "/routing/weights/ewma_ttft", .8, "READY_FOR_CONTROLLER_CONFIG_VALIDATION_ONLY",
     "Single increase in actual first-content latency weight: normalized weight rises from .2/1 to .8/1.6=.5; retain GPU/concurrency/queue evidence and all other settings.",
     "It may push more work to currently fast nodes and recreate the batch/queue feedback loop. No unit-safe TPOT signal is added and no improvement is assumed."),
    ("a03-service-curve", "/routing/strategy", "service_curve", "BLOCKED_PENDING_UNIT_STAGE_AND_COMMON_INSTRUMENTATION_FREEZE",
     "Reuse existing per-node service projection and first-content budget. Only strategy differs in candidate config; prior completed backend timing/stages must be qualified first.",
     "Original timing signals are absent; default legacy queue is not the observed queue model, knee identifiability and 60s readiness are unknown. Must not count a fallback or candidate-relative budget as meeting system P99."),
]
candidates = []
for name, pointer, value, status, direction, risk in candidate_defs:
    conf = copy.deepcopy(base)
    keys = pointer.strip("/").split("/")
    parent = conf
    for key in keys[:-1]:
        parent = parent[key]
    old = parent[keys[-1]]
    parent[keys[-1]] = value
    save("configs/" + name + ".json", conf)
    save("configs/" + name + ".jsonpatch", [{"op": "test", "path": pointer, "value": old}, {"op": "replace", "path": pointer, "value": value}])
    candidates.append({"id": name, "status": status, "single_changed_pointer": pointer, "before": old, "after": value,
                       "source_control": "configs/m7-control.json", "control_sha256": sha(ROOT / "configs/m7-control.json"),
                       "config": "configs/"+name+".json", "config_sha256": sha(ROOT / "configs" / (name+".json")),
                       "direction": direction, "counterexample_or_risk": risk, "performance": "NOT_RUN", "dual_goal": "UNKNOWN"})
save("candidate-plan.json", {
    "status": "OFFLINE_PROPOSALS_NOT_FROZEN_FOR_EXECUTION", "original_config_sha256": sha(base_path),
    "source_commit": manifest["source_commit"], "candidates": candidates,
    "screening": "Controller selects/freeze at most these three finite candidates; no parameter sweep. a03 is not execution-ready. Each comparison keeps frozen C128/60s, four primes/seeds, all original business samples and 128 output work units.",
    "acceptance": "Both scheduler-only and final composition require unrounded P99 improvement >=30% and P50<=fresh paired RR; at least 3 independent pairs/both orders before stable acceptance. Never add separate component percentages.",
})
save("mechanism.json", {
    "status": "OFFLINE_CAUSAL_HYPOTHESES_WITH_PINNED_OBSERVATIONS_NOT_PERFORMANCE_ACCEPTANCE",
    "source_commit": manifest["source_commit"], "source_pins": source_pins,
    "reference_pins": {"reference/summary.json": sha(ROUND / "reference/summary.json"), "original_configs/M7.json": sha(base_path), **evidence_pins},
    "historical_only": {"P50_reference_ms": historical_p50, "P99_reference_ms": summary["B0"]["all"]["ttft_ms"]["p99"],
                        "P99_30pct_reference_cap_ms": historical_p99_cap,
                        "M7_unrounded_P99_improvement_pct": 100*(1-summary["M7"]["all"]["ttft_ms"]["p99"]/summary["B0"]["all"]["ttft_ms"]["p99"])},
    "observed": arms,
    "root_cause_ledger": [
        {"id": "R2-M7-01", "state": "CONFIRMED_CODE_AND_CONFIGURATION", "finding": "Baseline M7 balances multiple normalized load terms with only 20% weighted first-content EWMA. No explicit concurrency ceiling, gateway queue, admission, adaptive guard or service-curve strategy is enabled; real+reserved work remains visible and atomically committed.",
         "source": ["scheduler.go:1669-1700", "scheduler.go:2745-2810", "scheduler.go:3347-3393", "scheduler.go:3957-4040", "configs/M7.json"]},
        {"id": "R2-M7-02", "state": "OBSERVED_MECHANISM_NOT_RANDOMIZED_CAUSAL_PROOF", "finding": "Load moved from low fast-node inflight and highly loaded slow nodes towards approximately equal per-node inflight. This transfers queue and batch amplification onto fast nodes; fast share increasing is throughput-driven and does not preserve their low-latency regime. First-content residual after queue/prefill also grows.", "source": ["runs/B0/requests-audited.json", "runs/M7/requests-audited.json", "runs/B0/telemetry.jsonl", "runs/M7/telemetry.jsonl"]},
        {"id": "R2-M7-03", "state": "SATURATION_AS_MAIN_CAUSE_NOT_SUPPORTED", "finding": "Actual queue metric counts currently waiting requests, not inflight minus 16. Waiting>=16 occurs at only 0-3 of 57 M7 business-lifecycle polls per node. Queue normalization saturation exists at a few polls but is not a supported dominant explanation. Polls are not per-pick score snapshots; decision logging was disabled.", "source": ["scheduler.go:4030-4040", "reference/manifest.json", "runs/M7/telemetry.jsonl"]},
        {"id": "R2-M7-04", "state": "CONFIRMED_MISSING_VALID_UNIT_TIMING", "finding": "All before/after node snapshots mark backend/EWMA TPOT and pure Prefill invalid. Both timing flags are absent from launches. Progress TPOT is block-based and all business requests emitted 16 content events for 128 work units; it is not a replacement timing target. A positive TPOT weight alone remains a common unknown contribution when all safe sources are absent. Queue and decode_queue use the same waiting metric and must not be double-counted.", "source": ["docs/interfaces/registry.md", "docs/interfaces/collector.md:115-134", "scheduler.go:4060-4114", "servicecurve.go:2085-2099", "runs/M7/instances-after.json", "runs/M7/processes.json"]},
        {"id": "R2-M7-05", "state": "FEEDBACK_LAG_AND_IDENTIFIABILITY_RISK", "finding": "First-content EWMA is published on request completion; metric collection runs every 1000ms. Fresh scrape age is not the age of the first-content condition that generated a completed sample. Default service-curve legacy mode may use total TTFT as prefill when stage timing is absent; observed mode requires qualified stage coverage and both sides of queue knee. Cold/expired/missing facts must remain unknown, not zero or a claimed met budget.", "source": ["docs/interfaces/registry.md", "servicecurve.go:1310-1375", "docs/interfaces/routing.md:154-175", "configs/M7.json"]},
        {"id": "R2-M7-06", "state": "DUAL_GOAL_NOT_ESTABLISHED", "finding": "Historical M7 has only 90 of 1624 requests <= the historical RR P50 (812 needed), while its P99 has 18 requests beyond the historical 30% cap (16 permitted by nearest rank). P50 is a distribution change, not a rounding or millisecond patch. These are descriptive historical CDF counts; they do not prove impossibility or predict a fresh control. No source defect presently justifies changing scoring defaults or existing budget/accounting code.", "source": ["reference/summary.json", "runs/M7/requests-audited.json"]},
    ],
    "dual_goal_feasibility": {"state": "UNKNOWN_REQUIRES_CONTROLLED_PAIRED_INTERVENTIONS", "risks": ["Low median and low tail can conflict under frozen high concurrency and batch-sensitive service curves.", "The RR median reflects a mixed fast/slow distribution; equalizing load can improve tail and degrade median.", "No empirical intervention or formal infeasibility proof has been run.", "Final L3 composition changes origin pressure; separate improvements cannot be added."]},
    "production_changes": 0, "go_native_http_load": "NOT_RUN_NEW_R2_TICKET_REQUIRED",
})
save("phase-ledger.json", {
    "phase": "R2_OFFLINE_MECHANISM_AND_FINITE_CANDIDATES", "scope": "M7 only; R1 parked",
    "confirmed": ["source hashes for six relevant production files match published pins", "historical raw CDF and telemetry summaries", "actual config and timing-validity launch/snapshot evidence"],
    "open": ["fresh paired dual-goal feasibility", "per-pick score and freshness history", "M11 exact timing consumer path qualification", "service-curve within-60s identifiability", "actual L3 composition impact"],
    "next": "Controller freezes candidate/config and owns all actual validation. No source default or admission changes proposed yet.",
})
test_rel = "internal/routing/r2_candidate_test.go"
test_path = ROOT / "source" / test_rel
test_source = test_path.read_text(encoding="utf-8")
assert not re.search(r"[A-Za-z]:[\\/]", test_source)
tokens = re.sub(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|`[^`]*`', '', test_source, flags=re.S)
stack = []
pairs = {'(': ')', '[': ']', '{': '}'}
for ch in tokens:
    if ch in pairs:
        stack.append(pairs[ch])
    elif ch in pairs.values():
        assert stack and stack.pop() == ch, "Go lexical delimiter mismatch"
assert not stack
assert len(re.findall(r'^func TestR2', test_source, re.M)) == 4
ast.parse(Path(__file__).read_text(encoding="utf-8"))
patch = "diff --git a/" + test_rel + " b/" + test_rel + "\nnew file mode 100644\n"
patch += ''.join(difflib.unified_diff([], test_source.splitlines(True), fromfile="/dev/null", tofile="b/"+test_rel))
(ROOT / "delivery.patch").write_text(patch, encoding="utf-8", newline="\n")


def leaf_changes(old, new, prefix=""):
    changed = []
    if isinstance(old, dict) and isinstance(new, dict):
        assert old.keys() == new.keys(), prefix
        for key in old:
            changed.extend(leaf_changes(old[key], new[key], prefix+"/"+key))
    elif old != new:
        changed.append(prefix)
    return changed


for candidate in candidates:
    assert leaf_changes(base, load(ROOT / candidate["config"])) == [candidate["single_changed_pointer"]]
artifact_names = ["mechanism.json", "phase-ledger.json", "candidate-plan.json", "signal-lineage.json",
                  "contract-proposal.json", "qualification-plan.md", "analyze-mechanism.py"]
save("CHANGES.json", {
    "member": "A-routing", "round": "R2-20261115", "source_commit": manifest["source_commit"],
    "production_source_changes": [], "interface_changes": [],
    "source_changes": [{"path": test_rel, "action": "added", "before_sha256": None, "after_sha256": sha(test_path)}],
    "unchanged_production_source_pins": source_pins,
    "control_config": {"evidence_ref": "original/configs/M7.json", "before_sha256": sha(base_path),
                       "copy": "configs/m7-control.json", "after_sha256": sha(ROOT / "configs/m7-control.json")},
    "config_candidates": candidates,
    "source_patch": {"path": "delivery.patch", "sha256": sha(ROOT / "delivery.patch")},
    "artifacts": {name: sha(ROOT / name) for name in artifact_names},
})
save("offline-check.json", {
    "status": "PASS_FILE_CHECKS_ONLY_NOT_GO_VALIDATION", "python_ast": "PASS",
    "six_relevant_production_hashes_match_published_source": True,
    "three_config_variants_each_one_changed_pointer": True,
    "Go_lexical_delimiters_only": "PASS_NOT_A_PARSER_OR_TYPECHECK",
    "test_drafts": 4, "gofmt_build_go_test_race": "NOT_RUN_NEW_R2_TICKET_REQUIRED",
    "http_service_pprof_load": "NOT_RUN", "performance_dual_goal": "UNKNOWN",
})
print(json.dumps({"status": "OFFLINE_ANALYSIS_EXPORTED", "requests_rechecked": sum(a["requests"] for a in arms.values()),
                  "candidates": len(candidates), "production_source_edits": 0,
                  "P99_historical_improvement_pct": 100*(1-summary["M7"]["all"]["ttft_ms"]["p99"]/summary["B0"]["all"]["ttft_ms"]["p99"])}))
