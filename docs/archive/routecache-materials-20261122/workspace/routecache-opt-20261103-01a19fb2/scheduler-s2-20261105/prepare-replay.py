"""Prepare causal, time-held-out S2 replay inputs from retained native logs.

Only formal request IDs in the four original request indexes are included.
The output is descriptive historical decision replay, never counterfactual
performance. All paths derive from this script; no live services are used.
"""

import collections
import csv
import datetime as dt
import decimal
import gzip
import hashlib
import json
import math
import pathlib
import re
import sys


HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
NS = 1_000_000_000
CALIBRATION_NS = 20 * NS
DECISION_PRECISION_NS = 1_000
TIME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})$")


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def timestamp_ns(value):
    """Parse RFC3339 without datetime's sub-microsecond truncation."""
    if not isinstance(value, str):
        return None
    m = TIME_RE.fullmatch(value)
    if not m:
        return None
    try:
        whole = dt.datetime.fromisoformat(m[1] + ("+00:00" if m[3] == "Z" else m[3]))
        epoch = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
        delta = whole.astimezone(dt.timezone.utc) - epoch
        return (delta.days * 86400 + delta.seconds) * NS + int((m[2] or "").ljust(9, "0"))
    except (ValueError, OverflowError):
        return None


def timestamp(value):
    if value is None:
        return None
    seconds, nanos = divmod(value, NS)
    whole = dt.datetime.fromtimestamp(seconds, dt.timezone.utc)
    return whole.strftime("%Y-%m-%dT%H:%M:%S") + f".{nanos:09d}Z"


def finite(value):
    return isinstance(value, (int, float, decimal.Decimal)) and not isinstance(value, bool) and math.isfinite(value)


def integer(value):
    return finite(value) and value == int(value)


def exposure(load):
    """Return one exact decode bucket, never a P95 or the 32+ lower bound."""
    result = {"decode_load": None, "decode_load_valid": False,
              "decode_load_overflow": False}
    reasons = []
    if not isinstance(load, dict):
        return result, {"reason": "missing_exposure"}
    duration = load.get("duration_ms")
    covered = load.get("decode_valid_ms")
    bins = load.get("decode_ms_by_count")
    if not integer(duration) or duration <= 0 or not integer(covered) or covered < 0:
        return result, {"reason": "invalid_exposure_duration"}
    if not isinstance(bins, list) or len(bins) != 33 or any(not integer(x) or x < 0 for x in bins):
        return result, {"reason": "invalid_exposure_bins"}
    if sum(bins) != covered or covered > duration:
        return result, {"reason": "inconsistent_exposure_coverage"}
    overflow_ms = bins[-1]
    result["decode_load_overflow"] = overflow_ms > 0
    max_ms = max(bins[:-1])
    winners = [i for i, ms in enumerate(bins[:-1]) if ms == max_ms]
    if covered * 5 < duration * 4:
        reasons.append("decode_coverage_below_80_percent")
    if max_ms * 5 < duration * 4:
        reasons.append("no_single_exact_decode_bucket_covers_80_percent")
    if len(winners) != 1:
        reasons.append("ambiguous_exact_decode_bucket")
    if overflow_ms:
        reasons.append("decode_overflow_32_plus")
    if not reasons:
        result["decode_load"] = winners[0]
        result["decode_load_valid"] = True
    all_covered = load.get("all_inflight_valid_ms")
    return result, {
        "reason": ";".join(reasons) if reasons else "ok",
        "source": load.get("source"), "phase": load.get("phase"),
        "decode_source": load.get("decode_source"), "duration_ms": duration,
        "decode_valid_ms": covered, "decode_coverage": covered / duration,
        "all_inflight_valid_ms": all_covered,
        "all_inflight_coverage": all_covered / duration if finite(all_covered) else None,
        "dominant_exact_decode_bucket": winners[0] if len(winners) == 1 else None,
        "dominant_exact_decode_ms": max_ms,
        "decode_overflow_ms": overflow_ms,
        "all_inflight_overflow_ms": load.get("all_inflight_ms_by_count", [None])[-1],
    }


