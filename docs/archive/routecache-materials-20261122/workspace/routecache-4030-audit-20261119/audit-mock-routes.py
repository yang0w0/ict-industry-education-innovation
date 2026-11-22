"""Audit the score evidence at Mock C64 steady GPU overrides."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from mock_joint_ab import AUDIT, HARNESS, load
from replay import distribution, sha256


def read_arm(reporter, root, name, direct, measured=None):
    labels = list(reporter.json_rows(root / "labels.jsonl"))
    directory = root / name / "gateway"
    rows = reporter.measure_face(directory, labels, None, 60)[0] if measured is None else measured
    access_path = directory / "gateway.log"
    logs = reporter.access_log(access_path)
    config = (directory / "gateway.yaml").read_text(encoding="utf-8")
    if "max_signal_age_ms:" in config:
        raise RuntimeError("Check the actual configured freshness gate")
    freshness_ms = 5000  # The pinned config package's default.
    strategies, comparisons, ages, excess = Counter(), Counter(), [], []
    stale_probes, windows = Counter(), defaultdict(Counter)
    opening = Counter()
    no_queue_ttft = []
    overlapping_queue = 0
    start_ns = min(row["request"]["start_ns"] for row in rows.values())
    for row in rows.values():
        ttft = row["request"]["ttft_ms"]
        if not row["mock"]:
            no_queue_ttft.append(ttft)
            continue
        entry = logs[row["request"]["request_id"]]
        strategy = entry["route_strategy"]
        strategies[strategy] += 1
        node = row["mock"]["event"]["mock_node"]
        window = (row["request"]["start_ns"] - start_ns) // 10_000_000_000 * 10
        windows[window][node] += 1
        if row["request"]["start_ns"] - start_ns < 1_000_000_000:
            opening[node] += 1
        queue = row["mock"]["phase_ms"]["queue_ms"]
        if ttft is not None and queue is not None:
            if not 0 <= queue <= ttft:
                overlapping_queue += 1
            else:
                no_queue_ttft.append(ttft - queue)
        if strategy == "first_token_stale_probe":
            evidence = entry.get("route_decision_evidence", [])
            scores = [s for trace in evidence if trace.get("selected_backend") == entry["backend_id"]
                      for s in trace["candidate_scores"] if s["backend_id"] == entry["backend_id"]]
            if len(scores) == 1 and scores[0].get("ttft_signal_valid"):
                age = scores[0]["ttft_signal_age_ms"]
                if freshness_ms < age < 20_000:
                    stale_probes["aged_between_5s_and_20s"] += 1
                else:
                    stale_probes["other_age"] += 1
            else:
                stale_probes["missing_or_ambiguous"] += 1
        if strategy != "first_token_steady_gpu":
            continue
        chosen, predicted = entry["backend_id"], entry.get("route_predicted_backend")
        evidence = entry.get("route_decision_evidence", [])
        if not predicted or len(evidence) != 1 or evidence[0].get("selected_backend") != chosen:
            comparisons["comparison_missing_or_ambiguous"] += 1
            continue
        scores = {s["backend_id"]: s for s in evidence[0]["candidate_scores"]}
        before, after = scores.get(predicted), scores.get(chosen)
        if before is None or after is None:
            comparisons["comparison_missing_or_ambiguous"] += 1
            continue
        delta = after["cost"] - before["cost"]
        if delta <= 0:
            comparisons["chosen_cost_no_greater"] += 1
            continue
        excess.append(delta)
        if not before.get("ttft_signal_valid") or not after.get("ttft_signal_valid"):
            comparisons["larger_chosen_cost_signal_unavailable"] += 1
            continue
        age = before["ttft_signal_age_ms"]
        ages.append(age)
        if max(age, after["ttft_signal_age_ms"]) > freshness_ms:
            comparisons["larger_chosen_cost_with_stale_signal"] += 1
            comparisons["larger_chosen_cost_predicted_stale"] += age > freshness_ms
        else:
            comparisons["larger_chosen_cost_both_fresh"] += 1
    common = sorted(rows.keys() & direct.keys())
    if not common or any(rows[k]["request"]["payload_sha256"] != direct[k]["request"]["payload_sha256"] for k in common):
        raise RuntimeError("Unmatched 60-second Mock payloads")
    both_origin = [k for k in common if rows[k]["mock"] and direct[k]["mock"]]
    paired = {scope: {role: reporter.summarize([values[k] for k in keys]) for role, values in (("D", direct), ("G", rows))}
              for scope, keys in (("common", common), ("both_origin", both_origin))}
    return dict(access_log_sha256=sha256(access_path), freshness_ms=freshness_ms, strategies=dict(strategies),
                comparisons=dict(comparisons), alternative_age_ms=distribution(ages), chosen_cost_excess_ms=distribution(excess),
                input_matched=paired, stale_probes=dict(stale_probes),
                first_second_origins=dict(opening), fixed_trace_zero_mock_queue_ms=distribution(no_queue_ttft),
                mock_queue_overlap_or_clock_mismatch=overlapping_queue,
                origins_by_ten_second_bucket={str(k): dict(v) for k, v in sorted(windows.items())})


def compare_steady(reporter, on, off):
    keys = sorted(on.keys() & off.keys())
    if not keys or any(on[k]["request"]["payload_sha256"] != off[k]["request"]["payload_sha256"] for k in keys):
        raise ValueError("Window pair has inconsistent input identities")
    both_origin = [k for k in keys if on[k]["mock"] and off[k]["mock"]]
    new = [k for k in keys if on[k]["request"]["kind"] == "new"]
    semantic = [k for k in keys if on[k]["request"]["kind"] == "semantic"]
    transitions = Counter()
    miss_became_hit_reasons = Counter()
    hit_became_miss_reasons = Counter()
    for key in semantic:
        left, right = on[key], off[key]
        a, b = (row["request"]["cache_layer"] == "L3" for row in (left, right))
        transitions[f"{'hit' if a else 'miss'}_to_{'hit' if b else 'miss'}"] += 1
        if not a and b:
            miss_became_hit_reasons[left["gateway"]["semantic_reason"]] += 1
        if a and not b:
            hit_became_miss_reasons[right["gateway"]["semantic_reason"]] += 1
    return {"matched": len(keys), "semantic_n": len(semantic),
            "semantic_hit_transitions_on_to_off": dict(transitions),
            "old_miss_reasons_when_off_hits": {k or "unknown": v for k, v in miss_became_hit_reasons.items()},
            "off_miss_reasons_when_old_hits": {k or "unknown": v for k, v in hit_became_miss_reasons.items()},
            "metrics": {name: {role: reporter.summarize([values[k] for k in group])
                               for role, values in (("on", on), ("off", off))}
                        for name, group in (("common", keys), ("both_origin", both_origin), ("new", new))}}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--refresh-only", action="store_true")
    mode.add_argument("--four-host", type=Path, help="Audit the four independent mock GPU group experiment")
    args = cli.parse_args()
    load("run", HARNESS / "run.py")
    reporter = load("original_mock_reporter", HARNESS / "report.py")
    baseline = AUDIT / "mock-routing"
    direct, _ = reporter.measure_face(baseline / "direct/baseline", list(reporter.json_rows(baseline / "labels.jsonl")), None, 60)
    arms = (("mock-routing", "enforce-1"), ("mock-followup", "enforce-cohort-off"),
            ("mock-followup", "shadow-cohort-off"), ("mock-followup", "enforce-2"),
            ("mock-veto", "steady-veto-1"), ("mock-veto", "steady-veto-2"))
    if args.refresh_only:
        arms = tuple(("mock-refresh", name) for name in ("veto-1", "refresh-1", "refresh-2", "veto-2"))
    if args.four_host:
        case = args.four_host.resolve()
        if any(sha256(case / fn) != sha256(baseline / fn) for fn in ("inputs.jsonl", "labels.jsonl")):
            raise ValueError("Four-group and direct pilot did not replay identical payloads and labels")
        labels = list(reporter.json_rows(case / "labels.jsonl"))
        routes, pairs = {}, {}
        for trial in ("1", "2"):
            measured = {}
            for setting in ("on", "off"):
                label = f"steady-{setting}-{trial}"
                measured[setting] = reporter.measure_face(case / label / "gateway", labels, None, 60)[0]
                routes[label] = read_arm(reporter, case, label, direct, measured[setting])
            pairs[trial] = compare_steady(reporter, measured["on"], measured["off"])
        with (case / "routing-audit.json").open("x", encoding="utf-8") as stream:
            json.dump({"window_details": routes, "steady_on_off_pairs": pairs}, stream, indent=2, allow_nan=False)
            stream.write("\n")
        return
    routes = {name: read_arm(reporter, AUDIT / parent, name, direct) for parent, name in arms}
    filename = "mock-refresh-routes.json" if args.refresh_only else "mock-routes.json"
    (AUDIT / filename).write_text(json.dumps(routes, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
