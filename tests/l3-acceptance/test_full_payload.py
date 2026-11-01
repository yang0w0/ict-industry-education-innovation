"""M16 complete-payload copy/integrity tests; synthetic fixtures, no services."""
from __future__ import annotations

import base64
import copy
import hashlib
import itertools
import json
import pathlib
import tempfile
import unittest

import full_payload as F
from l3harness import EvidenceError


def native_fixture():
    points = []
    for i in range(4):
        answer = {"choices": [{"message": {"content": "完整答案" + str(i)}}],
                  "usage": {"prompt_tokens": 3, "completion_tokens": 5, "total_tokens": 8}}
        payload = {"question": "公开问题" + str(i), "stored_at": 100, "expires_at": 200,
                   "value": base64.b64encode(json.dumps(answer, ensure_ascii=False).encode()).decode(),
                   "content_type": "application/json", "slots": {"nested": [i]},
                   "entry_kind": "profile", "evidence": "unit evidence", "session": "",
                   "native_extra_field": {"must_survive": [True, "原值"]}}
        payload.update({key: "scope-" + key for key in F.SCOPES})
        points.append({"id": "native-" + str(i), "payload": payload, "vector": [0.125] * 512})
    return F.freeze_native_source(points, {"kind": "synthetic unit fixture"})


