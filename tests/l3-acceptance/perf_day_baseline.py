"""Pure M16 checks for the existing native direct-targets trace client.

Public contract: docs/interfaces/tooling.md (native static RR). No process,
network, proxy, M14 control implementation, or production configuration here.
"""
from __future__ import annotations

import collections
import hashlib
import json
import math
from pathlib import Path
from urllib.parse import urlsplit


class BaselineError(ValueError):
    pass


def _require(value, message):
    if not value:
        raise BaselineError(message)


def _digest(value):
    try:
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (ValueError, TypeError, UnicodeError) as exc:
        raise BaselineError("trace contains invalid JSON values") from exc
    return hashlib.sha256(raw).hexdigest()


def validate_trace(records, *, request_cap):
    _require(type(request_cap) is int and request_cap > 0, "positive explicit request cap required")
    _require(isinstance(records, list) and 0 < len(records) <= request_cap, "trace empty or exceeds cap")
    ids, warmup, measured, previous = set(), [], [], -1
    for row in records:
        _require(isinstance(row, dict) and type(row.get("i")) is int and row["i"] > 0, "global trace I must be a positive integer")
        _require(row["i"] not in ids, "duplicate global trace I")
        ids.add(row["i"])
        at = row.get("at_ms")
        try:
            valid_time = type(at) in (int, float) and math.isfinite(at) and previous <= at
        except OverflowError:
            valid_time = False
        _require(valid_time, "planned at_ms must be finite nonnegative and nondecreasing")
        _require(at >= 0 and type(row.get("warmup", False)) is bool, "invalid planned time/warmup flag")
        previous = at
        (warmup if row.get("warmup", False) else measured).append(row["i"])
    return {"record_count": len(records), "request_cap": request_cap, "global_ids": [x["i"] for x in records],
            "warmup_ids": warmup, "measured_ids": measured, "records_sha256": _digest(records),
            "last_planned_at_ms": previous}


def load_trace(path, expected_sha256, *, request_cap):
    raw = Path(path).read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    _require(actual == expected_sha256, "immutable trace byte hash mismatch")
    try:
        records = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    except (ValueError, UnicodeError) as exc:
        raise BaselineError("invalid JSONL trace") from exc
    return records, dict(validate_trace(records, request_cap=request_cap), file_sha256=actual)


def _targets(targets):
    _require(isinstance(targets, (list, tuple)) and targets and all(isinstance(x, str) for x in targets), "ordered direct target strings required")
    _require(len(set(targets)) == len(targets), "ordered unique direct targets required")
    for target in targets:
        _require(isinstance(target, str) and target.strip() == target and "," not in target, "invalid direct target string")
        try:
            parsed = urlsplit(target)
            valid = (parsed.scheme in ("http", "https") and parsed.hostname in ("127.0.0.1", "localhost", "::1")
                     and parsed.port is not None and 0 < parsed.port <= 65535 and not parsed.username
                     and not parsed.password and parsed.path in ("", "/") and not parsed.query and not parsed.fragment)
        except ValueError:
            valid = False
        _require(valid, "target must be an owned loopback HTTP(S) base URL")
    return list(targets)


def _phases(n, direct_phase, warmup_phase):
    _require(all(type(p) is int and 0 <= p < n for p in (direct_phase, warmup_phase)), "direct phase outside target range")


def static_rr_mapping(records, targets, *, direct_phase=0, warmup_phase=0, request_cap):
    trace = validate_trace(records, request_cap=request_cap)
    targets = _targets(targets)
    _phases(len(targets), direct_phase, warmup_phase)
    mappings = []
    allocations = [collections.Counter() for _ in targets]
    for ordinal, row in enumerate(records, 1):
        warmup = row.get("warmup", False)
        phase = warmup_phase if warmup else direct_phase
        index = ((row["i"] - 1) % len(targets) + phase) % len(targets)
        mappings.append({"file_ordinal": ordinal, "global_i": row["i"], "local_i": row["i"],
                         "original_i": row.get("original_trace_i", row["i"]), "at_ms": row["at_ms"],
                         "warmup": warmup, "selected_phase": phase, "target_index": index,
                         "target_url": targets[index]})
        prefix = "warmup" if warmup else "measured"
        allocations[index][prefix + ".count"] += 1
        allocations[index][prefix + ".kind." + str(row.get("kind", "missing"))] += 1
        allocations[index][prefix + ".max_tokens." + str(row.get("max_tokens", "inherited"))] += 1
        allocations[index][prefix + ".length_tier." + str(row.get("length_tier", "unspecified"))] += 1
    return {"schema": "perf_day_native_direct_rr_v1", "trace": trace, "targets": targets,
            "direct_phase": direct_phase, "warmup_phase": warmup_phase, "mappings": mappings,
            "allocation": [{"target_index": i, "target_url": targets[i], "counts": dict(sorted(counts.items()))}
                           for i, counts in enumerate(allocations)],
            "selection": "global TraceRecord.I; no index reset, latency feedback or record rewriting"}


def _flag(command, name, *, boolean=False):
    hits = []
    for i, token in enumerate(command[1:], 1):
        if token == name:
            if boolean:
                _require(i + 1 == len(command) or command[i + 1] not in ("true", "false"), "boolean flags require -flag or -flag=true syntax")
                hits.append(True)
            else:
                _require(i + 1 < len(command) and not command[i + 1].startswith("-"), "missing flag argument: " + name)
                hits.append(command[i + 1])
        elif token.startswith(name + "="):
            hits.append(token.split("=", 1)[1])
    _require(len(hits) <= 1, "duplicate flag: " + name)
    return hits[0] if hits else None


def apply_transport(base_command, *, arm, direct_targets, gateway_url=None, direct_phase=0, warmup_phase=0):
    _require(isinstance(base_command, (list, tuple)) and base_command and all(isinstance(x, str) and x for x in base_command), "literal client command required")
    _require(arm in ("D", "G", "O"), "unknown performance arm")
    _require(_flag(base_command, "-trace") and _flag(base_command, "-model"), "explicit common trace/model required")
    _require(_flag(base_command, "-control-stdin", boolean=True) in (True, "true"), "existing ControlledClient mode required")
    _require(_flag(base_command, "-trace-out") is None and _flag(base_command, "-trace-send-for") is None, "generation/truncation flags forbidden in controlled replay")
    transport = ("-url", "-direct-targets", "-direct-phase", "-direct-warmup-phase")
    for flag in transport:
        _flag(base_command, flag)
    command, index = [base_command[0]], 1
    while index < len(base_command):
        token = base_command[index]
        exact = token in transport
        if exact or any(token.startswith(flag + "=") for flag in transport):
            index += 2 if exact else 1
        else:
            command.append(token)
            index += 1
    targets = _targets(direct_targets)
    _phases(len(targets), direct_phase, warmup_phase)
    if arm == "D":
        command.extend(["-url", targets[0], "-direct-targets", ",".join(targets), "-direct-phase", str(direct_phase),
                        "-direct-warmup-phase", str(warmup_phase)])
    else:
        _require(gateway_url is not None, "owned Gateway URL required")
        gateway = _targets([gateway_url])[0]
        _require(gateway not in targets, "Gateway URL cannot be a direct Mock URL")
        command.extend(["-url", gateway])
    return command
