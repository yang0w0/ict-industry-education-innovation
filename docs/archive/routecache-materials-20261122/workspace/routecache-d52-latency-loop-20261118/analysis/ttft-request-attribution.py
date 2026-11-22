"""Read a released D52 window and return aggregate, same-request TTFT attribution."""

from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys


PHASES = {
    "gateway_basics": ("gateway_auth_ms", "gateway_parse_ms", "cache_exact_ms"),
    "semantic_lookup": ("cache_semantic_ms",),
    "queue_and_dispatch": ("queue_wait_ms", "dispatch_ms"),
    "retry": ("retry_ms",),
    "upstream_headers": ("upstream_headers_ms",),
    "headers_to_first_content": ("first_token_ms",),
}
SEMANTIC_CHILDREN = ("rerank", "embedding", "vector")


def read_json(path):
    return json.loads(path.read_bytes())


def duration(value):
    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
        return value
    return None


def p99(values):
    if not values:
        return None
    ordered = sorted(values)
    index = 0.99 * (len(ordered) - 1)
    lo = int(index)
    return ordered[lo] + (ordered[min(lo + 1, len(ordered) - 1)] - ordered[lo]) * (index - lo)


def describe(values, population):
    return {
        "observed": len(values),
        "missing": population - len(values),
        "mean_ms": statistics.mean(values) if values else None,
        "median_ms": statistics.median(values) if values else None,
        "mean_contribution_ms": sum(values) / population if population else None,
    }


def value_groups(event, ttft, start_ns=None):
    segments = event.get("phase_segments") or {}
    raw = {name: duration(segments.get(name)) for names in PHASES.values() for name in names}
    exclusive = {}
    for name, keys in PHASES.items():
        present = [raw[key] for key in keys if raw[key] is not None]
        value = sum(present) if present else None
        exclusive[name] = min(value, ttft) if value is not None and value <= ttft + 0.05 else None
    unbounded = sum(value for value in raw.values() if value is not None)
    semantic = exclusive["semantic_lookup"]
    observed = event.get("semantic_observation") or {}
    nested, bounded = {}, {}
    for name in SEMANTIC_CHILDREN:
        caller_ns = duration((observed.get(name) or {}).get("caller_ns"))
        caller_ms = caller_ns / 1e6 if caller_ns is not None else None
        nested[name] = caller_ms
        bounded[name] = (
            min(caller_ms, semantic)
            if semantic is not None and caller_ms is not None and caller_ms <= semantic + 0.05
            else None
        )
    clock = {}
    handler = duration(event.get("handler_enter_unix_ns"))
    visible = duration(event.get("first_visible_ttft_ns"))
    upstream = duration(event.get("upstream_first_visible_ttft_ns"))
    if handler is not None and start_ns is not None:
        clock["client_start_to_handler_ms"] = (handler - start_ns) / 1e6
        if visible is not None:
            clock["gateway_first_to_client_residual_ms"] = ttft - (handler - start_ns + visible) / 1e6
    if visible is not None and upstream is not None and visible >= upstream:
        clock["handler_to_last_dispatch_ms"] = (visible - upstream) / 1e6
        recorded_pre_dispatch = sum(exclusive[name] or 0.0 for name in
                                    ("gateway_basics", "semantic_lookup", "queue_and_dispatch", "retry"))
        clock["pre_dispatch_other_ms"] = clock["handler_to_last_dispatch_ms"] - recorded_pre_dispatch
        if exclusive["upstream_headers"] is not None and exclusive["headers_to_first_content"] is not None:
            recorded_upstream = exclusive["upstream_headers"] + exclusive["headers_to_first_content"]
            clock["upstream_to_first_clock_residual_ms"] = upstream / 1e6 - recorded_upstream
    return {
        "exclusive": exclusive,
        "raw": raw,
        "nested": nested,
        "nested_bounded": bounded,
        "clock": clock,
        "exclusive_over_ttft": unbounded > ttft + 0.05,
        "unattributed_ms": max(ttft - unbounded, 0.0),
    }


