"""Synthetic in-memory raw-guard regression; no HTTP, temp files or services."""
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import unittest
import zlib

from perf_day_native import RawGuard, validate_capture_phase_policy
from perf_day_sources import SourceError


class MemoryPath:
    def __init__(self, data=b""):
        self.data = data

    def exists(self):
        return True

    def open(self, mode):
        return io.BytesIO(self.data)

    def stat(self):
        return type("Size", (), {"st_size": len(self.data)})()


class Diag:
    def __init__(self):
        self.failures = []

    def fail(self, kind, detail):
        self.failures.append((kind, detail))


def record(index=1, *, cache=None, units=20, done=True):
    request = json.dumps(dict(max_tokens=512, stream=True, temperature=0,
                             messages=[dict(role="user", content="synthetic question")])).encode()
    chunk = dict(id="synthetic-id", model="test-model-a", object="chat.completion.chunk", created=1,
                 choices=[dict(index=0, delta=dict(role="assistant", content="synthetic full answer"),
                               finish_reason="stop")],
                 usage=dict(prompt_tokens=2, completion_tokens=units, total_tokens=units+2))
    response = b"data: "+json.dumps(chunk).encode()+b"\n\n"+(b"data: [DONE]\n\n" if done else b"")
    value = dict(schema="loadgen_response_evidence_v1", sequence=index, run_id="synthetic",
                 trace_index=index, response_status=200, capture_error="", response_close_error="",
                 capture_limit_exceeded=False, request_body_base64=base64.b64encode(request).decode(),
                 request_body_bytes=len(request), request_body_sha256=hashlib.sha256(request).hexdigest(),
                 response_entity_base64=base64.b64encode(response).decode(), response_entity_bytes=len(response),
                 response_entity_sha256=hashlib.sha256(response).hexdigest(),
                 response_headers_redacted={} if cache is None else {"X-Cache-Status": [cache]},
                 target_url="http://127.0.0.1:1/v1/chat/completions")
    if cache == "HIT":
        value["response_headers_redacted"]["X-Cache-Layer"] = ["L3"]
    return json.dumps(value).encode()+b"\n"


class PhasePolicyTests(unittest.TestCase):
    def test_explicit_guarded_pool(self):
        validate_capture_phase_policy({"capture_limits": {"upstream_pool_policy": "guarded_idle",
            "upstream_pool_max_idle_ms": 250, "upstream_keepalive": True,
            "observe_upstream_phases": True}, "series_supplement": {"path": "synthetic"}})

    def test_guarded_pool_half_options_and_mistypes_rejected(self):
        base = {"upstream_pool_policy": "guarded_idle", "upstream_pool_max_idle_ms": 250,
                "upstream_keepalive": True, "observe_upstream_phases": True}
        for change in ({"upstream_pool_policy": None}, {"upstream_pool_policy": "unknown"},
                       {"upstream_pool_max_idle_ms": True}, {"upstream_pool_max_idle_ms": 250.0},
                       {"upstream_pool_max_idle_ms": 0}, {"upstream_pool_max_idle_ms": -1},
                       {"upstream_keepalive": False}, {"observe_upstream_phases": False},
                       {"upstream_pool_policy": "legacy"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_capture_phase_policy({"capture_limits": {**base, **change},
                                               "series_supplement": {"path": "synthetic"}})
        with self.assertRaises(ValueError):
            validate_capture_phase_policy({"capture_limits": base})

    def test_default_and_explicit_bool(self):
        for plan in ({}, {"capture_limits": {}},
                     {"capture_limits": {"observe_upstream_phases": False}},
                     {"capture_limits": {"observe_upstream_phases": True},
                      "series_supplement": {"path": "synthetic", "sha256": "bound-by-source-hashes"}}):
            with self.subTest(plan=plan):
                validate_capture_phase_policy(plan)

    def test_mistyped_or_unbound_policy_rejected(self):
        for limits in (None, [], {"observe_upstream_phases": 0},
                       {"observe_upstream_phases": 1}, {"observe_upstream_phases": "false"},
                       {"observe_upstream_phases": None}, {"observe_upstream_phases": True}):
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                validate_capture_phase_policy({"capture_limits": limits})


class RawGuardTests(unittest.TestCase):
    def guard(self, data, *, arm="D", kind="novel", count=1):
        rows = [dict(i=i, prompt="synthetic question", kind=kind) for i in range(1, count+1)]
        guard = RawGuard(Path("synthetic-unused-path"), rows, arm, Diag())
        guard.path = MemoryPath(data)
        return guard

    def test_incremental_flushed_gzip_requires_final_footer(self):
        compressor = zlib.compressobj(wbits=31)
        data = compressor.compress(record())+compressor.flush(zlib.Z_SYNC_FLUSH)
        guard = self.guard(data)
        guard.poll()
        self.assertEqual(guard.count, 1)
        self.assertFalse(guard.decoder.eof)
        guard.path.data += compressor.flush(zlib.Z_FINISH)
        result = guard.finish()
        self.assertTrue(result["gzip_eof"])
        self.assertFalse(result["native_source_validated"])

    def test_closed_multiple_records_preserve_all_denominator(self):
        guard = self.guard(gzip.compress(record()+record(2)), count=2)
        self.assertEqual(guard.finish()["records_checked"], 2)

    def test_direct_cache_headers_and_cost_reuse_rejected(self):
        for arm, cache in (("D", "MISS"), ("G", "HIT")):
            with self.subTest(arm=arm), self.assertRaises(ValueError):
                self.guard(gzip.compress(record(cache=cache)), arm=arm).finish()
        self.assertEqual(self.guard(gzip.compress(record(cache="DISABLED")), arm="G").finish()["records_checked"], 1)

    def test_new_reuse_rejected_repeat_requires_later_source_audit(self):
        with self.assertRaises(ValueError):
            self.guard(gzip.compress(record(cache="HIT")), arm="O").finish()
        guard = self.guard(gzip.compress(record(cache="HIT")), arm="O", kind="semantic_rewrite")
        self.assertFalse(guard.finish()["native_source_validated"])

    def test_incomplete_output_and_wrong_curve_range_rejected(self):
        for raw in (record(done=False), record(units=19)):
            with self.subTest(raw=raw[:40]), self.assertRaises((ValueError, SourceError)):
                self.guard(gzip.compress(raw)).finish()

    def test_duplicate_missing_and_bad_gzip_remain_invalid(self):
        for data, count in ((gzip.compress(record()+record()), 2), (gzip.compress(record()), 2),
                            (gzip.compress(record())[:-4], 1), (b"broken", 1)):
            with self.subTest(count=count, size=len(data)), self.assertRaises((ValueError, zlib.error)):
                self.guard(data, count=count).finish()


if __name__ == "__main__":
    unittest.main()
