"""Aggregate private CPU request-chain evidence without exporting request records."""

from collections import Counter, defaultdict
import hashlib
import hmac
import json
import math
from pathlib import Path
import re
import statistics


PORTS = (19011, 19012, 19013, 19014)
BACKENDS = dict(zip(("qwen-gpu0-a", "qwen-gpu0-b", "qwen-gpu1-a", "qwen-gpu1-b"), PORTS))
STAGES = ("enqueue", "schedule", "core_first", "sse_first")
CHAIN = ("issue", *STAGES, "client_first")
COMPLETE_PHASES = ("I_to_Q", "Q_to_S", "S_to_E", "E_to_V", "V_to_C")
E_COUNTERS = ("tokens", "request_tokens", "batch_requests", "batch_tokens", "prefill_rows", "decode_rows")
TO_NS = {"ns": 1, "nanoseconds": 1, "us": 1000, "µs": 1000, "microseconds": 1000,
         "ms": 10**6, "milliseconds": 10**6, "s": 10**9, "seconds": 10**9}
PHASES = {
    "enqueue_to_schedule_ms": ("enqueue", "schedule"),
    "schedule_to_core_first_ms": ("schedule", "core_first"),
    "core_first_to_client_first_ms": ("core_first", "client_first"),
    "core_first_to_sse_first_ms": ("core_first", "sse_first"),
    "sse_first_to_client_first_ms": ("sse_first", "client_first"),
}
HASH = re.compile(r"[0-9a-f]{64}").fullmatch
OPENING_NS = 5_000_000_000


def key_hash(secret, value):
    return hmac.new(bytes.fromhex(secret), value.encode("utf-8"), hashlib.sha256).hexdigest()


def is_time(value):
    return type(value) is int and value > 0


def is_hash(value):
    return isinstance(value, str) and HASH(value) is not None


def records(paths, digest):
    for path in paths:
        with path.open("rb") as stream:
            for line in stream:
                digest.update(line)
                if line.strip():
                    try:
                        yield json.loads(line)
                    except ValueError:
                        raise ValueError("Invalid private diagnostic record") from None


def index_rows(rows, identity, *, native=False):
    found, duplicates, unkeyed = {}, set(), 0
    for row in rows:
        fields = (row.get("metadata") or {}) if native else row
        if native and fields.get("benchmark_phase") != "profiling":
            continue
        session, request = fields.get("session_num"), fields.get(identity)
        if type(session) is not int or not isinstance(request, str) or not request:
            unkeyed += 1
            continue
        key = (session, request)
        if key in found:
            duplicates.add(key)
        else:
            found[key] = row
    return found, duplicates, unkeyed


def direct_port(metric):
    trace = metric.get("trace_data") or {}
    headers = trace.get("request_headers") or {}
    host = next((value for key, value in headers.items() if key.lower() == "host"), None)
    if not isinstance(host, str):
        return None
    match = re.fullmatch(r"(?:127\.0\.0\.1|localhost|\[::1\]):(\d+)", host)
    if match is None:
        return None
    port = int(match[1])
    return port if port in PORTS and trace.get("remote_port", port) == port else None


def gateway_retry_evidence(path, request_keys):
    attempts = defaultdict(list)
    digest = hashlib.sha256()
    if not path.is_file():
        return attempts, None
    with path.open("rb") as stream:
        for line in stream:
            digest.update(line)
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("msg") == "request" and row.get("request_id") in request_keys:
                attempts[row["request_id"]].append(row.get("retries", 0))
    return attempts, digest.hexdigest()


def stream_first(raw, secret):
    first = None
    choice_zero = False
    previous = 0
    seen = set()
    for row in raw.get("responses", ()):
        packets = row.get("packets")
        data = ("\n".join(p.get("value", "") for p in packets if p.get("name") == "data")
                if packets is not None else row.get("text", ""))
        if not data or data.strip() == "[DONE]":
            continue
        try:
            message = json.loads(data)
            visible = [choice for choice in message.get("choices", ())
                       if (choice.get("delta") or {}).get("content")]
        except (ValueError, TypeError, AttributeError):
            return None
        if not visible:
            continue
        at, identifier = row.get("perf_ns"), message.get("id")
        if not is_time(at) or at < previous or not isinstance(identifier, str) or not identifier.startswith("chatcmpl-"):
            return None
        if first is None:
            first = at
            choice_zero = (len(visible) == 1 and type(visible[0].get("index")) is int
                           and visible[0]["index"] == 0)
        previous = at
        seen.add(identifier)
    if len(seen) != 1:
        return None
    return first, key_hash(secret, next(iter(seen))), choice_zero


