"""Read-only legacy file audit. No services, networking, native runs or synthetic qualification."""

import argparse
import collections
import hashlib
import json
import math
from pathlib import Path


ARM_ORDER = ("D0", "R1", "S1", "S2", "R2", "D1")
HERE = Path(__file__).resolve().parent


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def records(path):
    with path.open(encoding="utf-8-sig") as stream:
        for number, line in enumerate(stream, 1):
            if line.strip():
                yield number, json.loads(line)


def percentile(values, p):
    values = sorted(values)
    if not values:
        return None
    rank = (len(values) - 1) * p
    lo, hi = math.floor(rank), math.ceil(rank)
    return values[lo] + (values[hi] - values[lo]) * (rank - lo)


def stats(values):
    return {"n": len(values), "mean": sum(values) / len(values) if values else None,
            "p50": percentile(values, .5), "p95": percentile(values, .95),
            "p99": percentile(values, .99), "max": max(values) if values else None}


def close(a, b):
    return isinstance(a, (float, int)) and not isinstance(a, bool) and math.isfinite(a) and math.isclose(a, b, rel_tol=1e-8, abs_tol=1e-6)


def sse_facts(row):
    contents, diagnostics, usages, models, origins = [], [], [], set(), set()
    done, finish, malformed, backend_timings = 0, False, 0, 0
    for packet in row.get("packets", []):
        line = packet.get("line", "").strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if payload == "[DONE]":
            done += 1
            continue
        try:
            event = json.loads(payload)
        except (ValueError, TypeError):
            malformed += 1
            continue
        if event.get("model"):
            models.add(event["model"])
        if event.get("id"):
            origins.add(event["id"])
        if "mock_diagnostic" in event:
            diagnostics.append(event["mock_diagnostic"])
        backend_timings += "timings" in event
        if isinstance(event.get("usage"), dict):
            usages.append(event["usage"])
        for choice in event.get("choices", []):
            finish = finish or choice.get("finish_reason") is not None
            content = choice.get("delta", {}).get("content")
            if isinstance(content, str) and content:
                contents.append((packet["perf_ns"], content))
    first = contents[0][0] if contents else None
    last = contents[-1][0] if contents else None
    units = usages[-1].get("completion_tokens") if usages else None
    ttft = (first - row["start_perf_ns"]) / 1e6 if first is not None else None
    tpot = (last - first) / 1e6 / (units - 1) if first is not None and isinstance(units, int) and not isinstance(units, bool) and units > 1 else None
    return {"ttft": ttft, "tpot": tpot, "done": done, "finish": finish,
            "units": units, "contents": len(contents), "answer": "".join(x[1] for x in contents),
            "diagnostics": diagnostics, "usages": usages, "backend_timings": backend_timings, "malformed": malformed,
            "models": sorted(models), "origin_response_ids": len(origins)}


def relative_file(root, name):
    path = (root / name.replace("\\", "/")).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Evidence manifest escapes its root")
    return path


