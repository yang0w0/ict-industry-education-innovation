"""Read-only, all-planned-request audit for the explicit extreme-load entry.

--- module boundary ---
M16: consumes frozen HTTP evidence; never starts services or changes old judges.
All machine paths are explicit caller inputs. Outputs use exclusive creation.
"""
import argparse
import base64
import bisect
import csv
import gzip
import hashlib
import importlib
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def read_json(path):
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as stream:
        return json.load(stream)


def nearest_rank(values, probability):
    require(0 < probability <= 1, "invalid nearest-rank probability")
    if not values:
        return None
    ordered = sorted(values)
    return ordered[math.ceil(probability * len(ordered)) - 1]


def describe(values, planned=None):
    values = list(values)
    require(all(type(v) in (int, float) and math.isfinite(v) for v in values), "non-finite metric")
    return dict(n=len(values), planned=planned,
                coverage=None if not planned else len(values) / planned,
                p50=nearest_rank(values, .5), p95=nearest_rank(values, .95),
                p99=nearest_rank(values, .99), max=max(values) if values else None,
                p99_rank=math.ceil(.99 * len(values)) if values else None,
                population="observed valid samples; failures remain in planned denominator")


def wall_ns(value):
    require(isinstance(value, str) and value, "missing wall timestamp")
    match = re.fullmatch(r"(.+?)(?:\.(\d+))?(Z|[+-]\d\d:\d\d)", value)
    require(match is not None, "unparseable wall timestamp")
    stamp = datetime.fromisoformat(match[1] + ("+00:00" if match[3] == "Z" else match[3]))
    return int(stamp.timestamp()) * 1000000000 + int((match[2] or "").ljust(9, "0")[:9] or 0)


def inflight_distribution(intervals, start, end):
    """Time-weighted HTTP in-flight counts, clipped to the registered window."""
    require(start < end, "empty concurrency observation window")
    events = defaultdict(int)
    for left, right in intervals:
        require(left <= right, "negative HTTP duration")
        if right <= start or left >= end:
            continue
        events[max(start, left)] += 1
        events[min(end, right)] -= 1
    current, cursor, peak, weights = 0, start, 0, Counter()
    for at in sorted(set(events) | {start, end}):
        weights[current] += at - cursor
        current += events.get(at, 0)
        require(current >= 0, "concurrency accounting underflow")
        peak = max(peak, current)
        cursor = at
    require(sum(weights.values()) == end - start and current == 0, "concurrency duration conservation")
    def quantile(p):
        threshold, cumulative = math.ceil(p * (end - start)), 0
        for count in sorted(weights):
            cumulative += weights[count]
            if cumulative >= threshold:
                return count
    return dict(peak=peak, mean=sum(k * v for k, v in weights.items()) / (end - start),
                p50=quantile(.5), p95=quantile(.95), p99=quantile(.99),
                duration_ns_by_inflight=dict(sorted(weights.items())),
                definition="HTTP-start to terminal; time weighted within formal arrival window")


def backlog_statistics(scheduled, terminals, duration, rps):
    """Frozen final-(duration-10)s one-second outstanding-request rule."""
    require(duration >= 1, "formal duration invalid")
    scheduled, terminals = sorted(scheduled), sorted(terminals)
    values = [bisect.bisect_left(scheduled, second) - bisect.bisect_left(terminals, second)
              for second in range(1, math.ceil(duration) + 1)]
    require(all(value >= 0 for value in values), "terminal precedes planned arrival")
    selected = values[10:]
    if len(selected) < 40:
        return dict(outstanding_at_each_second=values, evaluated=False, passed=None,
                    reason="tool qualification shorter than registered capacity observation")
    xmean = (len(selected) - 1) / 2
    ymean = sum(selected) / len(selected)
    slope = sum((i - xmean) * (v - ymean) for i, v in enumerate(selected)) / sum(
        (i - xmean) ** 2 for i in range(len(selected)))
    delta = sum(selected[-20:]) / 20 - sum(selected[:20]) / 20
    return dict(outstanding_at_each_second=values, evaluated=True, slope_requests_per_second=slope,
                last20_minus_first20=delta, slope_limit=max(.5, .02 * rps),
                mean_difference_limit=max(2, .1 * rps),
                passed=slope <= max(.5, .02 * rps) and delta <= max(2, .1 * rps))


def classify(row):
    if row.get("dispatch_granted") != "true":
        return "undispatched"
    if row.get("terminal_class") == "success":
        return "complete_success"
    status = int(row["status_code"])
    if status in (429, 503):
        return "rejected_" + str(status)
    if status == 504:
        return "http_504_timeout"
    state = " ".join(row.get(key, "") for key in
                     ("terminal_class", "transport_error_class", "transport_error", "control_cause")).lower()
    if "cancel" in state:
        return "client_cancel"
    if "deadline" in state or "timeout" in state or "timed out" in state:
        return "client_transport_timeout"
    if status == 0:
        return "status0_transport_error"
    if status == 200:
        return "incomplete_200"
    return "other_http_error"