def event_index(events, expected):
    anchors, stage_rows, counts = defaultdict(list), [], Counter()
    digest = hashlib.sha256()
    for row in events:
        digest.update(json.dumps(row, sort_keys=True, separators=(",", ":")).encode() + b"\n")
        kind = row.get("event")
        if kind not in (*STAGES, "anchor"):
            counts["unrecognized"] += 1
            continue
        counts[kind] += 1
        port, pid = row.get("port"), row.get("pid")
        if type(port) is not int or not is_time(pid) or not is_time(row.get("at")):
            counts["invalid_identity_or_time"] += 1
            continue
        if kind == "anchor":
            anchors[port, pid].append(row)
        elif port in PORTS:
            stage_rows.append(row)

    def valid_anchor(rows):
        return bool(rows) and all(
            row.get("process") == "engine" and row.get("boot") == expected.get("boot")
            and row.get("time_ns_id") == expected.get("time_ns_id")
            and type(row.get("perf_bracket_ns")) is int and row["perf_bracket_ns"] >= 0
            for row in rows)

    engine_clock = bool(expected.get("boot") and expected.get("time_ns_id"))
    valid = {key for key, rows in anchors.items() if engine_clock and valid_anchor(rows)}
    by_internal, by_external = defaultdict(list), defaultdict(list)
    link_out, link_in = defaultdict(set), defaultdict(set)
    for rank, row in enumerate(stage_rows):
        port = row["port"]
        external, internal = row.get("external"), row.get("internal")
        if (port, row["pid"]) not in valid:
            counts["unanchored_stage_events"] += 1
            continue
        if is_hash(internal):
            by_internal[port, internal].append((rank, row))
            if is_hash(external):
                link_out[port, internal].add(external)
                link_in[port, external].add(internal)
        if is_hash(external):
            by_external[port, external].append((rank, row))
        if not is_hash(external) and not is_hash(internal):
            counts["stage_events_without_key"] += 1
    counts["valid_engine_anchor_processes"] = len(valid)
    counts["ambiguous_external_keys"] = sum(len(items) != 1 for items in link_in.values())
    counts["ambiguous_internal_keys"] = sum(len(items) != 1 for items in link_out.values())
    return by_internal, by_external, link_out, link_in, counts, digest.hexdigest()


def describe(values, population):
    if not values:
        return dict(n=0, missing=population, mean=None, p50=None, p95=None, p99=None, max=None)
    values.sort()

    def quantile(p):
        index = (len(values) - 1) * p
        low, high = math.floor(index), math.ceil(index)
        return values[low] + (values[high] - values[low]) * (index - low)

    return dict(n=len(values), missing=population - len(values), mean=statistics.mean(values),
                p50=quantile(.50), p95=quantile(.95), p99=quantile(.99), max=values[-1])


def ns_value(value, scale):
    if type(value) in (int, float) and math.isfinite(value) and value >= 0 and scale is not None:
        return round(value * scale)
    return None


def complete_sample(sequence, metric, audited, choice_zero, core_event):
    phases = dict(zip(COMPLETE_PHASES, (b - a for a, b in zip(sequence, sequence[1:]))))
    total = sequence[-1] - sequence[0]
    ttft = (metric.get("metrics") or {}).get("time_to_first_token") or {}
    native = ns_value(ttft.get("value"), TO_NS.get(ttft.get("unit")))
    audited = ns_value((audited or {}).get("ttft_ms"), 10**6)
    return dict(phases=phases, total=total, nonnegative=all(span >= 0 for span in phases.values()),
                residual=sum(phases.values()) - total,
                native_residual=total - native if native is not None else None,
                audited_residual=total - audited if audited is not None else None,
                choice_zero=choice_zero, e_counters={key: core_event[key] for key in E_COUNTERS
                                                    if type(core_event.get(key)) is int and core_event[key] >= 0})


