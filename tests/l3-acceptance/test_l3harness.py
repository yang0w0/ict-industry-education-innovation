#!/usr/bin/env python3
"""L3 验收判定口径的单元测试（不启动任何服务）。

运行：python -m unittest discover -s tests/l3-acceptance -p "test_*.py" -v
"""

from __future__ import annotations

import json
import pathlib
import tempfile
import unittest
from unittest import mock

import l3harness as H


def make_row(*, request_id="req_1", profile_id="p1", outcome="HIT", reason="accepted",
             embedding="completed", qdrant_candidates=None, rerank_candidates=None,
             rerank_status="completed", final_stage=True):
    stages = [
        {"stage": "exact_lookup", "layer": "L1/L2", "outcome": "MISS", "reason": "可缓存"},
        {"stage": "entry", "score_threshold": 0.55, "margin_threshold": 0.05},
        {"stage": "stage1", "candidate_count": 1, "status": "executed", "verdict": "candidates"},
        {"stage": "embedding", "status": embedding, "dimension": 512, "model": "BAAI/bge-small-zh-v1.5"},
        {"stage": "qdrant", "status": "completed",
         "candidates": qdrant_candidates if qdrant_candidates is not None else [{"id": "p1", "dense_score": 0.8}]},
        {"stage": "rerank", "status": rerank_status,
         "candidates": rerank_candidates if rerank_candidates is not None else [{"id": "p1", "rerank": 0.9}]},
        {"stage": "scoring", "accepted": outcome == "HIT", "top1_semantic": 0.8, "top1_rerank": 0.9},
    ]
    if final_stage:
        stages.append({"stage": "final", "outcome": outcome, "reason": reason, "profile_id": profile_id})
    return {"request_id": request_id, "msg": "request", "l3_diagnostic": {"request_id": request_id, "stages": stages}}


class JudgeL3HitTest(unittest.TestCase):
    def setUp(self):
        self._original = H.qdrant_get_point
        self.payload = {"payload": {"question": "种子原文"}}
        H.qdrant_get_point = lambda address, collection, pid: self.payload if pid == "p1" else None

    def tearDown(self):
        H.qdrant_get_point = self._original

    def _request(self, **overrides):
        base = {
            "probe_text": "改写文本",
            "cache_layer": "L3",
            "cache_status": "HIT",
            "backend_id": "",
            "request_id": "req_1",
        }
        base.update(overrides)
        return base

    def _judge(self, request=None, row=None, seed="种子原文"):
        with tempfile.TemporaryDirectory() as tmp:
            mock_log = pathlib.Path(tmp) / "mock.log"
            mock_log.write_text("", encoding="utf-8")
            return H.judge_l3_hit(
                request=request or self._request(),
                row=row if row is not None else make_row(),
                seed_question=seed,
                qdrant_address="http://127.0.0.1:1",
                collection="c",
                mock_log=mock_log,
            )

    def test_full_evidence_passes(self):
        result = self._judge()
        self.assertTrue(result["passed"], result["evidence"])
        self.assertTrue(result["evidence"]["E1_text_differs_from_seed"])
        self.assertTrue(result["evidence"]["E3_hit_source_is_expected_seed"])

    def test_same_text_fails_e1(self):
        result = self._judge(request=self._request(probe_text="种子原文"))
        self.assertFalse(result["passed"])
        self.assertFalse(result["evidence"]["E1_text_differs_from_seed"])

    def test_layer_l2_is_not_l3(self):
        result = self._judge(request=self._request(cache_layer="L2"))
        self.assertFalse(result["passed"])
        self.assertFalse(result["evidence"]["E2_cache_layer_is_l3"])

    def test_wrong_hit_source_fails_e3(self):
        self.payload = {"payload": {"question": "另一条原文"}}
        result = self._judge()
        self.assertFalse(result["passed"])
        self.assertFalse(result["evidence"]["E3_hit_source_is_expected_seed"])

    def test_missing_embedding_stage_fails_e4(self):
        row = make_row(embedding="skipped")
        result = self._judge(row=row)
        self.assertFalse(result["passed"])
        self.assertFalse(result["evidence"]["E4_semantic_chain_executed"])

    def test_mock_origin_breaks_e5(self):
        with tempfile.TemporaryDirectory() as tmp:
            mock_log = pathlib.Path(tmp) / "mock.log"
            mock_log.write_text('{"event":"mock_request_stages","request_id":"req_1"}\n', encoding="utf-8")
            result = H.judge_l3_hit(
                request=self._request(),
                row=make_row(),
                seed_question="种子原文",
                qdrant_address="http://127.0.0.1:1",
                collection="c",
                mock_log=mock_log,
            )
        self.assertFalse(result["passed"])
        self.assertFalse(result["evidence"]["E5_no_new_mock_origin"])

    def test_backend_id_header_breaks_e5(self):
        result = self._judge(request=self._request(backend_id="mock-a"))
        self.assertFalse(result["passed"])
        self.assertFalse(result["evidence"]["E5_no_backend_id_header"])


class AccessLogTest(unittest.TestCase):
    def test_parses_only_request_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "gateway.log"
            path.write_text(
                "\n".join([
                    "2026/10/30 18:00:00 启动日志",
                    json.dumps({"msg": "request", "request_id": "req_a", "cache_status": "MISS"}),
                    "not-json",
                    json.dumps({"msg": "startup", "request_id": "req_b"}),
                    json.dumps({"msg": "request", "request_id": "req_b", "cache_status": "HIT"}),
                ]),
                encoding="utf-8",
            )
            rows = H.read_access_log(path)
            self.assertEqual([r["request_id"] for r in rows], ["req_a", "req_b"])
            self.assertEqual(H.find_access_row(path, "req_b")["cache_status"], "HIT")
            self.assertIsNone(H.find_access_row(path, "req_missing"))

    def test_stage_lookup(self):
        row = make_row()
        self.assertEqual(H.stage_by_name(row, "embedding")["dimension"], 512)
        self.assertIsNone(H.stage_by_name(row, "no_such_stage"))
        self.assertEqual(H.stage_by_name(None, "final"), None)


