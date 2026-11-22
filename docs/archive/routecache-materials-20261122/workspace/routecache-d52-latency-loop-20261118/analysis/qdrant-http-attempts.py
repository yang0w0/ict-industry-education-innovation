"""Reduce locally archived C32 Qdrant HTTP observations to numeric aggregates."""
import argparse
import ast
from collections import Counter
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
WINDOW = "C32-qdrant-http-20261118-a-r1-G"
RECEIPT = HERE.parent / "candidate/qdrant-http-observer/receipt.json"
SPLIT_NS = 40_000_000
LIMITS = [100_000, 1_000_000, 5_000_000, 10_000_000, 20_000_000, SPLIT_NS, 100_000_000, 250_000_000]
ACQUIRE, WRITE, FIRST = "get_to_got_conn_ns", "got_conn_to_wrote_request_ns", "wrote_request_to_first_byte_ns"
TO_WRITE, TO_FIRST = "do_to_wrote_request_ns", "do_to_first_byte_ns"
WALL, HEADERS, DECODE = "wall_ns", "do_to_headers_ns", "headers_to_full_decode_ns"
PHASES = (WALL, ACQUIRE, WRITE, FIRST, TO_WRITE, TO_FIRST, HEADERS, DECODE)
OUTCOMES = ("completed", "failed", "canceled", "deadline")
COUNTERS = ("started", "finished", *OUTCOMES, "get_conn_calls", "wrote_request_calls")
MODES = ("new", "direct", "join", "rejected", "refresh_retry")
CONNECTIONS = ("reused_idle", "reused_busy", "reused_idle_unknown", "fresh", "unknown")


def stage_helpers():
    # Reuse the portable helpers without loading the benchmark-only native parser.
    tree = ast.parse((HERE / "stage_breakdown.py").read_bytes())
    return "\n\n".join(ast.unparse(node) for node in tree.body
                       if isinstance(node, ast.FunctionDef) and node.name in {"dist", "slow_ttft"})


def collector_source(window=WINDOW, sha=None):
    """Build stdin source for analyze_remote.collect(window, source). No I/O to the host here."""
    source = Path(__file__).read_text(encoding="utf-8").rsplit('\nif __name__ == "__main__":', 1)[0]
    return (source.replace('HERE = Path(__file__).resolve().parent', 'HERE = Path.cwd()', 1)
            + "\n" + stage_helpers()
            + f"\nprint(json.dumps(reduce(Path(sys.argv[1]), {(sha or observer_sha())!r}, dist, slow_ttft, expected_window={window!r}), allow_nan=False))\n").encode()


def count(value):
    return value if type(value) is int and value >= 0 else None


def read(path):
    return json.loads(path.read_bytes())


def observer_sha():
    sha = read(RECEIPT)["candidate_sha256"]
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise ValueError("Invalid observer receipt SHA")
    return sha


def native_rows(folder):
    raw = folder / "requests-audited.jsonl"
    safe = folder / "requests-audited.safe.jsonl"
    hashed = not raw.is_file()
    proof_path = folder / "safe-export.json"
    if not raw.is_file() and not safe.is_file():
        raise ValueError("Native audited request records are required")
    payload = (safe if hashed else raw).read_bytes()
    rows = [json.loads(line) for line in payload.splitlines() if line.strip()]
    if hashed or proof_path.is_file():
        proof = read(proof_path)
        entry = proof["files"][safe.name]
        digest = entry["output_sha256" if hashed else "source_sha256"]
        if (proof["schema"] != "routecache.d52.safe-evidence.v1" or proof["arm"] != folder.name
                or entry["source"] != raw.name or digest != hashlib.sha256(payload).hexdigest()
                or entry["rows"] != len(rows)):
            raise ValueError("Native audit export receipt mismatch")
    if not rows or any(type(r["ok"]) is not bool or not count(r["start_ns"])
                       or (r["end_ns"] is None and r["ok"])
                       or (r["end_ns"] is not None and (count(r["end_ns"]) is None or r["end_ns"] < r["start_ns"]))
                       or (r["request_id"] is not None and not isinstance(r["request_id"], str)) for r in rows):
        raise ValueError("Invalid native audit rows")
    analysis = folder / "analysis.json"
    if analysis.is_file():
        counts = read(analysis)["counts"]
        if (counts["requests"], counts["successful"]) != (len(rows), sum(r["ok"] for r in rows)):
            raise ValueError("Native audit row totals disagree with window analysis")
    for row in rows:
        ttft = row["ttft_ms"]
        if type(ttft) not in (int, float) or not math.isfinite(ttft) or ttft < 0:
            row["ttft_ms"] = None
    return rows, hashed