def audit(root):
    issues, limitations = [], [
        "File-only audit of immutable existing evidence; not a new runtime, Go, native, HTTP or load test.",
        "Synthetic x-only shape/provenance checks do not establish semantic model correctness.",
        "Old near-zero deltas describe the configured stack; neither guard inactivity nor equal replicas alone proves the cause.",
        "Wall-clock log timestamps cannot establish monotonic causal visibility or a global atomic GPU snapshot.",
        "Fixed fit/cal plus finite sample age is a source-contract risk, not an observed 600s result."]
    limitations.append("One SSE response identity per stream is checked; actual RPC uniqueness is inherited from original origin/trace audits, not independently reconstructed here.")
    manifest = read_json(root / "evidence-manifest.json")
    verified = 0
    for name, expected in manifest.items():
        path = relative_file(root, name)
        if not path.is_file() or sha256(path) != expected:
            issues.append({"kind": "manifest_hash", "file": name})
        else:
            verified += 1
    request, prepared = read_json(root / "request.json"), read_json(root / "prepared.json")
    result, analysis = read_json(root / "result.json"), read_json(root / "analysis.json")
    readiness = read_json(root / "scheduler-readiness.json")
    supplemental_hashes = {name: sha256(root / name) for name in ("scheduler-readiness.json", "optimizer-plan.json", "analysis.json", "evidence-manifest.json")}
    if request.get("order") != list(ARM_ORDER):
        issues.append({"kind": "arm_order"})
    if [arm.get("name") for arm in result.get("arms", [])] != list(ARM_ORDER):
        issues.append({"kind": "result_arms"})
    if sha256(root / "config.json") != prepared.get("config_sha256"):
        issues.append({"kind": "prepared_config_hash"})
    config = read_json(root / "config.json")
    if config.get("cache", {}).get("enabled") is not False or config.get("cache", {}).get("l3", {}).get("enabled") is not False or config.get("prefix", {}).get("enabled") is not False:
        issues.append({"kind": "cache_prefix_config"})
    baseline = HERE.parent.parent / "baseline" / "source"
    source_hashes = {}
    for label, relative in (("M7", "internal/routing/decode_guard.go"), ("M11", "internal/api/decode_guard.go")):
        actual = sha256(baseline / relative)
        expected = readiness["source_evidence"][label]["sha256"]
        source_hashes[relative] = {"actual": actual, "recorded": expected, "matches": actual == expected}
        if actual != expected:
            issues.append({"kind": "referenced_source_hash", "module": label})
    arm_results, grouped, input_ledgers = [], {}, {}
    for arm_name in ARM_ORDER:
        gateway = arm_name[0] != "D"
        sub = root / "runs" / arm_name / ("G" if gateway else "D")
        ttfts, tpots, errors = [], [], []
        strategies, reasons, phases, candidates, exclusions, curve_reasons, curve_units, curve_sources = (collections.Counter() for _ in range(8))
        actual_diag, raw_fields, output_units = collections.Counter(), collections.Counter(), collections.Counter()
        ids, gateway_ids, seqs, ledgers = set(), set(), set(), {}
        records_n, start, end = 0, None, None
        diag_count, timing_count, usage_done_count, timer_recomputed, cache_or_merge, submitted, redirected = 0, 0, 0, 0, 0, 0, 0
        for line_number, row in records(sub / "raw" / "requests.jsonl"):
            records_n += 1
            record_issues = []
            rid, seq = row.get("request_id"), row.get("sequence")
            if not rid or rid in ids or seq in seqs:
                record_issues.append("missing_duplicate_id_or_sequence")
            ids.add(rid)
            seqs.add(seq)
            payload = dict(row.get("sent_payload", {}))
            payload.pop("model", None)
            ledgers[seq] = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
            headers = {key.lower(): value for key, value in row.get("headers", {}).items()}
            if gateway:
                if not headers.get("x-request-id") or headers["x-request-id"] in gateway_ids:
                    record_issues.append("missing_duplicate_gateway_id")
                gateway_ids.add(headers.get("x-request-id"))
                if row.get("cache_status") != "DISABLED" or headers.get("x-cache-status") != "DISABLED":
                    cache_or_merge += 1
            if row.get("reused") or row.get("wrong_reuse") or row.get("NEW_reuse"):
                cache_or_merge += 1
            facts = sse_facts(row)
            if facts["malformed"] or facts["done"] != 1 or not facts["finish"] or row.get("success") is not True or row.get("http_status") != 200 or not row.get("done") or not row.get("finish"):
                record_issues.append("failed_incomplete_or_malformed")
            if facts["answer"] != row.get("answer") or facts["units"] != row.get("completion_units") or facts["units"] != row.get("usage", {}).get("completion_tokens"):
                record_issues.append("output_usage_mismatch")
            if not isinstance(facts["units"], int) or facts["answer"] != "x" * facts["units"]:
                record_issues.append("legacy_synthetic_shape_mismatch")
            if facts["origin_response_ids"] != 1:
                record_issues.append("origin_response_identity")
            if row.get("actual_input_units") != row.get("expected_input_units"):
                record_issues.append("input_units_mismatch")
            if facts["ttft"] is None or facts["tpot"] is None:
                record_issues.append("missing_client_timer")
            elif not close(row.get("TTFT_ms"), facts["ttft"]) or not close(row.get("TPOT_ms"), facts["tpot"]):
                record_issues.append("client_timer_mismatch")
            else:
                timer_recomputed += 1
            if facts["ttft"] is not None:
                ttfts.append(facts["ttft"])
            if facts["tpot"] is not None:
                tpots.append(facts["tpot"])
            if facts["diagnostics"]:
                diag_count += 1
                for diag in facts["diagnostics"]:
                    actual_diag[str(diag.get("output_work_unit", "MISSING"))] += 1
            timing_count += facts["backend_timings"] > 0
            usage_done_count += bool(facts["usages"]) and facts["done"] == 1 and facts["finish"]
            output_units[str(facts["units"])] += 1
            raw_fields["semantic_not_applicable"] += row.get("origin_semantic_correctness") == "NOT_APPLICABLE_SYNTHETIC_X_ONLY"
            if record_issues:
                errors.append({"line": line_number, "reasons": record_issues})
            a, b = row.get("start_perf_ns"), row.get("end_perf_ns")
            if not isinstance(a, int) or not isinstance(b, int) or b < a:
                errors.append({"line": line_number, "reasons": ["invalid_terminal_interval"]})
            else:
                start = min(start, a) if start is not None else a
                end = max(end, b) if end is not None else b
        input_ledgers[arm_name] = ledgers
        primes = read_json(sub / "raw" / "primes.json")
        prime_valid = len(primes) == 4 and all(p.get("success") is True and p.get("done") and p.get("finish") and p.get("end_perf_ns", math.inf) <= start for p in primes)
        prime_seqs = {p.get("sequence") for p in primes}
        # Legacy primes have prime=false and overlapping sequence numbers with business.
        # Dedicated primes.json, request identities and before-business drain prove exclusion.
        prime_ids = {p.get("request_id") for p in primes}
        prime_valid = prime_valid and len(prime_ids) == 4 and not (prime_ids & ids)
        if not prime_valid:
            issues.append({"kind": "prime_drain", "arm": arm_name})
        log_by_id, malformed_log = {}, 0
        if gateway:
            with (sub / "logs" / "gateway.log").open(encoding="utf-8-sig") as stream:
                for line in stream:
                    if not line.startswith("{"):
                        continue
                    try:
                        log = json.loads(line)
                    except ValueError:
                        malformed_log += 1
                        continue
                    if log.get("request_id") in gateway_ids:
                        log_by_id.setdefault(log["request_id"], []).append(log)
            if len(log_by_id) != records_n or any(len(v) != 1 for v in log_by_id.values()):
                issues.append({"kind": "gateway_join_count", "arm": arm_name})
            for entries in log_by_id.values():
                log = entries[0]
                strategies[str(log.get("route_strategy", "MISSING"))] += 1
                if arm_name.startswith("S"):
                    decision = log.get("decode_guard_decision") or {}
                    reasons[str(decision.get("reason", "MISSING"))] += 1
                    phases[str(decision.get("phase", "MISSING"))] += 1
                    candidates[str(len(decision.get("nodes", [])))] += 1
                    exclusions[str(log.get("decode_guard_observation_exclusion", "MISSING"))] += 1
                    curve_reasons[str(log.get("service_curve_tpot_exclusion_reason", "MISSING"))] += 1
                    curve_units[str(log.get("service_curve_tpot_unit", "MISSING"))] += 1
                    curve_sources[str(log.get("service_curve_tpot_source", "MISSING"))] += 1
                    submitted += log.get("decode_guard_observation_submitted") is True
                    redirected += decision.get("redirected") is True
        seconds = (end - start) / 1e9 if start is not None and end is not None else None
        metrics = {"TTFT_ms": stats(ttfts), "TPOT_ms": stats(tpots), "RPS": records_n / seconds if seconds else None, "receive_seconds": seconds}
        old_audit = read_json(sub / "audit.json")
        for metric in ("TTFT_ms", "TPOT_ms"):
            for stat in ("n", "mean", "p50", "p95", "p99", "max"):
                if metrics[metric][stat] is None or not close(old_audit.get(metric, {}).get(stat), metrics[metric][stat]):
                    issues.append({"kind": "old_arm_metric_mismatch", "arm": arm_name, "field": metric + "." + stat})
        if records_n != 480 or errors or cache_or_merge or malformed_log:
            issues.append({"kind": "raw_arm_gate", "arm": arm_name, "n": records_n, "record_errors": len(errors), "cache_or_merge": cache_or_merge, "malformed_log": malformed_log})
        key = arm_name[0]
        group = grouped.setdefault(key, {"ttft": [], "tpot": [], "n": 0, "seconds": 0})
        group["ttft"].extend(ttfts)
        group["tpot"].extend(tpots)
        group["n"] += records_n
        group["seconds"] += seconds or 0
        item = {"arm": arm_name, "business_n": records_n, "error_denominator": records_n, "record_error_n": len(errors), "record_errors": errors,
                "primes_n": len(primes), "prime_drain_valid": prime_valid, "prime_flag_caveat": "Legacy primes.json records prime=false; separate file and identities define exclusion", "prime_sequence_values": sorted(prime_seqs),
                "timers_independently_recomputed": timer_recomputed, "wire_diagnostic_requests": diag_count, "wire_timings_requests": timing_count, "usage_done_finish_requests": usage_done_count, "wire_diagnostic_units": dict(actual_diag), "output_units": dict(output_units),
                "cache_or_merge_n": cache_or_merge, "semantic_not_applicable_n": raw_fields["semantic_not_applicable"], "metrics": metrics}
        if gateway:
            item["gateway_business_joined"] = len(log_by_id)
            item["route_strategy"] = dict(strategies)
        if arm_name.startswith("S"):
            item.update({"guard_reason": dict(reasons), "guard_phase": dict(phases), "candidate_count": dict(candidates), "observation_exclusion": dict(exclusions), "submitted": submitted, "redirected": redirected,
                         "service_curve_exclusion": dict(curve_reasons), "service_curve_units": dict(curve_units), "service_curve_sources": dict(curve_sources)})
            expected = next(x for x in readiness["arms"] if x["arm"] == arm_name)
            for field in ("route_strategy", "guard_reason", "guard_phase", "candidate_count", "observation_exclusion", "redirected"):
                if item[field] != expected[field]:
                    issues.append({"kind": "readiness_counter_mismatch", "arm": arm_name, "field": field})
            if sha256(sub / "logs" / "gateway.log") != expected["source_log_sha256"]:
                issues.append({"kind": "readiness_log_hash", "arm": arm_name})
        arm_results.append(item)
    same_input = all(input_ledgers[name] == input_ledgers["D0"] for name in ARM_ORDER)
    if not same_input:
        issues.append({"kind": "ordered_nonmodel_input_ledger_mismatch"})
    group_metrics = {}
    for key, values in grouped.items():
        group_metrics[key] = {"n": values["n"], "TTFT_ms": stats(values["ttft"]), "TPOT_ms": stats(values["tpot"]), "RPS": values["n"] / values["seconds"], "receive_seconds": values["seconds"]}
        for metric in ("TTFT_ms", "TPOT_ms"):
            for stat, actual in group_metrics[key][metric].items():
                if actual is None or not close(analysis["groups"][key][metric][stat], actual):
                    issues.append({"kind": "analysis_group_mismatch", "group": key, "field": metric + "." + stat})
        for metric in ("n", "RPS", "receive_seconds"):
            if not close(analysis["groups"][key][metric], group_metrics[key][metric]):
                issues.append({"kind": "analysis_group_mismatch", "group": key, "field": metric})
    R, S = group_metrics["R"], group_metrics["S"]
    deltas = {"TTFT_mean_reduction_pct": 100 * (R["TTFT_ms"]["mean"] - S["TTFT_ms"]["mean"]) / R["TTFT_ms"]["mean"],
              "TTFT_P99_reduction_pct": 100 * (R["TTFT_ms"]["p99"] - S["TTFT_ms"]["p99"]) / R["TTFT_ms"]["p99"],
              "TPOT_mean_reduction_pct": 100 * (R["TPOT_ms"]["mean"] - S["TPOT_ms"]["mean"]) / R["TPOT_ms"]["mean"],
              "RPS_gain_pct": 100 * (S["RPS"] - R["RPS"]) / R["RPS"]}
    for key, value in deltas.items():
        if not close(analysis["scheduler_vs_round_robin"].get(key), value):
            issues.append({"kind": "analysis_delta_mismatch", "field": key})
    return {"schema": "scheduler-file-audit/v1", "status": "FILE_EVIDENCE_CONSISTENT" if not issues else "FILE_AUDIT_ISSUES", "scope": "LEGACY_FILE_EVIDENCE_ONLY", "manifest_files": len(manifest), "manifest_verified": verified,
            "supplemental_sha256": supplemental_hashes, "referenced_baseline_source_hashes": source_hashes,
            "business_n": sum(a["business_n"] for a in arm_results), "primes_excluded_n": sum(a["primes_n"] for a in arm_results),
            "same_complete_ordered_nonmodel_input_ledger": same_input, "arms": arm_results, "group_metrics": group_metrics, "scheduler_vs_RR_recomputed": deltas,
            "issues": issues, "limitations": limitations, "candidate_functional_readiness": "UNKNOWN_NOT_TESTED", "candidate_performance": "NOT_RUN", "Go": "NOT_RUN", "native": "NOT_RUN", "HTTP": "NOT_RUN", "load": "NOT_RUN", "persistence_600s": "NOT_RUN", "real_GPU": "NOT_RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    root, output = args.evidence_root.resolve(), args.output.resolve()
    if not args.evidence_root.is_absolute() or not output.is_relative_to(HERE) or output == Path(__file__).resolve():
        parser.error("Use an absolute evidence root and an output file inside D-audit")
    result = audit(root)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "manifest_verified": result["manifest_verified"], "business_n": result["business_n"], "issues": len(result["issues"])}))
    raise SystemExit(0 if not result["issues"] else 1)


if __name__ == "__main__":
    main()
