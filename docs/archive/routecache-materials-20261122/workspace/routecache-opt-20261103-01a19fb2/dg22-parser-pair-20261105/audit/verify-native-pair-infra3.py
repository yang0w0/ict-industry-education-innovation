"""Offline independent verification of the CLOSED native DG22 parser OPPO round.

No runner import, network, subprocess, service, inventory or ledger mutation.
Raw SSE decoder and at-use HIT proof primitives are reused by explicit source SHA.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import importlib.util
import io
import json
import math
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TASK = HERE.parent
BASE = TASK.parent
ORDER = ("O", "P", "P", "O")
PAIRS = ((1, 2), (4, 3))
SCOPE = "native_C30_DG22_full_cache_retained_parser_OPPO_v1_infra3"
INITIAL_CHARGE = 56262
OUTPUT_RESERVE = 8*1024**2
RECOVERED_ID_SHA = "77e87cfb69766c4133b1160ff36ac0e84f19a36e54b2f45ce83b7734df315b55"
FUNCTION_CSV_SHA = "76eb5275636ff7415572c96ff8b8d5ad6cdaec25f86c869b48899a488a002b96"
FUNCTION_JSON_SHA = "41d25fae98f66b32e0932e4e118c97407683545bd20128ae9c90c7ed278b557b"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def choose(path):
    path = Path(path)
    return path if path.is_file() else Path(str(path) + ".gz")


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def near(a, b):
    return finite(a) and finite(b) and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)


def stats(values):
    values = sorted(x for x in values if finite(x))
    n = len(values)
    return {"count": n, "mean": math.fsum(values) / n if n else None,
            **{f"p{p}": values[math.ceil(n*p/100)-1] if n else None for p in (50, 95, 99)},
            "min": values[0] if n else None, "max": values[-1] if n else None,
            "quantiles": "nearest_rank"}


def canonical(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def content_clock(record):
    first = last = None
    for response in record.get("responses") or []:
        for packet in response.get("packets") or []:
            if packet.get("name") != "data":
                continue
            item = packet.get("value")
            if isinstance(item, str):
                if item.strip() == "[DONE]":
                    continue
                try:
                    item = json.loads(item)
                except ValueError:
                    continue  # decode_sse records the protocol failure.
            if not isinstance(item, dict):
                continue
            for choice in item.get("choices") or []:
                content = (choice.get("delta") or {}).get("content")
                if content is None:
                    content = (choice.get("message") or {}).get("content")
                if isinstance(content, str) and content:
                    first = response.get("perf_ns") if first is None else first
                    last = response.get("perf_ns")
    return first, last


def validate_infra3_plan(plan):
    if (plan.get("scope") != SCOPE or tuple(plan.get("order", ())) != ORDER
            or plan.get("initial_charge_seconds") != INITIAL_CHARGE
            or Path(plan.get("campaign_root", "")).resolve() != (BASE/"dp30v3").resolve()
            or any(plan.get(k) != v for k, v in (("concurrency", 30), ("workers", 4),
                ("record_processors", 2), ("issue_seconds", 60), ("arm_charge_seconds", 250),
                ("initial_four_arm_forecast_bytes", 578*1024**2),
                ("independent_verifier_reserve_bytes", OUTPUT_RESERVE)))):
        raise ValueError("Exact infra3 scope/OPPO/charge/C30/w4/RP2/578MiB-with8MiB-verifier contract required")
    roots = [Path(p).resolve() for p in plan.get("frozen_inventory_roots", [])]
    if (len(roots) != 13 or len(set(roots)) != 13
            or any(left != right and left in right.parents for left in roots for right in roots)):
        raise ValueError("Complete13 unique nonnested frozen inventory roots required")
    admitted = json.loads((TASK/"runner-v3/inventory-roots.json").read_text("utf-8"))
    if set(roots) != {Path(p).resolve() for p in admitted["roots"]}:
        raise ValueError("Plan roots differ from complete frozen13-root inventory definition")
    forecast = (plan.get("active_prediction_bytes", 0) + 3*plan.get("closed_arm_bound_bytes", 0)
                + plan.get("report_reserve_bytes", 0) + plan.get("interim_report_reserve_bytes", 0)
                + plan.get("independent_verifier_reserve_bytes", 0))
    if forecast != 578*1024**2:
        raise ValueError("578MiB forecast must include all original+interim+independent reserves exactly once")


class Audit:
    def __init__(self, output, limit):
        self.output, self.limit, self.spent = output, limit, 0
        self.inputs, self.issues = {}, []

    def track(self, path):
        path = choose(path).resolve()
        if str(path) not in self.inputs:
            st = path.stat()
            self.inputs[str(path)] = {"sha256": sha(path), "bytes": st.st_size, "mtime_ns": st.st_mtime_ns}
        return path

    def read(self, path):
        path = self.track(path)
        with (gzip.open(path, "rt", encoding="utf-8-sig") if path.suffix == ".gz"
              else path.open(encoding="utf-8-sig")) as stream:
            return json.load(stream)

    def lines(self, path, banner=False):
        path = self.track(path)
        with (gzip.open(path, "rt", encoding="utf-8-sig") if path.suffix == ".gz"
              else path.open(encoding="utf-8-sig")) as stream:
            for number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    yield number, json.loads(line)
                except ValueError:
                    if not banner or line.lstrip().startswith("{"):
                        raise ValueError(f"Invalid JSON: {path}:{number}")

    def csv(self, path):
        path = self.track(path)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))

    def check(self, condition, code, detail=None):
        if not condition:
            self.issues.append({"code": code, "detail": detail})
        return bool(condition)

    def write(self, name, data):
        if not isinstance(data, bytes):
            data = (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
        if self.spent + len(data) > self.limit:
            raise ValueError("Independent encoded output budget exceeded; no record truncation")
        path = self.output/name
        with path.open("xb") as stream:
            stream.write(data)
        self.spent += len(data)

    def rows(self, name, rows):
        fields = list(dict.fromkeys(key for row in rows for key in row)) or ["empty"]
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict))
                             else "UNKNOWN" if value is None else value for key, value in row.items()})
        data = stream.getvalue().encode("utf-8-sig")
        self.write(name, gzip.compress(data, mtime=0) if name.endswith(".gz") else data)


def unique(rows, key):
    result = {}
    for row in rows:
        identity = key(row)
        if not identity or identity in result:
            raise ValueError("Missing/duplicate identity: " + repr(identity))
        result[identity] = row
    return result


def at_use_proofs(audit, helper, root, batch, report, inputs, rows, logs, decoded, costs):
    """Reuse independently reviewed proof logic, without its duplicate artifact writes."""
    storage = root/"c030/nt/dependencies/qdrant-storage"
    for page in sorted(set(storage.rglob("page_*.dat")) | set(storage.rglob("page_*.dat.gz"))):
        audit.track(page)
    payloads = helper.recover_payloads(storage)
    import base64
    for item in payloads:
        item["body"] = json.loads(base64.b64decode(item["payload"]["value"], validate=True))
        item["content_sha256"] = helper.text_sha(helper.wording.content_value(item["payload"]))
    scopes = len({tuple(item["payload"].get(key) for key in helper.SCOPE_FIELDS) for item in payloads})
    prime_manifest = {}
    sources = helper.prove_prime_availability(batch, payloads, logs, prime_manifest)
    for path, digest in prime_manifest.items():
        audit.check(sha(audit.track(path)) == digest, "prime_proof_input_digest_changed", path)
    for row in rows:
        if row["cache_status"] != "MISS":
            continue
        rid = row["response_request_id"]
        event, dec = logs[rid], decoded[row["client_uuid"]]
        sources.append({"source_kind": "measured_MISS", "request_id": rid,
                        "request": inputs[row["label_id"]], "question": helper.question(inputs[row["label_id"]]),
                        "content_sha256": dec["content_sha256"], "source_log": event,
                        "complete_successful_origin": (not dec["errors"] and int(row["status"]) == 200
                            and event.get("backend_generation_complete") is True and costs[rid].get("Do_calls", 0) > 0),
                        "available_before_unix_ns": None, "availability_proved": False,
                        "availability_basis": "UNKNOWN async commit; actual-use proof only"})
    grammar = helper.wording.grammar_read()
    result = {}
    for row in rows:
        if row["cache_status"] == "HIT":
            rid = row["response_request_id"]
            result[rid] = helper.check_hit(row, inputs[row["label_id"]], logs[rid], decoded[row["client_uuid"]],
                                           payloads, sources, costs[rid], scopes, grammar)
    exported = unique([value for _, value in audit.lines(report/"HIT-provenance.jsonl.gz")], lambda r: r["request_id"])
    audit.check(set(exported) == set(result), "HIT_proof_population_mismatch")
    for rid, proof in result.items():
        audit.check(exported.get(rid, {}).get("verdict") == proof["verdict"], "HIT_proof_verdict_mismatch", rid)
    return result


def verify_arm(audit, native, layout, helper, plan, results, arm, inputs, labels, recovered):
    index = arm["index"]
    root = Path(plan["campaign_root"])/f"a{index:02d}"
    batch = root/"batches/c030-gateway"
    report = results/f"arm-{index:02d}"
    # Terminal ownership gate precedes all raw/trace inspection.
    window, closed = native.require_closed(batch)
    audit.track(batch/"window.json"); audit.track(batch/"native/closed.json")
    audit.check(window.get("state") == "complete" and window.get("exit_code") == 0,
                "native_window_failed", index)
    result = audit.read(root/"result.json")
    audit.check(result.get("state") == "complete", "arm_not_complete", index)
    rows = audit.csv(report/"requests.csv")
    exported = unique(audit.csv(report/"requests-with-native-and-proof.csv"), lambda r: r["label_id"])
    by_label = unique(rows, lambda r: r["label_id"])
    traces = unique([r for _, r in audit.lines(batch/"artifacts/profile_export.jsonl")],
                    lambda r: (r.get("metadata") or {}).get("x_request_id"))
    logs = unique([r for _, r in audit.lines(batch/"native/gateway.stdout.log", banner=True)
                   if r.get("msg") == "request"], lambda r: r["request_id"])
    cost = audit.read(batch/"backend-cost-verification.json")
    all_costs = unique(cost["requests"], lambda r: r["request_id"])
    costs = {rid: r for rid, r in all_costs.items() if not r.get("is_prime")}
    decoded, raw_meta, raw_line, clocks = {}, {}, {}, {}
    workers = set()
    for line, record in audit.lines(batch/"artifacts/profile_export_raw.jsonl"):
        meta = record.get("metadata") or {}
        uid = meta.get("x_request_id")
        if not uid or uid in decoded:
            raise ValueError("Missing/duplicate raw client UUID")
        decoded[uid], raw_meta[uid], raw_line[uid] = native.decode_sse(record), meta, line
        clocks[uid] = content_clock(record)
        workers.add(meta.get("worker_id"))
        label = meta.get("conversation_id")
        audit.check(label in inputs and canonical(record.get("payload")) == canonical(inputs.get(label)),
                    "raw_payload_or_fixed_ID_mismatch", {"arm": index, "input_id": label})
    audit.check(len(rows) == len(decoded) == len(traces) == len(costs) == result.get("issued") == arm["completion_counts"]["issued"],
                "all_issued_population_count_mismatch", index)
    audit.check(set(decoded) == set(traces) == {r["client_uuid"] for r in rows}, "raw_trace_CSV_UUID_set_mismatch", index)
    audit.check(set(costs) == {r["response_request_id"] for r in rows}, "backend_cost_request_set_mismatch", index)
    audit.check(set(exported) == set(by_label), "expanded_CSV_population_mismatch", index)
    proofs = at_use_proofs(audit, helper, root, batch, report, inputs, rows, logs, decoded, all_costs)
    reconstructed = []
    for row in rows:
        uid, rid, label = row["client_uuid"], row["response_request_id"], row["label_id"]
        trace, dec, event, origin = traces[uid], decoded[uid], logs[rid], costs[rid]
        headers = {str(k).lower(): str(v) for k, v in (trace.get("trace_data", {}).get("response_headers") or {}).items()}
        cache = headers.get("x-cache-status", "")
        status = trace.get("trace_data", {}).get("response_status_code")
        audit.check(not dec["errors"] and not trace.get("error") and status == 200, "raw_protocol_failure", {"arm": index, "id": label, "errors": dec["errors"]})
        audit.check(raw_meta[uid].get("conversation_id") == trace["metadata"].get("conversation_id") == label
                    and headers.get("x-request-id") == rid and event.get("cache_status") == cache == row["cache_status"]
                    and headers.get("x-cache-layer", "") == row["layer"], "request_join_or_cache_state_mismatch", rid)
        audit.check(row["cohort"] == labels[label]["cohort"], "cohort_mismatch", label)
        audit.check(near(dec["ttft_ms"], float(row["ttft_ms"])) and near(dec["tpot_ms"], float(row["tpot_ms_per_Mock_unit"]))
                    and dec["completion_units"] == int(row["output_Mock_units"]), "raw_delivery_formula_mismatch", rid)
        nt = native.native_value(trace, "time_to_first_token")
        audit.check(near(nt, float(exported[label]["native_TTFT_ms"])), "native_per_request_TTFT_mismatch", rid)
        proof = proofs.get(rid)
        safe = bool(proof and proof["verdict"] == "SAFE_REPLAY" and proof["Do_zero"])
        stages = origin.get("raw_stage_records") or []
        audit.check(type(origin.get("Do_calls")) is int and origin["Do_calls"] == len(stages), "Do_stage_reconciliation_failed", rid)
        if cache == "HIT":
            audit.check(safe and origin["Do_calls"] == 0, "actual_HIT_not_proved_correct_zero_Do", rid)
        elif cache == "MISS":
            audit.check(origin["Do_calls"] == 1 and all(s.get("status") == "completed" for s in stages), "MISS_not_single_complete_origin", rid)
        else:
            audit.check(cache == "MERGED" and origin["Do_calls"] == 0, "unknown_cache_status_or_origin", {"id": rid, "cache": cache})
        stage = stages[0] if len(stages) == 1 else {}
        gap = (stage["first_content_elapsed_ms"]-stage["prefill_end_elapsed_ms"]
               if finite(stage.get("first_content_elapsed_ms")) and finite(stage.get("prefill_end_elapsed_ms")) else None)
        reconstructed.append({"arm": index, "configuration": ORDER[index-1], "label_id": label,
            "client_uuid": uid, "response_request_id": rid, "cohort": row["cohort"],
            "frozen_payload_sha256": canonical(inputs[label]), "cache_status": cache, "layer": row["layer"],
            "native_TTFT_ms": nt, "first_body_TTFT_ms": dec["ttft_ms"], "TPOT_ms_per_Mock_unit": dec["tpot_ms"],
            "raw_start_perf_ns": dec["start_ns"], "raw_first_content_perf_ns": clocks[uid][0],
            "raw_last_content_perf_ns": clocks[uid][1],
            "completion_Mock_units": dec["completion_units"], "correct_HIT": safe,
            "provenance_verdict": proof["verdict"] if proof else "NOT_A_HIT", "actual_Do_calls": origin["Do_calls"],
            "semantic_reason": event.get("semantic_reason"), "actual_selected_point_id": proof.get("actual_selected_point_id") if proof else None,
            "actual_candidate_point_IDs": None, "actual_candidate_score": None,
            "configured_threshold": .55, "configured_margin": .05,
            "backend_id": stage.get("backend_id"), "backend_queue_ms": stage.get("queue_wall_ms"),
            "backend_prefill_ms": stage.get("prefill_wall_ms"), "prefill_end_to_first_content_ms": gap,
            "content_sha256": dec["content_sha256"], "raw_line": raw_line[uid], "prior_recovered_169": label in recovered})
    groups = {}
    statuses = {r["cache_status"] for r in reconstructed}
    for key in ["ALL", *sorted(statuses)]:
        part = reconstructed if key == "ALL" else [r for r in reconstructed if r["cache_status"] == key]
        groups[key] = {"requests": len(part), "first_body_TTFT_ms": stats(r["first_body_TTFT_ms"] for r in part),
                       "TPOT_ms_per_Mock_unit": stats(r["TPOT_ms_per_Mock_unit"] for r in part)}
    terms = {key: groups[key]["requests"]/len(rows)*groups[key]["TPOT_ms_per_Mock_unit"]["mean"] for key in statuses}
    audit.check(near(math.fsum(terms.values()), groups["ALL"]["TPOT_ms_per_Mock_unit"]["mean"]), "TPOT_partition_failed", index)
    for key, group in groups.items():
        exported_group = arm["groups"][key]
        audit.check(group["requests"] == exported_group["requests"] and near(group["TPOT_ms_per_Mock_unit"]["mean"],
                    exported_group["delivery_TPOT_ms_per_Mock_unit"]["avg"]), "reported_TPOT_group_mismatch", {"arm": index, "group": key})
    audit.check(sum(r["correct_HIT"] for r in reconstructed) == arm["actual_correct_HIT"]["verified"]
                and sum(r["cache_status"] == "HIT" for r in reconstructed) == arm["actual_correct_HIT"]["labelled_HIT"],
                "reported_actual_correct_HIT_count_mismatch", index)
    aggregate = audit.read(batch/"artifacts/profile_export_aiperf.json")
    audit.check(aggregate.get("is_complete") is True and not aggregate.get("was_cancelled") and not aggregate.get("error_summary"), "native_aggregate_not_successful", index)
    for key, reported in (("time_to_first_token", "native_TTFT_ms"), ("request_throughput", "native_request_throughput")):
        audit.check(aggregate.get(key) == arm.get(reported), "native_JSON_aggregate_mismatch", {"arm": index, "metric": key})
    audit.check(native.metric(aggregate, "request_count") == len(rows) and native.metric(aggregate, "completed_request_count") == len(rows)
                and native.metric(aggregate, "request_error_rate") == 0, "native_aggregate_counts_mismatch", index)
    duration = native.metric(aggregate, "benchmark_duration")
    work_rate = sum(r["completion_Mock_units"] for r in reconstructed)/duration if finite(duration) and duration > 0 else None
    audit.check(near(work_rate, arm["work_units_throughput"]), "work_throughput_formula_mismatch", index)
    launch = audit.read(batch/"launch.json")
    marker = audit.read(batch/"record-end-observation-verification.json")
    processors = audit.read(batch/"native-processor-ownership-verification.json")
    resource_rows = [r for _, r in audit.lines(batch/"resources.jsonl")]
    layout_result = layout.validate_layout(plan, window, launch, marker, processors)
    actual_layout = layout.validate_identity_proof(audit.read(batch/"layout-verification.json"),
        audit.read(batch/"artifacts/native-record-end-v1/registry.json"), resource_rows, workers)
    audit.check(layout_result.get("passed") is True and actual_layout.get("passed") is True, "C30_w4_RP2_actual_layout_failed", index)
    final = audit.read(batch/"final-resource-check.json")
    role = audit.read(batch/"final-role-resource-check.json")
    stable, start = audit.read(root/"stable-headroom.json"), audit.read(batch/"native-start-headroom.json")
    available = [r.get("available_memory_bytes") for r in resource_rows]
    available = [v for v in available if type(v) is int]
    stable_values = [r.get("available", r.get("available_memory_bytes")) for r in stable.get("samples", [])]
    audit.check(final.get("passed") is True and role.get("passed") is True and stable.get("passed") is True
                and finite(stable.get("seconds")) and stable["seconds"] >= 30 and stable_values
                and all(finite(v) and v >= plan["prearm_stable_memory_bytes"] for v in stable_values)
                and start.get("available", 0) >= plan["native_start_memory_bytes"] and available
                and min(available) >= plan["runtime_memory_bytes"], "resource_or_memory_gate_failed", index)
    quiescent = audit.read(batch/"dual-backend-quiescence.json")
    audit.check(quiescent.get("passed") is True and cost.get("passed") is True, "backend_quiescence_or_accounting_failed", index)
    primes = [r for r in cost["requests"] if r.get("is_prime")]
    audit.check(len(primes) == 4 and all(r.get("Do_calls") == 1 and len(r.get("raw_stage_records", [])) == 1
                and r["raw_stage_records"][0].get("status") == "completed" for r in primes), "four_genuine_prime_origins_failed", index)
    audit.check(audit.read(batch/"native/prime/strict-initialization.json").get("passed") is True, "strict_prime_initialization_failed", index)
    proc = defaultdict(list)
    rss_peak = 0
    for sample in resource_rows:
        gateway = [p for p in sample.get("processes", []) if p.get("role") == "gateway"]
        rss_peak = max(rss_peak, sum(p["rss"] for p in gateway))
        for p in gateway:
            proc[(p["pid"], p["create_time"])].append(p.get("cpu_seconds"))
    cpu = math.fsum(values[-1]-values[0] for values in proc.values() if values and all(finite(v) for v in values))
    audit.check(bool(proc) and near(cpu/len(rows), arm["gateway_cpu_seconds_per_success"])
                and rss_peak == arm["gateway_peak_rss_bytes"], "gateway_CPU_RSS_formula_mismatch", index)
    config = audit.read(batch/"configuration-verification.json")
    cfg = config.get("normalized_config", {})
    l3 = cfg.get("cache", {}).get("l3", {})
    audit.check(config.get("passed") is True and config.get("normalized_sha256") == plan["normalized_config_sha256_by_configuration"][ORDER[index-1]]
                and cfg.get("cache", {}).get("enabled") is True and l3.get("enabled") is True
                and l3.get("mode") == "enforce" and l3.get("score", {}).get("threshold") == .55
                and l3.get("score", {}).get("margin") == .05 and cfg.get("routing", {}).get("decode_guard", {}).get("enabled") is True,
                "DG22_full_cache_threshold_config_failed", index)
    protocol = audit.read(root/"protocol.json")
    expected_binary = plan["parser_gateway_binaries"][ORDER[index-1]]
    asset = audit.read(root/"c030/nt/asset-verification.json").get("assets", {}).get("gateway", {})
    audit.check(protocol.get("scope") == plan["scope"] and protocol.get("runtime_variant") == "DG22"
                and protocol.get("candidate", {}).get("sha256") == expected_binary["sha256"]
                and sha(audit.track(expected_binary["path"])) == expected_binary["sha256"]
                and asset.get("match") is True and asset.get("sha256") == expected_binary["sha256"], "parser_binary_identity_failed", index)
    for key, value in arm.get("acceptance_checks", {}).items():
        audit.check(value is True, "reported_acceptance_not_true", {"arm": index, "check": key, "value": value})
    audit.rows(f"arm-{index:02d}-independent-requests.csv.gz", reconstructed)
    return {"index": index, "configuration": ORDER[index-1], "issued": len(rows), "groups": groups,
        "native_TTFT_ms": aggregate["time_to_first_token"], "native_RPS": native.metric(aggregate, "request_throughput"),
        "correct_HIT": sum(r["correct_HIT"] for r in reconstructed), "HIT": sum(r["cache_status"] == "HIT" for r in reconstructed),
        "native_Do_calls": sum(r["actual_Do_calls"] for r in reconstructed), "prime_Do_calls": sum(r["Do_calls"] for r in primes),
        "TPOT_partition_terms": terms, "actual_layout": actual_layout, "gateway_CPU_per_success": cpu/len(rows),
        "work_units_throughput": work_rate,
        "gateway_RSS_peak_bytes": rss_peak, "runtime_available_min_bytes": min(available) if available else None,
        "selected_point_ID": "UNKNOWN when native trace does not expose it; never filled with C1 candidates",
        "closure_process_exit_receipts": len(closed.get("process_exits", []))}, reconstructed


def paired(audit, number, oi, pi, arms, rows, recovered):
    old = {r["label_id"]: r for r in rows[oi]}
    new = {r["label_id"]: r for r in rows[pi]}
    common, unmatched, mapped = [], [], []
    for label in sorted(set(old) | set(new)):
        o, p = old.get(label), new.get(label)
        if o is None or p is None:
            unmatched.append({"label_id": label, "issued_only_in": "O" if p is None else "P"})
            continue
        audit.check(o["frozen_payload_sha256"] == p["frozen_payload_sha256"] and o["cohort"] == p["cohort"], "paired_fixed_ID_payload_mismatch", label)
        transition = "GAIN_CORRECT_HIT" if p["correct_HIT"] and not o["correct_HIT"] else "LOST_CORRECT_HIT" if o["correct_HIT"] and not p["correct_HIT"] else "BOTH_CORRECT_HIT" if p["correct_HIT"] else "NEITHER_CORRECT_HIT"
        row = {"label_id": label, "O_cache_status": o["cache_status"], "P_cache_status": p["cache_status"],
               "O_correct_HIT": o["correct_HIT"], "P_correct_HIT": p["correct_HIT"], "transition": transition,
               "O_response_request_id": o["response_request_id"], "P_response_request_id": p["response_request_id"],
               "native_recovered_orig_MISS_patched_correct_HIT": o["cache_status"] == "MISS" and p["correct_HIT"],
               **{f"P_minus_O_{key}": p[key]-o[key] if finite(p[key]) and finite(o[key]) else None
                  for key in ("native_TTFT_ms", "first_body_TTFT_ms", "TPOT_ms_per_Mock_unit")}}
        common.append(row)
    for label in sorted(recovered):
        o, p = old.get(label), new.get(label)
        mapped.append({"label_id": label, "O_issued": o is not None, "P_issued": p is not None,
                       "O_cache_status": o["cache_status"] if o else None, "P_cache_status": p["cache_status"] if p else None,
                       "O_correct_HIT": o["correct_HIT"] if o else None, "P_correct_HIT": p["correct_HIT"] if p else None,
                       "actual_native_recovery": bool(o and p and o["cache_status"] == "MISS" and p["correct_HIT"]),
                       "scope": "Prior C1 recovered ID; this row is actual native state, not a guarantee"})
    audit.rows(f"pair-{number}-common-issued.csv.gz", common)
    audit.rows(f"pair-{number}-unmatched-issued.csv.gz", unmatched)
    audit.rows(f"pair-{number}-169-actual-native.csv", mapped)
    o, p = arms[oi], arms[pi]
    measurements = {"native_TTFT_P99": (o["native_TTFT_ms"]["p99"], p["native_TTFT_ms"]["p99"]),
                    "all_mean_TPOT": (o["groups"]["ALL"]["TPOT_ms_per_Mock_unit"]["mean"], p["groups"]["ALL"]["TPOT_ms_per_Mock_unit"]["mean"]),
                    "native_RPS": (o["native_RPS"], p["native_RPS"]),
                    "CPU_per_success": (o["gateway_CPU_per_success"], p["gateway_CPU_per_success"]),
                    "gateway_RSS": (o["gateway_RSS_peak_bytes"], p["gateway_RSS_peak_bytes"])}
    return {"pair": number, "O_arm": oi, "P_arm": pi, "O_full_issued": len(old), "P_full_issued": len(new),
            "common_issued": len(common), "unmatched_union": len(unmatched),
            "correct_HIT_transitions": dict(Counter(r["transition"] for r in common)),
            "net_common_correct_HIT_gain": sum(int(r["P_correct_HIT"])-int(r["O_correct_HIT"]) for r in common),
            "169_prior_C1_IDs": {"fixed_denominator": 169, "both_issued": sum(r["O_issued"] and r["P_issued"] for r in mapped),
                                 "actual_original_MISS_to_patched_correct_HIT": sum(r["actual_native_recovery"] for r in mapped)},
            "all_request_metrics": {key: {"O": a, "P": b, "P_minus_O": b-a,
                "reduction_fraction": (a-b)/a if a else None} for key, (a, b) in measurements.items()},
            "common_issued_scope": "Diagnostic only; formal all-request populations are never clipped"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--expected-plan-sha256", required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-output-bytes", type=int, default=8*1024**2)
    args = parser.parse_args()
    expected_sha = args.expected_plan_sha256.lower()
    if len(expected_sha) != 64 or any(c not in "0123456789abcdef" for c in expected_sha):
        raise ValueError("Explicit64-hex expected frozen plan SHA256 required")
    output = args.output.resolve()
    if output.exists() or not output.is_relative_to(HERE) or not 65536 <= args.max_output_bytes <= OUTPUT_RESERVE:
        raise ValueError("Use a fresh output child under audit with a positive complete-record budget")
    output.mkdir()
    audit = Audit(output, args.max_output_bytes)
    try:
        plan = audit.read(args.plan)
        if sha(args.plan) != expected_sha or tuple(plan.get("order", ())) != ORDER:
            raise ValueError("The explicit frozen infra3 OPPO plan is required")
        validate_infra3_plan(plan)
        if str(Path(__file__).resolve()) not in plan.get("files", {}) or plan["files"][str(Path(__file__).resolve())] != sha(__file__):
            raise ValueError("This exact independent verifier must be frozen in the plan")
        roots_file = audit.track(TASK/"runner-v3/inventory-roots.json")
        if plan.get("files", {}).get(str(roots_file)) != sha(roots_file):
            raise ValueError("Complete13-root definition must match the frozen plan binding")
        for helper_path in (BASE/"independent_verify.py", BASE/"dg22-c30-20261105/report.py",
                            BASE/"dg22-cache-c30-followup-20261105/review/verify-hit-provenance.py"):
            helper_path = audit.track(helper_path)
            if plan.get("files", {}).get(str(helper_path)) != sha(helper_path):
                raise ValueError("Independent raw/layout/HIT helper must match frozen source: " + str(helper_path))
        native = load("_parser_pair_raw_independent", audit.track(BASE/"independent_verify.py"))
        layout = load("_parser_pair_C30_layout", audit.track(BASE/"dg22-c30-20261105/report.py"))
        helper = load("_parser_pair_at_use_HIT", audit.track(BASE/"dg22-cache-c30-followup-20261105/review/verify-hit-provenance.py"))
        audit.track(helper.wording.__file__)
        results = args.results.resolve()
        report = audit.read(results/"SUMMARY.json")
        audit.check(report.get("plan_sha256") == expected_sha and Path(report.get("campaign_root", "")).resolve() == Path(plan["campaign_root"]).resolve(), "report_plan_campaign_mismatch")
        if tuple(report.get("order", ())) != ORDER or len(report.get("arms", [])) != 4:
            raise ValueError("Four closed OPPO report arms required; never inspect active raw data")
        baseline = audit.read(HERE/"functional-baseline.json")
        for path, digest in baseline["source_sha256"].items():
            audit.check(sha(audit.track(path)) == digest, "frozen_318_544_169_baseline_changed", path)
        recovered = set(baseline["recovered_input_IDs"])
        function_csv = BASE/"pf30v2/analysis/paired-recovery/paired-recovery.csv"
        function_json = BASE/"pf30v2/analysis/paired-recovery/functional-recovery.json"
        function_rows = audit.csv(function_csv)
        function_result = audit.read(function_json)
        controlled = [r for r in function_rows if r["classification"] == "RECOVERED_CORRECT_HIT"]
        audit.check(sha(function_csv) == FUNCTION_CSV_SHA and sha(function_json) == FUNCTION_JSON_SHA
                    and len(function_rows) == 544 and len({r["input_id"] for r in function_rows}) == 297
                    and len(controlled) == 318 and {r["input_id"] for r in controlled} == recovered
                    and function_result["classification"]["RECOVERED_CORRECT_HIT"] == 318,
                    "controlled_318_544_169_297_source_reconstruction_failed")
        id_digest = hashlib.sha256(("\n".join(sorted(recovered)) + "\n").encode()).hexdigest()
        audit.check(len(recovered) == 169 and baseline["sorted_recovered_ID_list_sha256"] == RECOVERED_ID_SHA == id_digest,
                    "prior_169_ID_baseline_mismatch")
        campaign = Path(plan["campaign_root"])
        inputs = unique([r for _, r in audit.lines(campaign/"data/requests.jsonl")], lambda r: r["session_id"])
        inputs = {key: value["payload"] for key, value in inputs.items()}
        labels = unique([r for _, r in audit.lines(campaign/"data/labels.jsonl")], lambda r: r["session_id"])
        audit.check(sha(choose(campaign/"data/requests.jsonl")) == plan["input_sha256"] and sha(choose(campaign/"data/labels.jsonl")) == plan["labels_sha256"], "frozen_workload_bytes_changed")
        arms, rows = {}, {}
        reported = unique(report["arms"], lambda r: r["index"])
        for index in range(1, 5):
            arms[index], rows[index] = verify_arm(audit, native, layout, helper, plan, results, reported[index], inputs, labels, recovered)
        pairs = [paired(audit, n, oi, pi, arms, rows, recovered) for n, (oi, pi) in enumerate(PAIRS, 1)]
        ledger = [r for _, r in audit.lines(BASE/"load-ledger.jsonl")]
        charges = [r for r in ledger if r.get("event") == "LOAD_CHARGED_BEFORE_ACTIVATION"]
        # The sealed owning bench.charged() carries a 22402-second historical seed.
        audit.track(BASE/"bench.py")
        current = 22402 + sum(r.get("charged_seconds", 0) for r in charges)
        scope_rows = [r for r in charges if r.get("scope") == plan["scope"] or
                      str(r.get("path", "")).lower().startswith(str(campaign).lower()+"\\")]
        audit.check(len(scope_rows) == 4 and all(r.get("charged_seconds") == 250 for r in scope_rows), "four_native_ledger_charges_not_exact", scope_rows)
        audit.check(current >= plan["initial_charge_seconds"] + 1000 and current + plan["protected_seconds"] + plan["C64_separately_pending_seconds"] <= 86400,
                    "ledger_total_or_protected_budget_failed", current)
        # Recompute registered per-pair verdict from independent metrics/populations;
        # resource/quality evidence is separately checked above, never rescued by averaging.
        evaluator = load("_parser_pair_registered_evaluator", audit.track(TASK/"review/evaluate.py"))
        recomputed_report = json.loads(json.dumps(report))
        for arm in recomputed_report["arms"]:
            measured = arms[arm["index"]]
            arm["native_TTFT_ms"] = measured["native_TTFT_ms"]
            arm["native_request_throughput"]["avg"] = measured["native_RPS"]
            arm["groups"]["ALL"]["delivery_TPOT_ms_per_Mock_unit"]["avg"] = measured["groups"]["ALL"]["TPOT_ms_per_Mock_unit"]["mean"]
            arm["first_body_TTFT_ms"]["p99"] = measured["groups"]["ALL"]["first_body_TTFT_ms"]["p99"]
            arm["gateway_cpu_seconds_per_success"] = measured["gateway_CPU_per_success"]
            arm["gateway_peak_rss_bytes"] = measured["gateway_RSS_peak_bytes"]
            arm["work_units_throughput"] = measured["work_units_throughput"]
            arm["actual_correct_HIT"]["verified"] = measured["correct_HIT"]
            arm["actual_correct_HIT"]["rate_all_issued"] = measured["correct_HIT"]/measured["issued"]
        verdict = evaluator.evaluate(recomputed_report)
        exported_verdict = audit.read(results/"verdict.json")
        audit.check(verdict["both_pairs_valid"] == exported_verdict["both_pairs_valid"]
                    and verdict["both_pairs_incremental_gain_supported"] == exported_verdict["both_pairs_incremental_gain_supported"],
                    "registered_verdict_mismatch")
        for actual, exported_pair in zip(verdict["pairs"], exported_verdict["pairs"]):
            audit.check(actual["quality"] == exported_pair["quality"] and actual["protection_gates"] == exported_pair["protection_gates"]
                        and actual["incremental_gates"] == exported_pair["incremental_gates"], "registered_pair_gates_mismatch", actual["pair"])
        for path, binding in audit.inputs.items():
            st = Path(path).stat()
            audit.check((st.st_size, st.st_mtime_ns) == (binding["bytes"], binding["mtime_ns"]), "input_changed_during_offline_verification", path)
        original = [arms[i]["native_TTFT_ms"]["p99"] for i in (1, 4)]
        noise = abs(original[0]-original[1])/(sum(original)/2)
        summary = {"schema": "independent_native_DG22_parser_OPPO_infra3_verification_v1", "passed": not audit.issues,
            "plan": str(args.plan.resolve()), "plan_sha256": expected_sha, "results": str(results), "order": ORDER,
            "infra3": {"scope": SCOPE, "initial_charge_seconds": INITIAL_CHARGE, "frozen_inventory_roots": plan["frozen_inventory_roots"],
                       "four_arm_forecast_bytes": 578*1024**2, "independent_output_included_bytes": OUTPUT_RESERVE},
            "arms": list(arms.values()), "pairs": pairs, "original_native_P99_noise_fraction": noise,
            "original_noise_limit_fraction": .05, "registered_verdict": verdict,
            "ledger": {"charged_total_seconds": current, "this_scope_charge_rows": scope_rows, "protected_seconds": plan["protected_seconds"],
                       "C64_pending_seconds": plan["C64_separately_pending_seconds"], "new_charge_seconds": 0},
            "issues": audit.issues, "new_business_requests": 0, "new_services": 0,
            "definitions": {"native_P99_RPS": "Exact untouched native JSON aggregates; first-body nearest rank is separate",
                "TPOT": "Request-equal (last nonempty content-first nonempty content)/(completion Mock units-1); no work weighting",
                "HIT_correctness": "Same-question synthetic replay with real prior complete source and actual-use proof; factual answer accuracy UNKNOWN",
                "169": "Prior C1 318/544,169/297 frozen IDs only; native recovery measured per issued ID and never substituted for native performance",
                "unknown": "Unexposed actual candidate point/score/async commit/counterfactual availability remain UNKNOWN",
                "resources": "Sampled PID+creation evidence and closed receipts; not a continuous OS/process census"},
            "output_budget": {"max_encoded_bytes": audit.limit, "encoded_bytes_before_summary_and_manifest": audit.spent}}
        audit.write("summary.json", summary)
        audit.write("evidence-sha256.json", {"verifier": {"path": str(Path(__file__).resolve()), "sha256": sha(__file__)}, "inputs": audit.inputs})
        print(json.dumps({"passed": not audit.issues, "issues": len(audit.issues), "output": str(output), "encoded_bytes": audit.spent}))
        return 0 if not audit.issues else 1
    except Exception as error:
        audit.write("FAILED.json", {"passed": False, "error": repr(error), "issues": audit.issues,
                                    "new_business_requests": 0, "partial_outputs_preserved": True})
        raise


if __name__ == "__main__":
    raise SystemExit(main())
