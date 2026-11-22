"""V2 future-cell diagnostic projection; no HTTP/process/service actions.

Usage: python derive-closed-cell-bottleneck-v2.py BATCH OUTPUT_JSON [PHASE]
An existing projection is reused only after every encoded input SHA still matches.
Client, Gateway and Mock timing domains are kept separate, per M11 contract.
M13 response stage headers are actual Mock monotonic wall milliseconds, not rules.
"""
from collections import Counter, defaultdict
import base64
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import time

batch = Path(sys.argv[1]).resolve(strict=True)
output = Path(sys.argv[2]).absolute()
phase = sys.argv[3] if len(sys.argv) > 3 else "formal"
assert Path(phase).name == phase and phase not in (".", "..")


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


if output.exists():
    previous = json.loads(output.read_bytes())
    assert previous["batch"] == str(batch) and previous["phase"] == phase
    assert previous["schema"] == "extreme_closed_cell_bottleneck_projection_v2"
    assert previous["tool_sha256"] == sha(Path(__file__).resolve()), "projection producer changed"
    for name, expected in previous["inputs"].items():
        assert sha(Path(name)) == expected["sha256"], "projection input changed: " + name
    print(json.dumps(dict(reused=True, path=str(output), sha256=sha(output))))
    raise SystemExit(0)

paths = dict(plan=batch / "plan.json", review=batch / "independent-review.json",
             receipt=batch / "run/runtime-receipt.json", csv=batch / "run" / phase / "requests.csv",
             raw=batch / "run" / phase / "responses.jsonl.gz", mock=batch / "run/runtime/logs/mock.log")
receipt = json.loads(paths["receipt"].read_bytes())
assert receipt["all_original_instances_exited"] is True, "live or unconfirmed batch refused"
plan = json.loads(paths["plan"].read_bytes())
review = json.loads(paths["review"].read_bytes())
gateway = batch / "run/runtime/logs/gateway-business.log.gz"
if gateway.is_file():
    paths["gateway"] = gateway
inputs = {str(path):dict(bytes=path.stat().st_size, sha256=sha(path)) for path in paths.values()}
decoded = {}


def raw_lines(name):
    path = paths[name]
    opener = gzip.open if path.suffix == ".gz" else open
    digest, count, size = hashlib.sha256(), 0, 0
    with opener(path, "rb") as source:
        for raw in source:
            digest.update(raw); size += len(raw); count += 1
            yield raw
    decoded[name] = dict(bytes=size, lines=count, sha256=digest.hexdigest())


def number(value, divisor=1):
    return float(value) / divisor if value not in (None, "") else None


def quantiles(values):
    values = sorted(v for v in values if v is not None and math.isfinite(v))
    return dict(n=len(values), p50=values[math.ceil(.5*len(values))-1] if values else None,
                p95=values[math.ceil(.95*len(values))-1] if values else None,
                p99=values[math.ceil(.99*len(values))-1] if values else None,
                max=max(values) if values else None)


def mock_stage_header(headers):
    """M13: contract=mock_stage_v1;queue_ms=...;prefill_ms=... .

    Preserve missing/ambiguous/malformed observations. Never infer zero and
    never take a numeric parameter or a different request as the measurement.
    """
    values = []
    if headers is None:
        headers = {}
    if not isinstance(headers, dict):
        return dict(observed=False, raw_values=[], contract=None, queue_wall_ms=None,
                    prefill_wall_ms=None, valid=False, error=dict(type="TypeError", detail="response header object required"),
                    unit="actual Mock monotonic wall milliseconds")
    for key, value in headers.items():
        if key.casefold() == "x-mock-stage-timing":
            values.extend(value if isinstance(value, list) else [value])
    result = dict(observed=bool(values), raw_values=values, contract=None,
                  queue_wall_ms=None, prefill_wall_ms=None, valid=False, error=None,
                  unit="actual Mock monotonic wall milliseconds")
    if not values:
        return result
    try:
        assert len(values) == 1 and isinstance(values[0], str), "one actual stage header required"
        fields = {}
        for entry in values[0].split(";"):
            name, separator, value = entry.strip().partition("=")
            assert separator and name not in fields, "missing or duplicate stage field"
            fields[name] = value.strip()
        assert set(fields) == {"contract", "queue_ms", "prefill_ms"}, "stage header fields differ"
        assert fields["contract"] == "mock_stage_v1", "unsupported stage timing contract"
        queue, prefill = float(fields["queue_ms"]), float(fields["prefill_ms"])
        assert math.isfinite(queue) and queue >= 0 and math.isfinite(prefill) and prefill >= 0, "invalid stage duration"
        result.update(contract=fields["contract"], queue_wall_ms=queue,
                      prefill_wall_ms=prefill, valid=True)
    except (AssertionError, TypeError, ValueError) as exc:
        result["error"] = dict(type=type(exc).__name__, detail=str(exc))
    return result