class FullPayloadTest(unittest.TestCase):
    def test_v2_metadata_preserved_legacy_compatible_and_unknown_version_rejected(self):
        legacy=native_fixture();source=copy.deepcopy(legacy)
        for point in source["points"]:point["payload"]["profile_identity_version"]="v2"
        source=F.freeze_native_source(source["points"],source["provenance"])
        with tempfile.TemporaryDirectory()as tmp:
            path=pathlib.Path(tmp)/"source.json";raw=F.canonical_bytes(source);path.write_bytes(raw)
            loaded=F.load_verified_source(path,hashlib.sha256(raw).hexdigest(),required_identity_version="v2")
            self.assertTrue(all(p["payload"]["profile_identity_version"]=="v2"for p in F.iter_points(loaded,8)))
            raw=F.canonical_bytes(legacy);path.write_bytes(raw)
            F.load_verified_source(path,hashlib.sha256(raw).hexdigest())
            with self.assertRaisesRegex(Exception,"requires complete native v2"):F.load_verified_source(path,hashlib.sha256(raw).hexdigest(),required_identity_version="v2")
        for invalid in(None,True,2,"","v3"):
            bad=copy.deepcopy(source);bad["points"][0]["payload"]["profile_identity_version"]=invalid
            with self.subTest(invalid=invalid),self.assertRaisesRegex(Exception,"identity version"):F.freeze_native_source(bad["points"],bad["provenance"])

    def test_replication_preserves_all_business_fields_and_source(self):
        source = native_fixture()
        before = copy.deepcopy(source)
        points = list(F.iter_points(source, 9))
        self.assertEqual([p["id"] for p in points], list(range(1, 10)))
        for ordinal, point in enumerate(points):
            original = source["points"][ordinal % 4]
            payload = point["payload"].copy()
            self.assertEqual(payload.pop("storage_source_id"), original["id"])
            self.assertEqual(payload.pop("storage_replica_ordinal"), ordinal // 4)
            self.assertEqual(payload, original["payload"])
            self.assertEqual(point["vector"], original["vector"])
        points[0]["payload"]["native_extra_field"]["must_survive"].append("mutation")
        points[0]["vector"][0] = 0.5
        self.assertEqual(source, before)

    def test_batch_growth_is_additive_and_lazy(self):
        source = native_fixture()
        points = [point for batch in F.iter_batches(source, 256, start=4, batch_size=100) for point in batch]
        self.assertEqual([p["id"] for p in points], list(range(5, 257)))
        self.assertEqual([len(b) for b in F.iter_batches(source, 256, start=4, batch_size=100)], [100, 100, 52])
        self.assertEqual([p["id"] for p in itertools.islice(F.iter_points(source, 10 ** 12), 3)], [1, 2, 3])

    def test_stream_fingerprints_match_independent_encoding_and_detect_changes(self):
        points = list(F.iter_points(native_fixture(), 9))
        raw = b"".join(json.dumps(p, ensure_ascii=False, sort_keys=True,
                                 separators=(",", ":"), allow_nan=False).encode() + b"\n" for p in points)
        self.assertEqual(F.point_fingerprint(iter(points)), hashlib.sha256(raw).hexdigest())
        before = F.stream_fingerprints(iter(points))
        points[8]["payload"]["value"] = points[0]["payload"]["value"] + " "
        after = F.stream_fingerprints(iter(points))
        self.assertEqual(before["ids_sha256"], after["ids_sha256"])
        self.assertNotEqual(before["payloads_sha256"], after["payloads_sha256"])
        self.assertNotEqual(before["points_sha256"], after["points_sha256"])
        self.assertNotEqual(F.point_fingerprint(points), F.point_fingerprint(reversed(points)))

    def test_payload_bytes_include_encoded_answer_and_replica_markers(self):
        source = native_fixture()
        points = list(F.iter_points(source, 9))
        stats = F.payload_statistics(iter(points))
        sizes = [len(json.dumps(p["payload"], ensure_ascii=False, sort_keys=True,
                               separators=(",", ":")).encode()) for p in points]
        self.assertEqual(stats["payload_utf8_bytes"]["total"], sum(sizes))
        self.assertEqual(stats["payload_utf8_bytes"]["min"], min(sizes))
        self.assertEqual(stats["source_counts"], {"native-0": 3, "native-1": 2, "native-2": 2, "native-3": 2})
        self.assertGreater(stats["payload_utf8_bytes"]["total"], source["distribution"]["payload_utf8_bytes"]["total"])

    def test_loader_checks_file_hash_and_derived_metadata(self):
        source = native_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "source.json"
            path.write_bytes(F.canonical_bytes(source))
            expected = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(F.load_verified_source(path, expected), source)
            with self.assertRaises(EvidenceError):
                F.load_verified_source(path, "0" * 64)
            source["distribution"]["count"] = 0
            path.write_bytes(F.canonical_bytes(source))
            with self.assertRaises(EvidenceError):
                F.load_verified_source(path, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_incomplete_encoded_answer_missing_fence_or_bad_vector_rejected(self):
        source = native_fixture()
        for field in ("value", "tenant_scope", "stored_at", "expires_at", "content_type",
                      "entry_kind", "evidence", "session", "slots"):
            points = copy.deepcopy(source["points"])
            del points[0]["payload"][field]
            with self.subTest(missing=field), self.assertRaises(EvidenceError):
                F.freeze_native_source(points, source["provenance"])
        for value in ("", "not-base64", base64.b64encode(b"{}").decode()):
            points = copy.deepcopy(source["points"])
            points[0]["payload"]["value"] = value
            with self.subTest(value=value), self.assertRaises(EvidenceError):
                F.freeze_native_source(points, source["provenance"])
        for vector in ([0.0] * 512, [0.1] * 511, [float("nan")] * 512, [True] * 512):
            points = copy.deepcopy(source["points"])
            points[0]["vector"] = vector
            with self.assertRaises(EvidenceError):
                F.freeze_native_source(points, source["provenance"])

    def test_identity_or_marker_collision_never_overwrites_business_field(self):
        source = native_fixture()
        points = copy.deepcopy(source["points"])
        points[0]["payload"]["storage_source_id"] = "native business field"
        with self.assertRaises(EvidenceError):
            F.freeze_native_source(points, source["provenance"])
        points = copy.deepcopy(source["points"])
        points[1]["id"] = points[0]["id"]
        with self.assertRaises(EvidenceError):
            F.freeze_native_source(points, source["provenance"])

    def test_invalid_growth_bounds_fail(self):
        source = native_fixture()
        for count, start in ((True, 0), (4, True), (3, 4), (-1, 0), (4, -1)):
            with self.subTest(count=count, start=start), self.assertRaises(EvidenceError):
                list(F.iter_points(source, count, start))


if __name__ == "__main__":
    unittest.main()