def load_judges(judge_root):
    root = Path(judge_root).resolve()
    require(root.is_absolute(), "judge root must be absolute")
    sys.path.insert(0, str(root))
    try:
        raw = importlib.import_module("audit_formal_raw")
        native = importlib.import_module("audit_native_sources")
    finally:
        sys.path.pop(0)
    require(Path(raw.__file__).resolve() == root / "audit_formal_raw.py", "wrong imported raw judge")
    require(Path(native.__file__).resolve() == root / "audit_native_sources.py", "wrong imported native judge")
    return raw, native


def raw_request_check(record, original, plan):
    request = base64.b64decode(record["request_body_base64"], validate=True)
    entity = base64.b64decode(record["response_entity_base64"], validate=True)
    require(digest(request) == record["request_body_sha256"], "captured request hash mismatch")
    require(digest(entity) == record["response_entity_sha256"], "captured response hash mismatch")
    require(len(request) == record["request_body_bytes"], "captured request length mismatch")
    require(len(entity) == record["captured_bytes"] == record["response_entity_bytes"], "captured response length mismatch")
    require(not record["capture_limit_exceeded"], "raw capture limit exceeded")
    body = json.loads(request)
    require(body["messages"] == [{"role": "user", "content": original["prompt"]}], "frozen prompt differs")
    require(body["model"] == plan["model"] and body["max_tokens"] == 512 and
            body["temperature"] == 0 and body["stream"] is True, "generation parameters differ")
    require(record["request_method"] == "POST", "unexpected HTTP method")
    return entity


