"""Independent, offline bm80 evidence checks. Importing performs no I/O.

No producer parser, source verdict, or aggregate statistic is imported. Times
from the controlled client and the observer stay in their own clock domains.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
import csv
import gzip
import hashlib
import io
import itertools
import json
import math
from pathlib import Path, PureWindowsPath
import random
import re
import uuid


class AuditError(ValueError):
    pass


IDENTITY_FIELDS = ("run_id", "arm", "phase", "stage_trace_index",
                   "original_trace_i", "intent_id")
SCOPES = ("tenant_scope", "model_scope", "revision_scope", "knowledge_scope",
          "constraint_scope", "extra_scope", "prompt_scope")
TERMINALS = {"success", "http_error", "transport_failure", "http_200_incomplete",
             "cancelled_before_send", "drain_cancelled", "control_cancelled",
             "other_exception"}
ORDER = (("A", "warmup", 6), ("A", "formal", 32), ("C", "source", 4),
         ("C", "warmup", 6), ("C", "formal", 32))


def require(condition, reason):
    if not condition:
        raise AuditError(reason)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "duplicate JSON key: " + key)
            result[key] = value
        return result

    def invalid(value):
        raise AuditError("nonfinite JSON: " + value)

    try:
        result = json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)
        canonical(result)
        return result
    except (UnicodeError, ValueError, TypeError) as exc:
        raise AuditError("invalid JSON: " + str(exc)) from exc


def identity(value):
    require(isinstance(value, dict) and set(value) == set(IDENTITY_FIELDS),
            "composite identity fields")
    require(all(isinstance(value[k], str) and value[k]
                for k in ("run_id", "arm", "phase", "intent_id")), "identity text")
    require(type(value["stage_trace_index"]) is int and value["stage_trace_index"] > 0,
            "identity stage index")
    original = value["original_trace_i"]
    require((value["phase"] == "source" and original is None) or
            (value["phase"] != "source" and type(original) is int and original > 0),
            "identity original index")
    return tuple(value[k] for k in IDENTITY_FIELDS)


def frozen_rows(inputs, run_id):
    result = []
    for arm, phase, count in ORDER:
        records = inputs["source_capture"] if phase == "source" else inputs["phases"][phase]
        require(len(records) == count, "frozen phase count")
        for i, original in enumerate(records, 1):
            require(original["i"] == i, "frozen phase order")
            key = dict(run_id=run_id, arm=arm, phase=phase, stage_trace_index=i,
                       original_trace_i=original.get("original_trace_i"),
                       intent_id=original["intent_id"])
            identity(key)
            result.append(dict(identity=key, original_row=original))
    require(len(result) == 80 and len({identity(r["identity"]) for r in result}) == 80,
            "all80 unique identities")
    return result


def verify_selection(inputs, curated):
    """Rebuild the documented original shuffle, without importing its generator."""
    parts = (["请问，", "想请教一下，", "我想了解，", "麻烦解答一下，", "能帮忙说明一下，"],
             ["关于这个问题：", "我有这个疑问：", "具体想问的是：", "问题如下：", "我关心的是："],
             ["谢谢。", "感谢解答。", "谢谢你的帮助。", "感谢说明。", "多谢。"],
             ["这就是我的问题。", "以上是我的疑问。", "期待你的回答。", "希望能得到解答。", "方便时请回答。"])
    original = []
    for positive in curated["positives"]:
        for a, b, c, d in itertools.product(*parts):
            original.append(dict(kind="semantic_rewrite", prompt=a+b+positive["question"]+c+d,
                                 intent_id=positive["seed_ref"], label="reuse_allowed",
                                 base_variant=positive["id"]))
    for i in range(5000):
        original.append(dict(kind="novel", prompt=f"请计算整数 {100000+i} 加上 {200000+2*i} 的结果。",
                             intent_id=f"arithmetic-{i}", label="reuse_forbidden",
                             expected_integer=300000+3*i))
    random.Random(20261030).shuffle(original)
    selected = {"warmup": [], "formal": []}
    counts = Counter()
    for original_i, row in enumerate(original, 1):
        kind = row["kind"]
        position = counts[kind]
        counts[kind] += 1
        if position >= 19:
            continue
        phase = "warmup" if position < 3 else "formal"
        rows = selected[phase]
        i = len(rows) + 1
        rows.append(dict(row, i=i, at_ms=(i-1)*1000, max_tokens=64, stream=True,
                         warmup=phase == "warmup", expected_l3_hit=kind == "semantic_rewrite",
                         expected_answer_id="ans-"+row["intent_id"],
                         rewrite_kind="rewrite_light" if kind == "semantic_rewrite" else "distinct",
                         original_trace_i=original_i, phase=phase, original_max_tokens=512))
    require(inputs["phases"] == selected, "selected prompts/order/labels differ from original shuffle")
    require(inputs["source_capture_questions"] == curated["seeds"], "original four source questions")
    prompts = [r["prompt"] for rows in selected.values() for r in rows]
    require(len(prompts) == len(set(prompts)), "warmup/formal prompt overlap")
    return {p: dict(Counter(r["kind"] for r in rows)) for p, rows in selected.items()}


def differences(a, b, prefix=""):
    if isinstance(a, dict) and isinstance(b, dict):
        result = []
        for key in sorted(set(a) | set(b)):
            path = prefix + "/" + key.replace("~", "~0").replace("/", "~1")
            if key not in a or key not in b:
                result.append(path)
            else:
                result.extend(differences(a[key], b[key], path))
        return result
    if type(a) is not type(b) or a != b:
        return [prefix]
    return []


def verify_templates(a, c):
    require(differences(a, c) == ["/cache/enabled", "/cache/l3/enabled"],
            "undeclared cross-arm configuration difference")
    require(a["cache"]["enabled"] is False and a["cache"]["l3"]["enabled"] is False,
            "A must disable both cache flags")
    require(c["cache"]["enabled"] is True and c["cache"]["l3"]["enabled"] is True,
            "C must enable both cache flags")
    return differences(a, c)


def replace_literals(value, replacements):
    if isinstance(value, str):
        for source, target in replacements.items():
            require(isinstance(source, str) and source and isinstance(target, str),
                    "literal replacement")
            value = value.replace(source, target)
        return value
    if isinstance(value, dict):
        return {k: replace_literals(v, replacements) for k, v in value.items()}
    if isinstance(value, list):
        return [replace_literals(v, replacements) for v in value]
    return value


def verify_materialized(template, actual, replacements):
    require(replace_literals(template, replacements) == actual,
            "actual config differs beyond declared runtime replacements")


def validate_usage(usage):
    require(isinstance(usage, dict), "missing terminal usage")
    names = ("prompt_tokens", "completion_tokens", "total_tokens")
    require(all(type(usage.get(k)) is int and usage[k] >= 0 for k in names), "usage units")
    require(usage["total_tokens"] == usage["prompt_tokens"]+usage["completion_tokens"],
            "usage conservation")
    return usage


def validate_body(body):
    require(isinstance(body, dict) and body.get("object") == "chat.completion"
            and isinstance(body.get("id"), str) and body["id"]
            and isinstance(body.get("model"), str) and body["model"]
            and type(body.get("created")) is int and body["created"] >= 0,
            "complete response metadata")
    choices = body.get("choices")
    require(isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict),
            "complete response single choice")
    choice = choices[0]
    message = choice.get("message")
    require(type(choice.get("index")) is int and choice["index"] == 0
            and isinstance(choice.get("finish_reason"), str) and choice["finish_reason"]
            and isinstance(message, dict) and message.get("role") == "assistant"
            and isinstance(message.get("content"), str) and message["content"].strip(),
            "complete response message/finish")
    validate_usage(body.get("usage"))
    return body


def decoded_receipt(record, role):
    try:
        raw = base64.b64decode(record[role+"_body_base64"], validate=True)
        require(sha256(raw) == record[role+"_sha256"], "receipt original byte SHA")
        headers = {k.lower(): v for k, v in record[role+"_headers"].items()}
        encoding = headers.get("content-encoding", "identity").strip().lower()
        if encoding in ("", "identity"):
            decoded = raw
        elif encoding == "gzip":
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as source:
                decoded = source.read(8388609)
        else:
            raise AuditError("unknown receipt content encoding")
        require(len(decoded) <= 8388608, "receipt decoded byte limit")
        require(decoded == base64.b64decode(record[role+"_decoded_body_base64"], validate=True)
                and sha256(decoded) == record[role+"_decoded_sha256"], "receipt decoded byte SHA")
        return strict_json(decoded)
    except (ValueError, OSError, EOFError) as exc:
        raise AuditError("invalid receipt bytes: "+str(exc)) from exc


def parse_sse(raw):
    """Strict complete single-choice text SSE; offsets address original entity bytes."""
    require(isinstance(raw, bytes) and 0 < len(raw) <= 1048576, "SSE byte limit")
    try:
        raw.decode("utf-8")
    except UnicodeError as exc:
        raise AuditError("SSE UTF8") from exc
    start = 3 if raw.startswith(b"\xef\xbb\xbf") else 0
    lines = re.compile(br"([^\r\n]*)(\r\n|\r|\n)").finditer(raw, start)
    data, events, consumed = [], [], start
    for match in lines:
        require(match.start() == consumed, "SSE line boundary")
        consumed = match.end()
        line = match.group(1)
        if not line:
            if data:
                events.append((b"\n".join(data), consumed))
                data = []
        elif not line.startswith(b":"):
            field, sep, value = line.partition(b":")
            if sep and value.startswith(b" "):
                value = value[1:]
            if field == b"data":
                data.append(value if sep else b"")
    require(consumed == len(raw) and not data, "unterminated SSE line/event")
    require(events, "empty SSE")
    metadata, content, usage, choice_extra = {}, [], None, {}
    finished, done, role = False, False, "assistant"
    content_offsets, json_count = [], 0
    finish_reason = None
    for payload, end in events:
        require(not done, "event after DONE")
        if payload == b"[DONE]":
            require(finished and usage is not None, "premature DONE")
            done = True
            continue
        item = strict_json(payload)
        require(isinstance(item, dict), "SSE JSON object")
        require("error" not in item, "SSE error event")
        require(item.get("object") in ("chat.completion.chunk", "chat.completion"), "SSE object")
        json_count += 1
        for name, value in item.items():
            if name not in {"object", "choices", "usage", "error"}:
                require(name not in metadata or metadata[name] == value, "SSE metadata changed")
                metadata[name] = value
        if item.get("usage") is not None:
            choices = item.get("choices")
            finishes_here = (isinstance(choices, list) and len(choices) == 1
                             and isinstance(choices[0], dict)
                             and choices[0].get("finish_reason") is not None)
            require(finished or finishes_here, "nonterminal usage")
            candidate = validate_usage(item["usage"])
            require(usage is None or usage == candidate, "conflicting usage")
            usage = candidate
        choices = item.get("choices")
        require(isinstance(choices, list) and len(choices) <= 1, "single-choice SSE")
        if not choices:
            require(finished and item.get("usage") is not None, "empty nonterminal choices")
            continue
        choice = choices[0]
        require(isinstance(choice, dict) and type(choice.get("index")) is int
                and choice["index"] == 0, "choice index")
        for name, value in choice.items():
            if name not in {"index", "delta", "finish_reason"}:
                require(name not in choice_extra or choice_extra[name] == value, "choice metadata changed")
                choice_extra[name] = value
        delta = choice.get("delta")
        require(isinstance(delta, dict), "missing SSE delta")
        require(not (set(delta) - {"role", "content"}), "unsupported nontext delta")
        if delta.get("role") is not None:
            require(delta["role"] == "assistant", "SSE role")
            role = delta["role"]
        text = delta.get("content")
        require(text is None or isinstance(text, str), "SSE text type")
        if text:
            require(not finished, "content after finish")
            content.append(text)
            content_offsets.append(end)
        reason = choice.get("finish_reason")
        if reason is not None:
            require(isinstance(reason, str) and bool(reason)
                    and (not finished or reason == finish_reason), "conflicting/invalid finish")
            finished, finish_reason = True, reason
    require(done and finished and content and usage is not None, "incomplete SSE output")
    require(isinstance(metadata.get("id"), str) and metadata["id"]
            and isinstance(metadata.get("model"), str) and metadata["model"]
            and type(metadata.get("created")) is int, "missing complete SSE metadata")
    body = dict(metadata, object="chat.completion", choices=[dict(choice_extra, index=0,
                message=dict(role=role, content="".join(content)), finish_reason=finish_reason)], usage=usage)
    validate_body(body)
    return dict(raw_sha256=sha256(raw), bytes=len(raw), json_events=json_count,
                content_events=len(content), content_end_offsets=content_offsets,
                body=body, body_sha256=sha256(canonical(body)), usage=usage,
                unit="Mock work units; cached replay is not new generation")


def native_point(point, wall_ns):
    require(isinstance(point, dict), "native point object")
    point_id = point.get("id")
    try:
        require(isinstance(point_id, str) and str(uuid.UUID(point_id)) == point_id, "opaque UUID format")
    except (ValueError, AttributeError) as exc:
        raise AuditError("opaque UUID format") from exc
    payload, vector = point.get("payload"), point.get("vector")
    require(isinstance(payload, dict) and payload.get("profile_identity_version") == "v2",
            "native v2 marker")
    require(payload.get("entry_kind") == "routecache_semantic", "native entry kind")
    require(all(isinstance(payload.get(k), str) and payload[k] for k in SCOPES), "native seven scopes")
    require(all(isinstance(payload.get(k), str) for k in ("question", "evidence", "session", "content_type"))
            and payload["question"].strip() and payload["content_type"].split(";", 1)[0].strip().lower() == "application/json"
            and isinstance(payload.get("slots"), dict)
            and all(isinstance(k, str) and isinstance(v, str) for k, v in payload["slots"].items()),
            "complete native business fields")
    require(type(payload.get("stored_at")) is int and type(payload.get("expires_at")) is int,
            "native TTL types")
    require(payload["expires_at"] - payload["stored_at"] == 86400, "unchanged native TTL")
    require(payload["stored_at"] <= wall_ns // 1000000000 < payload["expires_at"], "native TTL validity")
    require(isinstance(vector, list) and len(vector) == 512
            and all(type(v) in (int, float) and math.isfinite(v) for v in vector)
            and any(v != 0 for v in vector), "finite nonzero native 512 vector")
    require(not any(k.startswith(("storage_diag_", "storage_replica")) or k == "storage_source_id"
                    for k in payload), "replica in semantic pool")
    try:
        value_bytes = base64.b64decode(payload["value"], validate=True)
    except (KeyError, ValueError, TypeError) as exc:
        raise AuditError("native complete base64 value") from exc
    body = strict_json(value_bytes)
    validate_body(body)
    return dict(point_id=point_id, point_sha256=sha256(canonical(point)),
                value_sha256=sha256(value_bytes), body=body,
                vector_sha256=sha256(canonical(vector)),
                scopes={k: payload[k] for k in SCOPES})


def check_reuse(row, output_body, freeze, versions, completions, expected_scopes, *, historical_exact=False):
    """Normalized records must point to raw evidence; no producer verdict is trusted."""
    current = identity(row["identity"])
    require(identity(freeze["identity"]) == current, "wrong request freeze")
    require(row["identity"]["arm"] == "C", "cached adoption in A")
    require(row["original_row"].get("kind") != "novel", "novel cached reuse")
    cutoff = freeze["forward_ns"]
    allowed = freeze["historical_version_ids"] if historical_exact else freeze["version_ids"]
    require(len(allowed) <= (6762 if historical_exact else 42)
            and len(set(allowed)) == len(allowed), "frozen source pool bound")
    prefix = {identity(k) for k in freeze["completed_prefix"]}
    require(current not in prefix, "current request in completed prefix")
    candidates = []
    seen_ids = set()
    for version_id in allowed:
        require(version_id in versions, "unknown frozen version")
        version = versions[version_id]
        producer = identity(version["producer_key"])
        require(producer in prefix and producer != current and producer in completions,
                "uncompleted/current/future producer")
        completed = completions[producer]
        require(completed["success"] is True and completed["cache_status"] == "MISS",
                "source producer is not complete MISS")
        require(version["completed_ns"] == completed["observed_terminal_ns"]
                <= version["read_start_ns"] <= version["read_end_ns"] <= cutoff,
                "source observation causality")
        proof = native_point(version["point"], freeze["wall_ns"])
        require(historical_exact or proof["point_id"] not in seen_ids, "multiple current versions for one native ID")
        seen_ids.add(proof["point_id"])
        require(proof["body"] == completed["body"], "native value differs from actual producing response")
        require(proof["scopes"] == expected_scopes, "native effective scopes changed")
        if proof["body"] == output_body:
            require(producer[-1] == current[-1], "wrong-intent complete response reuse")
            candidates.append((version_id, proof["point_id"], producer))
    require(len(candidates) == 1, "missing or ambiguous pre-forward fullbody source")
    return candidates[0]


def nearest_rank(values, percentile):
    require(0 < percentile <= 1, "percentile range")
    require(all(type(v) in (int, float) and math.isfinite(v) for v in values), "nonfinite metric")
    if not values:
        return None
    ordered = sorted(values)
    return ordered[math.ceil(percentile*len(ordered))-1]


def distribution(values):
    return dict(n=len(values), p50=nearest_rank(values, .5), p95=nearest_rank(values, .95),
                p99=nearest_rank(values, .99), max=max(values) if values else None,
                percentile_method="nearest_rank; descriptive only")


def observer_metrics(observation, raw):
    """Reconstruct observer intervals from recorded byte positions, never client TTFT."""
    require(observation.get("raw_sse_sha256") == sha256(raw)
            and observation.get("raw_sse_bytes") == len(raw), "raw SSE hash/length")
    result = dict(clock="observer process only", pid=observation.get("pid"), missing=[])
    intervals = {
        "observer_accept_to_close_ms": ("proxy_accept", "proxy_closed"),
        "budget_gate_ms": ("budget_gate_start", "budget_gate_end"),
        "source_gate_including_client_commit_wait_ms": ("source_gate_start", "source_gate_end"),
        "schedule_gate_ms": ("schedule_gate_start", "schedule_gate_end"),
        "terminal_hold_including_release_write_ms": ("terminal_hold_start", "terminal_hold_end"),
    }
    for label, (start, end) in intervals.items():
        a, b = (observation.get(start+"_monotonic_ns"), observation.get(end+"_monotonic_ns"))
        if a is None or b is None:
            result[label] = None
            result["missing"].append(label)
        else:
            require(type(a) is int and type(b) is int and b >= a, "observer interval order")
            result[label] = (b-a)/1000000
    read_total, read_positions, last = 0, [], -1
    for event in observation["upstream_entity_read_events"]:
        t, size = event["monotonic_ns"], event["bytes"]
        require(type(t) is int and t >= last and type(size) is int and size > 0,
                "upstream read sequence")
        read_total += size
        read_positions.append((read_total, t))
        last = t
    require(read_total == len(raw), "upstream read byte conservation")
    write_total, write_positions, last = 0, [], -1
    for event in observation["downstream_entity_write_events"]:
        a, b, size = event["start_ns"], event["end_ns"], event["bytes"]
        require(type(a) is int and type(b) is int and last <= a <= b
                and type(size) is int and size > 0, "downstream write sequence")
        data = raw[write_total:write_total+size]
        require(len(data) == size and sha256(data) == event["sha256"], "downstream entity byte SHA")
        write_total += size
        write_positions.append((write_total, b))
        last = b
    if observation.get("client_delivery_complete") is True:
        require(write_total == len(raw), "delivered response byte conservation")
    result.update(upstream_entity_bytes=read_total, downstream_entity_bytes=write_total)
    try:
        parsed = parse_sse(raw)
    except AuditError:
        result["complete_sse"] = False
        return result
    result["complete_sse"] = True
    for label, positions in (("observer_upstream", read_positions),
                             ("observer_downstream", write_positions)):
        times = []
        for offset in parsed["content_end_offsets"]:
            time_ns = next((t for end, t in positions if end >= offset), None)
            if time_ns is not None:
                times.append(time_ns)
        result[label+"_observed_content_events"] = len(times)
        result[label+"_content_interval_ms"] = [(b-a)/1000000 for a, b in zip(times, times[1:])]
        result[label+"_content_window_ms"] = (times[-1]-times[0])/1000000 if times else None
    return result


def read_inventory(path):
    """Independent reconstruction of the documented first-base delta format."""
    path = Path(path)
    data = strict_json(path.read_bytes())
    if data.get("inventory_encoding") is not None:
        require(data["inventory_encoding"] == "l3_inventory_delta_v1", "unknown inventory encoding")
        name = data["base_path"]
        win = PureWindowsPath(name)
        require(isinstance(name, str) and win.name == name and not win.drive
                and name not in (".", ".."), "inventory base escape")
        base_path = path.parent/name
        raw = base_path.read_bytes()
        require(sha256(raw) == data["base_sha256"], "inventory base SHA")
        base = strict_json(raw)
        require(base.get("inventory_encoding") is None, "chained inventory base forbidden")
        files = {f["path"]: f for f in base["files"]}
        require(len(files) == len(base["files"]), "duplicate base file paths")
        removed = data["files_removed"]
        require(len(set(removed)) == len(removed) and all(name in files for name in removed),
                "removed inventory path not in base")
        changed = {f["path"]: f for f in data["files_changed"]}
        require(len(changed) == len(data["files_changed"]) and not set(removed) & set(changed),
                "duplicate/conflicting delta paths")
        for name in removed:
            del files[name]
        files.update(changed)
        data = {k: v for k, v in data.items() if k not in
                {"inventory_encoding", "base_path", "base_sha256", "files_changed", "files_removed"}}
        data["files"] = [files[k] for k in sorted(files)]
    paths = set()
    for file in data["files"]:
        name = PureWindowsPath(file["path"])
        require(not name.drive and not name.is_absolute() and ".." not in name.parts
                and str(name).casefold() not in paths, "budget-root file path/duplicate")
        paths.add(str(name).casefold())
        require(file["st_nlink"] == 1 and not file["attributes"] & 0x400, "inventory link/reparse")
    logical = sum(f["logical_bytes"] for f in data["files"] if f.get("logical_bytes") is not None)
    allocated = sum(f["allocated_bytes"] for f in data["files"] if f.get("allocated_bytes") is not None)
    require(data["file_count"] == len(data["files"]), "inventory file count")
    for label, total in (("logical_bytes", logical), ("partial_logical_bytes", logical),
                         ("allocated_bytes", allocated), ("partial_allocated_bytes", allocated)):
        if data.get(label) is not None:
            require(data[label] == total, "whole-root file sum: " + label)
    if data["logical_bytes"] is None:
        require(data["scan_errors"], "missing logical total without scan error")
    return data


def resource_evidence(folder):
    folder = Path(folder)
    samples = [strict_json(line) for line in (folder/"samples.jsonl").read_bytes().splitlines() if line]
    events = [strict_json(line) for line in (folder/"events.jsonl").read_bytes().splitlines() if line]
    inventories = []
    for event in events:
        if event["event"] == "INVENTORY":
            relative = PureWindowsPath(event["path"])
            require(not relative.drive and not relative.is_absolute() and ".." not in relative.parts,
                    "inventory reference escape")
            path = folder/Path(*relative.parts)
            require(sha256(path.read_bytes()) == event["sha256"], "inventory event byte SHA")
            value = read_inventory(path)
            inventories.append(dict(path=event["path"], logical_bytes=value["logical_bytes"],
                                    allocated_bytes=value["allocated_bytes"], files=len(value["files"])))
    require(samples, "no whole-root resource samples")
    nulls = [s for s in samples if s["logical_bytes"] is None]
    starts = [s["scan_start_unix_ns"] for s in samples]
    require(starts == sorted(starts), "sample start sequence")
    logical = [s["logical_bytes"] for s in samples if s["logical_bytes"] is not None]
    allocated = [s["allocated_bytes"] for s in samples if s["allocated_bytes"] is not None]
    hosts = [s["resources"]["host_available_physical_bytes"] for s in samples
             if s.get("resources", {}).get("host_available_physical_bytes") is not None]
    incomplete_limits = [s["sequence_id"] for s in nulls
                         if s.get("partial_logical_bytes", 0) is not None
                         and s.get("partial_logical_bytes", 0) >= 805306368]
    return dict(samples=len(samples), complete_logical_samples=len(logical), logical_null_samples=len(nulls),
                allocated_null_samples=len(samples)-len(allocated), max_logical_bytes=max(logical, default=None),
                max_allocated_bytes=max(allocated, default=None), min_host_available_bytes=min(hosts, default=None),
                host_available_null_samples=len(samples)-len(hosts),
                max_scan_start_gap_seconds=max(((b-a)/1000000000 for a, b in zip(starts, starts[1:])), default=None),
                early_limit_observations=[s["sequence_id"] for s in samples
                                          if s["logical_bytes"] is not None and s["logical_bytes"] >= 805306368],
                incomplete_partial_limit_observations=incomplete_limits,
                missing_samples=[dict(sequence_id=s["sequence_id"], stage=s["stage"],
                        scan_attempt=s.get("scan_attempt"), errors=s.get("scan_error_details"),
                        logical_bytes=s["logical_bytes"], partial_observed_file_sum=s.get("partial_logical_bytes")) for s in nulls],
                inventories= inventories,
                interpretation="Non-atomic complete/partial file sums; neither strict instantaneous peaks nor proven lower bounds. AllocationSize and volume-free delta are separate measures.")


def csv_bool(value):
    require(value in ("true", "false"), "missing/invalid CSV boolean")
    return value == "true"


def csv_int(value):
    if value in (None, ""):
        return None
    require(isinstance(value, str) and re.fullmatch(r"-?[0-9]+", value) is not None, "CSV integer")
    return int(value)


def client_metrics(row):
    """The raw nanosecond columns use request-relative client time, not proxy time."""
    fields = {"client_first_frame_ms": ("first_frame_observed", "first_frame_elapsed_ns"),
              "client_first_visible_ttft_ms": ("first_content_observed", "first_content_elapsed_ns"),
              "client_first_response_byte_ms": ("first_response_byte_observed", "first_response_byte_elapsed_ns")}
    result = {}
    for label, (observed, field) in fields.items():
        value = csv_int(row.get(field))
        present = csv_bool(row[observed])
        require(present == (value is not None), "client observation flag/value mismatch")
        require(value is None or value >= 0, "negative client event time")
        result[label] = None if value is None else value/1000000
    reported = float(row["ttft_ms"]) if csv_bool(row["first_content_observed"]) else None
    require(reported is None or math.isfinite(reported) and reported >= 0, "reported client TTFT")
    result["reported_ttft_ms"] = reported
    total = csv_int(row.get("total_elapsed_ns"))
    lag = csv_int(row.get("dispatch_lag_ns"))
    result["client_duration_ms"] = None if total is None else total/1000000
    result["client_lateness_ms"] = None if lag is None else lag/1000000
    first, last = csv_int(row.get("first_content_elapsed_ns")), csv_int(row.get("last_content_elapsed_ns"))
    require(last is None or (first is not None and first <= last and (total is None or last <= total)),
            "client content event order")
    result["client_content_window_ms"] = None if first is None or last is None else (last-first)/1000000
    units = csv_int(row.get("completion_tokens"))
    delivery_per_unit = (result["client_content_window_ms"]/(units-1)
                         if units is not None and units > 1 and first is not None and last is not None else None)
    result["client_delivery_ms_per_work_unit"] = delivery_per_unit
    valid_tpot = row.get("client_tpot_state") == "valid"
    result["client_tpot_ms"] = delivery_per_unit if valid_tpot else None
    if valid_tpot:
        require(delivery_per_unit is not None and row.get("client_tpot_valid_ms") not in (None, ""),
                "client TPOT applicability missing")
        require(abs(float(row["client_tpot_valid_ms"])-delivery_per_unit) <= .000051,
                "client TPOT differs from raw content event/units")
    result["clock"] = "request-relative controlled-client nanoseconds"
    return result


def phase_evidence(folder, rows):
    """Read real M14 artifacts directly, including aborted phases and undispatched rows."""
    folder = Path(folder)
    with (folder/"requests.csv").open(encoding="utf-8-sig", newline="") as handle:
        raw_rows = list(csv.DictReader(handle))
    require(len(raw_rows) == len(rows), "phase CSV planned count")
    expected = {r["identity"]["stage_trace_index"]: r for r in rows}
    require(len(expected) == len(rows), "phase composite identity collision")
    live = [strict_json(line) for line in (folder/"samples.jsonl").read_bytes().splitlines() if line]
    live_index = {v["trace_index"]: v for v in live}
    require(len(live_index) == len(live) == len(rows), "phase live terminal completeness")
    control = strict_json((folder/"requests_control.json").read_bytes())
    runner = strict_json((folder/"runner-result.json").read_bytes())
    controls = []
    for line in (folder/"client-control.jsonl").read_bytes().splitlines():
        if line.startswith(b"{"):
            value = strict_json(line)
            if "control_event" in value:
                controls.append(value)
    finalized = [v for v in controls if v["control_event"] == "FINALIZED"]
    require(len(finalized) == 1 and finalized[0]["control"]["pid"] == control["pid"],
            "missing/duplicate/wrong-instance FINALIZED")
    require(finalized[0]["observed"]["elapsed_ns"] >= control["finalized"]["elapsed_ns"],
            "FINALIZED observed before final control file")
    require(control["state"] == "FINALIZED" and control["outputs_flushed"] is True
            and control["accounting_complete"] is True and control["errors"] == [], "client output closure")
    require(runner["client_pid"] == control["pid"] and runner["client_finished"] is True
            and runner["forced"] is False and runner["fallback_used"] is False
            and runner["errors"] == [], "original client instance exit/collection")
    normalized, seen, runs = [], set(), set()
    for raw in raw_rows:
        index = csv_int(raw["trace_index"])
        require(index in expected and index not in seen, "CSV phase trace identity")
        seen.add(index)
        original = expected[index]
        require(raw["intent_id"] == original["identity"]["intent_id"], "CSV intent changed")
        require(raw["expected_answer_id"] == "", "static HTTP.id mapping not frozen empty")
        live_row = live_index[index]
        runs.add(raw["run_id"])
        granted = csv_bool(raw["dispatch_granted"])
        require(live_row["run_id"] == raw["run_id"]
                and live_row["terminal_class"] == raw["terminal_class"]
                and live_row["dispatch_granted"] is granted, "CSV/live terminal identity mismatch")
        status = csv_int(raw["status_code"])
        row = dict(identity=original["identity"], dispatch_granted=granted,
                   terminal_class=raw["terminal_class"], http_status=status,
                   cache_status=raw["cache_status"], cache_layer=raw["cache_layer"],
                   transport_error_class=raw["transport_error_class"],
                   control_cause=raw["control_cause"], client_run_id=raw["run_id"],
                   client_trace_index=index, **client_metrics(raw))
        if granted:
            grant, terminal = csv_int(raw["dispatch_granted_elapsed_ns"]), csv_int(raw["terminal_elapsed_ns"])
            require(grant is not None and terminal is not None and grant <= terminal,
                    "client grant/terminal order")
            require(grant <= control["stop_acknowledged"]["elapsed_ns"], "post-stop client grant")
        if raw["terminal_class"] == "success":
            require(status == 200 and all(csv_bool(raw[k]) for k in
                ("response_complete", "usage_observed", "output_units_valid"))
                and live_row["complete"] is True and live_row["output_valid"] is True
                and live_row["failed"] is False, "incomplete 200 called success")
        normalized.append(row)
    require(len(runs) == 1, "client run changed within one phase")
    counts = terminal_counts(normalized)
    granted_count = sum(r["dispatch_granted"] for r in normalized)
    require(control["planned"] == len(rows) and control["granted"] == granted_count
            and control["not_dispatched"] == counts.get("not_dispatched", 0)
            and control["terminal_count"] == granted_count
            and control["terminals"] == {k: v for k, v in counts.items() if k != "not_dispatched"}
            and control["granted_after_stop"] == 0, "independent control ledger conservation")
    arm, phase = rows[0]["identity"]["arm"], rows[0]["identity"]["phase"]
    stage = dict(arm=arm, phase=phase, exit_code=runner["child_returncode"], forced=runner["forced"],
                 outputs_closed=True, finalized_received=True,
                 dispatch_stopped_elapsed_ns=control["stop_acknowledged"]["elapsed_ns"],
                 grant_elapsed_ns=[csv_int(r["dispatch_granted_elapsed_ns"]) for r in raw_rows
                                   if csv_bool(r["dispatch_granted"])],
                 active_abort=control["outcome"] != "completed", control_errors=control["errors"])
    return dict(records=normalized, stage=stage, terminal_counts=counts,
                client_clock=control["clock"], client_pid=control["pid"],
                outcome=control["outcome"], drain_limit_ns=control["drain_limit_ns"],
                transport_auxiliary=control["transport_failures"],
                raw_csv_sha256=sha256((folder/"requests.csv").read_bytes()),
                raw_live_sha256=sha256((folder/"samples.jsonl").read_bytes()))


def key_from_export(value):
    if isinstance(value, str):
        value = strict_json(value)
    require(isinstance(value, list) and len(value) == len(IDENTITY_FIELDS), "export composite key")
    return dict(zip(IDENTITY_FIELDS, value))


def source_evidence(ledger, planned, raw_outputs):
    """Rebuild source versions and all reuse decisions from raw output/live evidence.

    ``raw_outputs`` is keyed by independent composite tuples and contains parsed
    raw SSE, raw client terminal, observer timestamps and actual cache headers.
    Producer decision fields and all producer aggregates are ignored.
    """
    require(ledger["max_points"] == 42 and len(ledger["versions"]) <= 6762
            and len(ledger["observations"]) <= 161, "source ledger bounds")
    expected = {identity(r["identity"]): r for r in planned}
    completions, completed_raw = {}, {}
    for exported_key, record in ledger["completed"].items():
        key = identity(key_from_export(exported_key))
        require(key in expected and key in raw_outputs and identity(record["identity"]) == key,
                "source completion identity not in raw request")
        actual = raw_outputs[key]
        require(actual["parsed"] is not None and record["body"] == actual["parsed"]["body"]
                and record["body_sha256"] == actual["parsed"]["body_sha256"]
                and record["raw_sse_sha256"] == actual["parsed"]["raw_sha256"], "completion fullbody/raw SHA")
        terminal = actual["client_terminal"]
        require(record["client_terminal"] == terminal and terminal["terminal_class"] == "success"
                and terminal["complete"] is True and terminal["output_valid"] is True
                and terminal["failed"] is False and terminal["dispatch_granted"] is True,
                "producer lacks actual successful client terminal")
        require(terminal["trace_index"] == key[3]
                and terminal["run_id"] == actual["client_run_id"], "producer local/composite mapping")
        require(record["proxy_upstream_complete_ns"] == actual["observation"]["upstream_complete_monotonic_ns"]
                <= record["completed_ns"], "proxy completion passed as client completion")
        require(record["cache_status"] == actual["cache_status"], "producer cache status changed")
        completions[key] = dict(success=True, cache_status=actual["cache_status"],
                                observed_terminal_ns=record["completed_ns"], body=actual["parsed"]["body"])
        completed_raw[key] = record
    versions, scopes, point_versions = {}, None, Counter()
    for version_id, version in ledger["versions"].items():
        index = version["observation_index"]
        require(type(index) is int and 0 <= index < len(ledger["observations"]), "source first observation index")
        observation = ledger["observations"][index]
        proof = native_point(version["point"], observation["wall_ns"])
        require(version_id == proof["point_sha256"] == version["version_id"]
                and version["point_id"] == proof["point_id"]
                and version["fullvalue_sha256"] == proof["value_sha256"]
                and version["vector_sha256"] == proof["vector_sha256"]
                and version["body"] == proof["body"]
                and version["body_sha256"] == sha256(canonical(proof["body"])), "native full version fingerprint")
        if scopes is None:
            scopes = proof["scopes"]
        require(proof["scopes"] == scopes == ledger["scopes"], "native seven-scope consistency")
        producer = identity(key_from_export(version["producer_request_key"]))
        require(producer in completions and producer[1] == "C"
                and completions[producer]["cache_status"] == "MISS", "native producer is not completed C MISS")
        require(version["intent_id"] == producer[-1]
                and completions[producer]["body"] == proof["body"], "native producer fullbody/intent")
        require(version["producer_completed_ns"] == completions[producer]["observed_terminal_ns"]
                <= version["first_read_start_ns"] == observation["read_start_ns"]
                <= version["first_visible_ns"] == observation["read_end_ns"], "source first visibility order")
        versions[version_id] = dict(point=version["point"], producer_key=key_from_export(version["producer_request_key"]),
                                    completed_ns=version["producer_completed_ns"],
                                    read_start_ns=version["first_read_start_ns"], read_end_ns=version["first_visible_ns"])
        point_versions[proof["point_id"]] += 1
    previously_seen, previous_points, previous_end = set(), set(), -1
    for index, observation in enumerate(ledger["observations"]):
        require(observation["observation_index"] == index
                and previous_end <= observation["read_start_ns"] <= observation["read_end_ns"],
                "source observation sequence")
        previous_end = observation["read_end_ns"]
        ids = observation["version_ids"]
        require(len(set(ids)) == len(ids) <= 42 and all(v in versions for v in ids), "snapshot version membership")
        points = [versions[v]["point"] for v in ids]
        native_ids = {point["id"] for point in points}
        require(len(native_ids) == len(points) == observation["point_count"]
                and previous_points <= native_ids, "source disappearance/reset/duplicate")
        previous_points = native_ids
        require(observation["snapshot_sha256"] == sha256(canonical(sorted(points, key=lambda p: p["id"]))),
                "snapshot complete point fingerprint")
        require(set(observation["new_version_ids"]) == set(ids)-previously_seen, "source version transition list")
        previously_seen.update(ids)
        prefix = {identity(key_from_export(k)) for k in observation["completed_prefix"]}
        require(prefix == {k for k, record in completed_raw.items()
                           if record["completed_ns"] <= observation["read_start_ns"]}, "snapshot completed-prefix mismatch")
        require(all(identity(versions[v]["producer_key"]) in prefix for v in ids), "future snapshot source producer")
    require(previously_seen == set(versions), "unobserved source version in export")
    reuse = []
    for exported_key, frozen in ledger["request_freezes"].items():
        key = identity(key_from_export(exported_key))
        require(key in expected and key in raw_outputs and identity(frozen["identity"]) == key,
                "request freeze raw identity")
        actual = raw_outputs[key]
        require(frozen["forward_ns"] == actual["observation"]["upstream_started_monotonic_ns"],
                "source cutoff is not actual Gateway forward")
        require(frozen["version_ids"] == sorted(frozen["version_ids"]), "freeze version order")
        observation_index = frozen["observation_index"]
        require(type(observation_index) is int and -1 <= observation_index < len(ledger["observations"]),
                "freeze observation index")
        if observation_index >= 0:
            observed = ledger["observations"][observation_index]
            require(set(frozen["version_ids"]) == set(observed["version_ids"])
                    and observed["read_end_ns"] <= frozen["forward_ns"], "freeze borrowed a later snapshot")
        else:
            require(not frozen["version_ids"], "source exists before first observation")
        prefix = [key_from_export(k) for k in frozen["completed_prefix"]]
        require({identity(k) for k in prefix} == {k for k, record in completed_raw.items()
                    if record["completed_ns"] <= frozen["forward_ns"]}, "request completed-prefix mismatch")
        historical = {v for v, item in versions.items()
                      if item["read_end_ns"] <= frozen["forward_ns"]
                      and item["completed_ns"] <= frozen["forward_ns"]
                      and item["point"]["payload"]["stored_at"]*1000000000 <= frozen["wall_ns"]
                      < item["point"]["payload"]["expires_at"]*1000000000}
        require(set(frozen["historical_version_ids"]) == historical
                and len(set(frozen["historical_version_ids"])) == len(frozen["historical_version_ids"]),
                "pre-forward historical native versions differ")
        if actual["parsed"] is None:
            continue
        status, layer = actual["cache_status"], actual["cache_layer"]
        require(status in {"DISABLED", "MISS", "BYPASS", "HIT", "MERGED", "ERROR"}, "unknown cache status")
        require(status != "ERROR", "cache_failure preserved with original HTTP/client terminal")
        require(layer in {"", "L1", "L2", "L3"} and (status != "HIT" or layer), "cache layer/status inconsistent")
        if key[1] == "A":
            require(status == "DISABLED" and not layer, "A is not cache-disabled Gateway")
        else:
            require(status != "DISABLED", "C cache unexpectedly disabled")
        if key[2] == "source":
            require(status == "MISS" and not layer, "initial native source is not real MISS")
        if key[1:4] == ("C", "warmup", 1):
            initial = [identity(versions[v]["producer_key"]) for v in frozen["version_ids"]]
            require(len(initial) == 4 and {p[-1] for p in initial} == {"S1", "S2", "S3", "S4"}
                    and all(p[1:3] == ("C", "source") for p in initial), "first C warmup did not start from four real sources")
        if status in {"HIT", "MERGED"}:
            normalized = dict(frozen, completed_prefix=prefix)
            exact = layer != "L3"
            selected, opaque, producer = check_reuse(expected[key], actual["parsed"]["body"],
                                                     normalized, versions, completions, scopes,
                                                     historical_exact=exact)
            reuse.append(dict(identity=frozen["identity"], source_version=selected, point_id=opaque,
                              producer_key=list(producer), cache_status=status, cache_layer=layer,
                              source_kind="historical_exact" if exact else "current_native",
                              source_was_current_at_cutoff=selected in frozen["version_ids"]))
        else:
            require(not layer, "nonreuse cache header claims a layer")
    return dict(versions=len(versions), observed_unique_native_ids=len(point_versions),
                same_id_version_updates=sum(v-1 for v in point_versions.values()),
                observations=len(ledger["observations"]), max_snapshot_points=max(
                    (o["point_count"] for o in ledger["observations"]), default=0),
                completed_client_records=len(completions), independently_bound_reuse=reuse)


def terminal_counts(records, *, allow_unknown=False):
    counts = Counter()
    for row in records:
        granted = row["dispatch_granted"]
        if allow_unknown and (type(granted) is not bool or row.get("terminal_class") == "unknown"):
            counts["unknown_grant_or_terminal"] += 1
            continue
        require(type(granted) is bool, "grant observation missing")
        if not granted:
            require(row.get("terminal_class") in (None, "", "not_dispatched")
                    and row.get("http_status") in (None, ""), "undispatched has HTTP terminal")
            counts["not_dispatched"] += 1
        else:
            require(row.get("terminal_class") in TERMINALS, "missing/unknown granted terminal")
            counts[row["terminal_class"]] += 1
    require(sum(counts.values()) == len(records), "terminal conservation")
    return dict(counts)


def summarize(records):
    result = {}
    for arm, phase, _ in ORDER:
        rows = [r for r in records if r["identity"]["arm"] == arm
                and r["identity"]["phase"] == phase]
        counts = terminal_counts(rows, allow_unknown=True)
        successful = [r for r in rows if r.get("terminal_class") == "success"]
        metrics = {}
        for name in ("reported_ttft_ms", "client_first_frame_ms", "client_first_visible_ttft_ms", "client_duration_ms",
                     "client_tpot_ms", "client_content_window_ms", "client_lateness_ms"):
            values = [r[name] for r in successful if r.get(name) is not None]
            metrics[name] = dict(distribution(values), missing=len(successful)-len(values))
        delivery = {}
        for label, statuses in (("MISS_generation_delivery", {"MISS"}),
                                ("DISABLED_generation_delivery", {"DISABLED"}),
                                ("HIT_MERGED_delivery", {"HIT", "MERGED"})):
            subset = [r for r in successful if r.get("cache_status") in statuses]
            values = [r["client_content_window_ms"] for r in subset
                      if r.get("client_content_window_ms") is not None]
            delivery[label] = dict(distribution(values), requests=len(subset),
                                   missing=len(subset)-len(values))
        all_metrics = {name: distribution([r[name] for r in rows if r.get(name) is not None])
                       for name in ("reported_ttft_ms", "client_first_frame_ms", "client_first_visible_ttft_ms", "client_duration_ms")}
        result[f"{arm}/{phase}"] = dict(planned=len(rows), terminal_counts=counts,
                 success_n=len(successful), metrics_success_only=metrics, delivery=delivery,
                 metrics_all_observed=all_metrics,
                 cache_status_counts_all=dict(Counter(r.get("cache_status", "missing") for r in rows)),
                 dispatch_lateness_all_observed=distribution(
                     [r["client_lateness_ms"] for r in rows if r.get("client_lateness_ms") is not None]))
    return result


def verify_closure(planned, terminals, stages):
    keys = [identity(r["identity"]) for r in planned]
    actual = [identity(r["identity"]) for r in terminals]
    require(len(keys) == 80 and len(set(keys)) == 80, "planned all80 identities")
    require(len(actual) == 80 and len(set(actual)) == 80 and set(actual) == set(keys),
            "all80 terminal identity closure")
    counts = terminal_counts(terminals)
    stage_keys = [(s["arm"], s["phase"]) for s in stages]
    require(len(stage_keys) == len(ORDER)
            and set(stage_keys) == {(a, p) for a, p, _ in ORDER}, "all client stages closed")
    for stage in stages:
        require(stage["exit_code"] == 0 and stage["forced"] is False, "client exit not clean")
        require(stage["outputs_closed"] is True and stage["finalized_received"] is True,
                "client output/FINALIZED closure")
        granted = sum(r["dispatch_granted"] for r in terminals
                      if (r["identity"]["arm"], r["identity"]["phase"]) == (stage["arm"], stage["phase"]))
        require(len(stage["grant_elapsed_ns"]) == granted, "client grant count mismatch")
        stop = stage.get("dispatch_stopped_elapsed_ns")
        if stop is not None:
            require(all(g <= stop for g in stage["grant_elapsed_ns"]), "grant after stop acknowledgment")
        require(stage.get("control_errors", []) == [], "client control errors")
        require(not stage.get("active_abort", False), "active abort is not successful completion")
    require(all(k in ("success", "not_dispatched") for k in counts), "failed terminal cannot pass")
    require(counts.get("success", 0) == 80, "unfinished planned workload cannot pass")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen-inputs", type=Path, required=True)
    parser.add_argument("--curated", type=Path, required=True)
    parser.add_argument("--template-a", type=Path, required=True)
    parser.add_argument("--template-c", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    inputs = strict_json(args.frozen_inputs.read_bytes())
    selected = verify_selection(inputs, strict_json(args.curated.read_bytes()))
    rows = frozen_rows(inputs, "bm80")
    switches = verify_templates(strict_json(args.template_a.read_bytes()),
                                strict_json(args.template_c.read_bytes()))
    result = dict(schema="bm80_c_independent_preflight_v1", selection=selected,
                  planned_by_arm=dict(Counter(r["identity"]["arm"] for r in rows)),
                  planned_by_phase=dict(Counter(r["identity"]["phase"] for r in rows)),
                  config_differences=switches,
                  files=[dict(path=str(p), bytes=p.stat().st_size, sha256=sha256(p.read_bytes()))
                         for p in (args.frozen_inputs, args.curated, args.template_a, args.template_c)],
                  independent_verifier_sha256=sha256(Path(__file__).read_bytes()),
                  executed_business_requests=0, actual_run_admission="not assessed")
    with args.out.open("xb") as output:
        output.write(canonical(result))
    print(json.dumps({"selection": selected, "planned_by_arm": result["planned_by_arm"],
                      "config_differences": switches}, ensure_ascii=True))


if __name__ == "__main__":
    main()
