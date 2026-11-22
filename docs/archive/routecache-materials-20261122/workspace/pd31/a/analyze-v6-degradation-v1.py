"""Main-serialized, bounded CSV/Mock-log diagnosis; no services or native archives."""
import argparse
import collections
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
import time

MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_TOTAL_INPUT_BYTES = 96 * 1024 * 1024
MAX_OUTPUT_BYTES = 4 * 1024 * 1024
READS = []


def read(path):
    path = Path(path)
    if not path.is_absolute() or not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("input must be an existing absolute file <=16MiB: " + str(path))
    if sum(item["bytes"] for item in READS)+path.stat().st_size>MAX_TOTAL_INPUT_BYTES:
        raise ValueError("total input exceeds96MiB")
    raw = path.read_bytes()
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError("input grew past read cap")
    READS.append(dict(path=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
    return raw


def obj(path):
    return json.loads(read(path).decode("utf-8-sig"))


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def dist(values, expected):
    valid = sorted(float(x) for x in values if x is not None and math.isfinite(float(x)))
    return dict(method="nearest_rank", expected=expected, observed=len(valid), missing=expected-len(valid),
        p50=valid[math.ceil(.5*len(valid))-1] if valid else None,
        p99=valid[math.ceil(.99*len(valid))-1] if valid else None,
        max=valid[-1] if valid else None)


def number(row, key):
    value = row.get(key)
    return float(value) if value not in (None, "") else None


def ttft(row):
    value = number(row, "first_content_elapsed_ns")
    return value / 1e6 if row.get("first_content_observed") == "true" and value is not None else None


def new_window(row):
    if (row.get("generation_state") != "valid" or row.get("output_units_valid") != "true"
            or row.get("terminal_class") != "success" or row.get("response_complete") != "true"):
        return None
    first, last, units = (number(row, key) for key in
        ("first_content_elapsed_ns", "last_content_elapsed_ns", "completion_tokens"))
    if first is None or last is None or units is None or units <= 1 or last < first:
        return None
    return (last-first)/1e6/(units-1)


def counts(rows, key):
    return dict(sorted(collections.Counter(str(r.get(key, "")) for r in rows).items()))


def stats(rows, trace, mock):
    new = [r for r in rows if trace[int(r["trace_index"])]["kind"] == "novel"]
    repeat = [r for r in rows if trace[int(r["trace_index"])]["kind"] == "semantic_rewrite"]
    generated = [r for r in rows if r["cache_status"] == "MISS"]
    hit = [r for r in rows if r["cache_status"] == "HIT"]
    stage = [mock[r["request_id"]] for r in generated if r["request_id"] in mock]
    queue = [number(r, "queue_rule_ms") for r in stage]
    return dict(planned=len(rows), terminal_counts=counts(rows,"terminal_class"),
        cache_status=counts(rows,"cache_status"), cache_layer=counts(rows,"cache_layer"),
        error_classes=counts(rows,"transport_error_class"), generation_states=counts(rows,"generation_state"),
        hit_rate_all=len(hit)/len(rows) if rows else None,
        hit_rate_repeat=sum(r["cache_status"]=="HIT" for r in repeat)/len(repeat) if repeat else None,
        TTFT_all_ms=dist([ttft(r) for r in rows],len(rows)),
        TTFT_NEW_ms=dist([ttft(r) for r in new],len(new)),
        TTFT_REPEAT_ms=dist([ttft(r) for r in repeat],len(repeat)),
        TTFT_HIT_ms=dist([ttft(r) for r in hit],len(hit)),
        TTFT_MISS_ms=dist([ttft(r) for r in generated],len(generated)),
        NEW_generation_window_ms_per_workunit=dist([new_window(r) for r in new],len(new)),
        NEW_cache_status=counts(new,"cache_status"), REPEAT_cache_status=counts(repeat,"cache_status"),
        NEW_output_work_units=counts(new,"completion_tokens"),
        dispatch_lag_ms=dist([number(r,"dispatch_lag_ns")/1e6 if number(r,"dispatch_lag_ns") is not None else None for r in rows],len(rows)),
        connection_wait_ms=dist([number(r,"connection_wait_ns")/1e6 if r.get("connection_wait_observed")=="true" and number(r,"connection_wait_ns") is not None else None for r in rows],len(rows)),
        mock_joined_completed=len(stage), mock_expected_MISS=len(generated),
        mock_status=counts(stage,"status"),
        mock_active_inflight_observed=False, mock_active_inflight=None,
        mock_queue_positive=sum(x is not None and x>0 for x in queue),
        mock_queue_at800ms_cap=sum(x is not None and x==800 for x in queue),
        mock_timings={key:dist([number(r,key) for r in stage],len(generated)) for key in
            ("queue_rule_ms","queue_wall_ms","prefill_rule_ms","prefill_wall_ms",
             "first_content_elapsed_ms","decode_wall_ms","decode_sleep_sum_ms","output_work_units")},
        mock_decode_sleep_per_output_work_unit=dist([
            number(r,"decode_sleep_sum_ms")/number(r,"output_work_units")
            if number(r,"decode_sleep_sum_ms") is not None and number(r,"output_work_units")
            else None for r in stage],len(generated)))


def compact_stats(rows, trace, mock):
    full=stats(rows,trace,mock)
    return {key:full[key] for key in ("planned","terminal_counts","cache_status","hit_rate_all",
        "TTFT_all_ms","NEW_generation_window_ms_per_workunit","mock_joined_completed",
        "mock_expected_MISS","mock_queue_positive","mock_queue_at800ms_cap","mock_timings",
        "mock_decode_sleep_per_output_work_unit")}


def analyze(label, root, independent):
    start_read = len(READS)
    plan = obj(root/"run/frozen-plan.json")
    summary = obj(root/"run/summary.json")
    audit = obj(independent)
    trace_raw = read(root/"run/formal/trace.jsonl")
    formal_plan=next(phase for phase in plan["phases"] if phase["name"]=="formal")
    if hashlib.sha256(trace_raw).hexdigest()!=formal_plan["trace_sha256"]:
        raise ValueError("local formal trace differs from frozen plan SHA")
    trace_rows = [json.loads(line) for line in trace_raw.decode("utf-8-sig").splitlines() if line]
    trace = {int(r["i"]):r for r in trace_rows}
    rows = list(csv.DictReader(read(root/"run/formal/requests.csv").decode("utf-8-sig").splitlines()))
    ids = [int(r["trace_index"]) for r in rows]
    expected_ids = sorted(trace)
    new_ids = sorted(i for i,r in trace.items() if r["kind"]=="novel")
    if (len(trace_rows)!=14400 or len(trace)!=14400 or len(rows)!=14400 or len(set(ids))!=14400
            or set(ids)!=set(trace) or len(new_ids)!=7200):
        raise ValueError("full denominator/identity mismatch: " + label)
    for row in rows:
        original = trace[int(row["trace_index"])]
        if row["kind"] != original["kind"] or row["intent_id"] != original["intent_id"]:
            raise ValueError("CSV kind/intent does not match frozen trace")
    mock, duplicate, nonstage = {}, [], 0
    for line in read(root/"run/runtime/logs/mock.log").decode("utf-8-sig").splitlines():
        begin = line.find('{')
        if begin < 0:
            nonstage += 1
            continue
        event = json.loads(line[begin:])
        if event.get("event") != "mock_request_stages":
            nonstage += 1
            continue
        key = event["request_id"]
        if key in mock:
            duplicate.append(key)
        mock[key] = event
    if duplicate:
        raise ValueError("duplicate Mock stage request IDs: " + str(len(duplicate)))
    csv_request_ids=[r["request_id"] for r in rows]
    if len(set(csv_request_ids))!=len(rows):
        raise ValueError("duplicate CSV request ID")
    joined = [r for r in rows if r["request_id"] in mock]
    bad_joins=[r["trace_index"] for r in joined if r["cache_status"]!="MISS"
               or int(r["completion_tokens"]) != mock[r["request_id"]].get("output_work_units")]
    if bad_joins:
        raise ValueError("Mock stage join contradicts cache status/output count")
    overall = stats(rows,trace,mock)
    expected=audit["phases"]["formal"]
    metric_checks={
        "TTFT": abs(overall["TTFT_all_ms"]["p99"]-expected["first_content_all_observed_ms"]["p99"]) < 1e-8,
        "NEW": abs(overall["NEW_generation_window_ms_per_workunit"]["p99"]-expected["preregistered_NEW_generation_window_ms_per_workunit"]["p99"]) < 1e-8,
        "all14400": overall["TTFT_all_ms"]["observed"]==14400,
        "NEW7200": overall["NEW_generation_window_ms_per_workunit"]["observed"]==7200}
    buckets=[]
    for at in range(0,600000,20000):
        selected=[r for r in rows if at<=int(trace[int(r["trace_index"])]["at_ms"])<at+20000]
        bucket=stats(selected,trace,mock)
        buckets.append(dict(from_ms=at,to_ms=at+20000,statistics=bucket,
            observed_MISS_requests_per_second=bucket["mock_expected_MISS"]/20,
            by_kind={kind:compact_stats([r for r in selected if r["kind"]==kind],trace,mock)
                     for kind in ("novel","semantic_rewrite")},
            by_repeat_intent={intent:compact_stats([r for r in selected if r["intent_id"]==intent],trace,mock)
                              for intent in ("S1","S2","S3","S4")}))
    by_intent=collections.defaultdict(list)
    for row in rows:
        key=row["intent_id"]
        if row["kind"]=="novel" and not key.startswith("curated:"):
            key="NEW_noncurated"
        by_intent[key].append(row)
    mock_args=plan["mock_argv"]
    report=dict(label=label,root=str(root),independent_passed=audit["passed"],
        source_evidence_valid=summary["source_audit"]["evidence_valid"],
        historical_invalid_face_remains_invalid=not audit["passed"],
        protocol_sha256=plan["formal_protocol_sha256"],
        trace_sha256=hashlib.sha256(trace_raw).hexdigest(),
        all_identity_sha256=fingerprint(expected_ids),NEW_identity_sha256=fingerprint(new_ids),
        mock_seed=mock_args[mock_args.index("-rng-seed")+1],
        gateway_binary_sha256=plan["assets"]["gateway_binary"]["sha256"],
        mock_binary_sha256=plan["assets"]["mock_binary"]["sha256"],
        metrics_match_C_summary=metric_checks,
        total_mock_stage_records=len(mock),unjoined_mock_stage_records=len(mock)-len(joined),
        mock_nonstage_lines=nonstage,overall=overall,fixed20s_buckets=buckets,
        by_intent={key:stats(value,trace,mock) for key,value in sorted(by_intent.items())},
        inputs=READS[start_read:])
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case",nargs=3,action="append",metavar=("LABEL","ROOT","C_SUMMARY"),required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if len(args.case)>3 or len({item[0] for item in args.case})!=len(args.case):
        parser.error("one to three uniquely labelled cases required")
    if not args.out.is_absolute() or args.out.exists() or not args.out.parent.is_dir():
        parser.error("out must be a new absolute file in an existing owned directory")
    started=time.time_ns()
    report=dict(schema="pd31_A_v6_degradation_diagnostic_v1",started_unix_ns=started,
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),cases=[],errors=[],
        preregistered_caps=dict(per_file_input_bytes=MAX_FILE_BYTES,total_input_bytes=MAX_TOTAL_INPUT_BYTES,
                               output_bytes=MAX_OUTPUT_BYTES,max_cases=3,bucket_seconds=20),
        formal_admission=False,all_input_rows_retained=True,
        boundaries=["No native/gateway archive decompression, services, tests or traffic.",
            "v5 O2 stays source-invalid; its metrics are conditional diagnostics only.",
            "Fixed20s buckets use frozen scheduled at_ms, never completion time or selected successes.",
            "No failed rows removed; missing observations remain counted and null.",
            "Cache zero delivery is never generated-window zero; NEW uses the preregistered7200 identity population.",
            "Mock decode sleep per output unit is a service diagnostic, not client TPOT or real-token evidence.",
            "Queue and decode correlations do not alone prove the trigger; no threshold or workload change is proposed."])
    try:
        for label,root,summary in args.case:
            report["cases"].append(analyze(label,Path(root),Path(summary)))
        report["same_trace"]=len({r["trace_sha256"] for r in report["cases"]})==1
        report["same_NEW_identity"]=len({r["NEW_identity_sha256"] for r in report["cases"]})==1
        report["all_metrics_match_existing_C"]=all(all(r["metrics_match_C_summary"].values()) for r in report["cases"])
    except Exception as exc:
        report["errors"].append(dict(type=type(exc).__name__,message=str(exc)))
    report["inputs_read"]=READS
    report["finished_unix_ns"]=time.time_ns()
    data=json.dumps(report,ensure_ascii=False,sort_keys=True,separators=(",", ":")).encode()+b"\n"
    if len(data)>MAX_OUTPUT_BYTES:
        raise ValueError("diagnostic output exceeds4MiB; no output overwritten")
    with args.out.open("xb") as handle:
        handle.write(data)
    print(json.dumps(dict(out=str(args.out),bytes=len(data),errors=report["errors"],cases=len(report["cases"]))))
    return 1 if report["errors"] or not report.get("all_metrics_match_existing_C",False) else 0


if __name__=="__main__":
    raise SystemExit(main())