def phase_audit(out, plan, phase, raw_judge, seen_ids):
    folder = out / phase["name"]
    trace_bytes = Path(phase["trace_path"]).read_bytes()
    require(digest(trace_bytes) == phase["trace_sha256"], "trace hash changed")
    trace = [json.loads(line) for line in trace_bytes.splitlines() if line]
    by_i = {int(item["i"]): item for item in trace}
    require(len(by_i) == len(trace) == phase["count"] and not seen_ids.intersection(by_i), "planned identity/count overlap")
    seen_ids.update(by_i)
    if not (folder / "requests.csv").exists():
        require(not folder.exists() or not any(folder.iterdir()), "missing CSV after phase activity")
        return dict(planned=len(trace), terminal_counts={"phase_not_started": len(trace)},
                    failures=len(trace), complete_success=0, started=False), {}, {}, []
    with (folder / "requests.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    by_row = {int(row["trace_index"]): row for row in rows}
    require(len(by_row) == len(rows) == len(trace) and set(by_row) == set(by_i), "CSV does not preserve every planned identity")
    command = read_json(folder / "client-command.json")["argv"]
    require(command.count("-url") == 1, "client target argument ambiguous")
    target = command[command.index("-url") + 1]
    require(plan["targets"] == [target], "actual client target differs")
    if plan["arm"] == "D":
        require(target == f"http://127.0.0.1:{plan['mock_port']}", "D did not target owned Mock")
    raw_path = folder / "responses.jsonl.gz"
    raw_index_path = Path(str(raw_path) + ".index.jsonl")
    close = read_json(str(raw_path) + ".summary.json")
    require(close["valid"] and not close["error"] and all(close[key] for key in
            ("closed", "gzip_closed", "raw_file_closed", "index_file_closed")), "raw close invalid")
    require(close["compressed_sha256"] == sha(raw_path) and close["index_sha256"] == sha(raw_index_path), "raw/index closed hash differs")
    index_rows = [json.loads(line) for line in raw_index_path.read_bytes().splitlines() if line]
    index = {(row["run_id"], row["trace_index"], row["sequence"]): row for row in index_rows}
    require(len(index) == len(index_rows), "raw index duplicate")
    raw_ids, success_parsed, entities = set(), {}, {}
    with gzip.open(raw_path, "rb") as stream:
        for line in stream:
            record = json.loads(line)
            key = (record["run_id"], record["trace_index"], record["sequence"])
            ident = int(record["trace_index"])
            require(key in index and ident in by_row and ident not in raw_ids, "unknown or duplicate raw identity")
            row, ix = by_row[ident], index[key]
            require(record["run_id"] == row["run_id"] == ix["run_id"], "raw actor identity mismatch")
            require(record["response_status"] == int(row["status_code"]) == ix["response_status"], "raw HTTP status mismatch")
            require(row["terminal_class"] == ix["terminal_class"], "raw terminal class mismatch")
            require(row["target_url"] == ix["target_url"] == target and
                    record["target_url"] == target + "/v1/chat/completions", "raw target mismatch")
            entity = raw_request_check(record, by_i[ident], plan)
            if row["terminal_class"] == "success":
                require(not record["capture_error"] and not record["response_close_error"], "successful body capture error")
                require(int(row["status_code"]) == 200 and row["response_complete"] == "true" and
                        row["output_units_valid"] == "true" and not row["error"] and
                        row["first_content_observed"] == "true", "false successful terminal")
                parsed = raw_judge.inspect_record(record, by_i[ident], plan["arm"])
                require(not parsed["new_reuse_forbidden"], "definite forbidden NEW reuse")
                units = parsed["body"]["usage"]["completion_tokens"]
                require(units == int(row["completion_tokens"]) == ix["completion_tokens"], "actual workunit count differs")
                require(ix["response_complete"] and ix["output_units_valid"], "raw index success incomplete")
                first, last = int(row["first_content_elapsed_ns"]), int(row["last_content_elapsed_ns"])
                require(first == ix["first_content_elapsed_ns"] and last == ix["last_content_elapsed_ns"] and
                        0 <= first <= last <= int(row["total_elapsed_ns"]), "body timing differs")
                success_parsed[ident] = parsed
            else:
                require(row["dispatch_granted"] == "true" and bool(row["http_started_at"]), "raw failed request was not started")
            raw_ids.add(ident)
            entities[ident] = dict(cache_status=raw_judge.header(record["response_headers_redacted"], "x-cache-status"),
                                   cache_layer=raw_judge.header(record["response_headers_redacted"], "x-cache-layer"))
    require(len(raw_ids) == len(index_rows) == close["records"] == close["terminal_records"], "raw/index conservation")
    control, runner = read_json(folder / "requests_control.json"), read_json(folder / "runner-result.json")
    require(control["state"] == "FINALIZED" and control["accounting_complete"] and control["outputs_flushed"] and
            control["granted_after_stop"] == 0 and not control["errors"], "stop/accounting close invalid")
    require(runner["client_finished"] and not runner["forced"] and not runner["fallback_used"] and
            not runner["evidence_may_be_missing"] and not runner["errors"], "runner lifecycle invalid")
    terminals, categories = Counter(), Counter()
    ttft, e2e, lateness, generation, units, intervals, schedules, completion = [], [], [], [], Counter(), [], [], []
    observed_first, all_write, clock_differences, new_count, effective, started, granted = [], [], [], 0, 0, 0, 0
    epoch = min(wall_ns(row["scheduled_at"]) - round(float(by_i[i]["at_ms"]) * 1e6)
                for i, row in by_row.items())
    duration = float(plan["formal_seconds"]) if phase["name"] == "formal" else max(
        1., max(float(item["at_ms"]) / 1000 for item in trace) + 1. / max(1., float(plan["rps"])))
    arrivals = []
    for ident, row in by_row.items():
        original = by_i[ident]
        state, is_granted, is_started = row["terminal_class"], row["dispatch_granted"] == "true", bool(row["http_started_at"])
        terminals[state] += 1
        categories[classify(row)] += 1
        new_count += original["kind"] == "novel"
        scheduled = (wall_ns(row["scheduled_at"]) - epoch) / 1e9
        require(abs(scheduled - float(original["at_ms"]) / 1000) < .00001, "planned arrival trajectory differs")
        schedules.append(scheduled)
        if not is_granted:
            require(not is_started and not row["dispatch_granted_at"] and not row["terminal_at"] and ident not in raw_ids,
                    "undispatched request has qualification/HTTP/raw timestamps")
            continue
        granted += 1
        require(bool(row["dispatch_granted_at"]) and bool(row["terminal_at"]), "granted request lacks terminal")
        if is_started:
            require(ident in raw_ids, "started HTTP request raw evidence absent")
            start, finish = wall_ns(row["http_started_at"]), wall_ns(row["terminal_at"])
            intervals.append((start, finish))
            arrivals.append((start - epoch) / 1e9)
            completion.append((finish - epoch) / 1e9)
            started += 1
            require(int(row["total_elapsed_ns"]) >= 0 and finish >= start, "negative HTTP duration")
            clock_differences.append((finish - start - int(row["total_elapsed_ns"])) / 1e6)
        else:
            require(ident not in raw_ids, "pre-HTTP terminal has raw request")
        lag = int(row["dispatch_lag_ns"])
        require(lag >= 0, "negative dispatch lag")
        lateness.append(lag / 1e6)
        if row["first_content_observed"] == "true":
            observed_first.append(int(row["first_content_elapsed_ns"]) / 1e6)
        if row["request_written_observed"] == "true":
            all_write.append(int(row["request_written_elapsed_ns"]) / 1e6)
        if state != "success":
            continue
        parsed = success_parsed[ident]
        actual_units = parsed["body"]["usage"]["completion_tokens"]
        first, last = int(row["first_content_elapsed_ns"]), int(row["last_content_elapsed_ns"])
        ttft.append(first / 1e6)
        e2e.append((lag + first) / 1e6)
        units[actual_units] += 1
        is_new = original["kind"] == "novel"
        window = None
        if is_new:
            require(row["client_tpot_state"] == "valid", "NEW timing invalid")
            window = (last - first) / 1e6 / (actual_units - 1)
            generation.append(window)
        if (lag + first) / 1e6 <= 1500 and (not is_new or window <= 35) and int(row["total_elapsed_ns"]) <= 30000000000:
            effective += 1
    require(control["planned"] == len(trace) and control["granted"] == granted and
            control["not_dispatched"] == len(trace) - granted and
            control["terminals"] == dict(Counter(row["terminal_class"] for row in by_row.values()
                                                if row["dispatch_granted"] == "true")), "control/CSV count mismatch")
    require(control["terminal_count"] == granted, "control terminal count differs")
    if control.get("stop_acknowledged"):
        ack = int(control["stop_acknowledged"]["elapsed_ns"])
        require(all(int(row["dispatch_granted_elapsed_ns"]) <= ack for row in by_row.values()
                    if row["dispatch_granted"] == "true"), "dispatch qualification after stop acknowledgment")
    bins = [0] * max(1, math.ceil(duration))
    for at in arrivals:
        if 0 <= at < duration:
            bins[min(len(bins) - 1, int(at))] += 1
    planned_bins = [0] * len(bins)
    for at in schedules:
        if 0 <= at < duration:
            planned_bins[min(len(bins) - 1, int(at))] += 1
    bucket_tolerance = max(2, .05 * float(plan["rps"]))
    bucket_fraction = sum(abs(a - b) <= bucket_tolerance for a, b in zip(bins, planned_bins)) / len(bins)
    lag_stats = describe(lateness, len(trace))
    arrival_valid = bool(started == len(trace) and lag_stats["p99"] is not None and
                         lag_stats["p99"] <= 50 and lag_stats["max"] <= 250 and bucket_fraction >= .95)
    failures = len(trace) - terminals.get("success", 0)
    result = dict(planned=len(trace), granted=granted, actual_HTTP_started=started, raw=len(raw_ids), started=True,
                  complete_success=terminals.get("success", 0), failures=failures,
                  failure_rate=failures / len(trace), terminal_counts=dict(terminals), failure_categories=dict(categories),
                  preregistered_NEW=new_count, actual_NEW_generation_samples=len(generation),
                  TTFT_success_ms=describe(ttft, len(trace)), planned_to_first_success_ms=describe(e2e, len(trace)),
                  first_content_all_observed_ms=describe(observed_first, len(trace)),
                  NEW_window_ms_per_Mock_workunit=describe(generation, new_count),
                  NEW_window_applicability="applicable" if new_count else "not_applicable_no_preregistered_NEW",
                  actual_workunit_distribution=dict(sorted(units.items())), dispatch_lateness_ms=lag_stats,
                  request_written_elapsed_ms=describe(all_write, len(trace)),
                  HTTP_wall_duration_minus_original_total_ms=describe(clock_differences, len(trace)),
                  actual_HTTP_arrival_rate=started / duration, actual_HTTP_started_within_window=sum(bins),
                  per_second_planned=planned_bins, per_second_HTTP_started=bins,
                  arrival_bucket_tolerance_requests=bucket_tolerance, arrival_matching_bucket_fraction=bucket_fraction,
                  arrival_precision_pass=arrival_valid, complete_success_throughput=terminals.get("success", 0) / duration,
                  effective_throughput=effective / duration, effective_success_count=effective,
                  effective_definition="success, planned-to-first <=1500ms, NEW window <=35ms/workunit, HTTP total <=30s",
                  actual_concurrency=inflight_distribution(intervals, epoch, epoch + round(duration * 1e9)),
                  backlog=backlog_statistics(schedules, completion, duration, float(plan["rps"])),
                  cache_classification=dict(Counter(str((value["cache_status"], value["cache_layer"])) for value in entities.values())),
                  control=dict(granted_after_stop=control["granted_after_stop"], not_dispatched=control["not_dispatched"],
                               drain_timed_out=control["drain_timed_out"], outcome=control["outcome"],
                               child_returncode=runner["child_returncode"]),
                  raw_sha256=sha(raw_path), index_sha256=sha(raw_index_path), csv_sha256=sha(folder / "requests.csv"))
    return result, by_row, success_parsed, trace


def audit_source_ledger(out, plan, all_rows):
    if plan["arm"] in ("D", "G"):
        return dict(valid=True, applicability="no cache; complete raw generation independently decoded and cache headers checked")
    path = out / "source-ledger.json.gz"
    ledger = read_json(path)
    decisions, failures = ledger["decisions"], ledger["failures"]
    seen, counts = set(), Counter()
    for item in decisions:
        ident = item["identity"]
        key = (ident["stage"], int(ident["trace_index"]))
        require(key in all_rows and key not in seen, "source decision duplicate/unknown identity")
        row = all_rows[key]
        require(row["terminal_class"] == "success", "source decision incorrectly counts a failed request")
        require(item["state"] in ("valid_generation", "valid_native_source"), "unproven or incorrect source decision")
        counts[item["state"]] += 1
        seen.add(key)
    for item in failures:
        ident = item.get("identity") or {}
        key = (ident.get("stage", item.get("phase")), int(ident.get("trace_index", item.get("trace_index"))))
        require(key in all_rows and key not in seen, "source failure duplicate/unknown identity")
        row = all_rows[key]
        require(row["terminal_class"] != "success", "actual success omitted from source audit")
        require((item.get("state") == "raw_response_unobserved" and not row["http_started_at"]) or
                item.get("reason") == "actual request not complete HTTP200", "source audit failure is not mere business failure")
        seen.add(key)
    require(seen == set(all_rows), "source audit does not cover every planned identity")
    return dict(valid=True, decisions=dict(counts), actual_failures_preserved=len(failures),
                source_ledger_sha256=sha(path), independently_native_verified=False)


def audit_native_successes(out, plan, all_rows, judge):
    """New failure-tolerant checker using unchanged v9 decoding helpers.

    Only genuinely failed CSV identities are excluded from successful delivery
    proofs. All native writes/reads/close events and original raw remain audited.
    The same unique enqueue, seven scopes, TTL and full projection rules apply.
    """
    summary = read_json(out / "runtime-receipt.json")
    close = summary["stack_close"]
    native_limit = plan["source_limits"]["max_body_bytes"]
    require(native_limit in (2097152, 8388608), "native decoded bound not registered")
    log_bytes, log_representation = judge.read_gateway_log(out, plan, close)
    accesses = {}
    for line in log_bytes.splitlines():
        if not line.startswith(b"{"):
            continue
        row = json.loads(line)
        if "request_id" in row and "l3_diagnostic" in row:
            require(row["request_id"] not in accesses, "duplicate actual Gateway request id")
            accesses[row["request_id"]] = row
    clients, origins, failures_excluded = [], [], 0
    for phase in plan["phases"]:
        trace = {row["i"]: row for row in map(json.loads, Path(phase["trace_path"]).read_bytes().splitlines())}
        raw_path = out / phase["name"] / "responses.jsonl.gz"
        if not raw_path.exists():
            continue
        with gzip.open(raw_path, "rb") as stream:
            for line in stream:
                row = json.loads(line)
                key = (phase["name"], int(row["trace_index"]))
                require(key in all_rows, "native audit unknown CSV identity")
                if all_rows[key]["terminal_class"] != "success":
                    failures_excluded += 1
                    continue
                require(row["response_status"] == 200, "false native successful response")
                parsed = judge.decode_stream(base64.b64decode(row["response_entity_base64"], validate=True))
                request_id = judge.header(row["response_headers_redacted"], "x-request-id")
                require(request_id in accesses, "successful client lacks actual Gateway access")
                access = accesses[request_id]
                stages = access["l3_diagnostic"]["stages"]
                ident = int(row["trace_index"])
                item = dict(global_i=ident, phase=phase["name"], intent_id=trace[ident]["intent_id"],
                            request_id=request_id, body=judge.stream_body(parsed),
                            status=judge.header(row["response_headers_redacted"], "x-cache-status"),
                            layer=judge.header(row["response_headers_redacted"], "x-cache-layer"),
                            selected=[s for s in stages if s.get("stage") == "source_selected"],
                            enqueues=[s["profile_enqueue"] for s in stages if "profile_enqueue" in s])
                require(item["status"] != "MERGED" and item["layer"] not in ("L1", "L2"),
                        "exact/inflight provenance not independently observed")
                clients.append(item)
                if item["enqueues"]:
                    require(len(item["enqueues"]) == 1 and item["status"] == "MISS", "origin enqueue is not unique actual MISS")
                    origins.append(item)
    origin_index = defaultdict(list)
    for origin in origins:
        enqueue = origin["enqueues"][0]
        origin_index[(enqueue["full_value_sha256"], canon(enqueue["queue_input_scopes"]))].append(origin)
    capture = close["native_capture"]
    event_path = Path(close["native_events_path"])
    require(capture["capture_valid"] and capture["closed"] and capture["events_dropped"] == 0, "native capture loss/close")
    operations, events = {}, 0
    with gzip.open(event_path, "rb") as stream:
        for line in stream:
            event = json.loads(line)
            events += 1
            require(event["sequence_id"] == events and event["clock_id"] == capture["clock_id"], "native actor/sequence mismatch")
            operation = operations.setdefault(event["operation_id"], {})
            require(event["kind"] not in operation, "duplicate native operation phase")
            operation[event["kind"]] = event
    require(events == capture["events"] == capture["written"], "native event conservation")
    versions, versions_by_id, indexes, vector_readbacks = {}, defaultdict(list), [], 0
    for operation in operations.values():
        require(set(operation) == {"native_request", "native_response", "native_transport_closed"}, "native final watermark missing")
        req, res, end = (operation[k] for k in ("native_request", "native_response", "native_transport_closed"))
        require(req["sequence_id"] < res["sequence_id"] < end["sequence_id"] and end["error"] is None,
                "native transport failed or closed out of order")
        request, response = judge.decoded_event(req, native_limit), judge.decoded_event(res, native_limit)
        route = req["target_path"].split("?", 1)[0]
        require(route == "/collections/" + plan["collection"] or route.startswith("/collections/" + plan["collection"] + "/"),
                "native operation escaped owned collection")
        status = res.get("status", res.get("http_status", res.get("status_code")))
        if req["method"] == "PUT" and route.endswith("/index"):
            require(status == 200 and response["status"] == "ok" and response["result"]["status"] == "completed", "native keyword PUT failed")
            indexes.append(dict(field=request["field_name"], schema=request["field_schema"]))
        for point in judge.points(request if req["method"] == "PUT" and route.endswith("/points") else None):
            payload, vector = point["payload"], point["vector"]
            value = base64.b64decode(payload["value"], validate=True)
            body = json.loads(value)
            require(payload["profile_identity_version"] == "v2" and payload["expires_at"] - payload["stored_at"] == 86400, "native identity/TTL changed")
            require(all(isinstance(payload.get(k), str) and payload[k] for k in judge.SCOPES), "native scopes missing")
            require(len(vector) == 512 and any(vector) and all(type(x) in (int, float) and math.isfinite(x) for x in vector), "actual vector invalid")
            candidates = origin_index.get((digest(value), canon({k: payload[k] for k in judge.SCOPES})), [])
            require(len(candidates) == 1, "native submitted source lacks unique real enqueue")
            origin = candidates[0]
            enqueue = origin["enqueues"][0]
            require(enqueue["accepted"] is True and enqueue["value_bytes"] == len(value), "native value/origin enqueue metadata mismatch")
            require(enqueue["value_available_before_queue_unix_ns"] <= req["event_unix_ns"] and canon(body) == canon(origin["body"]), "full origin unavailable before submit")
            key = digest(canon(dict(id=point["id"], payload=payload)))
            if key not in versions:
                version = dict(point=point, origin=origin, value_sha256=digest(value), body=body,
                               submit_sequence=req["sequence_id"], reads=[])
                versions[key] = version
                versions_by_id[point["id"]].append(version)
        for point in judge.points(response):
            observed = point["payload"]
            require(set(judge.SCOPES) | {"value", "stored_at", "expires_at", "profile_identity_version"} <= set(observed), "native actual read incomplete")
            for version in versions_by_id.get(point["id"], []):
                if not all(k in version["point"]["payload"] and canon(version["point"]["payload"][k]) == canon(v) for k, v in observed.items()):
                    continue
                missing = set(version["point"]["payload"]) - set(observed)
                view = (request or {}).get("with_payload")
                excludes = view.get("exclude", []) if isinstance(view, dict) else []
                require(missing <= set(excludes), "unobserved native fields lack actual projection")
                require(version["submit_sequence"] < req["sequence_id"], "native read before submit")
                version["reads"].append(res["event_unix_ns"])
                if isinstance(point.get("vector"), list):
                    require(len(point["vector"]) == 512 and all(type(x) in (int, float) and math.isfinite(x) for x in point["vector"]), "vector readback invalid")
                    require(max(abs(a - b) for a, b in zip(point["vector"], version["point"]["vector"])) <= 2e-6, "actual vector readback mismatch")
                    vector_readbacks += 1
    hits = 0
    proof_hash = hashlib.sha256()
    for client in clients:
        if client["status"] != "HIT":
            continue
        require(client["layer"] == "L3" and len(client["selected"]) == 1, "unproven selected source")
        selected = client["selected"][0]
        require(selected["query_scopes"] == selected["selected_scopes"], "selected/query scope mismatch")
        candidates = [v for v in versions_by_id.get(selected["actual_point_id"], [])
                      if v["value_sha256"] == selected["value_sha256"]
                      and {k: v["point"]["payload"][k] for k in judge.SCOPES} == selected["selected_scopes"]
                      and any(at <= selected["snapshot_check_unix_ns"] for at in v["reads"])]
        require(len(candidates) == 1, "selected native version not uniquely actually read before snapshot")
        version = candidates[0]
        payload, origin = version["point"]["payload"], version["origin"]
        require(payload["stored_at"] * 1000000000 == selected["stored_at_unix_ns"] and
                payload["expires_at"] * 1000000000 == selected["expires_at_unix_ns"], "native snapshot TTL mismatch")
        require(selected["stored_at_unix_ns"] <= selected["snapshot_check_unix_ns"] < selected["expires_at_unix_ns"] and selected["unexpired_at_snapshot"], "expired source")
        require(origin["intent_id"] == client["intent_id"] and origin["global_i"] != client["global_i"], "wrong/self source intent")
        require(canon(judge.projection(version["body"])) == canon(judge.projection(client["body"])), "source full projection differs")
        proof_hash.update(canon(dict(ident=client["global_i"], source=origin["global_i"], value=version["value_sha256"], snapshot=selected["snapshot_check_unix_ns"])) + b"\n")
        hits += 1
    return dict(valid=True, actual_success_clients=len(clients), failed_raw_excluded=failures_excluded,
                native_events=events, native_operations=len(operations), actual_versions=len(versions),
                actual_vector_readbacks=vector_readbacks, keyword_indexes=indexes,
                independently_verified_L3_hits=hits, ordered_proof_sha256=proof_hash.hexdigest(),
                native_events_sha256=sha(event_path), gateway_decoded_sha256=log_representation["decoded_sha256"],
                boundary="No altered old judge; failed business identities remain in raw/CSV denominator. Exact/MERGED provenance still unsupported and invalid.")


def audit_batch(out, judge_root=None):
    audit_started, audit_cpu_started = time.monotonic_ns(), time.process_time_ns()
    out = Path(out).resolve()
    plan = read_json(out / "frozen-plan.json")
    require(plan["schema"] == "extreme_load_batch_v1" and plan["arm"] in ("D", "G", "O"), "wrong frozen batch schema/arm")
    require(plan["max_tokens"] == 512 and plan["request_timeout_seconds"] == 30 and plan["drain_seconds"] == 30,
            "frozen output/deadline/drain changed")
    judge_root = judge_root or plan.get("judge_root")
    require(judge_root is not None, "explicit frozen judge root required")
    raw_judge, native_judge = load_judges(judge_root)
    before = sha(out / "frozen-plan.json")
    result = dict(schema="extreme_load_independent_audit_v1", run_id=plan["run_id"], arm=plan["arm"],
                  rps=plan["rps"], formal_seconds=plan["formal_seconds"], scenario=plan["scenario"],
                  rng_seed=plan["rng_seed"],
                  formal_trace_sha256=next(phase["trace_sha256"] for phase in plan["phases"] if phase["name"] == "formal"),
                  plan_sha256=before, protocol_sha256=plan["protocol_sha256"],
                  auditor_sha256=sha(Path(__file__)), raw_judge_sha256=sha(Path(raw_judge.__file__)),
                  native_helpers_sha256=sha(Path(native_judge.__file__)), errors=[], phases={},
                  experiment_valid=False, capacity_pass=False, performance_target_pass=None,
                  overload_recovery_pass=None, created_unix_ns=time.time_ns())
    seen_ids, all_rows = set(), {}
    try:
        master = Path(plan["master_root"])
        require(master.is_absolute(), "absolute experiment root required")
        protocol_path = master / "protocol.json"
        require(sha(protocol_path) == plan["protocol_sha256"], "frozen protocol changed")
        protocol = read_json(protocol_path)
        require(protocol.get("ordinary_performance_entry_enabled") is False, "ordinary entry unexpectedly open")
        manifest_path = master / "source-manifest.json"
        require(sha(manifest_path) == protocol["source_manifest_sha256"], "frozen source manifest changed")
        manifest = read_json(manifest_path)
        require(all(sha(item["path"]) == item["sha256"] for item in manifest["sources"]), "frozen source identity drift")
        require(all(sha(item["path"]) == item["sha256"] for item in plan["assets"].values()), "frozen binary/model identity drift")
        result["independent_identity_checks"] = dict(source_files=len(manifest["sources"]), assets=len(plan["assets"]), valid=True)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        result["errors"].append(dict(gate="frozen_identity", reason=str(exc)))
    for phase in plan["phases"]:
        try:
            report, rows, _, _ = phase_audit(out, plan, phase, raw_judge, seen_ids)
            result["phases"][phase["name"]] = report
            all_rows.update({(phase["name"], ident): row for ident, row in rows.items()})
        except (ValueError, KeyError, TypeError, OSError, UnicodeError, AssertionError) as exc:
            result["errors"].append(dict(gate="raw_or_control", phase=phase["name"], reason=str(exc)))
    require(len(seen_ids) == plan["business_chat_cap"], "planned denominator does not close")
    try:
        result["source_ledger"] = audit_source_ledger(out, plan, all_rows)
        if plan["arm"] == "O":
            result["native_sources"] = audit_native_successes(out, plan, all_rows, native_judge)
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, AssertionError) as exc:
        result["errors"].append(dict(gate="source", reason=str(exc)))
    try:
        runtime = read_json(out / "runtime-receipt.json")
        for gate in ("source_hashes_stable", "asset_hashes_stable", "all_original_instances_exited", "unforced", "resources_valid"):
            require(runtime.get(gate) is True, "runtime " + gate + " not proven")
        result["runtime_receipt_sha256"] = sha(out / "runtime-receipt.json")
        result["runtime_gates"] = {key: runtime[key] for key in
            ("source_hashes_stable", "asset_hashes_stable", "all_original_instances_exited", "unforced", "resources_valid")}
    except (ValueError, KeyError, TypeError, OSError) as exc:
        result["errors"].append(dict(gate="runtime", reason=str(exc)))
    require(sha(out / "frozen-plan.json") == before, "frozen plan mutated during independent audit")
    result["planned"] = plan["business_chat_cap"]
    result["actual_HTTP_started"] = sum(p.get("actual_HTTP_started", 0) for p in result["phases"].values())
    result["complete_success"] = sum(p.get("complete_success", 0) for p in result["phases"].values())
    result["all_planned_failure_or_undispatched"] = result["planned"] - result["complete_success"]
    result["experiment_valid"] = not result["errors"] and len(result["phases"]) == len(plan["phases"])
    formal = result["phases"].get("formal", {})
    if formal.get("started"):
        gates = dict(all_planned_complete_success=result["all_planned_failure_or_undispatched"] == 0,
                     TTFT=formal["TTFT_success_ms"]["p99"] is not None and formal["TTFT_success_ms"]["p99"] <= 1500,
                     NEW_complete=formal["actual_NEW_generation_samples"] == formal["preregistered_NEW"],
                     NEW_window=(formal["NEW_window_ms_per_Mock_workunit"]["p99"] is not None and
                                 formal["NEW_window_ms_per_Mock_workunit"]["p99"] <= 35) if formal["preregistered_NEW"] else True,
                     no_sustained_backlog=formal["backlog"].get("passed") is True,
                     generator_arrival_precision=formal["arrival_precision_pass"])
        result["capacity_gates"] = gates
        result["capacity_pass"] = result["experiment_valid"] and all(gates.values())
    result["interpretation"] = "Mock work units only. Capacity, paired performance and overload recovery are separate verdicts. No missing latency becomes zero."
    result["audit_wall_ns"] = time.monotonic_ns() - audit_started
    result["audit_cpu_ns"] = time.process_time_ns() - audit_cpu_started
    return result


