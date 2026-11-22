"""Bounded one-request forensic extraction; no native-event/ledger audit or HTTP."""
import argparse
import base64
import gzip
import io
import json
from pathlib import Path
import time
import traceback

from audit_direct_raw import canon, decode_stream, digest, require
from audit_formal_raw import header
from audit_native_sources import projection, read_gateway_log, stream_body


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    owned = Path(__file__).resolve().parent
    require(args.out.absolute().parent.resolve() == owned and not args.out.exists(), "new C output required")
    started, cpu = time.monotonic(), time.process_time()
    limit = dict(output_bytes=1048576, response_decoded_bytes=536870912,
                 individual_raw_line_bytes=4194304, wall_seconds=120, cpu_seconds=60)
    result = dict(schema="pd31_C_one_failed_native_reuse_diagnostic_v2", limits=limit,
                  original_face_status="failed_source_invalid_no_reclassification", native_events_parsed=False,
                  source_ledger_parsed=False, tests_services_HTTP_and_audits_executed=False,
                  source_proof_scope="Existing original raw plus independently verified closed Gateway logs; no new full native proof")
    decoded_total = 0

    def check():
        require(time.monotonic()-started <= limit["wall_seconds"], "diagnostic wall limit")
        require(time.process_time()-cpu <= limit["cpu_seconds"], "diagnostic CPU limit")

    def file_identity(path):
        raw = path.read_bytes()
        check()
        return dict(path=str(path), bytes=len(raw), sha256=digest(raw))

    def records(phase):
        nonlocal decoded_total
        path = args.batch / phase["name"] / "responses.jsonl.gz"
        with gzip.open(path, "rb") as source:
            while True:
                line = source.readline(limit["individual_raw_line_bytes"]+1)
                if not line:
                    break
                require(len(line) <= limit["individual_raw_line_bytes"], "raw line diagnostic bound")
                decoded_total += len(line)
                require(decoded_total <= limit["response_decoded_bytes"], "raw diagnostic total decoded bound")
                check()
                yield json.loads(line)

    def body(record):
        entity = base64.b64decode(record["response_entity_base64"], validate=True)
        require(digest(entity) == record["response_entity_sha256"] and
                len(entity) == record["captured_bytes"] == record["response_entity_bytes"], "target/origin raw hash/size")
        require(not record["capture_error"] and not record["response_close_error"] and
                not record["capture_limit_exceeded"] and record["response_status"] == 200, "target/origin raw incomplete")
        return projection(stream_body(decode_stream(entity)))

    try:
        identity_raw = args.identity.read_bytes()
        extracted = json.loads(identity_raw)
        identity = extracted["failed_request_identity"]
        failed_i = identity.get("trace_index")
        require(extracted.get("extraction_complete") is True
                and type(failed_i) is int and failed_i > 0
                and identity.get("original_trace_i", failed_i) == failed_i
                and all(isinstance(identity.get(key), str) and identity[key]
                        for key in ("run_id", "batch_id", "stage", "intent_id", "client_id"))
                and identity["run_id"] == identity["batch_id"],
                "diagnostic identity is incomplete or inconsistent")
        result["failed_identity_input"] = dict(path=str(args.identity), sha256=digest(identity_raw), identity=identity,
                                              primary_reason=extracted["failure_reason"])
        plan = json.loads((args.batch/"frozen-plan.json").read_bytes())
        summary = json.loads((args.batch/"summary.json").read_bytes())
        require(plan["run_id"] == identity["run_id"] and plan["arm"] == "O"
                and identity.get("arm", "O") == "O", "identity belongs to a different batch/arm")
        result["run_id"] = plan["run_id"]
        traces, raw_files, selected_phase = {}, [], None
        for phase in plan["phases"]:
            trace_path = Path(phase["trace_path"])
            trace_bytes = trace_path.read_bytes()
            require(digest(trace_bytes) == phase["trace_sha256"], "frozen trace changed")
            rows = [json.loads(line) for line in trace_bytes.splitlines()]
            require(len(rows) == phase["count"], "trace count")
            for row in rows:
                require(row["i"] not in traces, "trace identity duplicate")
                traces[row["i"]] = dict(phase=phase["name"], entry=row, trace_path=str(trace_path), trace_sha256=phase["trace_sha256"])
            raw_path = args.batch/phase["name"]/"responses.jsonl.gz"
            closed = json.loads(Path(str(raw_path)+".summary.json").read_bytes())
            actual = file_identity(raw_path)
            require(closed["valid"] and closed["closed"] and closed["gzip_closed"] and
                    closed["compressed_sha256"] == actual["sha256"], "original raw close/hash invalid")
            raw_files.append(actual)
            if phase["name"] == identity["stage"]:
                selected_phase = phase
        require(selected_phase is not None and failed_i in traces
                and traces[failed_i]["phase"] == identity["stage"]
                and traces[failed_i]["entry"]["intent_id"] == identity["intent_id"],
                "failed phase/intent differs from the frozen trace")
        failed = None
        for record in records(selected_phase):
            if record["trace_index"] == identity["trace_index"]:
                require(failed is None and record["run_id"] == identity["client_id"], "failed record identity")
                failed = record
                break
        require(failed is not None and header(failed["response_headers_redacted"], "x-cache-status") == "HIT"
                and header(failed["response_headers_redacted"], "x-cache-layer") == "L3", "failed response is not L3 HIT")
        failed_body = body(failed)
        target_projection = canon(failed_body)
        candidates = []
        second_pass_records = 0
        for phase in plan["phases"]:
            for record in records(phase):
                second_pass_records += 1
                if record["response_status"] != 200 or header(record["response_headers_redacted"], "x-cache-status") != "MISS":
                    continue
                parsed = body(record)
                if canon(parsed) == target_projection:
                    candidates.append(dict(global_i=record["trace_index"], phase=phase["name"],
                                           client_run_id=record["run_id"], response_body=parsed,
                                           request_id=header(record["response_headers_redacted"], "x-request-id"),
                                           response_entity_sha256=record["response_entity_sha256"]))
        require(second_pass_records == plan["business_chat_cap"], "all-raw identity search denominator incomplete")
        failed_id = header(failed["response_headers_redacted"], "x-request-id")
        wanted = {failed_id} | {r["request_id"] for r in candidates}
        require(None not in wanted, "actual request ID missing")
        log_bytes, representation = read_gateway_log(args.batch, plan, summary["stack_close"])
        check()
        result["independently_verified_gateway_log_representation"] = representation
        accesses = {}
        for line in io.BytesIO(log_bytes):
            check()
            if not line.startswith(b"{"):
                continue
            row = json.loads(line)
            request_id = row.get("request_id")
            if request_id in wanted and "l3_diagnostic" in row:
                require(request_id not in accesses, "duplicate actual Gateway access row")
                accesses[request_id] = dict(row=row, raw_line_sha256=digest(line), raw_line_bytes=len(line))
        del log_bytes
        require(wanted <= set(accesses), "target or matching-body origin access absent")
        failed_access = accesses[failed_id]["row"]
        stages = failed_access["l3_diagnostic"]["stages"]
        selected = [s for s in stages if s.get("stage") == "source_selected"]
        require(len(selected) == 1, "failed actual selected version not unique")
        eligible = []
        for candidate in candidates:
            access = accesses[candidate["request_id"]]["row"]
            enqueue = [s["profile_enqueue"] for s in access["l3_diagnostic"]["stages"] if "profile_enqueue" in s]
            candidate.update(frozen_trace=traces[candidate["global_i"]], actual_gateway_access=accesses[candidate["request_id"]],
                             observed_enqueues=enqueue)
            if (len(enqueue) == 1 and enqueue[0].get("accepted") is True and
                    enqueue[0].get("full_value_sha256") == selected[0].get("value_sha256")):
                eligible.append(candidate)
        result["failed_HIT"] = dict(global_i=failed_i, request_id=failed_id, frozen_trace=traces[failed_i],
                                    complete_response_body=failed_body, response_entity_sha256=failed["response_entity_sha256"],
                                    actual_gateway_access=accesses[failed_id], actual_source_selected=selected[0],
                                    actual_stage_names=[s.get("stage") for s in stages])
        result["matching_full_response_MISS_candidates"] = candidates
        result["actual_MISS_accepted_enqueue_same_observed_value_hash_count"] = len(eligible)
        observations = []

        def observe(value, prefix):
            if isinstance(value, dict):
                for key, item in value.items():
                    location = prefix+"."+key
                    if any(term in key.lower() for term in ("score", "margin", "reason", "reject")):
                        observations.append(dict(path=location, value=item))
                    observe(item, location)
            elif isinstance(value, list):
                for index, item in enumerate(value):
                    observe(item, prefix+"["+str(index)+"]")

        observe(failed_access, "failed_gateway_access")
        result["actual_score_margin_reason_reject_fields"] = observations or None
        require(len(eligible) == 1, "current diagnostic cannot uniquely map actual MISS+enqueue origin")
        origin = eligible[0]
        left, right = traces[failed_i]["entry"], origin["frozen_trace"]["entry"]
        result["uniquely_mapped_origin"] = origin
        result["comparison"] = dict(origin_global_i=origin["global_i"], failed_global_i=failed_i,
                                     origin_intent_id=right["intent_id"], failed_intent_id=left["intent_id"],
                                     same_global_i=origin["global_i"] == failed_i,
                                     same_intent_id=right["intent_id"] == left["intent_id"],
                                     exact_frozen_prompt_equal=right["prompt"] == left["prompt"],
                                     frozen_label_or_semantic_equivalence_not_modified=True,
                                     semantic_interpretation="Both exact frozen entries preserved for manual interpretation; distinct text alone does not establish different meaning.")
        for old in raw_files:
            require(file_identity(Path(old["path"])) == old, "original raw files changed")
        result["raw_file_identities"] = raw_files
        result["all_raw_second_pass_CRC_EOF_completed"] = True
        result["all_raw_records_searched"] = second_pass_records
        result["extraction_complete"] = True
    except Exception as exc:
        result["extraction_complete"] = False
        result["error"] = dict(type=type(exc).__name__, message=str(exc), traceback=traceback.format_exc())
    result["decoded_response_bytes_read"] = decoded_total
    result["analysis_cpu_seconds"] = time.process_time()-cpu
    result["analysis_wall_seconds"] = time.monotonic()-started
    encoded = canon(result)+b"\n"
    if len(encoded) > limit["output_bytes"]:
        result = dict(schema=result["schema"], extraction_complete=False, error="diagnostic output1MiB bound",
                      original_face_status="failed_source_invalid_no_reclassification",
                      attempted_output_bytes=len(encoded), limits=limit)
        encoded = canon(result)+b"\n"
    with args.out.open("xb") as output:
        output.write(encoded)
    print(json.dumps({k:result.get(k) for k in ("extraction_complete", "comparison", "actual_MISS_accepted_enqueue_same_observed_value_hash_count", "analysis_cpu_seconds", "analysis_wall_seconds", "error")}))
    return 0 if result["extraction_complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