def record(log, request_id, arm):
    common = {"arm": arm, "request_id": request_id, "formal_native": True}
    issues = []
    evidence = log.get("route_decision_evidence")
    if not isinstance(evidence, list) or len(evidence) != 1 or not isinstance(evidence[0], dict):
        evidence = {}
        issues.append("missing_or_nonunique_decision_evidence")
    else:
        evidence = evidence[0]
    entered = log.get("handler_enter_unix_ns")
    elapsed = log.get("gateway_decision_completed_elapsed_ms")
    recorded_decision = evidence.get("decision_timestamp")
    evidence_at = timestamp_ns(recorded_decision)
    if integer(entered) and finite(elapsed) and elapsed >= 0:
        decision_ns = int(entered) + int(decimal.Decimal(str(elapsed)) * 1_000_000)
        decision_source = "handler_enter_unix_ns+gateway_decision_completed_elapsed_ms"
        interval = [decision_ns - DECISION_PRECISION_NS, decision_ns + DECISION_PRECISION_NS]
    else:
        decision_ns = evidence_at
        decision_source = "route_decision_evidence.decision_timestamp_fallback"
        interval = [decision_ns, decision_ns] if decision_ns is not None else [None, None]
        issues.append("missing_precise_decision_completion_boundary")
    completed_ns = timestamp_ns(log.get("ts"))
    if decision_ns is None:
        issues.append("missing_decision_timestamp")
    if completed_ns is None:
        issues.append("missing_completion_log_timestamp")
    elif decision_ns is not None and completed_ns < interval[1]:
        issues.append("completion_precedes_decision_upper_boundary")
    prompt, output = log.get("estimated_prompt_tokens"), log.get("expected_output_tokens")
    if not integer(prompt) or prompt < 0:
        issues.append("invalid_estimated_prompt_tokens")
    if not integer(output) or output <= 0:
        issues.append("invalid_expected_output_tokens")
    candidate_ids = evidence.get("candidate_backend_ids")
    if not isinstance(candidate_ids, list) or not candidate_ids or len(set(candidate_ids)) != len(candidate_ids):
        candidate_ids = []
        issues.append("missing_or_duplicate_candidate_ids")
    fields = collections.defaultdict(dict)
    for field in evidence.get("fields", []):
        node = field.get("candidate_backend_id")
        name = field.get("field")
        if name in fields[node]:
            issues.append("duplicate_candidate_signal:" + str(node) + ":" + str(name))
        fields[node][name] = field
    nodes = []
    for node in candidate_ids:
        item = {"id": node, "eligible": True}
        for target, source in (("inflight", "effective_inflight"), ("active_decode", "active_decode")):
            field = fields[node].get(source)
            value = field.get("value") if field else None
            if not field or field.get("valid") is not True or not integer(value) or value < 0:
                issues.append("missing_valid_signal:" + node + ":" + source)
            else:
                item[target] = int(value)
        nodes.append(item)
    selected = evidence.get("selected_backend")
    if selected != log.get("backend_id") or selected not in candidate_ids:
        issues.append("selected_backend_not_correlated")
    snapshot = {
        "at": timestamp(decision_ns),
        "request": {"prompt_tokens": prompt, "expected_output": output}, "nodes": nodes,
    }
    clocks = {
        "decision_source": decision_source,
        "decision_interval_unix_ns": interval,
        "decision_interval_precision_assumption_ns": DECISION_PRECISION_NS,
        "evidence_decision_timestamp": recorded_decision,
        "completion_source": "gateway_request_access_log.ts",
        "completion_timestamp": log.get("ts"),
        "clock_limit": "single_gateway_epoch_orders_events;durations_use_same_request_monotonic_elapsed;no_cross_process_subtraction",
    }
    decision = dict(common, kind="decision", at=timestamp(decision_ns), snapshot=snapshot,
                    valid=not issues, invalid_reasons=list(issues), clock=clocks)
    obs_issues = list(issues)
    first = log.get("first_visible_ttft_ns")
    t_ms = None
    if finite(first) and first > 0 and finite(elapsed):
        t_ms = float(decimal.Decimal(str(first)) / 1_000_000 - decimal.Decimal(str(elapsed)))
    t_valid = t_ms is not None and t_ms > 0
    if not t_valid:
        obs_issues.append("missing_valid_select_to_first_visible_duration")
    d_ms = log.get("service_curve_tpot_ms")
    unit, source = log.get("service_curve_tpot_unit"), log.get("service_curve_tpot_source")
    completed = (log.get("backend_generation_complete") is True and log.get("stream") is True
                 and log.get("status") == 200 and log.get("cache_status") == "DISABLED")
    if not completed:
        obs_issues.append("not_complete_successful_disabled_cache_stream")
    d_valid = (completed and log.get("service_curve_tpot_valid") is True and finite(d_ms) and d_ms > 0
               and unit == "ms/mock_output_work_unit" and isinstance(source, str) and bool(source)
               and log.get("service_curve_tpot_contract") == "completed_generation_v2")
    if not d_valid:
        obs_issues.append("missing_valid_backend_tpot_contract")
    chosen = next((n for n in nodes if n["id"] == selected), {})
    inflight = chosen.get("inflight")
    load, load_meta = exposure(log.get("decode_load_exposure"))
    observation = {
        "instance_id": selected, "observed_at": timestamp(completed_ns),
        "prompt_tokens": prompt, "expected_output": output,
        "decision_inflight": inflight + 1 if inflight is not None else None,
        "t_ms": t_ms, "d_ms": d_ms if finite(d_ms) else None,
        "t_valid": t_valid and completed, "d_valid": d_valid,
        **load, "source": source, "unit": unit,
    }
    completion = dict(common, kind="observation", at=timestamp(completed_ns), observation=observation,
                      valid=not obs_issues, invalid_reasons=obs_issues, exposure=load_meta,
                      clock={"source": "gateway_request_access_log.ts", "known_visible_after_log": True})
    return decision_ns, completed_ns, decision, completion


