"""Pure M16 validation for the immutable bounded80 workload and native sources.

Transport and ControlledClient ownership remain with bounded80's runner. This
module never issues HTTP, invokes fixtures, hashes M8 identities, or deletes data.
"""
from __future__ import annotations

import base64
import collections
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import threading
import uuid


SCOPES = ("tenant_scope", "model_scope", "revision_scope", "knowledge_scope",
          "constraint_scope", "extra_scope", "prompt_scope")
KEYWORDS = ("entry_kind",) + SCOPES
PARAMETERS = {"stream": True, "max_tokens": 64, "temperature": 0}
PHASE_SOURCE = "source"


class SourceError(ValueError):
    pass


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def fingerprint(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise SourceError("duplicate JSON key")
        out[key] = value
    return out


def _json(raw):
    try:
        result = json.loads(raw, object_pairs_hook=_pairs,
                            parse_constant=lambda _: (_ for _ in ()).throw(SourceError("nonfinite JSON")))
        canonical(result)
        return result
    except (ValueError, UnicodeError, TypeError) as exc:
        raise SourceError("invalid complete JSON") from exc


def _require(condition, message):
    if not condition:
        raise SourceError(message)


def request_key(row):
    identity = row.get("identity", row)
    fields = ("run_id", "arm", "phase", "stage_trace_index", "original_trace_i", "intent_id")
    _require(isinstance(identity, dict) and all(key in identity for key in fields), "incomplete request identity")
    return canonical([identity[key] for key in fields]).decode("utf-8")


def load_frozen_inputs(path, expected_sha256, *, run_id):
    raw = Path(path).read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    _require(actual == expected_sha256 and isinstance(run_id, str) and run_id, "frozen input identity mismatch")
    data = _json(raw)
    _require(data.get("schema") == "li31_next_finite_mock_inputs_v1" and data.get("seed") == 20261030, "input schema/seed mismatch")
    questions = data.get("source_capture_questions")
    _require(isinstance(questions, list) and [x.get("id") for x in questions] == ["S1", "S2", "S3", "S4"], "four source order mismatch")
    phases = data.get("phases", {})
    seen_prompts, seen_original = set(), set()
    for phase, count, each in (("warmup", 6, 3), ("formal", 32, 16)):
        rows = phases.get(phase)
        _require(isinstance(rows, list) and len(rows) == count, "phase count mismatch")
        _require(collections.Counter(x.get("kind") for x in rows) == {"novel": each, "semantic_rewrite": each}, "kind allocation mismatch")
        for index, row in enumerate(rows, 1):
            kind = row["kind"]
            _require(type(row.get("i")) is int and row["i"] == index and row.get("phase") == phase
                     and row.get("at_ms") == (index - 1) * 1000 and type(row.get("at_ms")) is int, "trace order/schedule mismatch")
            _require(row.get("stream") is True and type(row.get("max_tokens")) is int and row["max_tokens"] == 64
                     and row.get("original_max_tokens") == 512 and row.get("warmup") is (phase == "warmup"), "request parameters changed")
            original = row.get("original_trace_i")
            _require(type(original) is int and original > 0 and original not in seen_original, "original trace identity repeated")
            seen_original.add(original)
            prompt = row.get("prompt")
            _require(isinstance(prompt, str) and prompt.strip() and prompt not in seen_prompts, "prompt overlap or missing prompt")
            seen_prompts.add(prompt)
            _require(row.get("expected_answer_id") == "ans-" + row.get("intent_id", ""), "answer label changed")
            _require(row.get("expected_l3_hit") is (kind == "semantic_rewrite") and
                     row.get("label") == ("reuse_allowed" if kind == "semantic_rewrite" else "reuse_forbidden"), "frozen labels changed")
    arms, all_rows = {}, []
    for arm in ("A", "C"):
        arm_phases = {"source": [], "warmup": copy.deepcopy(phases["warmup"]), "formal": copy.deepcopy(phases["formal"])}
        if arm == "C":
            for index, item in enumerate(questions, 1):
                arm_phases["source"].append({"i": index, "at_ms": (index - 1) * 1000,
                    "phase": "source", "original_trace_i": None, "original_max_tokens": None,
                    "prompt": item["question"], "intent_id": item["id"], "kind": "source_capture",
                    "label": "native_source", "expected_answer_id": "ans-" + item["id"],
                    "expected_l3_hit": False, "warmup": False, "max_tokens": 64, "stream": True,
                    "frozen_source_record": copy.deepcopy(item)})
        for phase in ("source", "warmup", "formal"):
            for row in arm_phases[phase]:
                row["identity"] = {"run_id": run_id, "arm": arm, "phase": phase,
                    "stage_trace_index": row["i"], "original_trace_i": row["original_trace_i"], "intent_id": row["intent_id"]}
                row["request_parameters"] = dict(PARAMETERS)
                all_rows.append(row)
        arms[arm] = arm_phases
    _require(len(all_rows) == 80 and len({request_key(row) for row in all_rows}) == 80, "80 request identity closure failed")
    return {"schema": "bounded80_inputs_v1", "input_sha256": actual, "arms": arms, "rows": all_rows}


def derive_client_trace(rows):
    derived, mapping = [], []
    for row in rows:
        client = {key: copy.deepcopy(value) for key, value in row.items()
                  if key not in ("identity", "request_parameters", "frozen_source_record")}
        label = client.get("expected_answer_id")
        _require(isinstance(label, str) and label.startswith("ans-"), "original answer label missing")
        client["expected_answer_id"] = ""
        derived.append(client)
        mapping.append({"identity": copy.deepcopy(row["identity"]), "original_row": copy.deepcopy(row),
                        "original_expected_answer_id": label, "client_expected_answer_id": "",
                        "required_audit": "pre_forward_native_version_fullbody_usage_intent_scope_TTL"})
    return {"rows": derived, "audit_mapping": mapping, "schema": "bounded80_client_label_mapping_v1"}


def _diff(left, right, prefix=""):
    if isinstance(left, dict) and isinstance(right, dict):
        result = []
        for key in sorted(set(left) | set(right)):
            if key not in left or key not in right:
                result.append(prefix + "/" + key)
            else:
                result.extend(_diff(left[key], right[key], prefix + "/" + key))
        return result
    if type(left) is not type(right) or left != right:
        return [prefix]
    return []


def validate_config_pair(template_A, template_C, actual_A, actual_C, replacements):
    def obj(value):
        return _json(Path(value).read_bytes()) if isinstance(value, (str, Path)) else copy.deepcopy(value)

    a, c, aa, cc = map(obj, (template_A, template_C, actual_A, actual_C))
    _require(_diff(a, c) == ["/cache/enabled", "/cache/l3/enabled"], "undeclared template differences")
    for arm, template, actual in (("A", a, aa), ("C", c, cc)):
        enabled = arm == "C"
        _require(template["cache"]["enabled"] is enabled and template["cache"]["l3"]["enabled"] is enabled, "cache switch mismatch")
        _require(template["cache"]["l3"]["stage1"]["index_refresh_ms"] == 3000, "business Stage1 changed")
        values = replacements.get(arm, {})
        allowed = {"NEXT_QDRANT_HTTP_HOSTPORT", "NEXT_EMBEDDING_HOSTPORT", "NEXT_RERANKER_HOSTPORT", "NEXT_MOCK_HOSTPORT", "NEXT_GATEWAY_HOSTPORT", "NEXT_COLLECTION"}
        _require(set(values) == allowed and all(isinstance(v, str) and v for v in values.values()), "replacement manifest incomplete")
        _require(all(re.fullmatch(r"127\.0\.0\.1:[1-9][0-9]{0,4}", v) and int(v.rsplit(":", 1)[1]) <= 65535
                     for k, v in values.items() if k != "NEXT_COLLECTION"), "nonloopback address replacement")
        _require(re.fullmatch(r"[A-Za-z0-9_-]+", values["NEXT_COLLECTION"]) is not None, "unsafe collection replacement")

        def substitute(value):
            if isinstance(value, str):
                for key, replacement in values.items():
                    value = value.replace("${" + key + "}", replacement)
                _require("${" not in value, "unresolved template environment")
                return value
            if isinstance(value, dict):
                return {key: substitute(item) for key, item in value.items()}
            if isinstance(value, list):
                return [substitute(item) for item in value]
            return value

        _require(canonical(substitute(template)) == canonical(actual), "materialized configuration drift")
    _require(replacements["A"]["NEXT_COLLECTION"] != replacements["C"]["NEXT_COLLECTION"], "arms share a collection")
    return {"valid": True, "template_differences": _diff(a, c), "actual_sha256": {"A": fingerprint(aa), "C": fingerprint(cc)},
            "replacements_sha256": fingerprint(replacements), "business_stage1_ms": 3000}


def _usage(value):
    _require(isinstance(value, dict), "terminal usage missing")
    fields = ("prompt_tokens", "completion_tokens", "total_tokens")
    _require(all(type(value.get(key)) is int and value[key] >= 0 for key in fields), "invalid usage units")
    _require(0 < value["completion_tokens"] <= 64 and value["total_tokens"] == value["prompt_tokens"] + value["completion_tokens"], "inconsistent complete usage")
    canonical(value)
    return value


def _complete_body(body):
    _require(isinstance(body, dict) and isinstance(body.get("id"), str) and body["id"]
             and isinstance(body.get("model"), str) and body["model"] and body.get("object") == "chat.completion"
             and type(body.get("created")) is int and body["created"] >= 0, "incomplete completion metadata")
    choices = body.get("choices")
    _require(isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict), "single complete choice required")
    choice = choices[0]
    message = choice.get("message")
    _require(type(choice.get("index")) is int and choice["index"] == 0
             and isinstance(message, dict) and message.get("role") == "assistant"
             and isinstance(message.get("content"), str) and message["content"].strip()
             and isinstance(choice.get("finish_reason"), str) and choice["finish_reason"], "incomplete answer body")
    _usage(body.get("usage"))
    canonical(body)
    return body


