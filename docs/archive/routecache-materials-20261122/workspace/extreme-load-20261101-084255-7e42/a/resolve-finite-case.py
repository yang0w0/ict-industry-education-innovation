"""Read-only finite-case resolution; --prepare only writes new input/windows.

No service, subprocess, HTTP, approval, strategy change or raw audit is provided.
The main agent and C retain individual-window admission. Run preparation only
after the active owned window closes. Existing files are never overwritten.
"""
from __future__ import annotations

import argparse
import copy
import datetime
from fractions import Fraction
import hashlib
import importlib
import json
from pathlib import Path
import re
import sys


MAX_SMALL = 2 * 1048576


def read(path):
    path = Path(path)
    if path.stat().st_size > MAX_SMALL:
        raise ValueError("small JSON budget exceeded: " + str(path))
    return json.loads(path.read_bytes())


def sha(path):
    path = Path(path)
    if path.stat().st_size > MAX_SMALL:
        raise ValueError("this helper hashes small metadata/source files only")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ref(path):
    return dict(path=str(path), sha256=sha(path))


def save(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        stream.write("\n")


def absolute(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("explicit absolute root/repository/output paths required")
    return path.resolve()


def bind(root):
    protocol_path = root / "protocol.json"
    policy_path = root / "main/finite-policy.json"
    protocol, policy = read(protocol_path), read(policy_path)
    flat_path = absolute(policy["execution_manifest_path"])
    flat = read(flat_path)
    matrix_path = absolute(policy["matrix"]["path"])
    if (protocol.get("schema") != "finite_DO_time_limited_protocol_v1"
            or policy.get("schema") != "finite_DO_time_limited_policy_v1"
            or flat.get("schema") != "finite_flat_execution_manifest_v1"
            or sha(flat_path) != policy["execution_manifest_sha256"]
            or sha(flat_path) != protocol["finite"]["execution_manifest_sha256"]
            or sha(policy_path) != protocol["finite"]["policy_sha256"]
            or sha(matrix_path) != policy["matrix"]["sha256"]
            or sha(root / "source-manifest.json") != protocol["source_manifest_sha256"]
            or policy["candidate_id"] != flat["candidate_id"]):
        raise ValueError("current finite protocol/policy/list/matrix identity mismatch")
    records = dict(protocol=ref(protocol_path), policy=ref(policy_path),
                   execution_manifest=ref(flat_path), matrix=ref(matrix_path),
                   source_manifest=ref(root / "source-manifest.json"))
    return protocol, policy, flat, records


def _closed_D_observation(root, name, audit_path, expected_audit_sha=None):
    plan_path = root / "batches" / name / "plan.json"
    runtime_path = root / "batches" / name / "run/runtime-receipt.json"
    row = dict(run_id=name, arm="D", status="not_closed", used_for_reference=False)
    if not audit_path.exists() or not runtime_path.exists() or not plan_path.exists():
        return row
    if expected_audit_sha is not None and sha(audit_path) != expected_audit_sha:
        raise ValueError("immutable D audit binding differs: " + name)
    audit, runtime, plan = read(audit_path), read(runtime_path), read(plan_path)
    row.update(audit=ref(audit_path), plan=ref(plan_path), runtime=ref(runtime_path))
    if (plan.get("arm") != "D" or plan.get("scenario") != "mixed"
            or plan.get("formal_seconds") != 60):
        row.update(status="different_D_reference_scope")
        return row
    rate = Fraction(str(plan.get("rps_rational", plan["rps"])))
    good = (audit.get("arm") == "D" and audit.get("experiment_valid") is True
            and runtime.get("all_original_instances_exited") is True
            and runtime.get("unforced") is True
            and runtime.get("source_hashes_stable") is True
            and runtime.get("asset_hashes_stable") is True
            and runtime.get("first_failure") is None)
    row.update(exact_RPS=str(rate), capacity_pass=audit.get("capacity_pass"),
               status="closed_valid" if good else "closed_invalid_not_a_server_limit",
               used_for_reference=good)
    return row


def D_observations(root, flat):
    """Read only D capacity booleans/scope, never an O benefit or P99."""
    rows = []
    legacy_path = root / "c/finite-canonical-review.json"
    if legacy_path.exists():
        legacy = read(legacy_path).get("legacy_reuse", {})
        if legacy.get("approved") is True:
            record = legacy["D_audit"]
            rows.append(_closed_D_observation(root, "b-d-12", absolute(record["path"]), record["sha256"]))
    cases = {c["case_id"]: c for c in flat["cases"]}
    for run in flat["runs"]:
        case = cases[run["case_id"]]
        if (run["arm"] != "D" or run["tier"] != 1 or run["round"] != 1
                or run.get("status") == "reuse_only"
                or case.get("kind") not in ("capacity", "capacity-refinement")):
            continue
        name = "f1-" + run["execution_id"]
        rows.append(_closed_D_observation(root, name, root / "batches" / name / "independent-review.json"))
    valid = [x for x in rows if x.get("used_for_reference")]
    stable = [Fraction(x["exact_RPS"]) for x in valid if x.get("capacity_pass") is True]
    failed = [Fraction(x["exact_RPS"]) for x in valid if x.get("capacity_pass") is False]
    highest = max(stable) if stable else None
    above = [x for x in failed if highest is not None and x > highest]
    return dict(schema="finite_D_observations_v1", observations=rows,
        highest_observed_short_stable_RPS=str(highest) if highest is not None else None,
        first_valid_failure_above_stable=str(min(above)) if above else None,
        valid_failure_rates_retained=[str(x) for x in sorted(set(failed))],
        failures_at_or_below_later_stable=[str(x) for x in sorted(set(failed)) if highest is not None and x <= highest],
        capacity_monotonicity_assumed=False, formal_600s_capacity_claim=False,
        frozen_reference=False, O_benefits_read_for_reference=False)


def frozen_D_reference(root, bindings, observations):
    path = root / "main/D-short-reference.json"
    review_path = root / "c/D-short-reference-review.json"
    if not path.exists() or not review_path.exists():
        raise ValueError("dependent rate pending main frozen D-short-reference.json and C exact-SHA review")
    data, review = read(path), read(review_path)
    if (data.get("frozen") is not True or review.get("approved") is not True
            or review.get("reference_sha256") != sha(path)
            or data.get("protocol_sha256") != bindings["protocol"]["sha256"]
            or data.get("execution_manifest_sha256") != bindings["execution_manifest"]["sha256"]):
        raise ValueError("frozen D reference/review does not bind current finite scope")
    evidence = data.get("evidence", [])
    if not evidence:
        raise ValueError("frozen D reference lacks immutable closed audit/plan/runtime evidence")
    allowed = {x["audit"]["sha256"]: x for x in observations["observations"] if x.get("used_for_reference")}
    for record in evidence:
        old = allowed.get(record.get("audit_sha256"))
        if old is None or record.get("plan_sha256") != old["plan"]["sha256"] or record.get("runtime_sha256") != old["runtime"]["sha256"]:
            raise ValueError("D reference evidence is not a matching closed D-only observation")
    if {record.get("audit_sha256") for record in evidence} != set(allowed):
        raise ValueError("D reference must retain all closed D stable/failure evidence, including nonmonotonic failures")
    rate = Fraction(str(data["exact_RPS"]))
    if rate <= 0 or str(rate) != observations["highest_observed_short_stable_RPS"]:
        raise ValueError("frozen reference is not the highest bound D short-stable point; owner/C must resolve scope")
    return rate, dict(reference=ref(path), review=ref(review_path), exact_RPS=str(rate),
                      note="frozen finite short reference; all lower/nonmonotonic failures retained")


def source_case(target, cases, requested):
    tier, key = target["tier"], target["case_id"]
    if tier == 1:
        if requested is not None and requested != key:
            raise ValueError("L1 source case cannot be substituted")
        return target
    fixed = {"l3-low": "l1-cov-01", "l3-mid": "l1-cov-02", "l3-edge": "l1-cov-03"}
    expected = fixed.get(key)
    if tier == 2:
        match = re.fullmatch(r"(?:fixed )?(l1-(?:cov|cap)-\d{2})", target["selection_rule"])
        expected = match.group(1) if match else None
    if expected is None:
        raise ValueError("worst/frontier source selection is unresolved; this helper does not guess a formal worst case")
    if requested is not None and requested != expected:
        raise ValueError("requested source case differs from frozen fixed selection rule")
    if expected not in cases:
        raise ValueError("fixed source case missing from immutable flat list")
    return cases[expected]


def resolve_rate(source, root, bindings, observations):
    if source.get("exact_RPS") is not None:
        rate = Fraction(str(source["exact_RPS"]))
        if rate <= 0:
            raise ValueError("positive exact rate required")
        return rate, dict(method="frozen exact source-case rate", reference=None)
    if source.get("kind") == "capacity-refinement":
        case_id = source["case_id"]
        path = root / "main" / ("refinement-resolution-" + case_id + ".json")
        review_path = root / "c" / ("refinement-resolution-" + case_id + "-review.json")
        if not path.exists() or not review_path.exists():
            raise ValueError("shared D/O refinement unresolved; requires main refinement-resolution and C exact-SHA review, never a D-only midpoint")
        data, review = read(path), read(review_path)
        if (data.get("frozen") is not True or data.get("case_id") != case_id
                or data.get("protocol_sha256") != bindings["protocol"]["sha256"]
                or data.get("execution_manifest_sha256") != bindings["execution_manifest"]["sha256"]
                or data.get("selection_rule") != source["RPS_resolution_rule"]
                or review.get("approved") is not True or review.get("resolution_sha256") != sha(path)):
            raise ValueError("shared refinement resolution is not frozen/reviewed in the current scope")
        intervals = data.get("pending_intervals", [])
        if not intervals or {x["arm"] for x in intervals} - {"D", "O"}:
            raise ValueError("reviewed D/O pending intervals missing")
        chosen = min(intervals, key=lambda x: (Fraction(x["high"]) - Fraction(x["low"]), x["arm"]))
        lo, hi = Fraction(chosen["low"]), Fraction(chosen["high"])
        rate = Fraction(str(data["exact_RPS"]))
        if (hi - lo <= 2 or not lo < rate < hi or rate.denominator != 1
                or rate.numerator % 2 or rate != ((lo + hi) // 4) * 2
                or data.get("selected_arm") != chosen["arm"]
                or rate in {Fraction(str(x)) for x in data.get("previously_tested_rates", [])}
                or case_id == "l1-cap-12" and data.get("previous_shared_refinement_closed") is not True):
            raise ValueError("shared refinement is not the unique permitted smallest-interval even midpoint")
        return rate, dict(method="owner/C reviewed smallest D/O pending interval, fixed arm-ID tie break",
                          resolution=ref(path), review=ref(review_path), selected_arm=chosen["arm"],
                          low=str(lo), high=str(hi), O_benefits_used_for_D_reference=False)
    reference_rate, record = frozen_D_reference(root, bindings, observations)
    rules = {"mid": ("D_short_stable_RPS/2", Fraction(1, 2)),
             "edge": ("9*D_short_stable_RPS/10", Fraction(9, 10)),
             "over": ("5*D_short_stable_RPS/4", Fraction(5, 4))}
    band = source.get("load_band")
    if band not in rules or source.get("RPS_resolution_rule") != rules[band][0]:
        raise ValueError("unsupported frozen rate expression; no eval or guessed substitution")
    return reference_rate * rules[band][1], dict(method="frozen D-only reference expression", **record)


def resolve(root, case_id, round_number=1, requested_source=None):
    protocol, policy, flat, bindings = bind(root)
    cases = {x["case_id"]: x for x in flat["cases"]}
    result = dict(schema="finite_case_resolution_v1", case_id=case_id, round=round_number,
                  candidate_id=flat["candidate_id"], candidate_fingerprint=policy["candidate_fingerprint"],
                  bindings=bindings, ready_for_input_preparation=False, execution_authorized=False,
                  measurement_candidate_changed=False, blocked_reasons=[], workload_manifest=None)
    observations = D_observations(root, flat)
    result["D_observations"] = observations
    try:
        if case_id not in cases or type(round_number) is not int:
            raise ValueError("unknown canonical case or round")
        target = cases[case_id]
        runs = [copy.deepcopy(x) for x in flat["runs"] if x["case_id"] == case_id and x["round"] == round_number]
        if len(runs) != 2 or {x["arm"] for x in runs} != {"D", "O"}:
            raise ValueError("round is not a registered D/O pair")
        if any(x.get("status") in ("reuse_only", "superseded", "not_selected") for x in runs):
            raise ValueError("this slot is reuse-only/superseded/not-selected; no new input or runtime")
        src = source_case(target, cases, requested_source)
        result.update(target_case=target, source_case=src, runs=sorted(runs, key=lambda x: x["position"]))
        gaps = []
        if src.get("cache_state") != "warm":
            gaps.append("cold/changing source and state qualification is not assumed")
        if src.get("input_length") != "short":
            gaps.append("medium/long runtime source/context qualification is not assumed")
        if src.get("profile") != "steady":
            gaps.append("dynamic segment runtime qualification is not assumed")
        if src.get("hit_condition") not in ("original-mix", "all-miss"):
            gaps.append("low/high/exact-hit source qualification is not silently extended")
        if gaps:
            raise ValueError("; ".join(gaps))
        rate, explanation = resolve_rate(src, root, bindings, observations)
        seconds = target["seconds"]
        if seconds != {1: 60, 2: 180, 3: 600}[target["tier"]] or any(x["seconds"] != seconds for x in runs):
            raise ValueError("tier/round duration mismatch; never truncate a 600-second trace")
        result.update(ready_for_input_preparation=True, exact_RPS=str(rate), seconds=seconds,
            input_admission="warm-short-steady", hit_condition=src["hit_condition"],
            source_recipe="legacy-original-prefix" if src.get("kind") in ("capacity", "capacity-refinement") else "full-range-exact-Fraction",
            rate_resolution=explanation, required_next_step="main/C exact input/window/resource/time approval, not provided by this helper")
    except (ValueError, FileNotFoundError, KeyError) as error:
        result["blocked_reasons"].append(str(error))
    result["status"] = ("resolved_for_input_preparation_only" if result["ready_for_input_preparation"]
                        else "not_executed_unresolved")
    return result


def require_idle(root):
    path = root / "main/execution-ledger.jsonl"
    if not path.exists() or path.stat().st_size > 8 * 1048576:
        raise ValueError("owned-window idle status cannot be established from the small ledger")
    active = set()
    for line in path.read_bytes().splitlines():
        event = json.loads(line)
        if event.get("event") == "CELL_ACTIVATED":
            active.add(event["name"])
        elif event.get("event") == "CELL_CLOSED":
            active.discard(event["name"])
    for name in list(active):
        receipt = root / "batches" / name / "run/runtime-receipt.json"
        if receipt.exists() and read(receipt).get("all_original_instances_exited") is True:
            active.discard(name)
    if active:
        raise ValueError("preparation held while owned windows are active: " + ",".join(sorted(active)))


def prepare(root, repo, result, output, shared_input=None):
    if not result["ready_for_input_preparation"]:
        raise ValueError("unresolved/not-qualified input case: " + "; ".join(result["blocked_reasons"]))
    require_idle(root)
    _, policy, flat, current = bind(root)
    if current != result["bindings"]:
        raise ValueError("binding changed between resolution and preparation")
    clock = read(root / "main/ten-day-timebox-v1.json")
    if datetime.datetime.now(datetime.timezone.utc).timestamp() >= datetime.datetime.fromisoformat(clock["last_new_load_at_asia_shanghai"]).timestamp():
        raise ValueError("new-load cutoff passed; inspection only")
    if output.exists() or not output.is_relative_to(root) or output == root:
        raise ValueError("new exclusive output directory inside this experiment required")
    prefix = "f" + str(int(re.fullmatch(r"candidate-(\d+)", flat["candidate_id"]).group(1)))
    windows = root / "main/finite-windows"
    names = [prefix + "-" + x["execution_id"] for x in result["runs"]]
    if any((windows / (name + ".json")).exists() or (root / "batches" / name).exists() for name in names):
        raise ValueError("a target window/execution name already exists; never overwrite or replay")
    inputs = root / "main/finite-inputs" / result["case_id"]
    if shared_input is None and inputs.exists():
        raise ValueError("shared input already exists; give its explicit manifest for matching reuse")
    output.mkdir(parents=True, exist_ok=False)
    try:
        protocol = read(root / "protocol.json")
        src = Path(protocol["v9_root"])
        rate, seconds = Fraction(result["exact_RPS"]), result["seconds"]
        if shared_input is not None:
            manifest_path = absolute(shared_input)
            data = read(manifest_path)
            offered = data.get("peak_rps_rational", data.get("peak_rps", data.get("rps")))
            offered = Fraction(offered["numerator"], offered["denominator"]) if isinstance(offered, dict) else Fraction(str(offered))
            if (offered != rate or data.get("formal_seconds") != seconds
                    or any(data.get(k) != v for k, v in (("profile", "steady"), ("cache_state", "warm"),
                              ("real_input_length", "short"), ("hit_condition", result["hit_condition"])))
                    or data.get("input_materialized") is not True):
                raise ValueError("shared input does not match the whole exact selected condition/duration")
        else:
            records = read(root / "source-manifest.json")["sources"]
            module_name = ("extreme_load_workload.py" if result["source_recipe"] == "legacy-original-prefix"
                           else "full_range_workload.py")
            module_path = repo / "tests/l3-acceptance" / module_name
            expected = next((row["sha256"] for row in records
                             if Path(row["path"]).resolve() == module_path.resolve()), None)
            if expected is None or sha(module_path) != expected:
                raise ValueError("input module/repository differs from the frozen owning source")
            sys.path.insert(0, str(repo / "tests/l3-acceptance"))
            inputs.parent.mkdir(exist_ok=True)
            if result["source_recipe"] == "legacy-original-prefix":
                if rate.denominator != 1:
                    raise ValueError("legacy capacity prefix requires integer rate")
                base = importlib.import_module("extreme_load_workload")
                raw = base.build_workload(src / "c/formal-data-v2", inputs, int(rate), seconds,
                                         "mixed", src / "c/build_formal_data.py", warmup_rps=12)
                data = dict(raw, schema="finite_legacy_prefix_input_v1", input_materialized=True,
                    cell_input_status="supported_pending_runtime_qualification", profile="steady", cache_state="warm",
                    real_input_length="short", hit_condition="original-mix", peak_rps_rational=str(rate),
                    segments=[dict(id="steady", start=0, end=seconds, rate_multiple="1")],
                    legacy_manifest=ref(inputs / "manifest.json"),
                    planned_denominators=dict(source=raw["source"], warmup=raw["warmup"], formal=raw["formal"],
                        formal_NEW=raw["formal_NEW"], formal_REPEAT=raw["formal_REPEAT"],
                        all_business=raw["source"] + raw["warmup"] + raw["formal"]))
                manifest_path = inputs / "controller-manifest.json"
                save(manifest_path, data)
            else:
                module = importlib.import_module("full_range_workload")
                module.build_workload(src / "c/formal-data-v2", inputs, rate, "steady", result["hit_condition"],
                    "warm", "short", src / "c/build_formal_data.py", matrix_path=Path(policy["matrix"]["path"]), seconds=seconds)
                manifest_path = inputs / "manifest.json"
                data = read(manifest_path)
        if data.get("cell_input_status") != "supported_pending_runtime_qualification":
            raise ValueError("constructed input remains not admitted for this narrow preparation scope")
        if bind(root)[3] != current:
            raise ValueError("binding changed during generation; preserve files, no windows")
        windows.mkdir(exist_ok=True)
        written = []
        for run, name in zip(result["runs"], names):
            window = dict(run, name=name, cell_id=result["case_id"], exact_RPS=str(rate), peak_rps=str(rate),
                scenario="miss" if result["hit_condition"] == "all-miss" else "mixed",
                input_admission="warm-short-steady", workload_manifest=str(manifest_path),
                workload_manifest_sha256=sha(manifest_path), protocol_sha256=current["protocol"]["sha256"],
                finite_policy_sha256=current["policy"]["sha256"],
                execution_manifest_sha256=current["execution_manifest"]["sha256"],
                source_case_id=result["source_case"]["case_id"],
                resolution_receipt=str(output / "resolution.json"), preparation_is_not_approval=True)
            path = windows / (name + ".json")
            save(path, window)
            written.append(ref(path))
        result.update(workload_manifest=ref(manifest_path), proposed_windows=written,
            planned_denominators=data["planned_denominators"], preparation_completed=True,
            execution_authorized=False, services_started=0, HTTP_requests=0)
        save(output / "resolution.json", result)
        return result
    except BaseException as error:
        save(output / "failure.json", dict(type=type(error).__name__, reason=str(error),
             case_id=result["case_id"], execution_authorized=False, partial_files_retained=True))
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--round", type=int, default=1)
    parser.add_argument("--source-case-id")
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--shared-input-manifest", type=Path)
    args = parser.parse_args()
    root, repo = absolute(args.root), absolute(args.repo)
    result = resolve(root, args.case_id, args.round, args.source_case_id)
    if args.prepare:
        if args.out is None:
            parser.error("--prepare requires a new --out directory")
        result = prepare(root, repo, result, absolute(args.out), args.shared_input_manifest)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0 if result["ready_for_input_preparation"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