def event_order(event):
    at = timestamp_ns(event["at"])
    return (at if at is not None else 1 << 100, event["kind"] != "decision", event["request_id"])


def verify_replay(output, expected_by_arm):
    checks = []
    for arm in output["arms"]:
        events = arm["events"]
        cutoff = timestamp_ns(arm["calibration_cutoff"])
        selected = {kind: [e for e in events if e["kind"] == kind]
                    for kind in ("decision", "observation")}
        for kind, rows in selected.items():
            assert len(rows) == len(expected_by_arm[arm["arm"]])
            assert {e["request_id"] for e in rows} == expected_by_arm[arm["arm"]]
            assert len({e["request_id"] for e in rows}) == len(rows)
        assert events == sorted(events, key=event_order)
        for event in events:
            at = timestamp_ns(event["at"])
            assert event["is_evaluation"] == (at is not None and at >= cutoff)
            assert event["valid"] == (not event["invalid_reasons"])
            assert event["use_for_calibration"] == (event["kind"] == "observation" and event["valid"]
                                                     and at is not None and at < cutoff)
        train = [timestamp_ns(e["at"]) for e in selected["observation"] if e["use_for_calibration"]]
        evaluation = [timestamp_ns(e["at"]) for e in selected["decision"] if e["is_evaluation"]]
        assert train and evaluation and max(train) < cutoff <= min(evaluation)
        separation = min(evaluation) - max(train)
        assert separation > DECISION_PRECISION_NS, "training/evaluation boundary within clock uncertainty"
        checks.append({"arm": arm["arm"], "complete_formal_ID_sets": True,
                       "unique_decision_and_observation_per_ID": True,
                       "chronological_decision_first_ties": True,
                       "training_frozen_at_cutoff": True, "is_evaluation_and_valid_flags_checked": True,
                       "last_training_observed_at": timestamp(max(train)),
                       "first_evaluation_decision_at": timestamp(min(evaluation)),
                       "training_to_first_evaluation_gap_ns": separation,
                       "gap_exceeds_decision_precision_interval": True})
    return checks