def paired_performance(direct, baseline, optimized):
    """No comparison of residual successful P99 when a stable arm has failed."""
    require(baseline["arm"] == "G" and optimized["arm"] == "O", "primary paired arms invalid")
    keys = ("rps", "formal_seconds", "scenario", "protocol_sha256", "rng_seed", "formal_trace_sha256")
    for key in keys:
        require(key in baseline and key in optimized and baseline[key] == optimized[key], "primary paired " + key + " differs")
    result = dict(GO=None, DO=None, performance_target_pass=False, unavailable_comparisons={})
    for name, base in (("GO", baseline), ("DO", direct)):
        if base is None or (name == "DO" and (base.get("arm") != "D" or
                any(key not in base or base[key] != optimized[key] for key in keys))):
            result["unavailable_comparisons"][name] = "Direct arm absent or does not match the frozen paired workload/seed."
            continue
        if not all(item["experiment_valid"] and item["capacity_pass"] for item in (base, optimized)):
            result["unavailable_comparisons"][name] = "This comparison has an invalid or unstable arm; retain goodput/failure/capacity results."
            continue
        first = base["phases"]["formal"]
        second = optimized["phases"]["formal"]
        a, b = first["TTFT_success_ms"]["p99"], second["TTFT_success_ms"]["p99"]
        x, y = first["NEW_window_ms_per_Mock_workunit"]["p99"], second["NEW_window_ms_per_Mock_workunit"]["p99"]
        require(a > 0 and x is not None and x > 0 and y is not None, "paired NEW comparison unavailable")
        result[name] = dict(TTFT_reduction=1 - b / a, NEW_window_reduction=1 - y / x,
                            effective_throughput_ratio=(second["effective_throughput"] / first["effective_throughput"])
                            if first["effective_throughput"] else None,
                            TTFT_50_pass=1 - b / a >= .5, NEW_30_pass=1 - y / x >= .3)
    result["performance_target_pass"] = bool(result["GO"] and result["GO"]["TTFT_50_pass"] and result["GO"]["NEW_30_pass"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--judge-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = audit_batch(args.batch, args.judge_root)
    encoded = canon(result) + b"\n"
    with args.out.open("xb") as output:
        output.write(encoded)
    print(json.dumps({key: result[key] for key in
                      ("run_id", "experiment_valid", "capacity_pass", "all_planned_failure_or_undispatched", "errors")}))
    return 0 if result["experiment_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