class RerankerSelfcheckTest(unittest.TestCase):
    def test_relevance_score_index_mapping_preserves_real_zero(self):
        stack = object.__new__(H.L3Stack)
        stack.embedding_url = "http://embedding.invalid"
        stack.reranker_url = "http://reranker.invalid"
        embedding = mock.Mock(status_code=200)
        embedding.json.return_value = {"data": [{"embedding": [0.25] * H.EMBEDDING_DIM}]}
        rerank = mock.Mock(status_code=200)
        rerank.json.return_value = {"results": [
            {"index": 1, "relevance_score": 0},
            {"index": 0, "relevance_score": 0.875},
        ]}
        with mock.patch.object(H.requests, "post", side_effect=[embedding, rerank]):
            result = stack._selfcheck()
        self.assertEqual(result["rerank_scores"], [0.875, 0.0])
        self.assertEqual(result["rerank_score_semantics"], "unknown")
        self.assertEqual(result["rerank_raw_response"], rerank.json.return_value)
        self.assertEqual(result["rerank_score_records"][0]["response_position"], 1)
        self.assertEqual(result["rerank_score_records"][1]["raw_scores"], {"relevance_score": 0})

    def test_score_field_preserves_zero_and_never_infers_scale(self):
        parsed = H.parse_rerank_response({"results": [
            {"index": 0, "score": 0}, {"index": 1, "score": -8.25},
        ]}, 2)
        self.assertEqual(parsed["scores"], [0.0, -8.25])
        self.assertEqual(parsed["score_records"][0]["field_source"], "score")
        self.assertEqual(parsed["score_semantics"], "unknown")

    def test_equal_dual_fields_preserve_both_raw_sources(self):
        parsed = H.parse_rerank_response({"results": [
            {"index": 0, "score": 0, "relevance_score": 0.0},
        ]}, 1)
        self.assertEqual(parsed["score_records"][0]["raw_scores"], {"score": 0, "relevance_score": 0.0})
        self.assertEqual(parsed["score_records"][0]["field_source"], "score+relevance_score")

    def test_conflicting_dual_fields_fail(self):
        with self.assertRaisesRegex(H.EvidenceError, "conflict"):
            H.parse_rerank_response({"results": [{"index": 0, "score": 0, "relevance_score": 0.01}]}, 1)

    def test_missing_or_invalid_scores_do_not_become_zero(self):
        for value in (None, True, False, "0.5", [], {}, float("nan"), float("inf"), -float("inf"), 10 ** 1000):
            for field in ("score", "relevance_score"):
                with self.subTest(field=field, value_type=type(value).__name__):
                    with self.assertRaises(H.EvidenceError):
                        H.parse_rerank_response({"results": [{"index": 0, field: value}]}, 1)
        with self.assertRaises(H.EvidenceError):
            H.parse_rerank_response({"results": [{"index": 0}]}, 1)
        with self.assertRaises(H.EvidenceError):
            H.parse_rerank_response({"results": [{"index": 0, "score": 0, "relevance_score": None}]}, 1)

    def test_empty_wrong_count_or_shape_fails(self):
        for response in ({}, {"results": None}, {"results": []}, {"results": {}}, [],
                         {"results": [{"index": 0, "score": 1}]},
                         {"results": [{"index": 0, "score": 1}, None]}):
            with self.subTest(response=response):
                with self.assertRaises(H.EvidenceError):
                    H.parse_rerank_response(response, 2)

    def test_invalid_duplicate_or_missing_indexes_fail(self):
        for index in (None, True, -1, 2, "1", 1.0, 0):
            with self.subTest(index=index):
                with self.assertRaises(H.EvidenceError):
                    H.parse_rerank_response({"results": [
                        {"index": 0, "score": 0.9}, {"index": index, "score": 0.1},
                    ]}, 2)
        with self.assertRaises(H.EvidenceError):
            H.parse_rerank_response({"results": [{"score": 0.9}, {"score": 0.1}]}, 2)

    def test_invalid_expected_document_count_fails(self):
        for count in (True, 0, -1, 1.5, "2"):
            with self.subTest(count=count):
                with self.assertRaises(H.EvidenceError):
                    H.parse_rerank_response({"results": []}, count)


class ConfigTest(unittest.TestCase):
    def test_generated_config_does_not_touch_repo_files(self):
        repo_cfg = H.REPO_ROOT / "config" / "config.dev.yaml"
        before = repo_cfg.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "generated.yaml"
            ports = H.PortMap(49310)
            path = H.build_gateway_config(
                out,
                ports=ports,
                collection="unit_test_collection",
                threshold=0.92,
                margin=0.08,
                knowledge_revision="unit-test",
            )
            self.assertTrue(path.exists())
            text = path.read_text(encoding="utf-8")
            self.assertIn("unit_test_collection", text)
            self.assertIn("0.92", text)
        self.assertEqual(repo_cfg.read_bytes(), before)

    def test_dependency_error_when_env_missing(self):
        import os

        old = os.environ.pop("L3_ACCEPT_QDRANT_BIN", None)
        try:
            with self.assertRaises(H.DependencyError):
                H.qdrant_binary()
        finally:
            if old is not None:
                os.environ["L3_ACCEPT_QDRANT_BIN"] = old


if __name__ == "__main__":
    unittest.main()