def parse_complete_sse(raw_bytes):
    _require(isinstance(raw_bytes, bytes) and 0 < len(raw_bytes) <= 4 * 1024 * 1024, "missing/oversize raw SSE")
    try:
        text = raw_bytes.decode("utf-8").removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeError as exc:
        raise SourceError("SSE is not complete UTF8") from exc
    _require(text.endswith("\n\n"), "unterminated SSE frame")
    metadata, message, choice_extra = {}, {}, {}
    pieces, usage, finish, done, frames, contents = [], None, None, False, 0, 0
    for frame in text.split("\n\n")[:-1]:
        data = []
        for line in frame.split("\n"):
            if not line or line.startswith(":"):
                continue
            field, _, value = line.partition(":")
            _require(field in ("data", "event", "id", "retry"), "unsupported SSE line")
            if field == "data":
                data.append(value.removeprefix(" "))
        if not data:
            continue
        _require(not done, "data after DONE")
        payload = "\n".join(data)
        if payload == "[DONE]":
            done = True
            continue
        chunk = _json(payload)
        _require(isinstance(chunk, dict) and "error" not in chunk, "SSE error response")
        frames += 1
        for key, value in chunk.items():
            if key in ("choices", "usage", "object"):
                continue
            _require(key not in metadata or canonical(metadata[key]) == canonical(value), "inconsistent streamed metadata")
            metadata[key] = value
        _require(chunk.get("object") in ("chat.completion.chunk", "chat.completion"), "unexpected stream object")
        if chunk.get("usage") is not None:
            current = _usage(chunk["usage"])
            _require(usage is None or usage == current, "conflicting streamed usage")
            usage = current
        choices = chunk.get("choices")
        _require(isinstance(choices, list) and len(choices) <= 1, "invalid streamed choices")
        for choice in choices:
            _require(isinstance(choice, dict) and type(choice.get("index")) is int and choice["index"] == 0, "stream choice index mismatch")
            delta = choice.get("delta")
            _require(isinstance(delta, dict) and set(delta) <= {"role", "content"}, "unsupported/incomplete streamed message")
            for key, value in delta.items():
                _require(isinstance(value, str), "nontext streamed message")
                if key == "content":
                    _require(finish is None or not value, "content after finish")
                    pieces.append(value)
                    contents += bool(value)
                else:
                    _require(value == "assistant" and ("role" not in message or message["role"] == value), "stream role changed")
                    message["role"] = value
            reason = choice.get("finish_reason")
            if reason is not None:
                _require(isinstance(reason, str) and reason and (finish is None or finish == reason), "invalid finish evidence")
                finish = reason
            for key, value in choice.items():
                if key not in ("index", "delta", "finish_reason"):
                    _require(key not in choice_extra or choice_extra[key] == value, "choice metadata changed")
                    choice_extra[key] = value
        if chunk.get("usage") is not None:
            _require(finish is not None, "usage was not terminal")
    _require(done and finish is not None and usage is not None and contents > 0, "SSE completion/DONE/usage missing")
    message.setdefault("role", "assistant")
    message["content"] = "".join(pieces)
    body = dict(metadata, object="chat.completion", choices=[dict(choice_extra, index=0, message=message, finish_reason=finish)], usage=usage)
    _complete_body(body)
    return {"schema": "bounded80_complete_sse_v1", "raw_sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "raw_bytes": len(raw_bytes), "body": body, "body_sha256": fingerprint(body), "usage": copy.deepcopy(usage),
            "usage_unit": "mock_output_work_unit", "data_events": frames, "content_events": contents, "done": True}


