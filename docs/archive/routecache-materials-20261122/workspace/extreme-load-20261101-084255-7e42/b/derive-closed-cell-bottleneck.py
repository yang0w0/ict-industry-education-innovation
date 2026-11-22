"""One-time immutable M16 diagnostic projection; no HTTP/process/service actions.

Usage: python derive-closed-cell-bottleneck.py BATCH OUTPUT_JSON [PHASE]
An existing projection is reused only after every encoded input SHA still matches.
Client, Gateway and Mock timing domains are kept separate, per M11 contract.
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
    raws[int(value["trace_index"])] = dict(request_body_sha256=value.get("request_body_sha256"),
          response_status=value.get("response_status"), capture_error=value.get("capture_error"),
          mock_diagnostic=diagnostics[0] if diagnostics else None)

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
                "first_visible_ttft_ns", "stage_prefill_ms", "stage_queue_wait_ms")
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
    if row["raw"] and row["raw"]["mock_diagnostic"] and len(row["mock_clock"]) == 1:
        actual = row["mock_clock"][0]
        if actual["status"] == "completed":
            assert actual["output_work_units"] == units
            assert abs(actual["decode_wall_ms"]-row["raw"]["mock_diagnostic"]["decode_wall_ms"]) < 1e-7
    rows.append(row)

report = dict(schema="extreme_closed_cell_bottleneck_projection_v1", created_unix_ns=time.time_ns(),
              batch=str(batch), phase=phase, arm=plan["arm"], scenario=plan.get("scenario"),
              rps=plan.get("rps"), experiment_valid=review["experiment_valid"],
              capacity_pass=review.get("capacity_pass"), planned_client_rows=len(clients), actual_raw_rows=len(raws),
              rows=rows, final_L3_reason_counts=dict(reason_counts),
              L3_stage_available_keys={key:sorted(values) for key,values in stage_key_sets.items()},
              gateway_non_json_startup_lines=non_json_gateway, direct_unkeyed_physical_logs=unkeyed_mock,
              decode_accounting=decoded, inputs=inputs, tool_sha256=sha(Path(__file__).resolve()),
              interpretation=["All client identities retained, including failed or undispatched rows; missing timings remain null.",
                  "Timing domains are separate. No Client/Gateway/Mock cross-process subtraction or unrelated-P99 subtraction.",
                  "This projection does not replace independent source/response auditing and does not authorize a performance pass.",
                  "Direct Mock has no fabricated physical request IDs. Raw response diagnostic binds actual per-client generation; unkeyed physical logs remain an attribution limitation."])
output.parent.mkdir(parents=True, exist_ok=True)
with output.open("x", encoding="utf-8") as target:
    json.dump(report, target, ensure_ascii=True, separators=(",", ":"))
    target.write("\n")
print(json.dumps(dict(reused=False, path=str(output), sha256=sha(output), bytes=output.stat().st_size,
                     planned=len(clients), actual_raw=len(raws))))