with paths["csv"].open(encoding="utf-8-sig", newline="") as source:
    clients = {int(row["trace_index"]):row for row in csv.DictReader(source)}
raws = {}
for raw in raw_lines("raw"):
    value = json.loads(raw)
    entity = base64.b64decode(value.get("response_entity_base64", ""), validate=True)
    diagnostics = []
    for line in entity.splitlines():
        if line.startswith(b"data:") and line[5:].strip() != b"[DONE]":
            event = json.loads(line[5:].strip())
            if "mock_diagnostic" in event:
                diagnostics.append(event["mock_diagnostic"])
    assert len(diagnostics) <= 1
    response_error, response_error_decode_failure = None, None
    if isinstance(value.get("response_status"), int) and value["response_status"] >= 400 and entity:
        try:
            parsed_error = json.loads(entity)
            response_error = parsed_error.get("error") if isinstance(parsed_error, dict) else None
        except (TypeError, ValueError) as exc:
            response_error_decode_failure = dict(type=type(exc).__name__, detail=str(exc))
    index = int(value["trace_index"])
    assert index not in raws, "duplicate raw response trace identity"
    raws[index] = dict(request_body_sha256=value.get("request_body_sha256"),
          response_status=value.get("response_status"), capture_error=value.get("capture_error"),
          response_error=response_error, response_error_decode_failure=response_error_decode_failure,
          mock_diagnostic=diagnostics[0] if diagnostics else None,
          record_binding=dict(run_id=value.get("run_id"), trace_index=index,
                              sequence=value.get("sequence"),
                              response_entity_sha256=value.get("response_entity_sha256"),
                              decoded_raw_record_sha256=hashlib.sha256(raw).hexdigest()),
          mock_stage_timing_header=mock_stage_header(value.get("response_headers_redacted", {})))

mock = defaultdict(list)
unkeyed_mock = 0
for raw in raw_lines("mock"):
    at = raw.find(b'{"event":"mock_request_stages"')
    if at >= 0:
        value = json.loads(raw[at:])
        if value.get("request_id"):
            mock[value["request_id"]].append(value)
        else:
            unkeyed_mock += 1
accesses, non_json_gateway = {}, 0
if "gateway" in paths:
    for raw in raw_lines("gateway"):
        if not raw.lstrip().startswith(b"{"):
            non_json_gateway += 1
            continue
        value = json.loads(raw)
        if value.get("msg") == "request":
            assert value["request_id"] not in accesses, "duplicate final Gateway access"
            accesses[value["request_id"]] = value

client_keys = ("dispatch_lag_ns", "request_written_elapsed_ns", "first_response_byte_elapsed_ns",
               "first_content_elapsed_ns", "last_content_elapsed_ns", "total_elapsed_ns")
gateway_keys = ("semantic_query_ms", "queue_wait_ms", "queue_reject", "gateway_decision_started_elapsed_ms",
                "gateway_decision_completed_elapsed_ms", "gateway_dispatch_started_elapsed_ms",
                "first_visible_ttft_ns", "stage_prefill_ms", "stage_queue_wait_ms",
                "status", "terminal", "rate_limit_dimension", "queue_class", "queue_lane",
                "queue_capacity_reason", "queue_capacity_admission_reason", "queue_reentries",
                "queue_redispatch_attempts", "queue_pick_calls", "gateway_dispatch_attempts_elapsed_ms")
mock_keys = ("status", "queue_rule_ms", "queue_wall_ms", "prefill_rule_ms", "prefill_wall_ms",
             "first_content_elapsed_ms", "decode_start_elapsed_ms", "generation_done_elapsed_ms",
             "decode_wall_ms", "decode_sleep_sum_ms", "output_work_units")
stage_keys = {"stage", "reason", "result", "outcome", "hit", "shadow", "failed", "timed_out",
              "duration_ms", "elapsed_ms", "elapsed_us", "candidate_count", "candidates", "selected"}