def prepare():
    arms = []
    totals = collections.Counter()
    sources = []
    expected_by_arm = {}
    for arm in range(1, 5):
        index_path = ROOT / "scheduler-c64-20261105-infra2" / f"arm-{arm:02d}" / "requests.csv"
        log_path = ROOT / "sc64i2" / f"a{arm:02d}" / "batches/c064-gateway/native/gateway.stdout.log.gz"
        with index_path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        ids = {row["response_request_id"] for row in rows}
        if len(ids) != len(rows) or "" in ids:
            raise ValueError(f"arm {arm}: duplicate/missing formal request IDs")
        expected_by_arm[arm] = ids
        logs = {}
        duplicate_ids = set()
        excluded = 0
        non_json_lines = 0
        with gzip.open(log_path, "rt", encoding="utf-8") as f:
            for line in f:
                try:
                    log = json.loads(line)
                except json.JSONDecodeError:
                    non_json_lines += 1
                    continue
                rid = log.get("request_id")
                if rid not in ids:
                    if log.get("msg") == "request":
                        excluded += 1
                    continue
                if rid in logs:
                    duplicate_ids.add(rid)
                logs[rid] = log
        missing = sorted(ids - logs.keys())
        if missing or duplicate_ids:
            raise ValueError(f"arm {arm}: missing logs={missing}, duplicate logs={sorted(duplicate_ids)}")
        events = []
        decision_times = []
        for row in rows:
            rid = row["response_request_id"]
            decision_ns, completed_ns, decision, completion = record(logs[rid], rid, arm)
            if decision_ns is not None:
                decision_times.append(decision_ns)
            events.extend((decision, completion))
        if not decision_times:
            raise ValueError(f"arm {arm}: no decision timestamps")
        cutoff = min(decision_times) + CALIBRATION_NS
        counts = collections.Counter(formal_requests=len(ids), excluded_nonformal_request_logs=excluded,
                                     non_json_gateway_log_lines=non_json_lines)
        reasons = collections.Counter()
        for event in events:
            at = timestamp_ns(event["at"])
            event["is_evaluation"] = at is not None and at >= cutoff
            event["use_for_calibration"] = (event["kind"] == "observation" and event["valid"]
                                              and at is not None and at < cutoff)
            counts[event["kind"] + "_events"] += 1
            if event["valid"]:
                counts["valid_" + event["kind"] + "_events"] += 1
            if event["kind"] == "decision" and event["is_evaluation"]:
                counts["evaluation_decisions"] += 1
            if event["kind"] == "observation":
                obs = event["observation"]
                counts["t_valid"] += bool(obs["t_valid"])
                counts["d_valid"] += bool(obs["d_valid"])
                counts["decode_load_valid"] += bool(obs["decode_load_valid"])
                counts["decode_load_overflow"] += bool(obs["decode_load_overflow"])
                z = event["exposure"]
                duration = z.get("duration_ms", 0)
                counts["decode_load_exact_80percent_before_overflow_exclusion"] += bool(
                    duration and z.get("decode_valid_ms", 0) * 5 >= duration * 4
                    and z.get("dominant_exact_decode_ms", 0) * 5 >= duration * 4)
                counts["calibration_observations"] += event["use_for_calibration"]
                counts["calibration_exact_decode_load"] += event["use_for_calibration"] and obs["decode_load_valid"]
                reasons["decode_load:" + event["exposure"].get("reason", "missing")] += 1
            for reason in event["invalid_reasons"]:
                reasons[event["kind"] + ":" + reason] += 1
        events.sort(key=event_order)
        source = {"arm": arm, "strategy": "B24" if arm in (1, 4) else "S1",
                  "index": str(index_path.relative_to(ROOT)).replace("\\", "/"),
                  "index_sha256": sha(index_path),
                  "gateway_log": str(log_path.relative_to(ROOT)).replace("\\", "/"),
                  "gateway_log_sha256": sha(log_path)}
        sources.append(source)
        arms.append({"arm": arm, "strategy": source["strategy"],
                     "first_formal_decision": timestamp(min(decision_times)),
                     "calibration_cutoff": timestamp(cutoff),
                     "counts": dict(sorted(counts.items())),
                     "invalid_and_exposure_reasons": dict(sorted(reasons.items())), "events": events})
        totals.update(counts)
    if totals["formal_requests"] != 6387:
        raise ValueError("unexpected formal denominator: " + str(totals["formal_requests"]))
    output = {
        "schema": "routecache_s2_time_heldout_replay_v1", "arms": arms,
        "metadata": {
            "script_sha256": sha(pathlib.Path(__file__).resolve()), "sources": sources,
            "counts": dict(sorted(totals.items())),
            "formal_request_scope": "all_6387_native_requests;initialization_excluded",
            "calibration": "each_arm_first_formal_decision_plus_20s;only_valid_observations_logged_strictly_before_cutoff;freeze_after_cutoff",
            "evaluation": "only_decisions_at_or_after_cutoff;postcutoff_observations_held_out_and_never_observed_for_training",
            "same_timestamp_order": "decision_before_observation;request_id_breaks_remaining_ties",
            "decision_clock": "handler_enter_unix_ns+gateway_decision_completed_elapsed_ms*1e6;record_conservative_+-1000ns_interval",
            "completion_clock": "request_access_log.ts;never_backdate_to_decode_or_terminal_time",
            "precision_limit": "gateway epoch is adjustable;ordering is historical evidence, not a synchronized cross-process clock or globally atomic node snapshot",
            "decode_load": "decode_ms_by_count exact bucket covers>=80% duration;decode_valid_ms>=80% duration;any_32plus_exposure_invalid",
            "event_validity": "valid means correlated request+decision+T/D observation usable;decode_load_valid is independent and required for marginal-risk training",
            "unselected_counterfactual": "unknown;replay_can_establish_changed_choices_only",
            "missing_policy": "invalid_events_retained;missing_fields_null_or_absent;never_fill_unknown_with_zero",
        },
    }
    data = json.dumps(output, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("utf-8")
    target = HERE / "replay-input.json.gz"
    target.write_bytes(gzip.compress(data, compresslevel=6, mtime=0))
    restored = json.loads(gzip.decompress(target.read_bytes()))
    if restored != output:
        raise AssertionError("gzip JSON roundtrip mismatch")
    checks = verify_replay(restored, expected_by_arm)
    receipt = {
        "schema": "routecache_s2_replay_preparation_v1", "status": "PASS",
        "replay_input": target.name, "replay_sha256": sha(target), "replay_bytes": target.stat().st_size,
        "metadata": output["metadata"], "validation": checks,
        "arms": [{k: a[k] for k in ("arm", "strategy", "first_formal_decision", "calibration_cutoff",
                                     "counts", "invalid_and_exposure_reasons")} for a in arms],
        "exact_80percent_with_overflow_rejected": [
            {"arm": arm["arm"], "request_id": event["request_id"], "exposure": event["exposure"]}
            for arm in arms for event in arm["events"]
            if event["kind"] == "observation" and event["exposure"].get("reason") == "decode_overflow_32_plus"],
        "not_performance_evidence": True,
    }
    (HERE / "replay-preparation.json").write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": target.name, "sha256": sha(target),
                      "counts": output["metadata"]["counts"],
                      "arms": [{k: a[k] for k in ("arm", "calibration_cutoff", "counts")} for a in arms]},
                     separators=(",", ":")))


