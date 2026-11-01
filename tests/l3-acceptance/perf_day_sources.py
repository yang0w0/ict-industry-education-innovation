"""Pure, bounded provenance consumer for explicitly frozen performance batches.

No HTTP, listener, process, tree walk, sleep, or implicit source creation. Native
capture producers and client evidence readers are separate owned components.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, fields
from datetime import datetime
from email.utils import parsedate_to_datetime
import gzip
import hashlib
import io
import json
import math
import os
from pathlib import Path
import queue
import re
import select
import socket
import stat
import threading
import time
import uuid
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


NATIVE_SCOPES = ("tenant_scope", "model_scope", "revision_scope", "knowledge_scope",
                 "constraint_scope", "extra_scope", "prompt_scope")
LOOKUP_INPUTS = ("tenant", "model", "revision", "knowledge", "constraint", "extra", "prompt")


class SourceError(RuntimeError):
    pass


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def fingerprint(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def require(condition, reason):
    if not condition:
        raise SourceError(reason)


def identity_key(identity):
    require(isinstance(identity, dict), "request identity missing")
    for name in ("run_id", "batch_id", "arm", "stage", "client_id", "intent_id"):
        require(isinstance(identity.get(name), str) and identity[name], "incomplete composite request identity")
    require(type(identity.get("trace_index")) is int and identity["trace_index"] >= 0, "invalid local trace index")
    require(identity.get("original_trace_i") is None or type(identity.get("original_trace_i")) is int,
            "invalid original trace identity")
    return canonical(identity).decode("utf-8")


@dataclass(frozen=True)
class SourceLimits:
    max_requests: int
    max_origins: int
    max_sources: int
    max_versions: int
    max_events: int
    max_pending: int
    max_body_bytes: int
    max_artifact_bytes: int
    max_output_units: int

    def __post_init__(self):
        for field in fields(self):
            require(type(getattr(self, field.name)) is int and getattr(self, field.name) > 0,
                    "all source bounds must be explicit positive integers")


def decode_entity(stored, *, stored_sha256, entity_sha256, entity_bytes, compression, limit):
    """Verify bounded at-rest bytes; caller owns paths and raw index/close proof."""
    require(isinstance(stored, bytes) and len(stored) <= limit, "stored body exceeds bound")
    require(hashlib.sha256(stored).hexdigest() == stored_sha256, "stored body SHA mismatch")
    require(type(entity_bytes) is int and 0 <= entity_bytes <= limit, "entity size exceeds bound")
    if compression == "identity":
        raw = stored
    elif compression == "gzip":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(stored)) as stream:
                raw = stream.read(limit + 1)
        except (OSError, EOFError) as exc:
            raise SourceError("invalid compressed entity") from exc
    else:
        raise SourceError("unknown at-rest compression")
    require(len(raw) == entity_bytes and len(raw) <= limit, "entity truncated or exceeds bound")
    require(hashlib.sha256(raw).hexdigest() == entity_sha256, "entity SHA mismatch")
    return raw


def json_value(raw):
    try:
        def unique_pairs(pairs):
            result = {}
            for key, value in pairs:
                require(key not in result, "duplicate JSON key")
                result[key] = value
            return result
        return json.loads(raw, object_pairs_hook=unique_pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(SourceError("nonfinite JSON")))
    except (ValueError, UnicodeError) as exc:
        raise SourceError("invalid JSON/UTF8") from exc


def validate_body(body, *, max_output_units):
    require(type(max_output_units) is int and max_output_units > 0, "frozen output bound missing")
    require(isinstance(body, dict) and isinstance(body.get("id"), str) and body["id"]
            and isinstance(body.get("model"), str) and body["model"]
            and body.get("object") == "chat.completion" and type(body.get("created")) is int
            and body["created"] >= 0, "incomplete completion metadata")
    choices = body.get("choices")
    require(isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict),
            "single complete choice required")
    choice = choices[0]
    message = choice.get("message")
    require(type(choice.get("index")) is int and choice["index"] == 0 and isinstance(message, dict)
            and message.get("role") == "assistant" and isinstance(message.get("content"), str)
            and message["content"].strip() and isinstance(choice.get("finish_reason"), str)
            and choice["finish_reason"], "incomplete answer body")
    usage = body.get("usage")
    names = ("prompt_tokens", "completion_tokens", "total_tokens")
    require(isinstance(usage, dict) and all(type(usage.get(k)) is int and usage[k] >= 0 for k in names),
            "complete typed usage missing")
    require(0 < usage["completion_tokens"] <= max_output_units
            and usage["total_tokens"] == usage["prompt_tokens"] + usage["completion_tokens"],
            "usage exceeds frozen output bound or inconsistent total")
    try:
        return fingerprint(body)
    except (ValueError, TypeError) as exc:
        raise SourceError("noncanonical complete body") from exc


def replay_projection(body, *, max_output_units):
    """M11 wrapAsChunk preserves these fields and regenerates created.

    Full source bytes and all unknown fields remain in the source artifact;
    this projection is an additional comparison, never a rewritten fullbody.
    """
    validate_body(body, max_output_units=max_output_units)
    choice = body["choices"][0]
    return dict(id=body["id"], model=body["model"], content=choice["message"]["content"],
                finish_reason=choice["finish_reason"], usage=body["usage"])


def parse_complete_sse(raw, *, limit, max_output_units):
    require(isinstance(raw, bytes) and len(raw) <= limit, "SSE exceeds frozen bound")
    try:
        text = raw.decode("utf-8")
    except UnicodeError as exc:
        raise SourceError("incomplete SSE UTF8") from exc
    require(text.endswith(("\n\n", "\r\n\r\n")), "incomplete SSE framing")
    metadata, content, ids, models, created_values, roles = [], [], [], [], [], []
    usage, finish, done, null_content = None, None, False, 0
    for frame in re.split(r"\r?\n\r?\n", text):
        lines = frame.splitlines()
        data = [line[5:].removeprefix(" ") for line in lines if line.startswith("data:")]
        if not data:
            require(not any(line and not line.startswith((":", "event:", "id:", "retry:")) for line in lines),
                    "unknown SSE framing")
            continue
        require(not done, "SSE data after DONE")
        payload = "\n".join(data)
        if payload == "[DONE]":
            done = True
            continue
        chunk = json_value(payload)
        require(isinstance(chunk, dict), "SSE chunk must be an object")
        metadata.append(chunk)  # includes unknown fields and every raw metadata value
        for name, values in (("id", ids), ("model", models)):
            value = chunk.get(name)
            require(value is None or isinstance(value, str), "invalid SSE metadata type")
            if value:
                values.append(value)
        created = chunk.get("created", 0)
        require(type(created) is int and created >= 0, "invalid SSE created")
        created_values.append(created)
        if chunk.get("usage") is not None:
            usage = chunk["usage"]
        choices = chunk.get("choices")
        require(isinstance(choices, list) and len(choices) <= 1, "invalid SSE choices")
        for choice in choices:
            require(isinstance(choice, dict) and type(choice.get("index")) is int and choice["index"] == 0,
                    "invalid SSE choice index")
            for name in ("delta", "message"):
                fragment = choice.get(name)
                require(fragment is None or isinstance(fragment, dict), "invalid SSE content container")
                if fragment is None:
                    continue
                if "role" in fragment:
                    require(fragment["role"] is None or isinstance(fragment["role"], str), "invalid SSE role")
                    roles.append(fragment["role"])
                value = fragment.get("content")
                require(value is None or isinstance(value, str), "invalid SSE content type")
                if "content" in fragment and value is None:
                    null_content += 1
                if isinstance(value, str) and value:
                    require(finish is None, "content after terminal finish")
                    content.append(value)
            if choice.get("finish_reason") is not None:
                require(isinstance(choice["finish_reason"], str) and choice["finish_reason"], "invalid finish reason")
                finish = choice["finish_reason"]
    require(done and content and ids and models and finish is not None and usage is not None,
            "incomplete SSE terminal/body/usage")
    nonzero_created = [value for value in created_values if value != 0]
    require(nonzero_created, "collector created fallback unobserved")
    body = dict(id=ids[-1], object="chat.completion", created=nonzero_created[-1], model=models[-1],
                choices=[dict(index=0, message=dict(role="assistant", content="".join(content)), finish_reason=finish)],
                usage=usage)
    body_sha = validate_body(body, max_output_units=max_output_units)
    return dict(body=body, usage=usage, body_sha256=body_sha,
                replay_projection_sha256=fingerprint(replay_projection(body, max_output_units=max_output_units)),
                raw_sha256=hashlib.sha256(raw).hexdigest(), raw_bytes=len(raw), raw_entity_unchanged=True,
                metadata_sequence=metadata, created_sequence=created_values, role_sequence=roles,
                null_delta_content_frames=null_content, done=True,
                projection_policy="pd31_m11_stream_projection_policy_v1")


def parse_loadgen_record(record, *, max_output_units, limit=2097152):
    """Read the public optional M14 v1 record; never rewrite original fields."""
    require(record.get("schema") == "loadgen_response_evidence_v1", "unknown raw client schema")
    require(record.get("capture_error") in (None, "") and record.get("response_close_error") in (None, "")
            and record.get("capture_limit_exceeded") is False, "raw capture incomplete/error")
    try:
        raw = base64.b64decode(record["response_entity_base64"], validate=True)
        request = base64.b64decode(record["request_body_base64"], validate=True)
    except (ValueError, KeyError) as exc:
        raise SourceError("invalid raw client base64") from exc
    require(len(raw) == record["response_entity_bytes"] <= limit
            and hashlib.sha256(raw).hexdigest() == record["response_entity_sha256"], "response entity SHA/length mismatch")
    require(len(request) == record["request_body_bytes"] <= 65536
            and hashlib.sha256(request).hexdigest() == record["request_body_sha256"], "request entity SHA/length mismatch")
    request_body = json_value(request)
    require(isinstance(request_body, dict) and type(request_body.get("max_tokens")) is int
            and request_body["max_tokens"] == max_output_units, "request output bound differs from frozen protocol")
    result = dict(run_id=record["run_id"], trace_index=record["trace_index"], raw_response_status=record["response_status"],
        http_status=record["response_status"] or None, request_body=request_body,
        request_body_sha256=record["request_body_sha256"], raw_entity_sha256=record["response_entity_sha256"],
        response_headers=record["response_headers_redacted"], target_url=record["target_url"], body=None)
    if record["response_status"] == 200:
        parsed = parse_complete_sse(raw, limit=limit, max_output_units=max_output_units)
        result.update(parsed=parsed, body=parsed["body"], body_sha256=parsed["body_sha256"])
    return result


def inspect_native_point(point, *, wall_ns, max_output_units):
    require(isinstance(point, dict) and isinstance(point.get("id"), str), "actual native opaque ID missing")
    try:
        require(str(uuid.UUID(point["id"])) == point["id"].lower() and len(point["id"]) == 36,
                "noncanonical actual native UUID")
    except ValueError as exc:
        raise SourceError("invalid actual native UUID") from exc
    payload, vector = point.get("payload"), point.get("vector")
    require(isinstance(payload, dict) and payload.get("entry_kind") == "routecache_semantic"
            and payload.get("profile_identity_version") == "v2", "native v2 payload missing")
    require(not any(key == "storage_source_id" or key.startswith("storage_replica") for key in payload),
            "storage replicas cannot prove an actual native source")
    scopes = {key: payload.get(key) for key in NATIVE_SCOPES}
    require(all(isinstance(value, str) and value for value in scopes.values()), "seven actual native scopes missing")
    require(all(isinstance(payload.get(key), str) for key in ("question", "evidence", "session", "content_type"))
            and payload["question"].strip() and isinstance(payload.get("slots"), dict)
            and all(isinstance(k, str) and isinstance(v, str) for k, v in payload["slots"].items()), "incomplete native business fields")
    require(payload["content_type"].split(";", 1)[0].strip().lower() == "application/json", "native value content type changed")
    require(type(wall_ns) is int and wall_ns >= 0 and type(payload.get("stored_at")) is int
            and type(payload.get("expires_at")) is int and payload["stored_at"] <= wall_ns // 1000000000 < payload["expires_at"],
            "native source TTL invalid/expired")
    try:
        valid_vector = (isinstance(vector, list) and len(vector) == 512
                        and all(type(v) in (int, float) and math.isfinite(v) for v in vector) and any(vector))
    except OverflowError:
        valid_vector = False
    require(valid_vector, "native vector dimension/type invalid")
    require(isinstance(payload.get("value"), str) and payload["value"], "native full value missing")
    try:
        value = base64.b64decode(payload["value"], validate=True)
    except ValueError as exc:
        raise SourceError("invalid native value base64") from exc
    body = json_value(value)
    body_sha = validate_body(body, max_output_units=max_output_units)
    return dict(body=body, body_sha256=body_sha, scopes=scopes,
                fullvalue_sha256=hashlib.sha256(value).hexdigest(), vector_sha256=fingerprint(vector),
                replay_projection_sha256=fingerprint(replay_projection(body, max_output_units=max_output_units)))


def fence_views(value):
    require(isinstance(value, dict) and set(value) == {"lookup_inputs", "native_scopes"},
            "actual fence views missing")
    lookup, native = value["lookup_inputs"], value["native_scopes"]
    require(isinstance(lookup, dict) and set(lookup) == set(LOOKUP_INPUTS), "seven actual lookup inputs missing")
    canonical(lookup)
    if native is not None:
        require(isinstance(native, dict) and set(native) == set(NATIVE_SCOPES)
                and all(isinstance(x, str) and x for x in native.values()), "seven actual native scopes missing")
    return json.loads(canonical(value))


class SourceLedger:
    """Ordered actor evidence, independent of producer client network completion.

    Version references are evidence SHA values, never recomputed M8 IDs.
    Unknown references stay pending; later *logical* sources cannot repair an
    earlier selection. Native actor capture is required for that mode.
    """
    def __init__(self, limits):
        require(isinstance(limits, SourceLimits), "frozen source limits required")
        self.limits = limits
        self.actors, self.last, self.closed = {}, {}, {}
        self.events, self.origins, self.versions, self.operations, self.reads = {}, {}, {}, {}, {}
        self.readbacks = {}
        self.requests, self.clients, self.deliveries, self.decisions = {}, {}, {}, {}
        self.blobs, self.retained_bytes, self.first_failure = {}, 0, None

    def _retain(self, value):
        raw = canonical(value)
        require(len(raw) <= self.limits.max_body_bytes, "single source artifact exceeds bound")
        key = hashlib.sha256(raw).hexdigest()
        if key not in self.blobs:
            require(self.retained_bytes + len(raw) <= self.limits.max_artifact_bytes, "retained source bytes exceed bound")
            self.blobs[key] = raw.decode("utf-8")
            self.retained_bytes += len(raw)
        return key

    def register_actor(self, actor):
        actor = json.loads(canonical(actor))
        clock = actor.get("clock_id")
        require(isinstance(clock, str) and clock and clock not in self.actors, "duplicate/missing actor clock")
        require(type(actor.get("pid")) is int and actor["pid"] > 0
                and type(actor.get("creation_filetime")) is int and actor["creation_filetime"] > 0,
                "original actor process identity missing")
        for name in ("actor_id", "binary_sha256", "config_sha256"):
            require(isinstance(actor.get(name), str) and actor[name], "actor source binding missing")
        self.actors[clock], self.last[clock] = actor, 0

    def register_requests(self, rows):
        require(not self.requests and len(rows) <= self.limits.max_requests, "planned request bound exceeded/replaced")
        for row in rows:
            key = identity_key(row["identity"])
            require(key not in self.requests and type(row.get("reuse_forbidden")) is bool, "duplicate or unlabelled request")
            self.requests[key] = json.loads(canonical(row))

    def _event(self, event):
        require(len(self.events) < self.limits.max_events, "source event bound exceeded")
        clock, sequence, ref = event.get("clock_id"), event.get("sequence_id"), event.get("event_id")
        require(clock in self.actors and clock not in self.closed, "unknown/closed actor clock")
        require(type(sequence) is int and sequence == self.last[clock] + 1, "source event sequence gap/duplicate")
        require(isinstance(ref, str) and ref and ref not in self.events, "duplicate/missing source event ID")
        require(type(event.get("event_monotonic_ns")) is int and type(event.get("event_unix_ns")) is int,
                "source event clock observation missing")
        self._retain(event)
        self.last[clock] = sequence
        self.events[ref] = json.loads(canonical(event))
        return ref

    def _earlier(self, source, target):
        if source["clock_id"] == target["clock_id"] and source["sequence_id"] < target["sequence_id"]:
            return True
        # Only actual capture-producer causal references bridge process clocks.
        # Artifact arrival order or matching body hashes never create an edge.
        pending, seen = list(target.get("causal_predecessors", [])), set()
        while pending:
            reference = pending.pop()
            if reference in seen:
                continue
            seen.add(reference)
            if reference == source["event_id"]:
                return True
            prior = self.events.get(reference)
            if prior is not None:
                if source["clock_id"] == prior["clock_id"] and source["sequence_id"] < prior["sequence_id"]:
                    return True
                pending.extend(prior.get("causal_predecessors", []))
        return False

    def observe_gateway_event(self, event):
        try:
            ref = self._event(event)
            kind = event.get("kind")
            if kind == "origin_complete":
                self._origin(event, ref)
            elif kind == "exact_store":
                self._exact(event, ref)
            elif kind == "native_submit":
                self._native_submit(event, ref)
            elif kind == "native_ack":
                self._ack(event, ref)
            elif kind == "native_read":
                self._read(event, ref)
            elif kind == "cache_delivery":
                key = identity_key(event["request_identity"])
                require(key in self.requests and key not in self.deliveries, "unknown/duplicate cache delivery identity")
                self.deliveries[key] = ref
            else:
                raise SourceError("unfrozen source event kind")
            return self.resolve_ready()
        except (SourceError, KeyError, TypeError, ValueError) as exc:
            self._fail("source_evidence_invalid", str(exc))
            raise

    def _origin(self, event, ref):
        require(len(self.origins) < self.limits.max_origins, "origin bound exceeded")
        require(event.get("actual_origin_status") == 200 and event.get("complete") is True
                and event.get("from_cache") is False, "origin is not an actual complete backend response")
        body_sha = validate_body(event["body"], max_output_units=self.limits.max_output_units)
        require(len(canonical(event["body"])) <= self.limits.max_body_bytes, "origin body exceeds bound")
        require(identity_key(event["producer_request_identity"]) in self.requests, "unplanned source producer")
        self.origins[ref] = dict(event_id=ref, body_sha256=body_sha, body_ref=self._retain(event["body"]),
            producer_request_identity=event["producer_request_identity"], fence_views=fence_views(event["fence_views"]))

    def _source(self, value):
        key = fingerprint(value)
        if key not in self.versions:
            require(len(self.versions) < self.limits.max_versions, "version bound exceeded")
            sources = {(v["kind"], v.get("native_point_id"), v.get("actual_record_key_digest")) for v in self.versions.values()}
            source = (value["kind"], value.get("native_point_id"), value.get("actual_record_key_digest"))
            require(source in sources or len(sources) < self.limits.max_sources, "source count exceeds bound")
            self.versions[key] = value
        return key

    def _exact(self, event, ref):
        origin = self.origins[event["origin_event_id"]]
        require(self._earlier(self.events[origin["event_id"]], event), "exact store precedes full origin")
        require(event.get("store_succeeded") is True and event.get("native_point_id") is None,
                "exact store failed or fabricated a native point")
        require(event["body_sha256"] == origin["body_sha256"] and fence_views(event["fence_views"]) == origin["fence_views"],
                "exact store changed body or fences")
        stored, expires = event["stored_at_unix_ns"], event["expires_at_unix_ns"]
        require(type(stored) is int and type(expires) is int and stored < expires, "actual exact TTL missing")
        require(isinstance(event["actual_record_key_digest"], str) and event["actual_record_key_digest"], "actual exact key missing")
        self._source(dict(kind="exact", event_id=ref, origin_event_id=origin["event_id"], body_sha256=origin["body_sha256"],
            actual_record_key_digest=event["actual_record_key_digest"], native_point_id=None,
            fence_views=origin["fence_views"], stored_at_unix_ns=stored, expires_at_unix_ns=expires))

    def _native_submit(self, event, ref):
        operation = event["operation_id"]
        require(operation not in self.operations and type(event.get("wait")) is bool, "duplicate/unbounded native operation")
        origin = self.origins[event["origin_event_id"]]
        require(self._earlier(self.events[origin["event_id"]], event), "native submit precedes full origin")
        points = event["points"]
        require(isinstance(points, list) and 0 < len(points) <= 128, "native batch bound exceeded")
        versions = []
        for point in points:
            observed = inspect_native_point(point, wall_ns=event["event_unix_ns"], max_output_units=self.limits.max_output_units)
            require(observed["body_sha256"] == origin["body_sha256"]
                    and observed["scopes"] == origin["fence_views"]["native_scopes"], "native body/origin seven scopes mismatch")
            payload = point["payload"]
            versions.append(self._source(dict(kind="native", event_id=ref, origin_event_id=origin["event_id"],
                body_sha256=origin["body_sha256"], native_point_id=point["id"], actual_record_key_digest=None,
                point_ref=self._retain(point), payload_sha256=fingerprint(payload), submitted_vector_sha256=fingerprint(point["vector"]),
                readback_vector_sha256=None, fence_views=origin["fence_views"],
                stored_at_unix_ns=payload["stored_at"] * 1000000000, expires_at_unix_ns=payload["expires_at"] * 1000000000)))
        self.operations[operation] = dict(event_id=ref, wait=event["wait"], version_ids=versions,
                                          write_succeeded=None, visible_via_ack=False, ack_event_id=None)

    def _ack(self, event, ref):
        operation = self.operations[event["operation_id"]]
        require(self._earlier(self.events[operation["event_id"]], event) and operation["ack_event_id"] is None,
                "native ACK order/duplicate invalid")
        success = event.get("http_status") == 200 and event.get("error") is None and event.get("native_operation_status") == "completed"
        operation.update(write_succeeded=success, visible_via_ack=success and operation["wait"], ack_event_id=ref)

    def _read(self, event, ref):
        require(event.get("http_status") == 200 and event.get("error") is None, "native read failed")
        result = []
        for observed in event["points"]:
            point_id, payload = observed["id"], observed["payload"]
            candidates = []
            for key, version in self.versions.items():
                if version["kind"] != "native" or version["native_point_id"] != point_id:
                    continue
                if not self._earlier(self.events[version["event_id"]], event):
                    continue
                submitted = json.loads(self.blobs[version["point_ref"]])
                omitted = event.get("actual_payload_exclude", [])
                require(set(omitted) <= {"session"}, "unproven native payload omissions")
                expected = {k: v for k, v in submitted["payload"].items() if k not in omitted}
                if payload != expected:
                    continue
                vector = observed.get("vector")
                if vector is not None:
                    require(isinstance(vector, list) and len(vector) == 512
                            and all(type(v) in (int, float) and math.isfinite(v) for v in vector), "readback vector dimension/type invalid")
                    require(max(abs(a - b) for a, b in zip(vector, submitted["vector"])) <= 2e-6,
                            "readback vector differs beyond frozen2e-6")
                    self.readbacks.setdefault(key, []).append(dict(event_id=ref, vector_sha256=fingerprint(vector)))
                candidates.append(key)
            # Incomplete metadata reads cannot create a full answer/source.
            require(candidates or "value" not in payload, "native read version has no earlier submitted source")
            result.extend(candidates)
        self.reads[ref] = result

    def observe_client_record(self, record):
        key = identity_key(record["request_identity"])
        require(key in self.requests and key not in self.clients, "unknown/duplicate client evidence identity")
        self.clients[key] = json.loads(canonical(record))
        return self.resolve_ready()

    def _decision(self, key):
        client, planned = self.clients[key], self.requests[key]
        if client.get("not_dispatched") is True:
            return dict(state="not_dispatched", source_kind=None)
        require(client.get("output_close_error") is None, "client evidence writer/close failure")
        if client.get("client_terminal") != "success":
            return dict(state="request_failed", source_kind=None, terminal=client.get("client_terminal"))
        require(client.get("response_complete") is True and client.get("output_valid") is True, "successful response lacks complete valid output")
        validate_body(client["body"], max_output_units=self.limits.max_output_units)
        headers = {k.lower(): v for k, v in client["response_headers"].items()}
        status, layer = headers.get("x-cache-status"), headers.get("x-cache-layer", "")
        reused = status in ("HIT", "MERGED") or bool(layer)
        if not reused:
            if status is None:
                require(planned.get("role") == "D" and isinstance(planned.get("owned_direct_target"), str)
                        and client.get("target_url") == planned["owned_direct_target"]
                        and "x-cache-status" not in headers and "x-cache-layer" not in headers,
                        "missing cache headers do not prove a direct request")
                return dict(state="valid_direct", source_kind=None)
            require(status in ("DISABLED", "MISS", "BYPASS"), "unknown/failing cache status")
            return dict(state="valid_nonreuse", source_kind=None)
        require(not planned["reuse_forbidden"], "definite forbidden cached reuse")
        if key not in self.deliveries:
            return None
        delivery = self.events[self.deliveries[key]]
        client_projection = fingerprint(replay_projection(client["body"], max_output_units=self.limits.max_output_units))
        require(delivery["delivery_projection_sha256"] == client_projection, "cache delivery/client emitted projection mismatch")
        mode = delivery["source_kind"]
        if mode == "merged_live":
            return dict(state="source_unproven", reason="live fanout requires actual chunk-prefix producer", source_kind=mode)
        if mode == "merged_full":
            origin_ref = delivery["origin_event_id"]
            if origin_ref not in self.origins:
                return None
            origin = self.origins[origin_ref]
            require(self._earlier(self.events[origin_ref], delivery), "future origin cannot repair MERGED")
            require(delivery.get("join_origin_event_id") == origin_ref, "MERGED has no actual join reference")
            candidates = [dict(origin_event_id=origin_ref, body_sha256=origin["body_sha256"],
                               fence_views=origin["fence_views"], native_point_id=None)]
        else:
            require(mode in ("native", "exact"), "unknown cache source kind")
            keys = self.reads.get(delivery.get("source_selection_event_id"), []) if mode == "native" else list(self.versions)
            candidates = []
            for version_id in keys:
                version = self.versions[version_id]
                if version["kind"] != mode or not self._earlier(self.events[version["event_id"]], delivery):
                    continue
                if mode == "native":
                    selection = self.events.get(delivery["source_selection_event_id"])
                    require(selection is not None and self._earlier(selection, delivery), "future native selection")
                    if version["native_point_id"] != delivery.get("native_point_id"):
                        continue
                elif version["actual_record_key_digest"] != delivery.get("actual_record_key_digest"):
                    continue
                checked_at = delivery.get("selected_at_unix_ns")
                require(type(checked_at) is int, "actual source selection/check time missing")
                if version["stored_at_unix_ns"] <= checked_at < version["expires_at_unix_ns"]:
                    candidates.append(dict(version, version_id=version_id))
        actual_fences = fence_views(delivery["fence_views"])
        matches = [v for v in candidates if fingerprint(replay_projection(
                   json.loads(self.blobs[self.origins[v["origin_event_id"]]["body_ref"]]),
                   max_output_units=self.limits.max_output_units)) == client_projection
                   and v["fence_views"] == actual_fences
                   and self.origins[v["origin_event_id"]]["producer_request_identity"]["intent_id"] == planned["identity"]["intent_id"]]
        require(matches, "cache source body/usage/fence/TTL/intent proof missing")
        require(all(identity_key(self.origins[v["origin_event_id"]]["producer_request_identity"]) != key for v in matches),
                "HIT cannot create its own origin")
        return dict(state="valid_reuse", source_kind=mode, native_point_ids=sorted({v["native_point_id"] for v in matches if v["native_point_id"]}),
                    source_version_ids=sorted(v["version_id"] for v in matches if "version_id" in v),
                    origin_event_ids=sorted({v["origin_event_id"] for v in matches}))

    def resolve_ready(self):
        changed = []
        for key in self.clients:
            if key in self.decisions:
                continue
            try:
                decision = self._decision(key)
            except (SourceError, KeyError, TypeError, ValueError) as exc:
                decision = dict(state="invalid", reason=str(exc), discovered_monotonic_ns=time.monotonic_ns())
                self._fail("source_validation_failed", str(exc))
            if decision is not None:
                self.decisions[key] = decision
                changed.append(dict(request_identity=self.requests[key]["identity"], **decision))
        require(len(self.clients) - len(self.decisions) <= self.limits.max_pending, "pending source bound exceeded")
        return changed

    def finish_stream(self, clock_id, watermark):
        require(clock_id in self.actors and clock_id not in self.closed, "unknown/already closed source stream")
        require(watermark.get("last_sequence_id") == self.last[clock_id]
                and watermark.get("events_dropped") == 0 and watermark.get("write_errors") == 0
                and watermark.get("closed") is True, "source stream gap/drop/write/close failure")
        self.closed[clock_id] = json.loads(canonical(watermark))

    def _fail(self, reason, detail):
        if self.first_failure is None:
            self.first_failure = dict(reason=reason, detail=detail, discovered_monotonic_ns=time.monotonic_ns())

    def finalize(self):
        self.resolve_ready()
        missing = sorted(set(self.requests) - set(self.decisions))
        unproven = [k for k, value in self.decisions.items() if value["state"] == "source_unproven"]
        if missing or unproven or set(self.closed) != set(self.actors):
            self._fail("source_evidence_unproven", dict(missing=missing, unproven=unproven, unclosed_actors=sorted(set(self.actors) - set(self.closed))))
        return dict(evidence_valid=self.first_failure is None, planned=len(self.requests),
                    results=len(self.decisions), first_failure=self.first_failure)

    def export(self):
        return json.loads(canonical(dict(schema="perf_day_source_ledger_v1", limits={field.name: getattr(self.limits, field.name) for field in fields(self.limits)},
            actors=self.actors, events=self.events, origins=self.origins, versions=self.versions,
            operations=self.operations, native_reads=self.reads, readback_witnesses=self.readbacks,
            clients=self.clients, decisions=self.decisions,
            closed=self.closed, blobs=self.blobs, retained_canonical_bytes=self.retained_bytes,
            first_failure=self.first_failure, note="submitted vs readback vectors are separate; no M8/native ID recomputation")))


@dataclass(frozen=True)
class CaptureLimits:
    max_events: int
    max_body_bytes: int
    max_artifact_bytes: int
    max_queue_items: int
    max_queued_bytes: int
    max_inflight: int
    timeout_seconds: int
    upstream_keepalive: bool = True
    observe_upstream_phases: bool = False
    upstream_pool_policy: str = "legacy"
    upstream_pool_max_idle_ms: int = 0

    def __post_init__(self):
        require(type(self.upstream_keepalive) is bool, "upstream_keepalive must be a frozen bool")
        require(type(self.observe_upstream_phases) is bool, "observe_upstream_phases must be a frozen bool")
        require(type(self.upstream_pool_policy) is str and self.upstream_pool_policy in ("legacy", "guarded_idle"),
                "upstream_pool_policy must be legacy or guarded_idle")
        require(type(self.upstream_pool_max_idle_ms) is int, "upstream_pool_max_idle_ms must be a frozen integer")
        if self.upstream_pool_policy == "guarded_idle":
            require(self.upstream_keepalive and self.observe_upstream_phases and self.upstream_pool_max_idle_ms > 0,
                    "guarded_idle requires keepalive, phase observation and positive idle milliseconds")
        else:
            require(self.upstream_pool_max_idle_ms == 0, "legacy pool requires zero guarded idle milliseconds")
        for field in fields(self):
            if field.name in ("upstream_keepalive", "observe_upstream_phases", "upstream_pool_policy", "upstream_pool_max_idle_ms"):
                continue
            require(type(getattr(self, field.name)) is int and getattr(self, field.name) > 0,
                    "capture limits must be frozen positive integers")


def _checked_directory(root, directory):
    root, directory = Path(root).absolute(), Path(directory).absolute()
    require(root.is_absolute() and directory.is_relative_to(root) and directory != root
            and ".." not in Path(directory).parts, "capture directory escapes owned root")
    for path in (root, *[root.joinpath(*directory.relative_to(root).parts[:i])
                         for i in range(1, len(directory.relative_to(root).parts) + 1)]):
        info = os.stat(path, follow_symlinks=False)
        require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                and not getattr(info, "st_file_attributes", 0) & 1024, "capture directory is not an ordinary owned directory")
    return root, directory


def _redacted_headers(headers):
    secret = {"authorization", "api-key", "x-api-key", "proxy-authorization", "cookie", "set-cookie"}
    return [[name, "<redacted>" if name.lower() in secret else value] for name, value in headers]


class _ObservedHTTPConnection(HTTPConnection):
    """Optional per-RPC observation around the original lazy connect/send calls.

    Completed bytes count arguments of send calls that returned successfully,
    not remote delivery or partial progress inside a failing socket.sendall.
    Neither wrapper preconnects, retries, changes data, or resets the timeout.
    """
    def begin_rpc(self, timing, attempt):
        # A pooled connection is checked out exclusively. Replace both references
        # on every RPC; never carry clocks/counters/errors over from its prior use.
        self._phase_timing, self._phase_attempt = timing, attempt
        attempt.update(phase_observation_version=1, connect_attempt_calls=0, connect_completed_calls=0,
            send_attempt_calls=0, send_completed_calls=0, send_attempted_bytes=0, send_completed_bytes=0,
            send_unknown_size_calls=0, send_completed_unknown_size_calls=0,
            failure_subphase=None, failure_errno=None, failure_winerror=None)

    def _observe_error(self, subphase, exc):
        # connect() can fail inside send(); the outer frame must not overwrite it.
        if self._phase_attempt["failure_subphase"] is None:
            self._phase_attempt.update(failure_subphase=subphase, failure_errno=getattr(exc, "errno", None),
                                       failure_winerror=getattr(exc, "winerror", None))

    def connect(self):
        timing, attempt = self._phase_timing, self._phase_attempt
        attempt["connect_attempt_calls"] += 1
        timing["upstream_connect_start_monotonic_ns"] = time.monotonic_ns()
        try:
            result = super().connect()
        except Exception as exc:
            timing["upstream_connect_error_monotonic_ns"] = time.monotonic_ns()
            self._observe_error("connect", exc)
            raise
        timing["upstream_connect_done_monotonic_ns"] = time.monotonic_ns()
        attempt["connect_completed_calls"] += 1
        return result

    def send(self, data):
        timing, attempt = self._phase_timing, self._phase_attempt
        size = data.nbytes if isinstance(data, memoryview) else len(data) if isinstance(data, (bytes, bytearray)) else None
        attempt["send_attempt_calls"] += 1
        if size is None:
            attempt["send_unknown_size_calls"] += 1
        else:
            attempt["send_attempted_bytes"] += size
        started = time.monotonic_ns()
        timing.setdefault("upstream_send_first_start_monotonic_ns", started)
        timing["upstream_send_last_start_monotonic_ns"] = started
        try:
            result = super().send(data)
        except Exception as exc:
            timing["upstream_send_error_monotonic_ns"] = time.monotonic_ns()
            self._observe_error("send", exc)
            # A failed sendall can have transmitted a prefix; it exposes no count.
            attempt["failed_send_partial_bytes"] = None
            raise
        timing["upstream_send_last_done_monotonic_ns"] = time.monotonic_ns()
        attempt["send_completed_calls"] += 1
        if size is None:
            attempt["send_completed_unknown_size_calls"] += 1
        else:
            attempt["send_completed_bytes"] += size
        return result


class NativeCaptureProxy:
    """O-only transparent Qdrant hop; bounded async capture, no Diagnostic lock.

    Caller creates/registers the artifact directory and owns service lifecycle.
    No Qdrant request is generated by construction, start, poll or close.
    """
    def __init__(self, *, root, directory, upstream_url, collection, limits, listen_port=0):
        require(isinstance(limits, CaptureLimits), "frozen capture limits required")
        _, self.directory = _checked_directory(root, directory)
        upstream = urlsplit(upstream_url)
        require(upstream.scheme == "http" and upstream.hostname == "127.0.0.1"
                and upstream.port and upstream.path in ("", "/") and not upstream.query
                and not upstream.fragment and upstream.username is None, "fixed loopback Qdrant upstream required")
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", collection) is not None,
                "single registered collection required")
        require(type(listen_port) is int and 0 <= listen_port <= 65535, "invalid capture port")
        self.upstream, self.collection, self.limits = upstream, collection, limits
        self.listen_port, self.clock_id = listen_port, uuid.uuid4().hex
        self.lock, self.changed = threading.RLock(), threading.Condition()
        self.write_queue, self.observations = queue.Queue(limits.max_queue_items), queue.Queue(limits.max_queue_items)
        self.inflight_gate = threading.BoundedSemaphore(limits.max_inflight)
        self.upstream_pool = queue.LifoQueue(limits.max_inflight)
        self.upstream_new = self.upstream_reuse = self.upstream_closed = self.upstream_attempts = 0
        if limits.upstream_pool_policy == "guarded_idle":
            self.upstream_pool_stats = dict(checkouts=0, inspected=0, retired=0, retired_closed=0,
                inspection_errors=0, retire_close_errors=0, retirement_reasons={})
        self.downstream_sockets, self.handler_threads = set(), set()
        self.handler_cpu_ns = self.writer_cpu_ns = 0
        self.inflight = self.sequence = self.queued_bytes = self.raw_bytes = self.written = 0
        self.failure_event, self.writer_stop = threading.Event(), threading.Event()
        self.first_failure = self.server = self.server_thread = self.writer_thread = None
        self.sealed, self.closed = False, False
        self.paths = {"events": self.directory / "native-events.jsonl.gz", "summary": self.directory / "capture-summary.json"}
        require(not any(path.exists() for path in self.paths.values()), "capture artifacts already exist")
        self.started_ns = self.cpu_started_ns = None

    def _fail(self, phase, exc):
        with self.lock:
            if self.first_failure is None:
                self.first_failure = dict(phase=phase, type=type(exc).__name__, detail=str(exc),
                                          discovered_monotonic_ns=time.monotonic_ns())
            self.sealed = True
            self.failure_event.set()

    def _publish(self, kind, **values):
        with self.lock:
            require(self.sequence < self.limits.max_events, "native capture event bound exceeded")
            self.sequence += 1
            record = dict(schema="perf_day_native_capture_v1", clock_id=self.clock_id,
                          sequence_id=self.sequence, event_id=f"{self.clock_id}:{self.sequence}",
                          kind=kind, event_monotonic_ns=time.monotonic_ns(), event_unix_ns=time.time_ns(), **values)
            encoded = canonical(record) + b"\n"
            require(self.raw_bytes + len(encoded) <= self.limits.max_artifact_bytes, "native capture artifact bound exceeded")
            require(self.queued_bytes + len(encoded) <= self.limits.max_queued_bytes, "native capture queued byte bound exceeded")
            require(not self.write_queue.full() and not self.observations.full(), "native capture queue overflow")
            self.raw_bytes += len(encoded)
            self.queued_bytes += len(encoded)
            self.write_queue.put_nowait(encoded)
            self.observations.put_nowait(record)
            return record["event_id"]

    def _writer(self):
        cpu_start = time.thread_time_ns()
        try:
            with self.paths["events"].open("xb") as output, gzip.GzipFile(fileobj=output, mode="wb", mtime=0) as compressed:
                while not self.writer_stop.is_set() or not self.write_queue.empty():
                    try:
                        raw = self.write_queue.get(timeout=.05)
                    except queue.Empty:
                        continue
                    compressed.write(raw)
                    with self.lock:
                        self.queued_bytes -= len(raw)
                        self.written += 1
        except Exception as exc:
            self._fail("capture_writer", exc)
        finally:
            self.writer_cpu_ns = time.thread_time_ns() - cpu_start

    def start(self):
        require(self.server is None and not self.closed, "capture already started/closed")
        owner = self
        class Server(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = False
            block_on_close = False
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def setup(self):
                super().setup()
                with owner.lock:
                    owner.downstream_sockets.add(self.connection)
                    owner.handler_threads.add(threading.current_thread())
            def finish(self):
                try:
                    super().finish()
                finally:
                    with owner.lock:
                        owner.downstream_sockets.discard(self.connection)
                        owner.handler_threads.discard(threading.current_thread())
            def log_message(self, *_):
                pass
            def do_GET(self): owner._handle(self)
            def do_POST(self): owner._handle(self)
            def do_PUT(self): owner._handle(self)
            def do_DELETE(self): owner._handle(self)
        try:
            self.server = Server(("127.0.0.1", self.listen_port), Handler)
            self.started_ns, self.cpu_started_ns = time.monotonic_ns(), time.process_time_ns()
            self.writer_thread = threading.Thread(target=self._writer, name="native-capture-writer", daemon=True)
            self.server_thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=.05),
                                                  name="native-capture-http", daemon=True)
            self.writer_thread.start()
            self.server_thread.start()
            return self
        except Exception as exc:
            self._fail("start", exc)
            if self.server is not None:
                self.server.server_close()
            raise

    @property
    def url(self):
        require(self.server is not None, "capture not started")
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def _handle(self, handler):
        cpu_start = time.thread_time_ns()
        handler.connection.settimeout(self.limits.timeout_seconds)
        admitted = self.inflight_gate.acquire(blocking=False)
        if self.sealed or not admitted:
            if admitted:
                self.inflight_gate.release()
            if not admitted:
                self._fail("inflight_bound", SourceError("native capture concurrency bound exceeded"))
            handler.send_error(503, "native capture sealed")
            handler.close_connection = True
            return
        with self.changed:
            self.inflight += 1
        connection, reusable, phase, operation = None, False, "read_request", uuid.uuid4().hex
        raw, response_headers, response_status = b"", [], None
        request_ref = response_ref = None
        upstream_attempt = None
        timing = dict(handler_start_monotonic_ns=time.monotonic_ns())
        try:
            parsed = urlsplit(handler.path)
            prefix = "/collections/" + self.collection
            require(not parsed.scheme and not parsed.netloc and not parsed.fragment
                    and (parsed.path == prefix or parsed.path.startswith(prefix + "/"))
                    and "%" not in parsed.path and ".." not in parsed.path.split("/"), "request outside registered collection")
            require(handler.headers.get("Transfer-Encoding") is None, "chunked request body not frozen")
            lengths = handler.headers.get_all("Content-Length", [])
            require(len(lengths) <= 1 and (not lengths or lengths[0].isdigit()), "invalid request Content-Length")
            length = int(lengths[0]) if lengths else 0
            require(length <= self.limits.max_body_bytes, "native request body exceeds bound")
            body = handler.rfile.read(length)
            require(len(body) == length, "native request body incomplete")
            timing["request_body_complete_monotonic_ns"] = time.monotonic_ns()
            request_ref = self._publish("native_request", operation_id=operation, method=handler.command,
                target_path=handler.path, headers=_redacted_headers(list(handler.headers.items())),
                body_base64=base64.b64encode(body).decode("ascii"), body_bytes=len(body),
                body_sha256=hashlib.sha256(body).hexdigest(), timing=dict(timing),
                upstream_keepalive=self.limits.upstream_keepalive)
            phase = "upstream_connect_write"
            upstream_attempt = dict(attempt=1, connection_id=uuid.uuid4().hex, from_pool=False, idle_ns=None,
                forwarded_connection_policy="no_connection_header" if self.limits.upstream_keepalive else "close")
            guarded = self.limits.upstream_pool_policy == "guarded_idle"
            if not guarded:
                with self.lock:
                    self.upstream_attempts += 1
            pooled = None
            if guarded:
                phase = "upstream_pool_checkout"
                upstream_attempt["attempt"] = 0
                pooled = self._checkout_guarded_upstream(upstream_attempt)
                if pooled is not None:
                    connection = pooled["connection"]
                require(not self.sealed, "native capture sealed during guarded checkout")
                phase = "upstream_connect_write"
            elif self.limits.upstream_keepalive:
                try:
                    pooled = self.upstream_pool.get_nowait()
                except queue.Empty:
                    pass
            if pooled is None:
                connection_type = _ObservedHTTPConnection if self.limits.observe_upstream_phases else HTTPConnection
                connection = connection_type(self.upstream.hostname, self.upstream.port, timeout=self.limits.timeout_seconds)
                with self.lock:
                    self.upstream_new += 1
            else:
                connection = pooled["connection"]
                upstream_attempt.update(connection_id=pooled["connection_id"], from_pool=True,
                    idle_ns=max(0, time.monotonic_ns() - pooled["idle_since_monotonic_ns"]))
                with self.lock:
                    self.upstream_reuse += 1
            if self.limits.observe_upstream_phases:
                connection.begin_rpc(timing, upstream_attempt)
            headers = {k: v for k, v in handler.headers.items() if k.lower() not in ("host", "connection", "proxy-connection", "transfer-encoding")}
            if not self.limits.upstream_keepalive:
                headers["Connection"] = "close"
            timing["upstream_start_monotonic_ns"] = time.monotonic_ns()
            if guarded:
                upstream_attempt["attempt"] = 1
                with self.lock:
                    self.upstream_attempts += 1
            connection.request(handler.command, handler.path, body=body, headers=headers)
            phase = "upstream_read_headers"
            response = connection.getresponse()
            response_status = response.status
            timing["upstream_headers_monotonic_ns"] = time.monotonic_ns()
            response_headers = response.getheaders()
            phase = "upstream_read_body"
            raw = response.read(self.limits.max_body_bytes + 1)
            require(len(raw) <= self.limits.max_body_bytes, "native response body exceeds bound")
            if response.length is not None:
                require(response.length == 0, "native response incomplete")
            reusable = self.limits.upstream_keepalive and not response.will_close
            timing["upstream_complete_monotonic_ns"] = time.monotonic_ns()
            response_ref = self._publish("native_response", operation_id=operation, request_event_id=request_ref,
                status=response.status, reason=response.reason, headers=_redacted_headers(response_headers),
                body_base64=base64.b64encode(raw).decode("ascii"), body_bytes=len(raw),
                body_sha256=hashlib.sha256(raw).hexdigest(), timing=dict(timing),
                upstream_attempt=dict(upstream_attempt))
            phase = "downstream_write"
            handler.send_response_only(response.status, response.reason)
            for name, value in response_headers:
                if name.lower() not in ("connection", "transfer-encoding", "content-length", "keep-alive"):
                    handler.send_header(name, value)
            handler.send_header("Content-Length", str(len(raw)))
            handler.end_headers()
            handler.wfile.write(raw)
            handler.wfile.flush()
            timing["downstream_complete_monotonic_ns"] = time.monotonic_ns()
            self._publish("native_transport_closed", operation_id=operation, request_event_id=request_ref,
                          response_event_id=response_ref, error=None, timing=dict(timing),
                          upstream_attempt=dict(upstream_attempt))
        except Exception as exc:
            self._fail(phase, exc)
            try:
                self._publish("native_transport_closed", operation_id=operation, request_event_id=request_ref,
                    response_event_id=response_ref, error=dict(phase=phase, type=type(exc).__name__, detail=str(exc)),
                    timing=dict(timing), upstream_attempt=None if upstream_attempt is None else dict(upstream_attempt))
            except Exception as capture_exc:
                self._fail("capture_failure_record", capture_exc)
            if phase != "downstream_write":
                try:
                    handler.send_error(502, "native capture failed")
                except OSError:
                    pass
        finally:
            if self.sealed:
                handler.close_connection = True
            if connection is not None:
                if reusable and not self.sealed:
                    try:
                        self.upstream_pool.put_nowait(dict(connection=connection,
                            connection_id=upstream_attempt["connection_id"], idle_since_monotonic_ns=time.monotonic_ns()))
                    except queue.Full:
                        self._close_upstream(connection)
                else:
                    self._close_upstream(connection)
            self.inflight_gate.release()
            with self.lock:
                self.handler_cpu_ns += time.thread_time_ns() - cpu_start
            with self.changed:
                self.inflight -= 1
                self.changed.notify_all()

    def _checkout_guarded_upstream(self, attempt):
        """Passive idle retirement before the sole request; never retry an RPC."""
        attempt.update(pool_policy="guarded_idle", pool_max_idle_ms=self.limits.upstream_pool_max_idle_ms,
            pool_checkout_start_monotonic_ns=time.monotonic_ns(), pool_inspected=0, pool_retired=0,
            pool_checks=[])
        with self.lock:
            self.upstream_pool_stats["checkouts"] += 1
        try:
            for _ in range(self.limits.max_inflight):
                try:
                    pooled = self.upstream_pool.get_nowait()
                except queue.Empty:
                    break
                connection = pooled["connection"]
                now = time.monotonic_ns()
                check = dict(connection_id=pooled["connection_id"],
                    idle_ns=max(0, now - pooled["idle_since_monotonic_ns"]), check_start_monotonic_ns=now)
                attempt["pool_checks"].append(check)
                attempt["pool_inspected"] += 1
                with self.lock:
                    self.upstream_pool_stats["inspected"] += 1
                inspection_error = None
                try:
                    if check["idle_ns"] >= self.limits.upstream_pool_max_idle_ms * 1000000:
                        check["reason"] = "expired"
                    elif connection.sock is None or connection.sock.fileno() < 0:
                        check["reason"] = "local_closed"
                    else:
                        readable, _, exceptional = select.select([connection.sock], [], [connection.sock], 0)
                        # Readability is not asserted to be EOF. Never consume data.
                        check["reason"] = "exceptional" if exceptional else "readable" if readable else "eligible"
                except Exception as exc:
                    inspection_error = exc
                    check.update(reason="inspection_error", error_type=type(exc).__name__,
                        errno=getattr(exc, "errno", None), winerror=getattr(exc, "winerror", None))
                    self._fail("upstream_pool_inspection", exc)
                    with self.lock:
                        self.upstream_pool_stats["inspection_errors"] += 1
                finally:
                    check["check_done_monotonic_ns"] = time.monotonic_ns()
                if check["reason"] == "eligible":
                    return pooled
                attempt["pool_retired"] += 1
                with self.lock:
                    self.upstream_pool_stats["retired"] += 1
                    reasons = self.upstream_pool_stats["retirement_reasons"]
                    reasons[check["reason"]] = reasons.get(check["reason"], 0) + 1
                try:
                    self._close_upstream(connection, raise_errors=True)
                except Exception as close_exc:
                    check.update(retire_close_succeeded=False, retire_close_error=dict(type=type(close_exc).__name__,
                        detail=str(close_exc), errno=getattr(close_exc, "errno", None), winerror=getattr(close_exc, "winerror", None)))
                    with self.lock:
                        self.upstream_pool_stats["retire_close_errors"] += 1
                    if inspection_error is not None:
                        raise inspection_error
                    raise
                else:
                    check["retire_close_succeeded"] = True
                    with self.lock:
                        self.upstream_pool_stats["retired_closed"] += 1
                if inspection_error is not None:
                    raise inspection_error
                require(not self.sealed, "native capture sealed while retiring idle upstream")
            return None
        finally:
            attempt["pool_checkout_done_monotonic_ns"] = time.monotonic_ns()

    def _close_upstream(self, connection, *, raise_errors=False):
        try:
            connection.close()
        except Exception as exc:
            self._fail("upstream_close", exc)
            if raise_errors:
                raise
        else:
            with self.lock:
                self.upstream_closed += 1

    def poll(self, max_items=256):
        require(type(max_items) is int and max_items > 0, "poll bound required")
        result = []
        while len(result) < max_items:
            try:
                result.append(self.observations.get_nowait())
            except queue.Empty:
                break
        return result

    def close(self):
        require(not self.closed, "capture already closed")
        self.sealed = True
        if self.server is not None and self.server_thread is not None and self.server_thread.is_alive():
            self.server.shutdown()
        if self.server is not None:
            self.server.server_close()
        if self.server_thread is not None:
            self.server_thread.join(2)
            if self.server_thread.is_alive():
                self._fail("http_close", SourceError("capture HTTP thread exit unconfirmed"))
        deadline = time.monotonic() + self.limits.timeout_seconds + 1
        with self.changed:
            while self.inflight and time.monotonic() < deadline:
                self.changed.wait(min(.1, max(0, deadline - time.monotonic())))
        if self.inflight:
            self._fail("inflight_close", SourceError("native capture handlers still active"))
        with self.lock:
            sockets, threads = list(self.downstream_sockets), list(self.handler_threads)
        for connection in sockets:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            connection.close()
        join_deadline = time.monotonic() + 2
        for thread in threads:
            thread.join(max(0, join_deadline - time.monotonic()))
        if any(thread.is_alive() for thread in threads):
            self._fail("handler_close", SourceError("native HTTP handler exit unconfirmed"))
        while not self.upstream_pool.empty():
            self._close_upstream(self.upstream_pool.get_nowait()["connection"])
        self.writer_stop.set()
        if self.writer_thread is not None:
            self.writer_thread.join(self.limits.timeout_seconds + 1)
            if self.writer_thread.is_alive():
                self._fail("writer_close", SourceError("capture writer exit unconfirmed"))
        self.closed = True
        complete = self.started_ns is not None and self.first_failure is None and self.written == self.sequence and not self.inflight
        summary = dict(schema="perf_day_native_capture_summary_v1", clock_id=self.clock_id, closed=True,
            capture_valid=complete, events=self.sequence, written=self.written, events_dropped=self.sequence - self.written,
            first_failure=self.first_failure, inflight_at_close=self.inflight,
            server_thread_exited=self.server_thread is None or not self.server_thread.is_alive(),
            writer_thread_exited=self.writer_thread is None or not self.writer_thread.is_alive(),
            elapsed_ns=None if self.started_ns is None else time.monotonic_ns() - self.started_ns,
            process_cpu_delta_ns=None if self.cpu_started_ns is None else time.process_time_ns() - self.cpu_started_ns,
            process_cpu_scope="whole runner process, not isolated proxy CPU", raw_canonical_bytes=self.raw_bytes,
            handler_thread_cpu_ns=self.handler_cpu_ns, writer_thread_cpu_ns=self.writer_cpu_ns,
            original_capture_pid=os.getpid(), http_entity_semantics="transfer framing removed; content encoding and entity bytes unchanged",
            upstream_retry_count=0,
            upstream_connection_mode="keepalive_pool" if self.limits.upstream_keepalive else "fresh_per_rpc",
            upstream_connections_new=self.upstream_new, upstream_connections_reused=self.upstream_reuse,
            upstream_connections_closed=self.upstream_closed, upstream_rpc_attempts=self.upstream_attempts,
            keepalive_policy=("bounded upstream pool and client keepalive; no forced per-request reconnect"
                if self.limits.upstream_keepalive else "fresh upstream connection per RPC; downstream client keepalive unchanged; no retries"),
            events_path=str(self.paths["events"]), event_file_sha256=None, event_file_bytes=None,
            queue_items_remaining=self.write_queue.qsize(), limits={f.name: getattr(self.limits, f.name) for f in fields(self.limits)},
            observer_cost="one extra Qdrant-only TCP hop, body buffering/hash/base64 and asynchronous gzip writer; no extra query or Diagnostic lock")
        if self.limits.upstream_pool_policy == "guarded_idle":
            summary["upstream_pool_guard"] = dict(self.upstream_pool_stats,
                policy=self.limits.upstream_pool_policy, max_idle_ms=self.limits.upstream_pool_max_idle_ms)
        if self.paths["events"].exists() and summary["writer_thread_exited"]:
            digest = hashlib.sha256()
            with self.paths["events"].open("rb") as source:
                for chunk in iter(lambda: source.read(65536), b""):
                    digest.update(chunk)
            summary.update(event_file_sha256=digest.hexdigest(), event_file_bytes=self.paths["events"].stat().st_size)
        try:
            with self.paths["summary"].open("xb") as output:
                output.write(canonical(summary))
        except Exception as exc:
            self._fail("summary_write", exc)
            raise SourceError("native capture summary write failed; retain artifacts") from exc
        return summary


def decode_capture_body(record, *, limit):
    require(record.get("schema") == "perf_day_native_capture_v1", "unknown native capture schema")
    try:
        raw = base64.b64decode(record["body_base64"], validate=True)
    except (ValueError, KeyError) as exc:
        raise SourceError("native wire base64 invalid") from exc
    require(len(raw) == record["body_bytes"] <= limit
            and hashlib.sha256(raw).hexdigest() == record["body_sha256"], "native wire length/SHA mismatch")
    headers = {k.lower(): v for k, v in record.get("headers", [])}
    encoding = headers.get("content-encoding", "identity").strip().lower()
    if encoding == "gzip":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                decoded = stream.read(limit + 1)
        except (OSError, EOFError) as exc:
            raise SourceError("native gzip invalid") from exc
    else:
        require(encoding in ("", "identity"), "unsupported native content encoding")
        decoded = raw
    require(len(decoded) <= limit, "decoded native entity exceeds bound")
    return dict(raw_sha256=record["body_sha256"], raw_bytes=len(raw), encoding=encoding,
                decoded_sha256=hashlib.sha256(decoded).hexdigest(), decoded_bytes=len(decoded),
                value=None if not decoded else json_value(decoded))


class NativeCaptureConsumer:
    """Actual capture + opt-in M8 metadata; no HTTP and no guessed UUID/edge.

    Origin binding is final only after all native/origin streams close. The
    normal Store -> queued worker dataflow is a separately frozen code edge.
    Multiple enqueue candidates remain unproven even when one arrived first.
    """
    def __init__(self, limits, *, collection, code_edge_policy):
        require(isinstance(limits, SourceLimits), "frozen source bounds required")
        require(code_edge_policy == "unique_normal_store_enqueue_value_scope_plus_frozen_worker_path",
                "native code/dataflow edge must be explicitly frozen")
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", collection) is not None, "invalid native collection")
        self.limits, self.collection, self.code_edge_policy = limits, collection, code_edge_policy
        self.clock_id, self.last_sequence = None, 0
        self.events, self.operations, self.versions, self.origins, self.reads = {}, {}, {}, {}, []
        self.seen_bytes = self.fullpoint_bytes = 0
        self.capture_summary = self.first_failure = None
        self.origins_closed = False

    def observe(self, record):
        try:
            require(len(self.events) < self.limits.max_events, "native consumer event bound exceeded")
            require(record.get("schema") == "perf_day_native_capture_v1", "native capture schema unknown")
            clock = record.get("clock_id")
            require(isinstance(clock, str) and clock and (self.clock_id is None or clock == self.clock_id), "native capture actor changed")
            require(type(record.get("sequence_id")) is int and record["sequence_id"] == self.last_sequence + 1,
                    "native capture sequence gap/duplicate")
            require(self.capture_summary is None and isinstance(record.get("event_id"), str)
                    and record["event_id"] not in self.events, "native stream closed or event duplicated")
            size = len(canonical(record))
            require(self.seen_bytes + size <= self.limits.max_artifact_bytes, "native consumer artifact bound exceeded")
            self.seen_bytes += size
            self.clock_id, self.last_sequence = clock, record["sequence_id"]
            kind, ref = record.get("kind"), record["event_id"]
            self.events[ref] = {name: record[name] for name in ("kind", "event_id", "clock_id", "sequence_id", "operation_id", "event_monotonic_ns", "event_unix_ns")}
            operation_id = record["operation_id"]
            if kind == "native_request":
                require(operation_id not in self.operations, "native operation duplicated")
                decoded = decode_capture_body(record, limit=self.limits.max_body_bytes)
                path = urlsplit(record["target_path"])
                prefix = "/collections/" + self.collection
                require(path.path == prefix or path.path.startswith(prefix + "/"), "native record outside registered collection")
                request = decoded["value"]
                operation = dict(request_event_id=ref, method=record["method"], path=path.path,
                    query=parse_qs(path.query), request_view=request, request_wire_sha256=decoded["raw_sha256"],
                    version_ids=[], response_event_id=None, transport_event_id=None,
                    write_succeeded=None, visible_via_ack=False)
                if record["method"] == "PUT" and path.path == prefix + "/points":
                    require(isinstance(request, dict) and isinstance(request.get("points"), list)
                            and 0 < len(request["points"]) <= 128, "native points batch invalid")
                    for point in request["points"]:
                        observed = inspect_native_point(point, wall_ns=record["event_unix_ns"], max_output_units=self.limits.max_output_units)
                        version_id = fingerprint(point)
                        if version_id not in self.versions:
                            require(len(self.versions) < self.limits.max_versions, "native version bound exceeded")
                            ids = {v["point"]["id"] for v in self.versions.values()}
                            require(point["id"] in ids or len(ids) < self.limits.max_sources, "native point count bound exceeded")
                            self.fullpoint_bytes += len(canonical(point))
                            require(self.fullpoint_bytes <= self.limits.max_artifact_bytes, "retained native point bytes exceed bound")
                            self.versions[version_id] = dict(point=json.loads(canonical(point)), observed=observed,
                                submit_event_ids=[], read_event_ids=[], readback_vectors=[], origin_candidates=[])
                        self.versions[version_id]["submit_event_ids"].append(ref)
                        operation["version_ids"].append(version_id)
                    operation["request_view"] = {"points_version_ids": operation["version_ids"]}
                self.operations[operation_id] = operation
            elif kind == "native_response":
                operation = self.operations[operation_id]
                require(operation["response_event_id"] is None and record["request_event_id"] == operation["request_event_id"],
                        "native response request/duplicate mismatch")
                decoded = decode_capture_body(record, limit=self.limits.max_body_bytes)
                value = decoded["value"]
                operation.update(response_event_id=ref, http_status=record["status"], response_entity=decoded)
                operation["response_entity"].pop("value")
                operation["native_response_status"] = value.get("status") if isinstance(value, dict) else None
                operation["native_result_status"] = value.get("result", {}).get("status") if isinstance(value, dict) and isinstance(value.get("result"), dict) else None
                if operation["version_ids"]:
                    native_status = value.get("result", {}).get("status") if isinstance(value, dict) and isinstance(value.get("result"), dict) else None
                    success = record["status"] == 200 and native_status == "completed"
                    operation.update(write_succeeded=success, native_operation_status=native_status,
                        visible_via_ack=success and operation["query"].get("wait") == ["true"])
                elif record["status"] == 200 and operation["method"] == "POST" and operation["path"].startswith("/collections/" + self.collection + "/points"):
                    self._read(operation, value, ref)
            elif kind == "native_transport_closed":
                operation = self.operations.get(operation_id)
                require(record.get("error") is None and operation is not None
                        and operation["transport_event_id"] is None
                        and record.get("response_event_id") == operation["response_event_id"], "native transport failed/unclosed")
                operation["transport_event_id"] = ref
            else:
                raise SourceError("unknown native capture event kind")
        except (SourceError, KeyError, TypeError, ValueError) as exc:
            if self.first_failure is None:
                self.first_failure = dict(reason=str(exc), event_id=record.get("event_id"), discovered_monotonic_ns=time.monotonic_ns())
            raise

    def _read(self, operation, response, ref):
        require(isinstance(response, dict), "native read response invalid")
        result = response.get("result")
        if isinstance(result, dict):
            points, offset = result.get("points"), result.get("next_page_offset")
        else:
            points, offset = result, None
        # Delete/upsert-related routes can return an operation ACK, not points.
        if not isinstance(points, list):
            return
        request = operation["request_view"] or {}
        with_payload = request.get("with_payload")
        omitted = with_payload.get("exclude", []) if isinstance(with_payload, dict) else []
        require(isinstance(omitted, list) and all(isinstance(k, str) for k in omitted), "native payload projection invalid")
        read = dict(event_id=ref, request_event_id=operation["request_event_id"], path=operation["path"],
                    points_count=len(points), next_page_offset=offset, with_payload=with_payload,
                    with_vector=request.get("with_vector"), version_ids=[], unbound_fullvalue_ids=[])
        for point in points:
            payload = point.get("payload") if isinstance(point, dict) else None
            if not isinstance(payload, dict) or "value" not in payload:
                continue
            candidates = []
            for key, version in self.versions.items():
                expected = {k: v for k, v in version["point"]["payload"].items() if k not in omitted}
                if version["point"]["id"] != point.get("id") or expected != payload:
                    continue
                vector = point.get("vector")
                if vector is not None:
                    try:
                        valid = isinstance(vector, list) and len(vector) == 512 and all(type(v) in (int, float) and math.isfinite(v) for v in vector)
                    except OverflowError:
                        valid = False
                    require(valid and max(abs(a - b) for a, b in zip(vector, version["point"]["vector"])) <= 2e-6,
                            "native readback vector outside frozen2e-6")
                    version["readback_vectors"].append(dict(event_id=ref, sha256=fingerprint(vector)))
                version["read_event_ids"].append(ref)
                candidates.append(key)
            read["version_ids"].extend(candidates)
            if not candidates:
                read["unbound_fullvalue_ids"].append(point.get("id"))
        self.reads.append(read)

    def observe_origin(self, *, origin_id, request_identity, body, lookup_inputs, diagnostic_enqueue, evidence_ref):
        require(not self.origins_closed and origin_id not in self.origins and len(self.origins) < self.limits.max_origins,
                "origin bound/duplicate/closed")
        identity_key(request_identity)
        body_sha = validate_body(body, max_output_units=self.limits.max_output_units)
        views = fence_views(dict(lookup_inputs=lookup_inputs, native_scopes=diagnostic_enqueue.get("queue_input_scopes")))
        require(type(diagnostic_enqueue.get("accepted")) is bool
                and re.fullmatch(r"[0-9a-f]{64}", diagnostic_enqueue.get("full_value_sha256", "")) is not None
                and type(diagnostic_enqueue.get("value_bytes")) is int and diagnostic_enqueue["value_bytes"] > 0,
                "actual normal Store enqueue evidence missing")
        self.origins[origin_id] = dict(request_identity=json.loads(canonical(request_identity)), body=json.loads(canonical(body)),
            body_sha256=body_sha, fence_views=views, enqueue=json.loads(canonical(diagnostic_enqueue)), evidence_ref=evidence_ref,
            producer_client_terminal_required=False)

    def close_capture(self, summary):
        require(self.capture_summary is None and (summary.get("clock_id") == self.clock_id or self.clock_id is None and self.last_sequence == 0)
                and summary.get("capture_valid") is True and summary.get("closed") is True
                and summary.get("events") == self.last_sequence and summary.get("written") == self.last_sequence
                and summary.get("events_dropped") == 0 and summary.get("first_failure") is None
                and all(op["transport_event_id"] is not None for op in self.operations.values()),
                "native capture watermark/transport close failed")
        self.capture_summary = json.loads(canonical(summary))
        self.clock_id = summary["clock_id"]

    def close_origins(self):
        require(not self.origins_closed, "origins already closed")
        self.origins_closed = True
        self._bind_origins()

    def _bind_origins(self):
        for version in self.versions.values():
            observed = version["observed"]
            raw_value = base64.b64decode(version["point"]["payload"]["value"], validate=True)
            version["origin_candidates"] = [key for key, origin in self.origins.items()
                if origin["enqueue"]["accepted"] and origin["enqueue"]["full_value_sha256"] == observed["fullvalue_sha256"]
                and origin["enqueue"]["value_bytes"] == len(raw_value)
                and origin["body_sha256"] == observed["body_sha256"]
                and origin["fence_views"]["native_scopes"] == observed["scopes"]]

    def validate_selected(self, *, selected, client_body, request_identity, lookup_inputs):
        identity_key(request_identity)
        if self.capture_summary is None or not self.origins_closed:
            return dict(state="pending", reason="all native/origin watermarks required for uniqueness")
        scopes = selected.get("selected_scopes")
        require(scopes == selected.get("query_scopes") and isinstance(scopes, dict) and set(scopes) == set(NATIVE_SCOPES),
                "actual selected/query seven scopes disagree")
        expected_projection = fingerprint(replay_projection(client_body, max_output_units=self.limits.max_output_units))
        matches = [(key, version) for key, version in self.versions.items()
            if version["point"]["id"] == selected.get("actual_point_id")
            and version["observed"]["fullvalue_sha256"] == selected.get("value_sha256")
            and version["observed"]["scopes"] == scopes and version["read_event_ids"]
            and version["point"]["payload"]["stored_at"] * 1000000000 == selected.get("stored_at_unix_ns")
            and version["point"]["payload"]["expires_at"] * 1000000000 == selected.get("expires_at_unix_ns")]
        checked = selected.get("snapshot_check_unix_ns")
        require(type(checked) is int, "actual selected snapshot clock missing")
        matches = [(key, version) for key, version in matches
            if any(self.events[read]["event_unix_ns"] <= checked
                   and any(self.events[submit]["sequence_id"] < self.events[read]["sequence_id"]
                           and self.events[submit]["event_unix_ns"] <= self.events[read]["event_unix_ns"]
                           for submit in version["submit_event_ids"])
                   for read in version["read_event_ids"])]
        if len(matches) != 1 or len(matches[0][1]["origin_candidates"]) != 1:
            return dict(state="source_unproven", reason="actual read version/origin enqueue not unique",
                        candidate_versions=[key for key, _ in matches],
                        candidate_origins=sorted({key for _, v in matches for key in v["origin_candidates"]}))
        key, version = matches[0]
        origin_id = version["origin_candidates"][0]
        origin = self.origins[origin_id]
        available = origin["enqueue"].get("value_available_before_queue_unix_ns")
        if type(available) is not int or not any(available <= self.events[ref]["event_unix_ns"] <= checked for ref in version["submit_event_ids"]):
            return dict(state="source_unproven", reason="full origin availability before native submit/selection unproven")
        require(origin["body_sha256"] == version["observed"]["body_sha256"]
                and expected_projection == version["observed"]["replay_projection_sha256"], "selected source fullbody/usage differs from client replay")
        require(origin["fence_views"]["lookup_inputs"] == lookup_inputs
                and origin["request_identity"]["intent_id"] == request_identity["intent_id"], "selected source input fences/intent mismatch")
        require(identity_key(origin["request_identity"]) != identity_key(request_identity), "HIT cannot create its own origin")
        require(type(checked) is int and selected["stored_at_unix_ns"] <= checked < selected["expires_at_unix_ns"]
                and selected.get("unexpired_at_snapshot") is True, "selected source TTL snapshot unproven/expired")
        return dict(state="valid_native_source", actual_point_id=version["point"]["id"], version_id=key,
                    origin_id=origin_id, submit_event_ids=version["submit_event_ids"], read_event_ids=version["read_event_ids"],
                    edge_provenance=self.code_edge_policy, ttl_scope="actual source_selected snapshot, not original eligibility check time",
                    source_created=origin["body"]["created"], replay_created=client_body["created"],
                    eligibility_checked_at_unix_ns=selected.get("eligibility_checked_at_unix_ns"),
                    selected_session_observed=selected.get("selected_session_observed"),
                    selected_session_sha256=selected.get("selected_session_sha256"))

    def successful_index_fields(self):
        return sorted({op["request_view"].get("field_name") for op in self.operations.values()
            if op["method"] == "PUT" and op["path"] == "/collections/" + self.collection + "/index"
            and isinstance(op["request_view"], dict) and isinstance(op["request_view"].get("field_name"), str)
            and op["request_view"].get("field_schema") == "keyword" and op.get("http_status") == 200
            and op.get("native_response_status") == "ok" and op.get("native_result_status") == "completed"
            and op["transport_event_id"] is not None})

    def export(self):
        self._bind_origins()
        return json.loads(canonical(dict(schema="perf_day_native_consumer_v1", limits={f.name: getattr(self.limits, f.name) for f in fields(self.limits)},
            code_edge_policy=self.code_edge_policy, events=self.events, operations=self.operations, versions=self.versions,
            origins=self.origins, reads=self.reads, capture_summary=self.capture_summary, origins_closed=self.origins_closed,
            first_failure=self.first_failure, seen_canonical_bytes=self.seen_bytes,
            note="actual full points retained once; normal learning unchanged; no UUID recomputation or extra HTTP")))


def _header_map(headers):
    result = {}
    pairs = headers.items() if isinstance(headers, dict) else headers
    for key, value in pairs:
        values = value if isinstance(value, list) else [value]
        require(len(values) == 1 and isinstance(values[0], str) and key.lower() not in result,
                "ambiguous response header")
        result[key.lower()] = values[0]
    return result


def _rfc3339_ns(value):
    require(isinstance(value, str), "client wall timestamp missing")
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})", value)
    require(match is not None, "client wall timestamp invalid")
    base = datetime.fromisoformat(match[1] + ("+00:00" if match[3] == "Z" else match[3]))
    return int(base.timestamp()) * 1000000000 + int((match[2] or "0").ljust(9, "0"))


def validate_replay_created(*, replay_created, snapshot_check_unix_ns, response_headers, client_index):
    """Same-host absolute envelope; no cross-process elapsed-time subtraction."""
    headers = _header_map(response_headers)
    if headers.get("date") is None or client_index is None or type(snapshot_check_unix_ns) is not int:
        return dict(state="source_unproven", reason="replay Date/client wall/source snapshot envelope unobserved")
    if not client_index.get("http_started_at") or not client_index.get("terminal_at"):
        return dict(state="source_unproven", reason="client HTTP start/terminal wall timestamp missing")
    require(type(replay_created) is int and replay_created >= 0, "invalid replay created seconds")
    start = _rfc3339_ns(client_index["http_started_at"])
    terminal = _rfc3339_ns(client_index["terminal_at"])
    try:
        date = parsedate_to_datetime(headers["date"])
        require(date.tzinfo is not None, "HTTP Date zone missing")
        date_seconds = int(date.timestamp())
    except (TypeError, ValueError, OverflowError) as exc:
        raise SourceError("invalid actual HTTP Date") from exc
    require(start <= snapshot_check_unix_ns <= terminal and date_seconds*1000000000 <= terminal
            and (date_seconds+1)*1000000000 > start, "client/source/HTTP Date absolute envelope inconsistent")
    lower = max(start, snapshot_check_unix_ns) // 1000000000
    upper = min(terminal // 1000000000, date_seconds)
    require(lower <= replay_created <= upper, "replay created outside actual selection/HTTP Date/client envelope")
    return dict(state="valid_replay_created", replay_created=replay_created, lower_seconds=lower, upper_seconds=upper,
        snapshot_check_unix_ns=snapshot_check_unix_ns, actual_http_date=headers["date"],
        actual_http_started_at=client_index["http_started_at"], actual_terminal_at=client_index["terminal_at"],
        policy="same-host epoch bounds with integer-second precision; not an elapsed latency measurement")


def actual_tenant_binding(access_row, key_tenants, client_argv):
    """Bind observed authenticated tenant to the actual frozen client key flag.

    Never retain or echo the key itself in the provenance result.
    """
    indexes = [i for i, value in enumerate(client_argv) if value == "-key"]
    tenant = access_row.get("tenant") if isinstance(access_row, dict) else None
    if len(indexes) != 1 or indexes[0] + 1 >= len(client_argv):
        return dict(state="source_unproven", tenant=None, reason="actual client key argument unobserved/ambiguous")
    expected = key_tenants.get(client_argv[indexes[0] + 1])
    if not isinstance(tenant, str) or not tenant or tenant != expected:
        return dict(state="source_unproven", tenant=None, reason="actual access tenant/client key mapping unproven")
    return dict(state="actual_tenant_bound", tenant=tenant, provenance="access tenant and actual client argv/config key_tenants")


def audit_face(plan, out, stack_receipt=None):
    """Bounded final audit; caller has stopped services and closed all writers.

    Missing exact-layer TTL/join or source-selection evidence is explicitly
    unproven, never silently promoted to native proof or definite wrong reuse.
    """
    out = Path(out)
    bounds = SourceLimits(**plan["source_limits"])
    deadline = time.monotonic() + plan["audit_timeout_seconds"]
    consumed, failures, decisions, clients, gateway = 0, [], [], [], {}
    receipt = stack_receipt or {}
    def check():
        require(time.monotonic() < deadline, "source audit time bound exceeded")
    def records(path, compressed, raw_proof=None):
        nonlocal consumed
        opener = gzip.open if compressed else open
        digest, decoded_bytes = hashlib.sha256(), 0
        with opener(path, "rb") as source:
            while True:
                check()
                line = source.readline((bounds.max_body_bytes + 65536) * 2 + 1)
                if not line:
                    break
                consumed += len(line)
                if raw_proof is not None:
                    digest.update(line); decoded_bytes += len(line)
                require(len(line) <= (bounds.max_body_bytes + 65536) * 2
                        and consumed <= bounds.max_artifact_bytes, "audit raw bytes/record exceeds frozen bound")
                if not line.strip():
                    continue
                yield line
        if raw_proof is not None:
            require(decoded_bytes == raw_proof["raw_bytes"] and digest.hexdigest() == raw_proof["raw_sha256"],
                    "Gateway gzip decoded original bytes/hash differ")
    for label, path in receipt.get("gateway_access_logs", {}).items():
        if label != "gateway-business":
            continue
        compressed, raw_proof = str(path).endswith(".log.gz"), None
        if compressed:
            log_receipt = receipt.get("gateway_log_gzip") or {}
            matches = [row for row in log_receipt.get("files", []) if row.get("label") == label and row.get("gzip_path") == str(path)]
            require(plan.get("gzip_closed_gateway_logs") is True and log_receipt.get("state") == "complete"
                    and len(matches) == 1 and matches[0].get("raw_removed") is True, "Gateway gzip representation receipt missing")
            raw_proof = matches[0]
        for line in records(path, compressed, raw_proof):
            if not line.lstrip().startswith(b"{"):
                continue
            try:
                row = json_value(line)
            except SourceError:
                continue  # Non-access process logs stay in their original artifact.
            if isinstance(row, dict) and row.get("msg") == "request" and isinstance(row.get("request_id"), str):
                gateway.setdefault(row["request_id"], []).append(row)
    native = None
    if receipt.get("native_events_path"):
        native = NativeCaptureConsumer(bounds, collection=plan["collection"],
            code_edge_policy="unique_normal_store_enqueue_value_scope_plus_frozen_worker_path")
        for line in records(receipt["native_events_path"], True):
            native.observe(json_value(line))
        native.close_capture(receipt["native_capture"])
    config_path = receipt.get("configurations", {}).get("business", {}).get("path")
    if config_path:
        import yaml
        config = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    else:
        config = None
    def lookup_view(parsed, tenant):
        request = parsed["request_body"]
        model = next((row for row in (config or {}).get("models", []) if row.get("name") == request.get("model")), {})
        # Values come from actual request/config, never recomputed M8 hashes.
        # Exclude the current user question from the prompt fence input.
        messages = request.get("messages", [])
        return dict(tenant=tenant,
            model=request.get("model"), revision=model.get("cache_revision"),
            knowledge=(config or {}).get("cache", {}).get("l3", {}).get("knowledge_revision"),
            constraint={k: v for k, v in request.items() if k not in ("messages", "model")},
            extra={"model_max_context": model.get("max_context")}, prompt=messages[:-1])
    for phase in plan["phases"]:
        check()
        traces = [json_value(line) for line in records(phase["trace_path"], False)]
        require(len(traces) == phase["count"] and len({row["i"] for row in traces}) == len(traces), "phase trace count/identity mismatch")
        by_index, observed = {row["i"]: row for row in traces}, set()
        raw_path = out / phase["name"] / "responses.jsonl.gz"
        index_path = Path(str(raw_path) + ".index.jsonl")
        raw_indexes = {}
        command_path = out / phase["name"] / "client-command.json"
        client_argv = json_value(command_path.read_bytes()).get("argv", []) if command_path.exists() else []
        if index_path.exists():
            for line in records(index_path, False):
                row = json_value(line)
                key = (row.get("run_id"), row.get("trace_index"), row.get("sequence"))
                require(key not in raw_indexes, "duplicate client raw index identity")
                raw_indexes[key] = row
        if raw_path.exists():
            for line in records(raw_path, True):
                raw = json_value(line)
                index = raw.get("trace_index")
                require(index in by_index and index not in observed, "unknown/duplicate actual client trace identity")
                observed.add(index)
                frozen = by_index[index]
                ident = dict(run_id=plan["run_id"], batch_id=plan.get("batch_id", plan["run_id"]), arm=plan["arm"],
                    stage=phase["name"], client_id=raw["run_id"], trace_index=index,
                    original_trace_i=frozen.get("original_trace_i", index), intent_id=frozen["intent_id"])
                try:
                    parsed = parse_loadgen_record(raw, max_output_units=bounds.max_output_units, limit=bounds.max_body_bytes)
                    require(parsed["http_status"] == 200 and parsed["body"] is not None, "actual request not complete HTTP200")
                    request = parsed["request_body"]
                    require(request.get("stream") is True and request.get("temperature") == 0
                            and request.get("messages", [{}])[-1].get("content") == frozen["prompt"], "frozen request body differs")
                    headers = _header_map(parsed["response_headers"])
                    status, layer = headers.get("x-cache-status"), headers.get("x-cache-layer")
                    stages = []
                    access = gateway.get(headers.get("x-request-id"), [])
                    if len(access) == 1:
                        stages = (access[0].get("l3_diagnostic") or {}).get("stages", [])
                    enqueue = [stage["profile_enqueue"] for stage in stages if isinstance(stage.get("profile_enqueue"), dict)]
                    tenant_binding = actual_tenant_binding(access[0] if len(access) == 1 else None,
                        (config or {}).get("auth", {}).get("key_tenants", {}), client_argv)
                    lookup = lookup_view(parsed, tenant_binding["tenant"])
                    client = dict(identity=ident, frozen_label=frozen, status=status, layer=layer,
                        raw_entity_sha256=parsed["raw_entity_sha256"], body=parsed["body"], lookup_inputs=lookup,
                        source_selected=[stage for stage in stages if stage.get("stage") == "source_selected"],
                        response_status=parsed["raw_response_status"], gateway_trace_records=len(access))
                    client["tenant_binding"] = tenant_binding
                    client["public_input_view_scope"] = "actual request/config projection; not claimed to be full M8 internal normalization inputs"
                    client["response_headers"] = parsed["response_headers"]
                    client["client_index"] = raw_indexes.get((raw["run_id"], index, raw.get("sequence")))
                    if native is not None and len(enqueue) == 1 and tenant_binding["state"] == "actual_tenant_bound":
                        native.observe_origin(origin_id=identity_key(ident), request_identity=ident, body=parsed["body"],
                            lookup_inputs=lookup, diagnostic_enqueue=enqueue[0], evidence_ref=dict(request_id=headers.get("x-request-id"), raw_entity_sha256=parsed["raw_entity_sha256"]))
                    clients.append(client)
                except (SourceError, KeyError, TypeError, ValueError) as exc:
                    failures.append(dict(identity=ident, state="request_evidence_invalid", reason=str(exc)))
        for index in sorted(set(by_index) - observed):
            failures.append(dict(phase=phase["name"], trace_index=index, state="raw_response_unobserved",
                                 note="absence alone does not prove not-dispatched"))
    if native is not None:
        native.close_origins()
    for client in clients:
        check()
        status, layer = client["status"], client["layer"]
        reused = status in ("HIT", "MERGED") or bool(layer)
        result = dict(identity=client["identity"], cache_status=status, cache_layer=layer, state=None)
        if plan["arm"] == "G":
            result.update(state="valid_generation" if status == "DISABLED" and not layer else "cache_off_classification_invalid")
        elif status == "ERROR":
            result.update(state="cache_failure")
        elif status not in ("MISS", "BYPASS", "HIT", "MERGED"):
            result.update(state="cache_classification_invalid")
        elif client["frozen_label"].get("kind") == "novel" and reused:
            result.update(state="definite_forbidden_reuse")
        elif client["identity"]["stage"] == "source" and status != "MISS":
            result.update(state="native_source_not_origin_miss")
        elif not reused:
            result.update(state="valid_generation")
        elif client["tenant_binding"]["state"] != "actual_tenant_bound":
            result.update(state="source_unproven", reason=client["tenant_binding"]["reason"], actual_tenant=None)
        elif status == "HIT" and layer == "L3" and native is not None and len(client["source_selected"]) == 1:
            try:
                result.update(native.validate_selected(selected=client["source_selected"][0], client_body=client["body"],
                    request_identity=client["identity"], lookup_inputs=client["lookup_inputs"]))
                if result["state"] == "valid_native_source":
                    envelope = validate_replay_created(replay_created=client["body"]["created"],
                        snapshot_check_unix_ns=client["source_selected"][0].get("snapshot_check_unix_ns"),
                        response_headers=client["response_headers"], client_index=client["client_index"])
                    result["replay_created_envelope"] = envelope
                    if envelope["state"] != "valid_replay_created":
                        result.update(state="source_unproven", reason=envelope["reason"])
            except (SourceError, KeyError, TypeError, ValueError) as exc:
                result.update(state="source_validation_failed", reason=str(exc))
        else:
            result.update(state="source_unproven", reason="exact layer TTL/store or MERGED join/chunk provenance not observed",
                          actual_record_key_digest=None, actual_store_unix_ns=None, actual_expiry_unix_ns=None, native_point_id=None)
        decisions.append(result)
    valid_states = {"valid_generation", "valid_native_source"}
    counts = {}
    for row in decisions:
        counts[row["state"]] = counts.get(row["state"], 0) + 1
    export = dict(schema="perf_day_face_source_evidence_v1", decisions=decisions, failures=failures,
                  native=None if native is None else native.export(), source_policy="frozen M11 projection and unique enqueue code/dataflow edge")
    ledger_path = out / "source-ledger.json.gz"
    with ledger_path.open("xb") as destination, gzip.GzipFile(fileobj=destination, mode="wb", mtime=0) as output:
        output.write(canonical(export))
    result = dict(schema="perf_day_face_source_audit_v1", evidence_valid=not failures and len(decisions) == sum(p["count"] for p in plan["phases"])
        and all(row["state"] in valid_states for row in decisions), planned=sum(p["count"] for p in plan["phases"]),
        actual_responses=len(clients), states=counts, raw_evidence_failures=len(failures), first_failures=failures[:16],
        source_ledger_path=str(ledger_path), source_ledger_sha256=hashlib.sha256(ledger_path.read_bytes()).hexdigest(),
        consumed_uncompressed_bytes=consumed, audit_time_budget_seconds=plan["audit_timeout_seconds"],
        distinction="source_unproven is not a definite wrong reuse; no future read or HIT response creates its own origin")
    with (out / "source-audit.json").open("xb") as destination:
        destination.write(canonical(result))
    return result