rows, reason_counts, stage_key_sets = [], Counter(), defaultdict(set)
for index, client in sorted(clients.items()):
    request_id = client["request_id"]
    access = accesses.get(request_id)
    stages = (access or {}).get("l3_diagnostic", {}).get("stages", [])
    projection = []
    for stage in stages:
        label = stage.get("stage", "unknown")
        stage_key_sets[label].update(stage)
        projected = {key:value for key,value in stage.items() if key in stage_keys
                     and not isinstance(value, (dict, list)) and (not isinstance(value, str) or len(value) <= 256)}
        projection.append(projected)
        if label == "final":
            reason_counts[str(stage.get("reason", "unavailable"))] += 1
    row = dict(trace_index=index, request_id=request_id or None, kind=client["kind"],
               request_state=client["request_state"], status_code=number(client["status_code"]),
               error=client["error"], cache_status=client["cache_status"], cache_layer=client["cache_layer"],
               output_units=number(client["completion_tokens"]),
               response_complete=client["response_complete"], raw=raws.get(index),
               client_clock={key:number(client[key]) for key in client_keys},
               gateway_clock={key:access.get(key) for key in gateway_keys} if access else None,
               L3_stages=projection,
               mock_clock=[{key:value.get(key) for key in mock_keys} for value in mock.get(request_id, [])])
    first, last, units = number(client["first_content_elapsed_ns"]), number(client["last_content_elapsed_ns"]), number(client["completion_tokens"])
    row["client_NEW_window_ms_per_workunit"] = ((last-first) / 1e6 / (units-1)
        if client["kind"] == "novel" and client["status_code"] == "200" and not client["error"]
        and client["response_complete"] == "true" and client["request_state"] == "completed"
        and units is not None and units > 1 and first is not None and last is not None else None)
    raw_record = row["raw"] or {}
    header = raw_record.get("mock_stage_timing_header") or {}
    diagnostic = raw_record.get("mock_diagnostic") or {}
    complete = (client["status_code"] == "200" and not client["error"]
                and client["response_complete"] == "true" and client["request_state"] == "completed"
                and client["cache_status"] not in ("HIT", "MERGED")
                and diagnostic.get("contract") == "mock_decode_v1"
                and diagnostic.get("generation_complete") is True
                and diagnostic.get("output_work_unit") == "mock_output_work_unit"
                and type(diagnostic.get("output_work_units")) is int
                and diagnostic["output_work_units"] > 0
                and diagnostic["output_work_units"] == units
                and type(diagnostic.get("decode_wall_ms")) in (int, float)
                and math.isfinite(diagnostic["decode_wall_ms"]) and diagnostic["decode_wall_ms"] > 0)
    row["same_response_Mock_clock"] = dict(
        header_record_binding=raw_record.get("record_binding"),
        queue_wall_ms=header.get("queue_wall_ms"), prefill_wall_ms=header.get("prefill_wall_ms"),
        decode_wall_ms=diagnostic.get("decode_wall_ms"),
        output_work_units=diagnostic.get("output_work_units"),
        output_unit=diagnostic.get("output_work_unit"),
        complete_generation=complete,
        stage_header_valid=header.get("valid", False),
        qualified_stage_calibration=complete and header.get("valid", False),
        scope="Header and complete-generation body from this exact raw response; no synthetic physical request ID.")
    if row["raw"] and row["raw"]["mock_diagnostic"] and len(row["mock_clock"]) == 1:
        actual = row["mock_clock"][0]
        if actual["status"] == "completed":
            assert actual["output_work_units"] == units
            assert abs(actual["decode_wall_ms"]-row["raw"]["mock_diagnostic"]["decode_wall_ms"]) < 1e-7
    rows.append(row)

report = dict(schema="extreme_closed_cell_bottleneck_projection_v2", created_unix_ns=time.time_ns(),
              batch=str(batch), phase=phase, arm=plan["arm"], scenario=plan.get("scenario"),
              rps=plan.get("rps"), experiment_valid=review["experiment_valid"],
              capacity_pass=review.get("capacity_pass"), planned_client_rows=len(clients), actual_raw_rows=len(raws),
              rows=rows, final_L3_reason_counts=dict(reason_counts),
              L3_stage_available_keys={key:sorted(values) for key,values in stage_key_sets.items()},
              gateway_non_json_startup_lines=non_json_gateway, direct_unkeyed_physical_logs=unkeyed_mock,
              decode_accounting=decoded, inputs=inputs, tool_sha256=sha(Path(__file__).resolve()),
              prior_producer_sha256="3d4aa2ffae51901915de860f8653979f7b9768b6572845e4a745fc95f41e1cde",
              stage_header_contract="docs/interfaces/mock-backend.md:64-66; actual queue/prefill wall ms before response bytes",
              interpretation=["All client identities retained, including failed or undispatched rows; missing timings remain null.",
                  "Timing domains are separate. No Client/Gateway/Mock cross-process subtraction or unrelated-P99 subtraction.",
                  "This projection does not replace independent source/response auditing and does not authorize a performance pass.",
                  "Direct Mock has no fabricated physical request IDs. Its own response stage header and complete raw generation diagnostic are bound to the same trace index and raw-record SHA.",
                  "Stage headers alone do not establish complete generation; failed/canceled/incomplete responses do not qualify stage calibration.",
                  "The stage header contains actual queue/prefill wall measurements, not prefill rules, decode sleep sums or a real model token TPOT; unkeyed physical-log attribution remains limited."])
output.parent.mkdir(parents=True, exist_ok=True)
with output.open("x", encoding="utf-8") as target:
    json.dump(report, target, ensure_ascii=True, separators=(",", ":"))
    target.write("\n")
print(json.dumps(dict(reused=False, path=str(output), sha256=sha(output), bytes=output.stat().st_size,
                     planned=len(clients), actual_raw=len(raws))))
