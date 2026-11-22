"""Pure final-R07 analysis; no I/O, CPU-profile parsing, or causal inference."""
import math

_SLOTS = ("speculation", "fallback")
_INTERVALS = {
    "caller_wall_ms": ("caller_begin_elapsed_ns", "caller_end_elapsed_ns"),
    "worker_wall_ms": ("worker_begin_elapsed_ns", "worker_end_elapsed_ns"),
}
_RPC_INTERVALS = {
    "build_ms": ("build_begin_elapsed_ns", "build_end_elapsed_ns"),
    "Do_to_headers_ms": ("do_enter_elapsed_ns", "headers_return_elapsed_ns"),
    "body_read_ms": ("read_begin_elapsed_ns", "read_end_elapsed_ns"),
    "JSON_decode_ms": ("decode_begin_elapsed_ns", "decode_end_elapsed_ns"),
    "RPC_owner_wall_ms": ("build_begin_elapsed_ns", "end_elapsed_ns"),
}


def ns_to_ms(value):
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("expected finite nullable nanoseconds")
    return value / 1_000_000


def convert_ns_fields(value):
    """New values only; preserve null, measured zero, negative elapsed and IDs."""
    if isinstance(value, dict):
        if any(key.endswith("_ns") and key[:-3] + "_ms" in value for key in value):
            raise ValueError("raw/derived unit name collision")
        return {key[:-3] + "_ms" if key.endswith("_ns") else key:
                ns_to_ms(item) if key.endswith("_ns") else convert_ns_fields(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [convert_ns_fields(item) for item in value]
    return value


def _intervals(value, pairs, clock_known):
    result = {}
    for name, (begin, end) in pairs.items():
        a, b = value.get(begin), value.get(end)
        # Validate present values even when the interval is unavailable.
        ns_to_ms(a)
        ns_to_ms(b)
        result[name] = ns_to_ms(b - a) if clock_known and a is not None and b is not None else None
    return result


def analyze_rerank_events(rows, *, run_phase, gateway_process_identity):
    """One pinned process/phase per call. rows may wrap access records in event.

    Unique actual HTTP owners use (phase, process identity, worker_id). Shared
    copies have different handler-origin points: compare their interval lengths
    and status, never their absolute elapsed points. No nested totals produced.
    """
    if not isinstance(run_phase, str) or not run_phase or not isinstance(gateway_process_identity, str) or not gateway_process_identity:
        raise ValueError("explicit run phase and process identity required")
    requests, owners = [], {}
    counts = {"requests": 0, "root_present": 0, "root_missing": 0,
              "speculation_present": 0, "speculation_null": 0,
              "fallback_present": 0, "fallback_null": 0,
              "completed_dependency_present": 0, "completed_dependency_null": 0,
              "rpc_copies": 0, "rpc_null": 0}
    for index, wrapped in enumerate(rows):
        event = wrapped.get("event", wrapped) or {}
        observation = event.get("semantic_observation") or {}
        root = observation.get("rerank_execution")
        counts["requests"] += 1
        row = {"input_index": index, "actual_request_id": event.get("request_id", wrapped.get("actual_request_id")),
               "rerank_execution_ms": None, "slots": {name: None for name in _SLOTS}}
        legacy = observation.get("rerank") or {}
        row["legacy_caller_ms"] = ns_to_ms(legacy.get("caller_ns"))
        row["legacy_caller_kind"] = "apply_wait" if legacy.get("mode") == "speculative" else "pool_run_or_unknown"
        if root is None:
            counts["root_missing"] += 1
            requests.append(row)
            continue
        if not isinstance(root, dict) or set(root) - {"clock_basis", *_SLOTS}:
            raise ValueError("expected final R07 fixed two-slot root")
        counts["root_present"] += 1
        row["rerank_execution_ms"] = convert_ns_fields(root)
        known_clock = root.get("clock_basis") in ("handler", "lookup")
        for name in _SLOTS:
            slot = root.get(name)
            counts[name + ("_null" if slot is None else "_present")] += 1
            if slot is None:
                continue
            dependency = slot.get("completed_dependency")
            counts["completed_dependency_" + ("null" if dependency is None else "present")] += 1
            rpc = slot.get("rpc")
            counts["rpc_null" if rpc is None else "rpc_copies"] += 1
            intervals = _intervals(slot, _INTERVALS, known_clock)
            intervals["worker_run_ms"] = ns_to_ms(slot.get("worker_run_ns"))
            detail = {"caller_kind": "apply_wait_and_validation" if name == "speculation" else "fallback_pool_run",
                      "completed_dependency_mode": dependency.get("mode") if dependency is not None else None,
                      "intervals_ms": intervals, "rpc_intervals_ms": None,
                      "actual_RPC_owner": None, "issues": []}
            if rpc is not None:
                rpc_intervals = _intervals(rpc, _RPC_INTERVALS, known_clock)
                detail["rpc_intervals_ms"] = rpc_intervals
                worker_id = rpc.get("worker_id")
                if type(worker_id) is not int or not 0 < worker_id < 2**64:
                    raise ValueError("expected exact uint64 RPC worker identity")
                key = (run_phase, gateway_process_identity, worker_id)
                identity = {"run_phase": run_phase, "gateway_process_identity": gateway_process_identity,
                            "worker_id": worker_id}
                detail["actual_RPC_owner"] = identity
                signature = {"status": rpc.get("status"), "intervals_ms": rpc_intervals}
                owner = owners.get(key)
                if owner is None:
                    owner = {"identity": identity, "facts": signature, "copies": 0,
                             "conflict": False, "caller_refs": []}
                    owners[key] = owner
                elif owner["facts"] != signature:
                    owner["conflict"] = True
                owner["copies"] += 1
                owner["caller_refs"].append({"input_index": index, "slot": name})
            for field, duration in {**intervals, **(detail["rpc_intervals_ms"] or {})}.items():
                if duration is not None and duration < 0:
                    detail["issues"].append("negative_interval:" + field)
            if not known_clock:
                detail["issues"].append("unknown_clock_basis")
            row["slots"][name] = detail
        requests.append(row)
    for owner in owners.values():
        if owner["conflict"]:
            owner["facts"] = None  # Fail closed; do not select one conflicting copy.
    counts["unique_RPC_owners"] = len(owners)
    counts["RPC_owner_conflicts"] = sum(owner["conflict"] for owner in owners.values())
    return {"counts": counts, "requests": requests, "unique_RPC_owners": list(owners.values()),
            "denominators": {"slot_present_null": "root_present", "dependency_present_null": "present slots",
                             "rpc_copies_null": "present slots", "missing_root": "all requests"},
            "limits": ["No sums of caller/worker/RPC/nested stages; durations are wall envelopes.",
                       "Do-to-headers is not service eval; write/enqueue/eval null remains UNKNOWN.",
                       "CPU raw profiles require the sole validator's later pprof analysis; no root cause inferred."]}
