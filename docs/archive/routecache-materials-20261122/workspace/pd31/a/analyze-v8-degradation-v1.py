"""V8 main-serialized CSV/Mock diagnosis; descriptive evidence, no causal/performance admission."""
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
START = None
MAX_WALL_SECONDS = 120
MAX_LINE_BYTES = 256 * 1024


def guard():
    if START is not None and time.monotonic()-START > MAX_WALL_SECONDS:
        raise ValueError("diagnostic wall cap exceeded")


def read(path):
    guard()
    path = Path(path)
    if not path.is_absolute() or not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("input must be an existing absolute file <=16MiB: " + str(path))
    if sum(item["bytes"] for item in READS)+path.stat().st_size>MAX_TOTAL_INPUT_BYTES:
        raise ValueError("total input exceeds96MiB")
    with path.open("rb") as handle:
        raw = handle.read(MAX_FILE_BYTES+1)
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


def stats(rows, trace, mock, arm="O"):
    new = [r for r in rows if trace[int(r["trace_index"])]["kind"] == "novel"]
    repeat = [r for r in rows if trace[int(r["trace_index"])]["kind"] == "semantic_rewrite"]
    generated = rows if arm == "D" else [r for r in rows if r["cache_status"] == "MISS"]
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
        mock_joined_completed=len(stage), mock_expected_MISS=None if arm == "D" else len(generated),
        mock_expected_generation=len(generated), mock_per_ID_join_available=(arm != "D"),
        mock_status=counts(stage,"status"),
        mock_active_inflight_observed=False, mock_active_inflight=None,
        mock_inflight_boundary="Actual Mock stage schema has no active/inflight field; client in_flight and timing overlap are not backend concurrency.",
        mock_queue_positive=sum(x is not None and x>0 for x in queue),
        mock_queue_at800ms_cap=sum(x is not None and x==800 for x in queue),
        mock_timings={key:dist([number(r,key) for r in stage],len(generated)) for key in
            ("queue_rule_ms","queue_wall_ms","prefill_rule_ms","prefill_wall_ms",
             "first_content_elapsed_ms","generation_done_elapsed_ms","decode_wall_ms","decode_sleep_sum_ms","output_work_units")},
        mock_decode_sleep_per_output_work_unit=dist([
            number(r,"decode_sleep_sum_ms")/number(r,"output_work_units")
            if number(r,"decode_sleep_sum_ms") is not None and number(r,"output_work_units")
            else None for r in stage],len(generated)))


def compact_stats(rows, trace, mock, arm="O"):
    full=stats(rows,trace,mock,arm)
    return {key:full[key] for key in ("planned","terminal_counts","cache_status","hit_rate_all",
        "TTFT_all_ms","NEW_generation_window_ms_per_workunit","mock_joined_completed",
        "mock_expected_MISS","mock_queue_positive","mock_queue_at800ms_cap","mock_timings",
        "mock_decode_sleep_per_output_work_unit")}


def mock_aggregate(events):
    return dict(records=len(events),status=counts(events,"status"),
        field_names=sorted({key for e in events for key in e}),
        queue_positive=sum((number(e,"queue_rule_ms") or 0)>0 for e in events),
        queue_at800ms_cap=sum(number(e,"queue_rule_ms")==800 for e in events),
        output_work_units=counts(events,"output_work_units"),
        actual_backend_inflight_observed=False,actual_backend_inflight=None,
        timings={key:dist([number(e,key) for e in events],len(events)) for key in
                 ("queue_rule_ms","queue_wall_ms","generation_done_elapsed_ms","decode_wall_ms","decode_sleep_sum_ms")})


def length_bands(rows,mock):
    result={}
    new=[r for r in rows if r["kind"]=="novel"]
    for label,lo,hi in (("20_39",20,39),("40_59",40,59),("60_80",60,80),("outside_or_missing",None,None)):
        selected=[r for r in new if (lo<=number(r,"completion_tokens")<=hi if lo is not None and number(r,"completion_tokens") is not None
                    else lo is None and (number(r,"completion_tokens") is None or not 20<=number(r,"completion_tokens")<=80))]
        stage=[mock[r["request_id"]] for r in selected if r["request_id"] in mock]
        result[label]=dict(planned=len(selected),terminal_counts=counts(selected,"terminal_class"),
            output_units=counts(selected,"completion_tokens"),
            NEW_generation_window=dist([new_window(r) for r in selected],len(selected)),
            TTFT_ms=dist([ttft(r) for r in selected],len(selected)),
            mock_joined=len(stage),mock_queue_ms=dist([number(e,"queue_rule_ms") for e in stage],len(selected)))
    return result