def gateway_events(path, by_request):
    digest = hashlib.sha256()
    joined = set()
    with path.open("rb") as stream:
        for line in stream:
            digest.update(line)
            try:
                event = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if event.get("msg") != "request":
                continue
            key = event.get("request_id")
            if key not in by_request:
                continue
            if key in joined:
                raise ValueError("Repeated gateway request key")
            joined.add(key)
            row = by_request[key]
            row["phases"] = value_groups(event, row["ttft_ms"], row["start_ns"])
    return digest.hexdigest(), joined


def counterfactual(rows, access, target):
    times = [row["ttft_ms"] for row in rows]
    values = [access(row["phases"]) for row in rows]
    modified = [t - 0.5 * v if v is not None else t for t, v in zip(times, values)]
    before = sum(t > target for t in times)
    after = sum(t > target for t in modified)
    original_p99, reduced_p99 = p99(times), p99(modified)
    return {
        "covered": sum(v is not None for v in values),
        "over_before": before,
        "over_after": after,
        "fewer_over": before - after,
        "p99_before_ms": original_p99,
        "p99_after_ms": reduced_p99,
        "p99_reduction_ms": original_p99 - reduced_p99 if times else None,
    }


def summarize(rows, target):
    primary = Counter()
    child_primary = Counter()
    for row in rows:
        timing = row["phases"]
        for values, counts in ((timing["exclusive"], primary), (timing["nested_bounded"], child_primary)):
            best = max((v for v in values.values() if v is not None), default=0.0)
            winners = [key for key, value in values.items() if best > 0 and value == best]
            counts[winners[0] if len(winners) == 1 else "tie" if winners else "unknown"] += 1
    result = {"n": len(rows), "over": sum(row["ttft_ms"] > target for row in rows),
              "mean_ttft_ms": statistics.mean(row["ttft_ms"] for row in rows) if rows else None,
              "p99_ms": p99([row["ttft_ms"] for row in rows]),
              "classes": dict(Counter(row["class"] for row in rows)),
              "dominant_exclusive": dict(primary), "largest_observed_semantic_child": dict(child_primary),
              "exclusive_sum_above_ttft": sum(row["phases"]["exclusive_over_ttft"] for row in rows),
              "unattributed_ms": describe([r["phases"]["unattributed_ms"] for r in rows], len(rows)),
              "stages": {}, "semantic_children": {}, "raw_phase_keys": {}, "clock_checks": {}}
    for name in PHASES:
        values = [r["phases"]["exclusive"][name] for r in rows if r["phases"]["exclusive"][name] is not None]
        result["stages"][name] = {
            **describe(values, len(rows)),
            "half": counterfactual(rows, lambda phase: phase["exclusive"][name], target),
        }
    for name in SEMANTIC_CHILDREN:
        values = [r["phases"]["nested"][name] for r in rows if r["phases"]["nested"][name] is not None]
        result["semantic_children"][name] = {
            **describe(values, len(rows)),
            "excluded_from_half": sum(r["phases"]["nested"][name] is not None and
                                      r["phases"]["nested_bounded"][name] is None for r in rows),
            "half": counterfactual(rows, lambda phase: phase["nested_bounded"][name], target),
        }
    for key in (key for keys in PHASES.values() for key in keys):
        values = [r["phases"]["raw"][key] for r in rows if r["phases"]["raw"][key] is not None]
        result["raw_phase_keys"][key] = describe(values, len(rows))
    for key in sorted({key for row in rows for key in row["phases"]["clock"]}):
        values = [row["phases"]["clock"][key] for row in rows if key in row["phases"]["clock"]]
        result["clock_checks"][key] = {
            **describe(values, len(rows)), "negative": sum(v < 0 for v in values),
        }
    return result


def read_audit(path):
    data = path.read_bytes()
    return [json.loads(line) for line in data.splitlines() if line], hashlib.sha256(data).hexdigest()


