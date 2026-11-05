"""M16: freeze native profiles and replicate them for bounded storage diagnostics.

Interface: docs/interfaces/tests.md. Only validates/copies observed HTTP payloads;
never implements M8 serialization, generates answers, or changes business fields.
"""
from __future__ import annotations

import base64
import binascii
import collections
import copy
import hashlib
import json
import math
import pathlib

from l3harness import EvidenceError


SCHEMA = "l3_full_payload_source_v1"
MARKERS = ("storage_source_id", "storage_replica_ordinal")
SCOPES = ("tenant_scope", "model_scope", "revision_scope", "knowledge_scope",
          "constraint_scope", "extra_scope", "prompt_scope")


def canonical_bytes(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def decode_native_value(payload: dict) -> tuple[bytes, dict]:
    """Inspect a captured native non-stream JSON answer; preserve original bytes."""
    value = payload.get("value")
    if not isinstance(value, str) or not value:
        raise EvidenceError("complete native payload requires a nonempty encoded value")
    try:
        raw = base64.b64decode(value, validate=True)
        answer = json.loads(raw.decode("utf-8"))
    except (binascii.Error, UnicodeError, ValueError) as exc:
        raise EvidenceError("native value is not base64 encoded UTF-8 JSON") from exc
    if not raw or not isinstance(answer, dict):
        raise EvidenceError("native answer must contain a JSON response object")
    choices = answer.get("choices")
    if not isinstance(choices, list) or not choices:
        raise EvidenceError("native answer response has no choices")
    for choice in choices:
        message = choice.get("message") if isinstance(choice, dict) else None
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise EvidenceError("native non-stream answer lacks message content")
    if not any(choice["message"]["content"].strip() for choice in choices):
        raise EvidenceError("native answer content is empty")
    return raw, answer


def _validate_points(points: list, dimension: int = 512) -> None:
    if not isinstance(points, list) or len(points) != 4:
        raise EvidenceError("storage source requires exactly four complete native profiles")
    identities = set()
    for point in points:
        if not isinstance(point, dict) or type(point.get("id")) not in (str, int):
            raise EvidenceError("native source point has no valid id")
        identity = str(point["id"])
        if not identity or identity in identities:
            raise EvidenceError("native source point ids must be unique")
        identities.add(identity)
        payload, vector = point.get("payload"), point.get("vector")
        if not isinstance(payload, dict) or any(key in payload for key in MARKERS):
            raise EvidenceError("native payload missing or already contains storage replica markers")
        if "profile_identity_version"in payload and payload["profile_identity_version"]!="v2":
            raise EvidenceError("unknown or invalid native profile identity version")
        if not isinstance(payload.get("question"), str) or not payload["question"]:
            raise EvidenceError("native payload has no question")
        for field in ("content_type", "entry_kind", "evidence", "session"):
            if not isinstance(payload.get(field), str):
                raise EvidenceError(f"native payload lacks observed string field: {field}")
        if not isinstance(payload.get("slots"), dict):
            raise EvidenceError("native payload lacks observed slots object")
        for field in SCOPES:
            if not isinstance(payload.get(field), str):
                raise EvidenceError(f"native payload lacks scope field: {field}")
        for field in ("stored_at", "expires_at"):
            if type(payload.get(field)) is not int:
                raise EvidenceError(f"native payload lacks integer timestamp: {field}")
        if payload["expires_at"] <= payload["stored_at"]:
            raise EvidenceError("native payload expiration must follow storage time")
        if not isinstance(vector, list) or len(vector) != dimension:
            raise EvidenceError("native source vector dimension mismatch")
        try:
            finite = all(type(v) in (int, float) and math.isfinite(v) for v in vector)
        except OverflowError:
            finite = False
        if not finite or not any(v != 0 for v in vector):
            raise EvidenceError("native source vector must be finite and nonzero")
        decode_native_value(payload)
        canonical_bytes(point)


def _distribution(counts: collections.Counter) -> dict:
    count = sum(counts.values())
    return {"count": count, "min": min(counts) if count else None,
            "max": max(counts) if count else None,
            "total": sum(size * n for size, n in counts.items()),
            "histogram": {str(size): n for size, n in sorted(counts.items())}}


def payload_statistics(points) -> dict:
    metrics = {key: collections.Counter() for key in (
        "payload_utf8_bytes", "question_utf8_bytes", "question_characters",
        "encoded_value_utf8_bytes", "decoded_response_bytes", "answer_text_utf8_bytes",
        "answer_text_characters")}
    source_counts = collections.Counter()
    usages = collections.Counter()
    count = 0
    for point in points:
        payload = point["payload"]
        raw, answer = decode_native_value(payload)
        text = "".join(choice["message"]["content"] for choice in answer["choices"])
        values = {"payload_utf8_bytes": len(canonical_bytes(payload)),
                  "question_utf8_bytes": len(payload["question"].encode("utf-8")),
                  "question_characters": len(payload["question"]),
                  "encoded_value_utf8_bytes": len(payload["value"].encode("utf-8")),
                  "decoded_response_bytes": len(raw),
                  "answer_text_utf8_bytes": len(text.encode("utf-8")),
                  "answer_text_characters": len(text)}
        for key, value in values.items():
            metrics[key][value] += 1
        source_counts[str(payload.get("storage_source_id", point["id"]))] += 1
        usages[canonical_bytes(answer.get("usage")).decode("utf-8")] += 1
        count += 1
    return {"count": count, **{key: _distribution(value) for key, value in metrics.items()},
            "source_counts": dict(source_counts), "native_usage_values": dict(usages),
            "usage_note": "captured response usage; replicated values are not new generated tokens; Mock units remain Mock work units"}


def stream_fingerprints(points) -> dict:
    hashes = {name: hashlib.sha256() for name in ("ids", "payloads", "points")}
    count = 0
    for point in points:
        values = {"ids": point["id"], "payloads": {"id": point["id"], "payload": point["payload"]},
                  "points": point}
        for name, value in values.items():
            hashes[name].update(canonical_bytes(value) + b"\n")
        count += 1
    return {"count": count, **{name + "_sha256": value.hexdigest() for name, value in hashes.items()},
            "order": "frozen source order or ascending replica ID; vector hash is evidence, numeric tolerance is checked separately"}


def point_fingerprint(points) -> str:
    return stream_fingerprints(points)["points_sha256"]


def freeze_native_source(points: list, provenance: dict) -> dict:
    _validate_points(points)
    if not isinstance(provenance, dict) or not provenance:
        raise EvidenceError("native source provenance must be nonempty")
    return {"schema": SCHEMA, "points": copy.deepcopy(points),
            "provenance": copy.deepcopy(provenance),
            "observed_payload_fields": sorted(set().union(*(p["payload"] for p in points))),
            "source_fingerprints": stream_fingerprints(points),
            "distribution": payload_statistics(points)}


def load_verified_source(path: pathlib.Path, expected_sha256: str, *, required_identity_version=None) -> dict:
    raw = pathlib.Path(path).read_bytes()
    if not isinstance(expected_sha256, str) or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise EvidenceError("complete payload source SHA-256 mismatch")
    source = json.loads(raw.decode("utf-8"))
    if not isinstance(source, dict) or source.get("schema") != SCHEMA:
        raise EvidenceError("unsupported complete payload source schema")
    frozen = freeze_native_source(source.get("points"), source.get("provenance"))
    if required_identity_version is not None:
        if required_identity_version!="v2"or any(p["payload"].get("profile_identity_version")!="v2"for p in source["points"]):
            raise EvidenceError("this acceptance requires complete native v2 source profiles")
    for field in ("observed_payload_fields", "source_fingerprints", "distribution"):
        if source.get(field) != frozen[field]:
            raise EvidenceError(f"complete payload source metadata mismatch: {field}")
    return source


def iter_points(source: dict, count: int, start: int = 0):
    if type(count) is not int or type(start) is not int or not 0 <= start <= count:
        raise EvidenceError("replica bounds require integer 0 <= start <= count")
    points = source["points"]
    _validate_points(points)
    for ordinal in range(start, count):
        original = points[ordinal % len(points)]
        payload = copy.deepcopy(original["payload"])
        payload["storage_source_id"] = str(original["id"])
        payload["storage_replica_ordinal"] = ordinal // len(points)
        yield {"id": ordinal + 1, "payload": payload, "vector": list(original["vector"])}


def iter_batches(source: dict, count: int, start: int = 0, batch_size: int = 128):
    if type(batch_size) is not int or batch_size < 1:
        raise EvidenceError("batch_size must be a positive integer")
    batch = []
    for point in iter_points(source, count, start):
        batch.append(point)
        if len(batch) == batch_size:
            yield batch
            batch = []
    if batch:
        yield batch