def gateway_events(folder, rows, hashed):
    ids = [r["request_id"] for r in rows if r["request_id"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate native request identity")
    wanted, events = set(ids), {}
    with (folder / "gateway.log").open("rb") as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except (ValueError, UnicodeError):
                continue
            if not isinstance(event, dict) or event.get("msg") != "request":
                continue
            rid = event.get("request_id")
            if not isinstance(rid, str) or not rid:
                continue
            if hashed:
                rid = hashlib.sha256(rid.encode()).hexdigest()
            if rid in wanted:
                if rid in events:
                    raise ValueError("Duplicate matched gateway request event")
                events[rid] = event.get("semantic_observation") or {}
    return events


def multi_hook(http):
    return any((count(http.get(k)) or 0) > 1 for k in ("get_conn_calls", "wrote_request_calls"))


def connection(http):
    if multi_hook(http) or count(http.get("get_conn_calls")) != 1:
        return "unknown"
    reused, idle = http.get("reused"), http.get("was_idle")
    if reused is True:
        if type(idle) is bool:
            return "reused_idle" if idle else "reused_busy"
        return "reused_idle_unknown"
    return "fresh" if reused is False and idle is False else "unknown"


def phases(http, caller):
    values = {k: count(http.get(k)) for k in PHASES}
    if any(count(http.get(k)) not in (0, 1) for k in ("get_conn_calls", "wrote_request_calls")):
        values.update(dict.fromkeys((ACQUIRE, WRITE, FIRST, TO_WRITE, TO_FIRST)))
    if http.get("write_ok") is not True or count(http.get("wrote_request_calls")) != 1:
        values.update(dict.fromkeys((WRITE, FIRST)))
    wall = values[WALL]
    if wall is not None:
        values = {key: value if value is None or value <= wall else None for key, value in values.items()}

    def residual(total, *parts):
        return count(total - sum(parts)) if total is not None and None not in parts else None

    return {**values,
            "do_headers_unattributed_ns": residual(values[HEADERS], values[ACQUIRE], values[WRITE], values[FIRST]),
            "first_byte_to_headers_ns": residual(values[HEADERS], values[TO_FIRST]),
            "after_decode_to_wall_end_ns": residual(values[WALL], values[HEADERS], values[DECODE]),
            "vector_caller_minus_http_wall_ns": residual(caller, values[WALL])}


def phase_table(samples, dist):
    clocks = (*phases({}, None), "vector_caller_ns")
    result = {"n": len(samples)}
    for key in clocks:
        stats = dist(sample[key] / 1e6 for sample in samples if sample[key] is not None)
        result[key.removesuffix("_ns") + "_ms"] = {**stats, "missing": len(samples) - stats["n"]}
    return result


def split_table(rows, dist):
    output = {}
    for band in ("lt40ms", "ge40ms"):
        band_rows = [(conn, sample) for conn, sample in rows
                     if (sample["vector_caller_ns"] >= SPLIT_NS) == (band == "ge40ms")]
        groups = {"all": [sample for _, sample in band_rows],
                  "reused": [sample for conn, sample in band_rows if conn.startswith("reused_")]}
        groups.update({k: [sample for conn, sample in band_rows if conn == k] for k in CONNECTIONS})
        output[band] = {}
        for name, samples in groups.items():
            paired = [s for s in samples if all(s[k] is not None for k in
                      (ACQUIRE, WRITE, FIRST, HEADERS, DECODE, "do_headers_unattributed_ns", "after_decode_to_wall_end_ns"))]
            output[band][name] = {**phase_table(samples, dist), "complete_phase_pairs": phase_table(paired, dist)}
    return output


def request_summary(rows, events, dist, slow_ttft):
    tail = slow_ttft(sorted(rows, key=lambda r: r["start_ns"]))
    slow_hits = {id(r) for r in tail if r["cache_status"] == "HIT"}
    inventory = Counter(dict.fromkeys(("matched_with_vector_clock", "qdrant_lookup_rows",
                        "requests_with_recognized_retry", "recognized_retries", "requests_with_unknown_retry_count",
                        "known_prior_omitted", "requests_with_unknown_prior_accounting", "requests_with_prior_slots",
                        "refresh_ended_without_next_recorded_flight", "inconsistent_retry_history"), 0))
    exclusions, slow_hit_disposition = Counter(), Counter()
    snapshots = {where: {"modes": Counter(), "outcomes": Counter(), "connections": Counter(), "clocks": []}
                 for where in ("final", "prior", "retry_final")}
    clean = {"new": [], "direct": [], "slow_hit_new": [], "slow_hit_direct": []}

    def record(where, snapshot, caller):
        section = snapshots[where]
        snapshot = snapshot if isinstance(snapshot, dict) else {}
        mode = snapshot.get("mode")
        http = snapshot.get("http")
        section["modes"][mode if mode in MODES else "unknown"] += 1
        outcome = http.get("outcome") if isinstance(http, dict) else None
        section["outcomes"][outcome if outcome in OUTCOMES else "unknown"] += 1
        if isinstance(http, dict):
            section["connections"][connection(http)] += 1
            section["clocks"].append({**phases(http, caller), "vector_caller_ns": caller})
            section.setdefault("multi_hook_rows", 0)
            section["multi_hook_rows"] += multi_hook(http)
        return mode, http

    for row in rows:
        rid = row["request_id"]
        observation = events.get(rid, {})
        lookup = observation.get("qdrant_http")
        vector = observation.get("vector") or {}
        caller = count(vector.get("caller_ns"))
        inventory["matched_with_vector_clock"] += rid in events and caller is not None
        reason = "gateway_event_missing" if rid not in events else "qdrant_lookup_missing"
        if isinstance(lookup, dict):
            inventory["qdrant_lookup_rows"] += 1
            retries, omitted = count(lookup.get("refresh_retries")), count(lookup.get("prior_omitted"))
            prior = lookup.get("prior", [])
            prior_valid = isinstance(prior, list) and len(prior) <= 3
            inventory["requests_with_recognized_retry"] += retries is not None and retries > 0
            inventory["recognized_retries"] += retries or 0
            inventory["requests_with_unknown_retry_count"] += retries is None
            inventory["known_prior_omitted"] += omitted or 0
            inventory["requests_with_unknown_prior_accounting"] += omitted is None or not prior_valid
            mode, http = record("final", lookup.get("final"), caller)
            if retries:
                record("retry_final", lookup.get("final"), caller)
            if prior_valid:
                inventory["requests_with_prior_slots"] += bool(prior) or bool(omitted)
                for attempt in prior:
                    record("prior", attempt, None)
                if retries is not None and omitted is not None:
                    gap = retries - len(prior) - omitted
                    inventory["refresh_ended_without_next_recorded_flight"] += gap == 1
                    inventory["inconsistent_retry_history"] += gap not in (0, 1)
            if retries is None:
                reason = "retry_count_unknown"
            elif retries:
                reason = "recognized_retry"
            elif not prior_valid or prior or omitted != 0:
                reason = "inconsistent_zero_retry_history"
            elif mode == "join":
                reason = "joined_worker"
            elif mode not in ("new", "direct") or vector.get("mode") != mode:
                reason = "worker_creation_unverified"
            elif not isinstance(http, dict):
                reason = "final_http_missing"
            elif not row["ok"] or vector.get("status") != "completed" or http.get("outcome") != "completed":
                reason = "unsuccessful_final"
            elif (vector.get("rpc_started") is not True or vector.get("rpc_done") is not True
                  or type(http.get("http_status")) is not int or not 200 <= http["http_status"] < 300):
                reason = "successful_rpc_unverified"
            elif multi_hook(http):
                reason = "multiple_transport_hooks"
            elif caller is None:
                reason = "vector_caller_clock_missing"
            else:
                sample = (connection(http), {**phases(http, caller), "vector_caller_ns": caller})
                clean[mode].append(sample)
                if id(row) in slow_hits:
                    clean["slow_hit_" + mode].append(sample)
                reason = "included_" + mode
        exclusions[reason] += 1
        if id(row) in slow_hits:
            slow_hit_disposition[reason] += 1

    for section in snapshots.values():
        clocks = section.pop("clocks")
        section["snapshot_slots"] = sum(section["modes"].values())
        section["http_snapshot_missing"] = section["snapshot_slots"] - len(clocks)
        section["phase_ms"] = phase_table(clocks, dist)
        section.setdefault("multi_hook_rows", 0)
    return {"native_requests": len(rows), "native_successful": sum(r["ok"] for r in rows),
            "no_native_request_identity": sum(not r["request_id"] for r in rows), "matched_events": len(events),
            "snapshot_accounting": inventory, "request_disposition": exclusions, "snapshots": snapshots,
            "slow_hit_request_disposition": slow_hit_disposition,
            "slow_ttft_top_1pct_n": len(tail), "slow_ttft_hit_n": sum(r["cache_status"] == "HIT" for r in tail),
            "slow_ttft_merged_n": sum(r["cache_status"] == "MERGED" for r in tail),
            "zero_retry_successful_worker_creators": {k: split_table(v, dist) for k, v in clean.items()}}


def process_start(path):
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0] == "process_start_time_seconds":
            value = Decimal(fields[1])
            return value if value.is_finite() and value > 0 else None
    return None


def store_summary(folder, same_gateway_process=False):
    after_path = folder / "cache-after-drain.json"
    if not after_path.is_file():
        after_path = folder / "diagnostics/after-cache.json"
    if not (folder / "cache-after-prime.json").is_file() or not after_path.is_file():
        return {"status": "missing_cache_cut", "finished": None}
    prom = folder / "prometheus"
    before_path = folder / "cache-after-prime.json"
    scope = "after_prime_to_after_drain"
    process_before = process_start(prom / "after-prime-gateway.prom")
    if process_before is None and (folder / "diagnostics/before-cache.json").is_file() and (prom / "before-gateway.prom").is_file():
        before_path = folder / "diagnostics/before-cache.json"
        process_before = process_start(prom / "before-gateway.prom")
        scope = "pre_native_to_after_drain"
    before, after = [read(p)["semantic_l3"] for p in (before_path, after_path)]
    # The Go debug response omits the field when its epoch pointer is nil.
    opening, closing = before.get("qdrant_http"), after.get("qdrant_http")
    process_after = process_start(prom / "after-gateway.prom")
    process_pair = process_before is not None and process_after is not None
    continuous = process_pair and process_before == process_after
    if process_pair and not continuous:
        return {"status": "gateway_process_changed", "finished": None}
    continuity = "matched_process_start" if continuous else "externally_verified" if same_gateway_process else "unknown"
    if closing is None:
        return {"status": "closing_epoch_unknown", "finished": None}
    if (not isinstance(closing, dict) or not count(closing.get("epoch")) or
            (opening is not None and (not isinstance(opening, dict) or count(opening.get("epoch")) != closing["epoch"]))):
        return {"status": "epoch_invalid_or_changed", "finished": None}
    zero_opening = opening is None
    if zero_opening:
        if continuity == "unknown" or closing["epoch"] != 1:
            return {"status": "null_opening_continuity_or_first_epoch_unverified", "finished": None}
        opening = {**dict.fromkeys(COUNTERS, 0), "phase_limits_ns": LIMITS,
                   **{k: {"missing": 0, "bins": [0] * (len(LIMITS) + 1)} for k in PHASES}}
    valid = all(count(cut.get(k)) is not None for cut in (opening, closing) for k in COUNTERS)
    if not valid or any(cut["finished"] > cut["started"] or
                        cut["finished"] != sum(cut[k] for k in OUTCOMES) for cut in (opening, closing)):
        return {"status": "invalid_store_counters", "finished": None}
    delta = {k: closing[k] - opening[k] for k in COUNTERS}
    if min(delta.values()) < 0:
        return {"status": "store_counters_decreased", "finished": None}

    def histogram(phase):
        cells = [cut.get(phase) for cut in (opening, closing)]
        if any(not isinstance(cell, dict) for cell in cells):
            return None
        bins = [cell.get("bins") for cell in cells]
        missing = [count(cell.get("missing")) for cell in cells]
        if (any(cut.get("phase_limits_ns") != LIMITS for cut in (opening, closing)) or None in missing
                or any(not isinstance(b, list) or len(b) != len(LIMITS) + 1 or
                       any(count(v) is None for v in b) for b in bins)
                or any(sum(b) + m != cut["finished"] for b, m, cut in zip(bins, missing, (opening, closing)))):
            return None
        diff = [b - a for a, b in zip(*bins)]
        missing_diff = missing[1] - missing[0]
        if min(*diff, missing_diff) < 0:
            return None
        return {"bins": diff, "missing": missing_diff, "observed": sum(diff)}

    rpc = [count(cut.get("rpc", {}).get("lookup", {}).get("vector_search")) for cut in (before, after)]
    lookup_delta = count(rpc[1] - rpc[0]) if None not in rpc else None
    inflight = [cut["started"] - cut["finished"] for cut in (opening, closing)]
    histograms = {phase: histogram(phase) for phase in PHASES}
    return {"status": "reconciled" if all(v is not None for v in histograms.values()) and not any(inflight)
            else "check_histograms_or_inflight", "process_continuity": continuity, "opening_zero_from_null": zero_opening,
            **delta, "scope": scope, "inflight_at_opening_cut": inflight[0],
            "inflight_after_prime": inflight[0] if scope == "after_prime_to_after_drain" else None,
            "inflight_after_drain": inflight[1],
            "lookup_vector_search_delta": lookup_delta,
            "lookup_vector_search_minus_observed_started": lookup_delta - delta["started"] if lookup_delta is not None else None,
            "exclusive_phase_upper_bounds_ns": LIMITS, "histograms": histograms}


def server_histogram(path):
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        metric, sep, rest = line.partition("{")
        kind = metric.removeprefix("rest_responses_duration_seconds_")
        if not sep or kind == metric or kind not in ("bucket", "count", "sum"):
            continue
        labels, _, sample = rest.rpartition("}")
        tags = dict(re.findall(r'(\w+)="([^"\\]*)"', labels))
        if (tags.get("endpoint"), tags.get("method"), tags.get("status")) != ("/collections/{name}/points/query", "POST", "200"):
            continue
        key = (kind, Decimal(tags["le"]) if kind == "bucket" else None)
        val = Decimal(sample.split()[0])
        if key in values or not val.is_finite() or val < 0 or (kind != "sum" and val != int(val)):
            raise ValueError("Invalid or duplicate server histogram sample")
        if kind == "bucket" and not (key[1].is_finite() and key[1] >= 0 or key[1] == Decimal("Infinity")):
            raise ValueError("Invalid server bucket bound")
        values[key] = val
    return values


def server_summary(folder, store):
    prom = folder / "prometheus"
    before, after = prom / "after-prime-qdrant.prom", prom / "after-qdrant.prom"
    scope = "after_prime_to_after_drain"
    if not before.is_file():
        before, scope = prom / "before-qdrant.prom", "pre_native_to_after_drain"
    if not before.is_file() or not after.is_file():
        return {"status": "missing_server_scrape_pair", "successful_http_200": None}
    try:
        initial, final = server_histogram(before), server_histogram(after)
        start, end = process_start(before), process_start(after)
        if not initial and final:
            # This server creates the label series on first use. Report the
            # observed closing counters explicitly without assuming an opening zero.
            scope = "closing_cumulative_query_series_absent_at_opening"
            initial = dict.fromkeys(final, Decimal(0))
        if initial.keys() != final.keys() or (start is not None and end is not None and start != end):
            raise ValueError("Incompatible server scrapes")
        delta = {k: final[k] - initial[k] for k in initial}
        total = int(delta["count", None])
        duration_sum = delta["sum", None]
        buckets = sorted((bound, int(value)) for (kind, bound), value in delta.items() if kind == "bucket")
        if (min(delta.values()) < 0 or buckets[-1] != (Decimal("Infinity"), total)
                or any(y < x for (_, x), (_, y) in zip(buckets, buckets[1:]))):
            raise ValueError("Inconsistent server query histogram")
        mean = float(1000 * duration_sum / total) if total else None
        if mean is not None and not math.isfinite(mean):
            raise ValueError("Invalid server mean")
        bounds = [{"upper_bound_ms": float(bound * 1000) if bound.is_finite() else None, "n": n}
                  for bound, n in buckets]
        if any(b["upper_bound_ms"] is not None and not math.isfinite(b["upper_bound_ms"]) for b in bounds):
            raise ValueError("Invalid server bounds")
    except (ArithmeticError, IndexError, KeyError, ValueError):
        return {"status": "invalid_server_histogram", "successful_http_200": None}
    return {"status": "observed", "scope": scope, "successful_http_200": total,
            "mean_ms": mean, "cumulative_buckets": bounds,
            "at_most_5ms": next((n for bound, n in buckets if bound == Decimal("0.005")), None),
            "store_completed_observed_do": store.get("completed"),
            "server_200_minus_store_completed_at_prime_cut": total - store["completed"]
            if scope == "after_prime_to_after_drain" and store.get("completed") is not None else None}


def connection_resources(folder, rows, dist):
    path = folder / "resources.jsonl"
    if not path.is_file():
        return {"status": "missing_resource_samples"}
    start = min(row["start_ns"] for row in rows) / 1e9
    stop = start + 60
    fds = {"gateway": [], "qdrant": []}
    identity = {name: set() for name in fds}
    time_wait = []
    sampled = 0
    with path.open() as stream:
        for record in map(json.loads, stream):
            if not start <= record["unix"] < stop:
                continue
            sampled += 1
            for process in record.get("processes", []):
                name = process["name"]
                if name in fds:
                    identity[name].add((process["pid"], process["create_time"]))
                    if count(process.get("fds")) is not None:
                        fds[name].append(process["fds"])
            states = record.get("tcp_state_counts")
            if isinstance(states, dict) and states and count(states.get("06", 0)) is not None:
                time_wait.append(states.get("06", 0))
    def summary(values):
        return {**dist(values), "peak_observed": max(values, default=None)}
    return {"sample_ticks": sampled, "tcp_time_wait_network_namespace": summary(time_wait),
            "fd_counts": {name: {"process_identities": len(identity[name]), **summary(values)}
                          for name, values in fds.items()},
            "scope": "During the 60 second issue interval. FD counts cover the whole named process. TCP state counts cover the monitored namespace."}


def reduce(folder, sha, dist, slow_ttft, same_gateway_process=False, expected_window=WINDOW):
    manifest = read(folder / "manifest.json")
    if folder.name != expected_window or (manifest.get("role"), manifest.get("concurrency")) != ("G", 32):
        raise ValueError("Expected the qdrant-http C32 G diagnostic window")
    if manifest.get("gateway_sha256") != sha:
        raise ValueError("Observer gateway SHA mismatch")
    rows, hashed = native_rows(folder)
    requests = request_summary(rows, gateway_events(folder, rows, hashed), dist, slow_ttft)
    store = store_summary(folder, same_gateway_process)
    return {"observer_gateway_sha_verified": True, "concurrency": 32, "caller_split_ms": 40,
            "requests": requests, "store_http_do": store, "qdrant_server": server_summary(folder, store),
            "connection_resources": connection_resources(folder, rows, dist),
            "scope": "Store deltas count finished observed Do invocations. Final/prior rows count request snapshots; "
                     "joins are excluded from creator cohorts and may repeat a creator's worker. NEW identifies the "
                     "creator, and the schema does not expose whether others joined it. Server HTTP 200 counts have "
                     "independent coverage. Hook elapsed times include scheduling and cannot isolate network transit."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("window", nargs="?", type=Path, default=HERE.parent / "results/qdrant-http-20261118-a" / WINDOW)
    parser.add_argument("--same-gateway-process", action="store_true",
                        help="Use independently verified gateway continuity across the cache cuts.")
    args = parser.parse_args()
    helpers = {"math": math}
    exec(stage_helpers(), helpers)
    try:
        result = reduce(args.window, observer_sha(), helpers["dist"], helpers["slow_ttft"], args.same_gateway_process)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, KeyError, TypeError, ValueError) as error:
        if type(error) is ValueError and error.args and error.args[0] in (
                "Expected the qdrant-http C32 G diagnostic window", "Observer gateway SHA mismatch",
                "Native audited request records are required", "Native audit export receipt mismatch",
                "Duplicate native request identity", "Duplicate matched gateway request event",
                "Invalid native audit rows", "Native audit row totals disagree with window analysis"):
            parser.exit(2, error.args[0] + "\n")
        parser.exit(2, "Required diagnostic evidence is missing, unreadable, or invalid.\n")


if __name__ == "__main__":
    main()