def inspect_native_point(point, *, wall_ns, expected_scopes=None):
    _require(isinstance(point, dict) and isinstance(point.get("id"), str), "native opaque UUID missing")
    try:
        _require(str(uuid.UUID(point["id"])) == point["id"].lower() and len(point["id"]) == 36, "noncanonical native UUID")
    except (ValueError, AttributeError) as exc:
        raise SourceError("invalid native opaque UUID") from exc
    payload, vector = point.get("payload"), point.get("vector")
    _require(isinstance(payload, dict) and payload.get("entry_kind") == "routecache_semantic"
             and payload.get("profile_identity_version") == "v2", "native v2 payload required")
    _require(not any(key.startswith("storage_replica") or key == "storage_source_id" for key in payload), "replica source forbidden")
    _require(all(isinstance(payload.get(key), str) and payload[key] for key in SCOPES), "seven native scopes missing")
    scopes = {key: payload[key] for key in SCOPES}
    _require(expected_scopes is None or scopes == expected_scopes, "native scope drift")
    _require(all(isinstance(payload.get(key), str) for key in ("question", "evidence", "session", "content_type"))
             and payload["question"].strip() and isinstance(payload.get("slots"), dict)
             and all(isinstance(k, str) and isinstance(v, str) for k, v in payload["slots"].items()), "native business fields incomplete")
    _require(payload["content_type"].split(";", 1)[0].strip().lower() == "application/json", "native value type changed")
    _require(type(wall_ns) is int and wall_ns >= 0 and type(payload.get("stored_at")) is int and type(payload.get("expires_at")) is int
             and payload["stored_at"] <= wall_ns // 1000000000 < payload["expires_at"]
             and payload["stored_at"] < payload["expires_at"], "native TTL invalid/expired")
    try:
        vector_valid = isinstance(vector, list) and len(vector) == 512 and all(type(x) in (int, float) and math.isfinite(x) for x in vector) and any(vector)
    except OverflowError:
        vector_valid = False
    _require(vector_valid, "native vector invalid")
    try:
        _require(isinstance(payload.get("value"), str) and payload["value"], "native full value missing")
        decoded = base64.b64decode(payload["value"], validate=True)
        body = _complete_body(_json(decoded.decode("utf-8")))
    except (ValueError, UnicodeError) as exc:
        raise SourceError("native full value invalid") from exc
    return {"point": copy.deepcopy(point), "point_id": point["id"], "version_id": fingerprint(point),
            "fullvalue_sha256": hashlib.sha256(decoded).hexdigest(), "body": body, "body_sha256": fingerprint(body),
            "vector_sha256": fingerprint(vector), "scopes": scopes}