def selftest():
    base = timestamp_ns("2026-11-05T11:13:31.6662136+08:00")
    assert timestamp(base) == "2026-11-05T03:13:31.666213600Z"
    assert timestamp_ns("2026-11-05T03:13:31.666213699Z") == base + 99
    assert timestamp_ns(None) is None
    bins = [0] * 33
    bins[4] = 800
    bins[5] = 200
    exact, _ = exposure({"duration_ms": 1000, "decode_valid_ms": 1000, "decode_ms_by_count": bins})
    assert exact["decode_load_valid"] and exact["decode_load"] == 4
    bins[4], bins[5], bins[32] = 800, 0, 200
    overflow, _ = exposure({"duration_ms": 1000, "decode_valid_ms": 1000, "decode_ms_by_count": bins})
    assert overflow["decode_load_overflow"] and not overflow["decode_load_valid"] and overflow["decode_load"] is None
    missing, _ = exposure(None)
    assert not missing["decode_load_valid"] and missing["decode_load"] is None
    events = [{"at": timestamp(base), "kind": kind, "request_id": "x"}
              for kind in ("observation", "decision")]
    assert sorted(events, key=event_order)[0]["kind"] == "decision"
    empty = record({}, "missing", 1)
    assert not empty[2]["valid"] and not empty[3]["valid"]
    assert empty[3]["observation"]["decision_inflight"] is None
    print("prepare-replay selftest: PASS (nanosecond clock, exact 80% bucket, overflow/missing rejection, tie ordering)")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif sys.argv[1:]:
        raise SystemExit("usage: prepare-replay.py [--selftest]")
    else:
        prepare()