def chain_cohort(keys, exclusions, available, samples, audit, audit_duplicates, retries, role):
    outcome = Counter(exclusions[key] for key in keys if key in exclusions)
    count = len(keys) - outcome["cache_reuse"]
    complete = [samples[key] for key in keys if key in samples]
    measured = len(complete)
    coverage = Counter(stage for key in keys for stage in available[key])
    reliable_audit = [audit[key] for key in keys if key in audit and key not in audit_duplicates]
    truncation = [row["truncated"] for row in reliable_audit if type(row.get("truncated")) is bool]
    result = dict(issued=len(keys), cache_reuse=outcome["cache_reuse"], origin_or_unresolved=count,
                  complete_chains=measured, missing_complete_chains=count - measured,
                  keys_seen={key: dict(observed=coverage[key], missing=count - coverage[key])
                             for key in ("I", "Q", "S", "E", "V", "C")},
                  exclusions=dict(outcome),
                  truncation=dict(observed=len(truncation), missing=len(keys)-len(truncation), truncated=sum(truncation)),
                  nonnegative=dict(checked=measured, violations=sum(not row["nonnegative"] for row in complete),
                                   rejected_order=outcome["nonmonotonic_chain"]),
                  client_first_choice_zero=dict(verified=sum(row["choice_zero"] for row in complete),
                                                missing=sum(not row["choice_zero"] for row in complete)),
                  E_counters={key: describe([row["e_counters"][key] for row in complete
                                             if key in row["e_counters"]], measured) for key in E_COUNTERS},
                  phases_ns={name: describe([row["phases"][name] for row in complete], measured)
                             for name in COMPLETE_PHASES})
    for name, key in (("C_minus_I_ns", "total"), ("sum_phases_minus_C_minus_I_ns", "residual"),
                      ("C_minus_I_minus_native_TTFT_ns", "native_residual"),
                      ("C_minus_I_minus_audited_TTFT_ns", "audited_residual")):
        values = [row[key] for row in complete if row[key] is not None]
        result[name] = describe(values, measured)
        if key.endswith("residual"):
            result[name]["nonzero"] = sum(bool(value) for value in values)
    if role == "G":
        attempts = [retries.get(row.get("request_id"), ()) for row in reliable_audit]
        checked = [item[0] for item in attempts if len(item) == 1 and type(item[0]) is int and item[0] >= 0]
        result["gateway_retries"] = dict(observed=len(checked), missing=len(keys)-len(checked),
                                          retried_requests=sum(bool(value) for value in checked), retries=sum(checked))
    return result