class SourceLedger:
    def __init__(self, rows, *, max_points=42):
        _require(max_points == 42 and 0 < len(rows) <= 80, "invalid source ledger bounds")
        self.rows = {request_key(row): copy.deepcopy(row) for row in rows}
        _require(len(self.rows) == len(rows), "duplicate ledger identities")
        self.max_points, self.scopes = max_points, None
        self.completed, self.versions, self.current, self.freezes = {}, {}, {}, {}
        self.observations, self.client_runs = [], {}
        self.lock = threading.RLock()

    def _row(self, row):
        key = request_key(row)
        _require(key in self.rows and canonical(row) == canonical(self.rows[key]), "unfrozen request row")
        return key

    def observe_points(self, points, *, read_start_ns, read_end_ns, wall_ns, next_page_offset=None):
        with self.lock:
            _require(type(read_start_ns) is int and type(read_end_ns) is int and 0 <= read_start_ns <= read_end_ns, "observation time invalid")
            _require(isinstance(points, list) and len(points) <= self.max_points and next_page_offset is None, "native point cap/incomplete snapshot")
            _require(len(self.observations) < 161, "bounded observation count exceeded")
            ids = [point.get("id") for point in points if isinstance(point, dict)]
            _require(len(ids) == len(points) and len(set(ids)) == len(ids) and set(self.current) <= set(ids), "native point disappeared/duplicate")
            prefix = [key for key, item in self.completed.items() if item["completed_ns"] <= read_start_ns]
            prepared, new_versions = {}, []
            for point in points:
                item = inspect_native_point(point, wall_ns=wall_ns, expected_scopes=self.scopes)
                if self.scopes is None:
                    self.scopes = dict(item["scopes"])
                version = item["version_id"]
                if version not in self.versions:
                    producers = [(key, self.completed[key]) for key in prefix
                        if self.completed[key]["identity"]["arm"] == "C" and not self.completed[key]["decision"]["reused"]
                        and self.completed[key]["cache_status"] == "MISS" and self.completed[key]["body_sha256"] == item["body_sha256"]]
                    _require(len(producers) == 1, "native version lacks unique completed-prefix MISS producer")
                    producer_key, producer = producers[0]
                    item.update(producer_request_key=producer_key, producer_completed_ns=producer["completed_ns"],
                                intent_id=producer["identity"]["intent_id"], first_read_start_ns=read_start_ns,
                                first_visible_ns=read_end_ns, observation_index=len(self.observations))
                    new_versions.append(item)
                prepared[item["point_id"]] = version
            _require(len(self.versions) + len(new_versions) <= 6762, "bounded source version capacity exceeded")
            for item in new_versions:
                self.versions[item["version_id"]] = item
            self.current = prepared
            event = {"observation_index": len(self.observations), "read_start_ns": read_start_ns, "read_end_ns": read_end_ns,
                     "wall_ns": wall_ns, "completed_prefix": prefix, "snapshot_sha256": fingerprint(sorted(points, key=lambda x: x["id"])),
                     "point_count": len(points), "version_ids": [prepared[key] for key in sorted(prepared)],
                     "new_version_ids": [item["version_id"] for item in new_versions]}
            self.observations.append(event)
            return copy.deepcopy(event)

    def freeze_request(self, row, *, forward_ns, wall_ns):
        with self.lock:
            key = self._row(row)
            _require(key not in self.freezes and key not in self.completed and type(forward_ns) is int and forward_ns >= 0
                     and type(wall_ns) is int and wall_ns >= 0, "request cutoff duplicate/invalid")
            versions = [self.versions[value] for value in self.current.values()]
            _require(all(item["first_visible_ns"] <= forward_ns and item["producer_completed_ns"] <= forward_ns for item in versions), "source not visible before forward")
            if self.observations:
                _require(self.observations[-1]["read_end_ns"] <= forward_ns, "observation crosses request forward")
            prefix = [k for k, v in self.completed.items() if v["completed_ns"] <= forward_ns]
            historical = sorted(version for version, item in self.versions.items()
                if item["first_visible_ns"] <= forward_ns and item["producer_request_key"] in prefix
                and item["producer_completed_ns"] <= forward_ns and item["scopes"] == self.scopes
                and item["point"]["payload"]["stored_at"] * 1000000000 <= wall_ns
                < item["point"]["payload"]["expires_at"] * 1000000000)
            frozen = {"identity": copy.deepcopy(row["identity"]), "request_key": key, "forward_ns": forward_ns, "wall_ns": wall_ns,
                      "version_ids": sorted(self.current.values()), "historical_version_ids": historical, "completed_prefix": prefix,
                      "observation_index": len(self.observations) - 1}
            self.freezes[key] = frozen
            return copy.deepcopy(frozen)

    def validate_reuse(self, row, parsed_output, *, headers, actual_native_id=None):
        with self.lock:
            key = self._row(row)
            _require(key in self.freezes, "pre-forward source freeze missing")
            frozen = self.freezes[key]
            _complete_body(parsed_output.get("body"))
            _require(parsed_output.get("body_sha256") == fingerprint(parsed_output["body"]) and parsed_output.get("done") is True, "unvalidated output body")
            _require(isinstance(parsed_output.get("raw_sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", parsed_output["raw_sha256"]), "raw SSE identity missing")
            hdr = {str(k).lower(): v for k, v in headers.items()}
            status, layer = hdr.get("x-cache-status"), hdr.get("x-cache-layer", "")
            _require(status in ("MISS", "BYPASS", "DISABLED", "HIT", "MERGED", "ERROR") and layer in ("", "L1", "L2", "L3"), "unknown cache response")
            _require(status != "ERROR", "cache failure response")
            reused = status in ("HIT", "MERGED") or bool(layer)
            if row["identity"]["arm"] == "A":
                _require(status == "DISABLED" and not reused, "cache-off arm status mismatch/reuse")
            else:
                _require(status != "DISABLED", "cache-on arm unexpectedly disabled")
            _require(not (row["kind"] == "novel" and reused), "novel cached reuse forbidden")
            if row["identity"]["phase"] == "source":
                _require(status == "MISS" and not layer, "native source request was not MISS")
            if not reused:
                _require(not layer, "nonreuse response claims cache layer")
                return {"valid": True, "reused": False, "cache_status": status, "cache_layer": layer, "source_version_id": None}
            _require(status in ("HIT", "MERGED") and (status != "HIT" or layer), "inconsistent cache headers")
            matches = []
            eligible = frozen["version_ids"] if layer == "L3" else frozen["historical_version_ids"]
            for version in eligible:
                source = self.versions[version]
                if (source["producer_request_key"] in frozen["completed_prefix"] and source["intent_id"] == row["intent_id"]
                        and source["body_sha256"] == parsed_output["body_sha256"] and source["scopes"] == self.scopes
                        and source["point"]["payload"]["stored_at"] * 1000000000 <= frozen["wall_ns"]
                        < source["point"]["payload"]["expires_at"] * 1000000000
                        and (actual_native_id is None or source["point_id"] == actual_native_id)):
                    matches.append(source)
            _require(len(matches) == 1, "reuse lacks unique prior-visible same-intent fullbody source")
            source = matches[0]
            return {"valid": True, "reused": True, "cache_status": status, "cache_layer": layer,
                    "source_version_id": source["version_id"], "point_id": source["point_id"],
                    "source_kind": "current_native" if layer == "L3" else "historical_exact",
                    "source_was_current_at_cutoff": source["version_id"] in frozen["version_ids"],
                    "producer_request_key": source["producer_request_key"], "cutoff_forward_ns": frozen["forward_ns"]}

    def complete_request(self, row, parsed_output, *, headers, completed_ns, wall_ns,
                         client_terminal, proxy_upstream_complete_ns, actual_native_id=None):
        with self.lock:
            key = self._row(row)
            _require(key not in self.completed, "request completion duplicated")
            _require(isinstance(client_terminal, dict) and client_terminal.get("terminal_class") == "success"
                     and client_terminal.get("complete") is True and client_terminal.get("output_valid") is True
                     and client_terminal.get("failed") is False and client_terminal.get("dispatch_granted") is True
                     and type(client_terminal.get("status")) in (int, str) and client_terminal["status"] in (200, "200")
                     and type(client_terminal.get("trace_index")) is int and client_terminal["trace_index"] == row["i"]
                     and isinstance(client_terminal.get("run_id"), str) and client_terminal["run_id"], "client successful terminal evidence missing")
            decision = self.validate_reuse(row, parsed_output, headers=headers, actual_native_id=actual_native_id)
            _require(type(completed_ns) is int and type(proxy_upstream_complete_ns) is int
                     and self.freezes[key]["forward_ns"] <= proxy_upstream_complete_ns <= completed_ns, "client/proxy completion causality invalid")
            phase = (row["identity"]["arm"], row["identity"]["phase"])
            client_run = client_terminal["run_id"]
            _require(phase not in self.client_runs or self.client_runs[phase] == client_run, "client run changed within phase")
            self.client_runs[phase] = client_run
            result = {"request_key": key, "identity": copy.deepcopy(row["identity"]), "completed_ns": completed_ns,
                      "proxy_upstream_complete_ns": proxy_upstream_complete_ns, "wall_ns": wall_ns,
                      "client_terminal": copy.deepcopy(client_terminal), "body": copy.deepcopy(parsed_output["body"]),
                      "body_sha256": parsed_output["body_sha256"], "raw_sse_sha256": parsed_output["raw_sha256"],
                      "cache_status": decision["cache_status"], "decision": decision}
            self.completed[key] = result
            return copy.deepcopy(result)

    def freeze_initial_sources(self, payload_schema, *, wall_ns):
        with self.lock:
            sources = [self.versions[value] for value in self.current.values()]
            _require(len(sources) == 4 and len({x["intent_id"] for x in sources}) == 4
                     and {x["intent_id"] for x in sources} == {"S1", "S2", "S3", "S4"}
                     and all(self.completed[x["producer_request_key"]]["identity"]["phase"] == "source" for x in sources), "initial native source four not proven")
            _require(isinstance(payload_schema, dict) and set(payload_schema) == set(KEYWORDS)
                     and all(isinstance(payload_schema[key], dict) and payload_schema[key].get("data_type") == "keyword"
                             and type(payload_schema[key].get("points")) is int and payload_schema[key]["points"] == 4 for key in KEYWORDS), "native eight keyword not ready")
            for source in sources:
                inspect_native_point(source["point"], wall_ns=wall_ns, expected_scopes=self.scopes)
            def distribution(values):
                return {"count": len(values), "min": min(values), "max": max(values), "total": sum(values),
                        "histogram": dict(sorted(collections.Counter(str(x) for x in values).items()))}
            distribution_fields = {
                "question_utf8_bytes": [len(x["point"]["payload"]["question"].encode("utf-8")) for x in sources],
                "answer_text_utf8_bytes": [len(x["body"]["choices"][0]["message"]["content"].encode("utf-8")) for x in sources],
                "encoded_value_utf8_bytes": [len(x["point"]["payload"]["value"].encode("utf-8")) for x in sources],
                "decoded_response_bytes": [len(base64.b64decode(x["point"]["payload"]["value"])) for x in sources],
                "payload_utf8_bytes": [len(canonical(x["point"]["payload"])) for x in sources]}
            return {"schema": "bounded80_native_initial_four_v1", "versions": copy.deepcopy(sources),
                    "native_keyword_schema": copy.deepcopy(payload_schema), "wall_ns": wall_ns,
                    "distribution": {name: distribution(values) for name, values in distribution_fields.items()},
                    "native_usage_values": dict(collections.Counter(canonical(x["body"]["usage"]).decode("utf-8") for x in sources)),
                    "usage_unit": "mock_output_work_unit", "scopes": copy.deepcopy(self.scopes)}

    def export(self):
        with self.lock:
            return copy.deepcopy({"schema": "bounded80_source_ledger_v1", "max_points": self.max_points,
                                  "versions": self.versions, "observations": self.observations,
                                  "request_freezes": self.freezes, "completed": self.completed, "scopes": self.scopes,
                                  "visibility_cutoff": "actual Gateway forward; producer client success observed before read started"})