def measure(job, concurrency, repeat=2):
    if read_json(job / "status.json")["stage"] != "COMPLETE":
        raise ValueError("Attribution requires a completed job")
    stem = f"C{concurrency}-{job.name.removeprefix('latency-loop-')}-r{repeat}"
    pair_path = job / f"{stem}-result.json"
    pair = read_json(pair_path)
    target = 0.60 * pair["D"]["ttft_p99_ms"]
    arms, samples = {}, {}
    for role in ("D", "G"):
        folder = job / f"{stem}-{role}"
        rows, sha = read_audit(folder / "requests-audited.jsonl")
        eligible = [r for r in rows if r["ok"] and duration(r["ttft_ms"]) is not None]
        if (len(rows) != pair[role]["requests"] or
                not math.isclose(p99([r["ttft_ms"] for r in eligible]), pair[role]["ttft_p99_ms"], abs_tol=1e-5)):
            raise ValueError("Native TTFT population differs from the paired window")
        first_ns = min(r["start_ns"] for r in rows)
        for row in eligible:
            row["opening"] = row["start_ns"] - first_ns < 10**9
        arms[role] = {
            "requests": len(rows), "ttft_samples": len(eligible), "first_second": sum(r["opening"] for r in eligible),
            "transport_failed": sum(not r["ok"] for r in rows), "truncated": sum(r["truncated"] for r in rows),
            "measurement_errors": sum(bool(r["measurement_errors"]) for r in rows),
            "oracle_wrong": sum(r.get("oracle_ok") is False for r in eligible),
            "audit_sha256": sha, "p99_ms": pair[role]["ttft_p99_ms"],
        }
        samples[role] = eligible

    rows = samples["G"]
    by_request = {row["request_id"]: row for row in rows if row["request_id"]}
    if len(by_request) != sum(bool(r["request_id"]) for r in rows):
        raise ValueError("Duplicate eligible native request key")
    digest, joined = gateway_events(job / f"{stem}-G" / "gateway.log", by_request)
    for row in rows:
        row.setdefault("phases", value_groups({}, row["ttft_ms"]))
        row["class"] = row["kind"] + ("_reuse" if row["cache_status"] in ("HIT", "MERGED") else "_origin")
    tail = sorted(rows, key=lambda r: r["ttft_ms"], reverse=True)[:math.ceil(len(rows) / 100)]
    over = [row for row in rows if row["ttft_ms"] > target]
    result = {"concurrency": concurrency, "repeat": repeat, "target_ms": target, "arms": arms,
              "gateway_log_sha256": digest, "paired_result_sha256": hashlib.sha256(pair_path.read_bytes()).hexdigest(),
              "gateway_joined": len(joined), "gateway_missing": len(rows) - len(joined),
              "gateway_joined_key_sha256": hashlib.sha256("\n".join(sorted(joined)).encode()).hexdigest(),
              "groups": {}}
    for name, group in (("all", rows), ("opening", [r for r in rows if r["opening"]]),
                        ("later", [r for r in rows if not r["opening"]]), ("slowest_one_pct", tail),
                        ("slowest_opening", [r for r in tail if r["opening"]]),
                        ("slowest_later", [r for r in tail if not r["opening"]]), ("over_target", over),
                        ("over_opening", [r for r in over if r["opening"]]),
                        ("over_later", [r for r in over if not r["opening"]]),
                        ("over_later_semantic_origin", [r for r in over if not r["opening"] and r["class"] == "semantic_origin"]),
                        ("over_later_new_origin", [r for r in over if not r["opening"] and r["class"] == "new_origin"])):
        result["groups"][name] = summarize(group, target)
    return result


if __name__ == "__main__":
    root = Path(sys.argv[1])
    jobs = {size: root / f"latency-loop-c{size}-b216-mtp3-kv45-20261118-a" for size in (32, 64)}
    print(json.dumps({
        "scope": "Same-request 50% reduction of one phase at a time, with fixed request membership, route, "
                 "answer, all other durations and arrivals. Missing phases receive no savings. "
                 "Semantic caller spans are nested and are never added to parent or each other.",
        "windows": {f"C{size}": measure(job, size) for size, job in jobs.items()},
    }, allow_nan=False))