def summarize(root, folder, role, events, *, secret, expected_clock, observe_complete=None):
    if role not in ("D", "G") or len(bytes.fromhex(secret)) < 16:
        raise ValueError("Invalid private diagnostic configuration")
    folder = Path(folder)
    if not folder.is_absolute() and not folder.is_dir():
        folder = Path(root) / folder
    artifacts = folder / "native" / "artifacts"
    filenames = {
        "raw": sorted(artifacts.rglob("profile_export_raw.jsonl")) or sorted(artifacts.rglob("raw_records_*.jsonl")),
        "metrics": sorted(artifacts.rglob("profile_export.jsonl")),
        "audit": [folder / "requests-audited.jsonl"] if (folder / "requests-audited.jsonl").is_file() else [],
    }
    indexes, integrity, hashes = {}, {}, {}
    for name, paths in filenames.items():
        digest = hashlib.sha256()
        rows, duplicate, unkeyed = index_rows(records(paths, digest),
                                              "client_request_id" if name == "audit" else "x_request_id",
                                              native=name != "audit")
        indexes[name] = (rows, duplicate)
        integrity[name] = dict(files=len(paths), unique_keys=len(rows), duplicate_keys=len(duplicate), unkeyed=unkeyed)
        hashes[name] = digest.hexdigest() if paths else None
    raw, raw_duplicates = indexes["raw"]
    metrics, metric_duplicates = indexes["metrics"]
    audit, audit_duplicates = indexes["audit"]
    integrity["raw_only"] = len(raw.keys() - metrics.keys())
    integrity["metrics_only"] = len(metrics.keys() - raw.keys())
    initial = min((row["start_perf_ns"] for row in raw.values() if is_time(row.get("start_perf_ns"))), default=None)
    selected = {key: row for key, row in raw.items() if initial is not None and is_time(row.get("start_perf_ns"))
                and initial <= row["start_perf_ns"] < initial + OPENING_NS}
    issue_order = sorted(selected, key=lambda key: selected[key]["start_perf_ns"])
    first64 = set(issue_order[:64]) if observe_complete is not None else None
    client_bracket = expected_clock.get("perf_bracket_ns")
    client_clock = (expected_clock.get("aiperf_mono_confirmed") is True and bool(expected_clock.get("boot"))
                    and bool(expected_clock.get("time_ns_id")) and type(client_bracket) is int and client_bracket >= 0)
    by_int, by_ext, link_out, link_in, event_counts, hashes["events"] = event_index(events, expected_clock)
    retries = {}
    if role == "G":
        gateway_keys = {audit[key].get("request_id") for key in selected if key in audit}
        gateway_keys.discard(None)
        retries, hashes["gateway"] = gateway_retry_evidence(folder / "gateway.log", gateway_keys)
    outcomes, excluded, candidate = Counter(), {}, {}
    available, complete = defaultdict(set), {}

    def exclude(key, reason):
        outcomes[reason] += 1
        excluded[key] = reason

    for key, row in selected.items():
        record, audited = metrics.get(key), audit.get(key)
        if key in raw_duplicates or key in metric_duplicates or key in audit_duplicates:
            exclude(key, "duplicate_native_or_audit_key")
        elif role == "G" and audited and audited.get("cache_status") in ("HIT", "MERGED"):
            exclude(key, "cache_reuse")
        elif record is None:
            exclude(key, "missing_native_metric")
        else:
            meta = row["metadata"]
            other = record["metadata"]
            if any(not is_time(meta.get(name)) or meta[name] != other.get(name)
                   for name in ("request_start_ns", "request_end_ns")) or meta["request_end_ns"] <= meta["request_start_ns"]:
                exclude(key, "invalid_native_order_or_metadata")
                continue
            port = direct_port(record) if role == "D" else BACKENDS.get((audited or {}).get("backend"))
            if port is None:
                exclude(key, "missing_backend")
                continue
            if role == "G":
                attempts = retries[audited.get("request_id")]
                if len(attempts) != 1 or type(attempts[0]) is not int or attempts[0] < 0:
                    exclude(key, "missing_or_ambiguous_gateway_attempt")
                    continue
                if attempts[0]:
                    exclude(key, "gateway_retry")
                    continue
            first = stream_first(row, secret)
            end = row.get("end_perf_ns")
            if first is None or first[0] < row["start_perf_ns"] or (is_time(end) and first[0] > end):
                exclude(key, "missing_or_ambiguous_visible_sse")
                continue
            candidate[key] = (port, first[1], row["start_perf_ns"], first[0], first[2])
            available[key].add("C")

    occurrences = Counter(item[1] for item in candidate.values())
    external_ports = defaultdict(set)
    for port, external in by_ext:
        external_ports[external].add(port)
    phase_values = {name: [] for name in PHASES}
    stage_missing, stage_multiple = Counter(), Counter()
    chains = 0
    for key, (port, external, start, first, choice_zero) in candidate.items():
        external_key = (port, external)
        linked = link_in[external_key]
        if occurrences[external] != 1 or len(linked) > 1 or len(external_ports[external]) > 1:
            exclude(key, "ambiguous_external_link")
            continue
        if not linked:
            exclude(key, "missing_internal_external_link")
            continue
        internal_key = (port, next(iter(linked)))
        if len(link_out[internal_key]) != 1:
            exclude(key, "ambiguous_internal_link")
            continue
        related = dict(by_int[internal_key] + by_ext[external_key])
        stages = defaultdict(list)
        for item in related.values():
            stages[item["event"]].append(item["at"])
        for stage, letter in zip(STAGES, ("Q", "S", "E", "V")):
            if not stages[stage]:
                stage_missing[stage] += 1
            elif len(stages[stage]) != 1:
                stage_multiple[stage] += 1
            else:
                available[key].add(letter)
        if not client_clock:
            exclude(key, "client_clock_unverified")
            continue
        if any(len(stages[stage]) > 1 for stage in STAGES):
            exclude(key, "multiple_stage_events")
            continue
        times = {"issue": start, "client_first": first,
                 **{stage: values[0] for stage, values in stages.items() if values}}
        sequence = [times[k] for k in CHAIN if k in times]
        if any(a > b for a, b in zip(sequence, sequence[1:])):
            exclude(key, "nonmonotonic_chain")
            continue
        for name, (left, right) in PHASES.items():
            if left in times and right in times:
                phase_values[name].append((times[right] - times[left]) / 1e6)
        if all(stage in times for stage in STAGES):
            chains += 1
            core_event = next(item for item in related.values() if item["event"] == "core_first")
            complete[key] = complete_sample(sequence, metrics[key], audit.get(key), choice_zero, core_event)
            if observe_complete is not None:
                observe_complete(dict(port=port, internal=internal_key[1], external=external,
                                      first64=key in first64, **times))
        else:
            exclude(key, "missing_stage_events")

    for key in selected:
        if excluded.get(key) != "cache_reuse":
            available[key].add("I")
    cohorts = {name: chain_cohort(keys, excluded, available, complete, audit, audit_duplicates, retries, role)
               for name, keys in (("all", issue_order), ("first64", issue_order[:64]), ("later", issue_order[64:]))}

    quality_file = folder / "analysis.json"
    counts = json.loads(quality_file.read_bytes()).get("counts", {}) if quality_file.is_file() else {}
    quality = {key: counts[key] for key in ("requests", "successful", "failed", "truncated",
                "native_raw_records", "native_metric_records", "unique_payloads", "oracle_correct",
                "oracle_wrong", "oracle_unmeasured", "new_cache_reuse", "semantic_hits")
               if type(counts.get(key)) is int}
    if isinstance(counts.get("measurement_errors"), dict):
        quality["measurement_errors"] = sum(value for value in counts["measurement_errors"].values()
                                            if type(value) is int)
    population = len(selected) - outcomes["cache_reuse"]
    return dict(role=role, issue_scope_seconds=5, includes_drain_for_selected_requests=True,
                profiling_raw_requests=len(raw), without_issue_clock=len(raw) - sum(
                    is_time(row.get("start_perf_ns")) for row in raw.values()), opening_requests=len(selected),
                opening_origin_or_unresolved=population, opening_cache_reuse=outcomes["cache_reuse"],
                complete_chains=chains, missing_complete_chains=population - chains,
                phases={key: describe(values, population) for key, values in phase_values.items()},
                exclusions=dict(outcomes), stage_missing=dict(stage_missing), stage_multiple=dict(stage_multiple),
                event_counts=dict(event_counts), native_integrity=integrity, quality=quality,
                client_clock_confirmed=client_clock, client_perf_bracket_ns=client_bracket,
                complete_chain_breakdown=dict(cohorts=cohorts, order="actual start_perf_ns, native raw record order for ties",
                    timestamps=dict(I="client native issue", Q="engine enqueue", S="first observed scheduler return that includes the request",
                                    E="frontend receipt of first engine output with token IDs",
                                    V="first visible upstream SSE frame", C="first visible native client SSE frame"),
                    coverage_scope="Uniquely usable keys in the selected origin or unresolved population. Phase summaries use only complete ordered chains.",
                    S_to_E_scope="Observed host CPU/IPC interval between scheduler return and frontend output processing. GPU kernel timing requires a separate trace.",
                    visible_payload_signatures_bound=False),
                source_sha256=hashes)
