"""Compare bounded source-confirmation waits on aligned C64 Mock windows."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from mock_joint_ab import HARNESS, load
from replay import distribution, sha256


def measure(root, name, reporter, labels):
    arm = root / name / "gateway"
    rows, native = reporter.measure_face(arm, labels, None, 60)
    late = Counter()
    final = Counter()
    waits = []
    wait_by_request = []
    visits = Counter()
    recoveries = Counter()
    slices = defaultdict(list)
    first_start_ns = min(entry["request"]["start_ns"] for entry in rows.values())
    for entry in rows.values():
        request = entry["request"]
        gateway = entry["gateway"]
        reason = gateway["semantic_reason"] or "none"
        slices[(request["start_ns"] - first_start_ns) // 5_000_000_000 * 5].append(entry)
        stages = [stage for stage in gateway["l3_stages"] if stage["stage"] == "source_confirmation"]
        for stage in stages:
            visits[stage["reason"]] += 1
        if reason == "source_evidence_changed":
            final[stages[-1]["reason"] if stages else "unobserved"] += 1
        waited = [stage for stage in stages if "profile_wait_ms" in stage]
        if waited:
            values = [stage["profile_wait_ms"] for stage in waited]
            waits.extend(values)
            wait_by_request.append(sum(values))
            for stage in waited:
                recoveries[stage["reason"]] += 1
        if request["ttft_ms"] >= 300:
            node = entry["mock"]["event"]["mock_node"] if entry["mock"] else "cache"
            late[(request["kind"], node, reason)] += 1
    sources = [arm / name for name in ("cache-before.json", "cache-after.json")]
    before, after = (json.loads(path.read_bytes())["semantic_l3"] for path in sources)
    cache = {key: after[key] - before[key] for key in ("stores", "dropped_profiles", "timeouts", "failures")}
    cache["lookup_rpcs"] = {key: after["rpc"]["lookup"][key] - before["rpc"]["lookup"][key]
                            for key in ("embedding", "rerank", "vector_search", "vector_other")}
    result = {"gateway_log_sha256": sha256(arm / "gateway.log"), "native": native,
              "summary": reporter.summarize(list(rows.values())), "source_confirmations": dict(visits),
              "final_source_misses_by_cause": dict(final), "profile_waits_ms": distribution(waits),
              "profile_wait_ms_per_waited_request": distribution(wait_by_request),
              "wait_verdicts": dict(recoveries), "cache_counter_deltas": cache,
              "issue_5s_slices": {int(seconds): {
                  "ttft_ms": distribution(row["request"]["ttft_ms"] for row in group),
                  "at_least_300ms": dict(Counter(row["gateway"]["semantic_reason"] or "none" for row in group
                                                 if row["request"]["ttft_ms"] >= 300)),
              } for seconds, group in sorted(slices.items())},
              "at_least_300ms": [{"kind": k[0], "node": k[1], "reason": k[2], "n": n} for k, n in late.most_common()]}
    return result, rows


def match(reference, trial, reporter):
    ids = sorted(reference.keys() & trial.keys())
    if not ids or any(reference[k]["request"]["payload_sha256"] != trial[k]["request"]["payload_sha256"] for k in ids):
        raise ValueError("Paired windows disagree on input identity")
    both_miss = [k for k in ids if reference[k]["mock"] and trial[k]["mock"]]
    no_point = [k for k in ids if all(rows[k]["gateway"]["semantic_reason"] != "verified_planning"
                                     for rows in (reference, trial))]
    semantic = [k for k in ids if reference[k]["request"]["kind"] == "semantic"]
    ordinary_hits = [k for k in no_point if not reference[k]["mock"] and not trial[k]["mock"]]
    same_origin = [k for k in both_miss if reference[k]["mock"]["event"]["gateway_node"] ==
                   trial[k]["mock"]["event"]["gateway_node"]]
    proofs = Counter()
    for k in semantic:
        old, new = reference[k], trial[k]
        if old["gateway"]["semantic_reason"] == "source_evidence_changed":
            proofs["source_changed_to_hit" if not new["mock"] else "source_changed_still_miss"] += 1
        if not old["mock"] and new["mock"]:
            proofs["old_hit_to_miss"] += 1
    subsets = {"all": ids, "both_origin": both_miss, "ordinary_both_hit": ordinary_hits,
               "no_point_hit_either_arm": no_point, "same_backend_both_origin": same_origin, "semantic": semantic}
    deltas = {scope: [trial[k]["request"]["ttft_ms"] - reference[k]["request"]["ttft_ms"] for k in keys]
              for scope, keys in subsets.items()}
    return {"matched": len(ids), "semantic_transitions": dict(proofs),
            "scores": {scope: {role: reporter.summarize([rows[k] for k in keys]) for role, rows in
                               (("reference", reference), ("wait", trial))} for scope, keys in subsets.items()},
            "wait_minus_reference_ms": {scope: distribution(values) for scope, values in deltas.items()},
            "same_key_regression_over_5ms": {scope: sum(value > 5 for value in values) for scope, values in deltas.items()}}


def compare_direct(direct, gateway, reporter):
    ids = sorted(direct.keys() & gateway.keys())
    if not ids or any(direct[k]["request"]["payload_sha256"] != gateway[k]["request"]["payload_sha256"] for k in ids):
        raise ValueError("Archived direct and candidate input identities disagree")
    origins = [k for k in ids if direct[k]["mock"] and gateway[k]["mock"]]
    return {"matched": len(ids), "both_origin": len(origins),
            "scores": {scope: {name: reporter.summarize([rows[k] for k in keys]) for name, rows in
                               (("direct", direct), ("gateway", gateway))}
                       for scope, keys in (("all", ids), ("both_origin", origins))}}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path)
    opts = cli.parse_args()
    root = opts.root.resolve()
    load("run", HARNESS / "run.py")
    reporter = load("source_wait_audit_reporter", HARNESS / "report.py")
    labels = list(reporter.json_rows(root / "labels.jsonl"))
    baseline = root.parent / "mock-routing"
    for fn in ("inputs.jsonl", "labels.jsonl"):
        if sha256(baseline / fn) != sha256(root / fn):
            raise ValueError(f"Archived direct inputs differ at {fn}")
    direct = reporter.measure_face(baseline / "direct/baseline", labels, None, 60)[0]
    windows, pairs, direct_pairs = {}, {}, {}
    for idx in (1, 2):
        data = {}
        for group in ("reference", "wait"):
            name = f"steady-on-{group}-{idx}"
            windows[name], data[group] = measure(root, name, reporter, labels)
        pairs[str(idx)] = match(data["reference"], data["wait"], reporter)
        direct_pairs[str(idx)] = compare_direct(direct, data["wait"], reporter)
    out = opts.out or root / "source-wait-audit.json"
    with out.open("x", encoding="utf-8") as f:
        json.dump({"windows": windows, "pairs": pairs, "matched_archived_direct": direct_pairs}, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()
