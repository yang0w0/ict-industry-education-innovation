"""Independent all-planned-request audit. No B statistics or verdicts imported."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from audit_direct_raw import canon, decode_stream, describe, digest, require


def header(headers, name):
    values = [value for key, value in headers.items() if key.lower() == name]
    require(len(values) <= 1, "duplicate header spelling")
    if not values:
        return None
    value = values[0]
    if isinstance(value, list):
        require(len(value) == 1, "ambiguous header values")
        value = value[0]
    require(isinstance(value, str), "header type")
    return value


def inspect_record(record, original, arm):
    request = base64.b64decode(record["request_body_base64"], validate=True)
    entity = base64.b64decode(record["response_entity_base64"], validate=True)
    require(digest(request) == record["request_body_sha256"] and digest(entity) == record["response_entity_sha256"], "raw hash mismatch")
    require(len(request) == record["request_body_bytes"] and len(entity) == record["captured_bytes"] == record["response_entity_bytes"], "raw byte count mismatch")
    require(not record["capture_error"] and not record["response_close_error"] and not record["capture_limit_exceeded"], "capture incomplete")
    body = json.loads(request)
    require(body["messages"] == [{"role": "user", "content": original["prompt"]}], "frozen single-user input differs")
    require(body["model"] == "test-model-a" and body["temperature"] == 0 and body["max_tokens"] == 512 and body["stream"] is True, "frozen generation parameters differ")
    status = header(record["response_headers_redacted"], "x-cache-status")
    layer = header(record["response_headers_redacted"], "x-cache-layer")
    if arm == "D":
        require(status is None and layer is None, "direct response unexpectedly has Gateway cache headers")
    elif arm == "G":
        require(status == "DISABLED" and layer in (None, ""), "cache-off response classification invalid")
    else:
        require(status in ("MISS", "BYPASS", "HIT", "MERGED"), "candidate cache status invalid")
        require(status != "HIT" or layer in ("L1", "L2", "L3"), "stored hit layer absent")
    result = dict(raw_sha256=digest(entity), cache_status=status, cache_layer=layer,
                  new_reuse_forbidden=original["kind"] == "novel" and (status in ("HIT", "MERGED") or bool(layer)))
    if record["response_status"] == 200:
        parsed = decode_stream(entity)
        units = parsed["usage"]["completion_tokens"]
        require(20 <= units <= 80, "unchanged Mock work-unit distribution violated")
        result.update(body=parsed, projection_sha256=digest(canon({key: parsed[key] for key in ("id", "model", "content", "usage", "finish_reason")})))
    return result


def audit(out):
    out = Path(out)
    plan = json.loads((out / "frozen-plan.json").read_bytes())
    arm = plan.get("arm", "D")
    require(arm in ("D", "G", "O"), "frozen arm missing")
    all_ids, observed_ids, phase_reports, evidence_errors, proof, terminals = set(), set(), {}, [], [], []
    hashes = {}
    for phase in plan["phases"]:
        name = phase["name"]
        raw_trace = Path(phase["trace_path"]).read_bytes()
        require(digest(raw_trace) == phase["trace_sha256"], "phase trace SHA changed")
        trace = [json.loads(line) for line in raw_trace.splitlines()]
        by_i = {row["i"]: row for row in trace}
        require(len(by_i) == phase["count"] == len(trace) and not all_ids & set(by_i), "planned identity/count overlap")
        all_ids.update(by_i)
        folder = out / name
        csv_path = folder / "requests.csv"
        if not csv_path.exists():
            state = "terminal_evidence_missing" if folder.exists() and any(folder.iterdir()) else "phase_not_started"
            terminals.extend(dict(phase=name, global_i=i, terminal_class=state, dispatched=None) for i in by_i)
            phase_reports[name] = dict(planned=len(trace), raw=0, terminal_counts={state: len(trace)}, complete_success=False)
            if state != "phase_not_started":
                evidence_errors.append(dict(phase=name, reason=state))
            continue
        csv_rows = list(csv.DictReader(csv_path.open(encoding="utf-8-sig", newline="")))
        csv_by_i = {int(row["trace_index"]): row for row in csv_rows}
        require(len(csv_by_i) == len(csv_rows) and not set(csv_by_i) - set(by_i), "CSV duplicate/unknown identity")
        command=json.loads((folder/"client-command.json").read_bytes())["argv"]
        require(command.count("-url")==1, "actual client target argument ambiguous")
        target=command[command.index("-url")+1]
        if arm=="D":
            require(plan["targets"]==[target] and target==f"http://127.0.0.1:{plan['mock_port']}", "direct target is not its frozen owned Mock")
        raw_path = folder / "responses.jsonl.gz"
        index_path = Path(str(raw_path) + ".index.jsonl")
        close_path = Path(str(raw_path) + ".summary.json")
        raw_records = [json.loads(line) for line in gzip.open(raw_path, "rb")]
        raw_indices = [json.loads(line) for line in index_path.read_bytes().splitlines()]
        index = {(row["run_id"], row["trace_index"], row["sequence"]): row for row in raw_indices}
        require(len(index) == len(raw_indices) == len(raw_records), "raw/index conservation")
        close = json.loads(close_path.read_bytes())
        require(close["valid"] and not close["error"] and all(close[key] for key in ("closed", "gzip_closed", "raw_file_closed", "index_file_closed")), "capture close invalid")
        require(close["compressed_sha256"] == digest(raw_path.read_bytes()) and close["index_sha256"] == digest(index_path.read_bytes()), "closed raw/index SHA")
        require(close["records"] == len(raw_records) and close["terminal_records"] == len(raw_indices), "capture close counts")
        phase_seen, success_ttft, observed_ttft, generation, cached_window, lag = set(), [], [], [], [], []
        states, units, cache = Counter(), Counter(), Counter()
        for record in raw_records:
            key = (record["run_id"], record["trace_index"], record["sequence"])
            require(key in index and record["trace_index"] in csv_by_i, "unreferenced raw record")
            ix, row = index[key], csv_by_i[record["trace_index"]]
            i = record["trace_index"]
            require(i not in observed_ids and i not in phase_seen, "duplicate actual request")
            observed_ids.add(i)
            phase_seen.add(i)
            require(row["run_id"] == ix["run_id"] == record["run_id"] and row["terminal_class"] == ix["terminal_class"], "client raw identity/state mismatch")
            require(record["target_url"]==target+"/v1/chat/completions" and row["target_url"]==ix["target_url"]==target, "actual target does not match frozen client transport")
            require(int(row["status_code"]) == ix["response_status"] == record["response_status"], "client HTTP classification mismatch")
            try:
                parsed = inspect_record(record, by_i[i], arm)
                if parsed["new_reuse_forbidden"]:
                    evidence_errors.append(dict(phase=name, global_i=i, reason="definite_forbidden_NEW_reuse"))
                cache[str((parsed["cache_status"], parsed["cache_layer"]))] += 1
                if row["first_content_observed"] == "true":
                    first, last = int(row["first_content_elapsed_ns"]), int(row["last_content_elapsed_ns"])
                    require(first == ix["first_content_elapsed_ns"] and last == ix["last_content_elapsed_ns"] and 0 <= first <= last, "original content timing mismatch")
                    observed_ttft.append(first / 1e6)
                if row["terminal_class"] == "success":
                    require(row["first_content_observed"]=="true", "complete success lacks actual first-content observation")
                    require(ix["response_complete"] and ix["output_units_valid"] and row["response_complete"] == "true" and row["output_units_valid"] == "true", "success output incomplete")
                    count = parsed["body"]["usage"]["completion_tokens"]
                    require(count == int(row["completion_tokens"]) == ix["completion_tokens"], "usage mismatch")
                    success_ttft.append(first / 1e6)
                    units[count] += 1
                    interval = (last - first) / 1e6 / (count - 1)
                    if by_i[i]["kind"] == "novel" and not parsed["new_reuse_forbidden"]:
                        require(row["client_tpot_state"] == "valid", "NEW content window invalid")
                        generation.append(interval)
                    elif parsed["cache_status"] in ("HIT", "MERGED"):
                        cached_window.append(interval)
                    proof.append(dict(phase=name, global_i=i, request_key=list(key), raw_entity_sha256=parsed["raw_sha256"],
                        projection_sha256=parsed["projection_sha256"], cache_status=parsed["cache_status"], cache_layer=parsed["cache_layer"],
                        source_native_proven=False, created_observations=parsed["body"]["created_observations"],
                        last_nonzero_created=parsed["body"]["last_nonzero_created"], usage=parsed["body"]["usage"]))
            except (ValueError, TypeError, KeyError, UnicodeError) as exc:
                evidence_errors.append(dict(phase=name, global_i=i, reason=str(exc), terminal_class=row["terminal_class"]))
        for i, original in by_i.items():
            row = csv_by_i.get(i)
            state = row["terminal_class"] if row else "terminal_evidence_missing"
            states[state] += 1
            granted = row["dispatch_granted"] == "true" if row else None
            terminals.append(dict(phase=name, global_i=i, terminal_class=state, dispatched=granted, raw_present=i in phase_seen))
            if row and row["dispatch_lag_ns"]:
                lag.append(int(row["dispatch_lag_ns"]) / 1e6)
            if granted and i not in phase_seen:
                evidence_errors.append(dict(phase=name, global_i=i, reason="granted_request_raw_unobserved"))
        control = json.loads((folder / "requests_control.json").read_bytes())
        runner = json.loads((folder / "runner-result.json").read_bytes())
        require(control["state"] == "FINALIZED" and control["accounting_complete"] and control["outputs_flushed"] and control["granted_after_stop"] == 0, "controlled close/accounting invalid")
        complete = runner["child_returncode"] == 0 and not runner["forced"] and states == {"success": len(trace)}
        phase_reports[name] = dict(planned=len(trace), raw=len(phase_seen), terminal_counts=dict(states), complete_success=complete,
            first_content_success_ms=describe(success_ttft), first_content_all_observed_ms=describe(observed_ttft),
            preregistered_NEW_generation_window_ms_per_workunit=describe(generation),
            cache_delivery_window_ms_per_workunit=describe(cached_window), actual_output_work_units=dict(units),
            dispatch_lag_ms=describe(lag), cache_classification=dict(cache), client_exit=runner["child_returncode"], forced=runner["forced"])
        for path in folder.iterdir():
            if path.is_file():
                hashes[str(path.relative_to(out))] = digest(path.read_bytes())
    require(len(all_ids) == len(terminals) == plan["business_chat_cap"], "all planned terminal denominator not closed")
    return dict(schema="performance_day_independent_raw_audit_v1", arm=arm, run_id=plan["run_id"],
        audit_source_sha256=digest(Path(__file__).read_bytes()), independent_SSE_parser_sha256=digest(Path(__file__).with_name("audit_direct_raw.py").read_bytes()),
        planned=len(all_ids), actual_raw=len(observed_ids), phases=phase_reports, all_planned_terminals=terminals,
        raw_evidence_errors=evidence_errors, raw_evidence_valid=not evidence_errors, raw_proofs=proof, raw_file_hashes=hashes,
        source_validation="Pending independent actual source/version audit; cache headers/this raw audit alone never prove a native or exact source.",
        formal_performance_admission=False, interpretation="Conditional descriptive quantiles preserve all failed/planned denominators. No observer-cost subtraction, alternate TPOT population, or offline-to-online claim.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--batch", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    result = audit(args.batch)
    encoded = canon(result) + b"\n"
    if args.out.suffix == ".gz":
        with args.out.open("xb") as rawout, gzip.GzipFile(filename="", fileobj=rawout, mode="wb", mtime=0) as output:
            output.write(encoded)
    else:
        args.out.open("xb").write(encoded)
    print(json.dumps({key: result[key] for key in ("run_id", "arm", "planned", "actual_raw", "raw_evidence_valid", "formal_performance_admission")}))
    return 0 if result["raw_evidence_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