def tail_examples(rows,trace,mock,arm):
    new=[r for r in rows if r["kind"]=="novel"]
    valid=[r for r in new if new_window(r) is not None]
    chosen=sorted(valid,key=lambda r:(-new_window(r),int(r["trace_index"])))[:72]
    result=[]
    for r in chosen:
        t=trace[int(r["trace_index"])]; e=mock.get(r["request_id"],{})
        result.append(dict(trace_index=int(r["trace_index"]),at_ms=t["at_ms"],request_id=r["request_id"] if arm!="D" else None,
            output_work_units=number(r,"completion_tokens"),TTFT_ms=ttft(r),NEW_window=new_window(r),
            cache_status=r["cache_status"],mock_joined=bool(e),
            mock={k:e.get(k) for k in ("queue_rule_ms","queue_wall_ms","generation_done_elapsed_ms","decode_sleep_sum_ms","decode_wall_ms")}))
    return dict(population=7200,missing_window=len(new)-len(valid),selection="top72 observed NEW windows; descriptive examples only, never the metric denominator",rows=result)


def burst_cohorts(rows,trace,arm):
    cohorts=collections.defaultdict(list)
    for r in rows:
        cohorts[int(trace[int(r["trace_index"])]["at_ms"])//1000].append(r)
    return [dict(second=second,planned=len(cohorts[second]),
        scheduled_MISS=sum(r["cache_status"]=="MISS" for r in cohorts[second]) if arm!="D" else None,
        scheduled_NEW=sum(r["kind"]=="novel" for r in cohorts[second]),
        scheduled_REPEAT_MISS=sum(r["kind"]=="semantic_rewrite" and r["cache_status"]=="MISS" for r in cohorts[second]) if arm!="D" else None)
        for second in range(600)]


def analyze(label, root, independent):
    start_read = len(READS)
    plan = obj(root/"run/frozen-plan.json")
    summary = obj(root/"run/summary.json")
    audit = obj(independent)
    arm=plan["arm"]
    if arm not in ("D","O"):
        raise ValueError("only frozen D/O arms supported")
    formal_plan=next(phase for phase in plan["phases"] if phase["name"]=="formal")
    trace_path=Path(formal_plan["trace_path"]) if arm=="D" else root/"run/formal/trace.jsonl"
    trace_raw = read(trace_path)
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
    mock, duplicate, nonstage, mock_events = {}, [], 0, []
    mock_path=root/"run/mock.log" if arm=="D" else root/"run/runtime/logs/mock.log"
    for line in read(mock_path).decode("utf-8-sig").splitlines():
        guard()
        if len(line.encode())>MAX_LINE_BYTES:
            raise ValueError("Mock line cap exceeded")
        begin = line.find('{')
        if begin < 0:
            nonstage += 1
            continue
        event = json.loads(line[begin:])
        if event.get("event") != "mock_request_stages":
            nonstage += 1
            continue
        mock_events.append(event)
        if arm != "D":
            key = event["request_id"]
            if not key:
                raise ValueError("Gateway Mock event missing actual request_id")
            if key in mock:
                duplicate.append(key)
            mock[key] = event
    if duplicate:
        raise ValueError("duplicate Mock stage request IDs: " + str(len(duplicate)))
    csv_request_ids=[r["request_id"] for r in rows]
    if arm != "D" and (len(set(csv_request_ids))!=len(rows) or any(not key for key in csv_request_ids)):
        raise ValueError("duplicate CSV request ID")
    joined = [r for r in rows if r["request_id"] in mock]
    bad_joins=[r["trace_index"] for r in joined if r["cache_status"]!="MISS"
               or int(r["completion_tokens"]) != mock[r["request_id"]].get("output_work_units")]
    if bad_joins:
        raise ValueError("Mock stage join contradicts cache status/output count")
    if len(mock_events)!=audit["physical_completed"]:
        raise ValueError("Mock completed stage denominator differs from independent physical summary")
    if arm != "D" and len(joined)!=sum(r["cache_status"]=="MISS" for r in rows):
        raise ValueError("Gateway formal MISS/Mock actual-ID join incomplete")
    overall = stats(rows,trace,mock,arm)
    expected=audit["phases"]["formal"]
    metric_checks={
        "TTFT": abs(overall["TTFT_all_ms"]["p99"]-expected["first_content_all_observed_ms"]["p99"]) < 1e-8,
        "NEW": abs(overall["NEW_generation_window_ms_per_workunit"]["p99"]-expected["preregistered_NEW_generation_window_ms_per_workunit"]["p99"]) < 1e-8,
        "all14400": overall["TTFT_all_ms"]["observed"]==14400,
        "NEW7200": overall["NEW_generation_window_ms_per_workunit"]["observed"]==7200}
    buckets=[]
    for at in range(0,600000,20000):
        selected=[r for r in rows if at<=int(trace[int(r["trace_index"])]["at_ms"])<at+20000]
        guard()
        bucket=stats(selected,trace,mock,arm)
        buckets.append(dict(from_ms=at,to_ms=at+20000,statistics=bucket,
            observed_MISS_requests_per_second=bucket["mock_expected_MISS"]/20 if arm != "D" else None,
            NEW_workunit_bands=length_bands(selected,mock),
            by_kind={kind:compact_stats([r for r in selected if r["kind"]==kind],trace,mock,arm)
                     for kind in ("novel","semantic_rewrite")},
            by_repeat_intent={intent:compact_stats([r for r in selected if r["intent_id"]==intent],trace,mock,arm)
                              for intent in ("S1","S2","S3","S4")}))
    by_intent=collections.defaultdict(list)
    for row in rows:
        key=row["intent_id"]
        if row["kind"]=="novel" and not key.startswith("curated:"):
            key="NEW_noncurated"
        by_intent[key].append(row)
    mock_args=plan["mock_argv"]
    report=dict(label=label,root=str(root),arm=arm,independent_passed=audit["passed"],
        source_evidence_valid=summary.get("source_audit",{}).get("evidence_valid") if arm != "D" else None,
        Direct_per_HTTP_ID_proof_available=False if arm=="D" else None,
        identity_basis="original trace_index/i and full frozen trace SHA; Gateway adds actual HTTP request_id",
        historical_invalid_face_remains_invalid=not audit["passed"],
        protocol_sha256=plan["formal_protocol_sha256"],
        trace_sha256=hashlib.sha256(trace_raw).hexdigest(),
        all_identity_sha256=fingerprint(expected_ids),NEW_identity_sha256=fingerprint(new_ids),
        mock_seed=mock_args[mock_args.index("-rng-seed")+1],
        gateway_binary_sha256=plan["assets"].get("gateway_binary",{}).get("sha256"),
        mock_binary_sha256=plan["assets"]["mock" if arm=="D" else "mock_binary"]["sha256"],
        mock_full_run_aggregate=mock_aggregate(mock_events),
        mock_full_run_scope="Includes source/warmup/formal; Direct events have no HTTP IDs and are never assigned to CSV rows or time buckets.",
        metrics_match_C_summary=metric_checks,
        total_mock_stage_records=len(mock_events),unjoined_mock_stage_records=len(mock_events)-len(joined),
        mock_nonstage_lines=nonstage,overall=overall,fixed20s_buckets=buckets,
        by_intent={key:stats(value,trace,mock,arm) for key,value in sorted(by_intent.items())},
        tail_windows={name:stats([r for r in rows if lo<=int(trace[int(r["trace_index"])]["at_ms"])<hi],trace,mock,arm)
                      for name,lo,hi in (("0_200s",0,200000),("200_340s",200000,340000),("340_420s",340000,420000),("420_600s",420000,600000))},
        NEW_workunit_bands=length_bands(rows,mock),
        NEW_tail_representatives=tail_examples(rows,trace,mock,arm),
        fixed1s_dispatch_cohorts=burst_cohorts(rows,trace,arm),
        inputs=READS[start_read:])
    return report


def main():
    global START
    START=time.monotonic()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case",nargs=3,action="append",metavar=("LABEL","ROOT","C_SUMMARY"),required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if not 3<=len(args.case)<=4 or len({item[0] for item in args.case})!=len(args.case):
        parser.error("three to four uniquely labelled cases required")
    if not args.out.is_absolute() or args.out.exists() or not args.out.parent.is_dir():
        parser.error("out must be a new absolute file in an existing owned directory")
    started=time.time_ns()
    report=dict(schema="pd31_A_v8_degradation_diagnostic_v1",started_unix_ns=started,
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),cases=[],errors=[],
        preregistered_caps=dict(per_file_input_bytes=MAX_FILE_BYTES,total_input_bytes=MAX_TOTAL_INPUT_BYTES,
                               output_bytes=MAX_OUTPUT_BYTES,max_cases=4,bucket_seconds=20,
                               line_bytes=MAX_LINE_BYTES,wall_seconds=MAX_WALL_SECONDS,tail_examples_per_case=72),
        formal_admission=False,all_input_rows_retained=True,
        boundaries=["No native/gateway archive decompression, services, tests or traffic.",
            "v8 second-round performance failure stays failed; v6 O2 is historical context only.",
            "Direct has no per-HTTP IDs: only trace-index identity and whole-run unjoined Mock aggregates; no invented joins.",
            "Mock actual active/inflight is unobserved; 1s cohorts are scheduled client MISS bursts, not backend arrival concurrency.",
            "Seed and output-length associations are descriptive; differing cache histories also change Mock request/RNG consumption.",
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
        if not report["same_trace"] or not report["same_NEW_identity"]:
            raise ValueError("cross-case frozen trace or NEW identity mismatch")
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
