#!/usr/bin/env python3
"""L3 验收的**分桶与判定**单元测试（不启动任何服务）。

运行：python -m unittest discover -s tests/l3-acceptance -p "test_*.py" -v

覆盖两件事：
  1. summarise() 把探针结果分到「明确正例 / 明确负例 / 歧义样本 / 缺测无效」
     四个桶里，分母与用例文件的冻结标签一致，歧义样本不进确定口径。
  2. evaluate() 的验收判定：确认的错误复用必须判失败；「全部不命中」不得
     判通过；歧义样本不作为通过或失败的依据。
"""

from __future__ import annotations

import unittest

import run_eval_matrix as M


def probe(case_id, label, *, ambiguous=False, hit=False, status=200, reason=None):
    """构造一条与 summarise() 输入形状一致的探针记录。"""
    if reason is None:
        reason = "accepted" if hit else "missing_slot"
    return {
        "case_id": case_id,
        "label": label,
        "ambiguous": ambiguous,
        "hard_negative": False,
        "seed_ref": "S1",
        "question": "占位问句",
        "status": status,
        "cache_status": "HIT" if hit else "MISS",
        "cache_layer": "L3" if hit else "",
        "backend_id": "" if hit else "mock-a",
        "semantic_query_ms": "1",
        "semantic_reason": reason,
        "l3_hit": hit,
        "origin_served": not hit,
        "trace": {"final_outcome": "HIT" if hit else "MISS", "final_reason": reason, "profile_id": "", "scoring": {}},
        "attribution": {"expected_seed_question": "占位种子", "hit_profile_question": "", "source_correct": hit},
        "candidate_set_before": {"ids": [], "questions": []},
        "strays_removed_before": [],
        "candidate_set_matches_baseline": True,
        "qdrant_candidates_within_baseline": True,
    }


def summarise(probes):
    return M.summarise({"arm": "A", "threshold": 0.55, "margin": 0.05, "probes": probes})


class BucketsTest(unittest.TestCase):
    def test_four_buckets_are_separated(self):
        summary = summarise([
            probe("P1", "reuse_allowed", hit=True),
            probe("P2", "reuse_allowed", hit=False),
            probe("N1", "reuse_forbidden", hit=False),
            probe("N2", "reuse_forbidden", hit=True),
            probe("A1", "reuse_forbidden", ambiguous=True, hit=True),
            probe("X1", "reuse_forbidden", status=500),
        ])
        b = summary["buckets"]
        self.assertEqual(b["definite_positives"]["total"], 2)
        self.assertEqual(b["definite_positives"]["hit"], 1)
        self.assertEqual(b["definite_positives"]["recall"], "1/2")
        # total 是该标签的样本数，valid 是可用分母；缺测样本单列，不进分母。
        self.assertEqual(b["definite_negatives"]["total"], 3)
        self.assertEqual(b["definite_negatives"]["valid"], 2)
        self.assertEqual(b["definite_negatives"]["wrong_reuse"], 1)
        self.assertEqual(b["definite_negatives"]["wrong_reuse_ids"], ["N2"])
        self.assertEqual(b["definite_negatives"]["wrong_reuse_rate"], "1/2")
        self.assertEqual(b["ambiguous"]["total"], 1)
        self.assertEqual(b["ambiguous"]["hit_ids"], ["A1"])
        self.assertEqual(b["invalid_or_missing"]["total"], 1)
        self.assertEqual(b["invalid_or_missing"]["ids"], ["X1"])
        # 缺测样本不得出现在任何确定口径的分子里。
        self.assertNotIn("X1", b["definite_negatives"]["wrong_reuse_ids"])
        self.assertNotIn("X1", b["definite_negatives"]["correctly_rejected_ids"])

    def test_ambiguous_not_counted_in_definite_denominator(self):
        summary = summarise([
            probe("N1", "reuse_forbidden", hit=False),
            probe("A1", "reuse_forbidden", ambiguous=True, hit=True),
        ])
        b = summary["buckets"]
        self.assertEqual(b["definite_negatives"]["wrong_reuse_rate"], "0/1")
        self.assertEqual(b["ambiguous"]["hit"], 1)
        # 含歧义样本的平铺计数仍然保留，但明确标注不能当确定口径用。
        self.assertEqual(summary["legacy_including_ambiguous"]["negatives_wrong_reuse"], 1)
        self.assertIn("不可当作确定误复用率", summary["legacy_including_ambiguous"]["note"])


class VerdictTest(unittest.TestCase):
    def test_clean_run_passes(self):
        summary = summarise([
            probe("P1", "reuse_allowed", hit=True),
            probe("N1", "reuse_forbidden", hit=False),
            probe("A1", "reuse_forbidden", ambiguous=True, hit=False),
        ])
        verdict = M.evaluate([summary])
        self.assertTrue(verdict["ok"], verdict["failures"])
        self.assertEqual(verdict["accept_arm"], "A")

    def test_confirmed_wrong_reuse_fails(self):
        summary = summarise([
            probe("P1", "reuse_allowed", hit=True),
            probe("N1", "reuse_forbidden", hit=True),
        ])
        verdict = M.evaluate([summary])
        self.assertFalse(verdict["ok"])
        self.assertTrue(any("N1" in f for f in verdict["failures"]))

    def test_all_missed_positives_fail(self):
        # 「全部不命中」不得被当成通过。
        summary = summarise([
            probe("P1", "reuse_allowed", hit=False),
            probe("P2", "reuse_allowed", hit=False),
            probe("N1", "reuse_forbidden", hit=False),
        ])
        verdict = M.evaluate([summary])
        self.assertFalse(verdict["ok"])
        self.assertTrue(any("没有命中" in f for f in verdict["failures"]))

    def test_known_missed_positives_are_not_a_regression(self):
        # P7/P8 这类「已知暂不命中」的正例只减少召回，不构成失败判据。
        summary = summarise([
            probe("P1", "reuse_allowed", hit=True),
            probe("P7", "reuse_allowed", hit=False),
            probe("P8", "reuse_allowed", hit=False),
            probe("N1", "reuse_forbidden", hit=False),
        ])
        verdict = M.evaluate([summary])
        self.assertTrue(verdict["ok"], verdict["failures"])

    def test_ambiguous_hit_is_neither_pass_nor_fail(self):
        summary = summarise([
            probe("P1", "reuse_allowed", hit=True),
            probe("A1", "reuse_forbidden", ambiguous=True, hit=True),
        ])
        verdict = M.evaluate([summary])
        self.assertTrue(verdict["ok"], verdict["failures"])

    def test_invalid_sample_fails_as_insufficient_evidence(self):
        summary = summarise([
            probe("P1", "reuse_allowed", hit=True),
            probe("N1", "reuse_forbidden", status=500),
        ])
        verdict = M.evaluate([summary])
        self.assertFalse(verdict["ok"])
        self.assertTrue(any("缺测" in f for f in verdict["failures"]))

    def test_contrast_arm_is_not_judged_by_recall(self):
        # 对照档（0.92/0.08）正例本来就全部不命中：它只参与安全判据。
        contrast = M.summarise({
            "arm": "B", "threshold": 0.92, "margin": 0.08,
            "probes": [
                probe("P1", "reuse_allowed", hit=False, reason="low_score"),
                probe("N1", "reuse_forbidden", hit=False, reason="low_score"),
            ],
        })
        accept = M.summarise({
            "arm": "A", "threshold": 0.55, "margin": 0.05,
            "probes": [
                probe("P1", "reuse_allowed", hit=True),
                probe("N1", "reuse_forbidden", hit=False),
            ],
        })
        verdict = M.evaluate([accept, contrast], accept_arm="A")
        self.assertTrue(verdict["ok"], verdict["failures"])
        self.assertEqual(verdict["accept_arm"], "A")


if __name__ == "__main__":
    unittest.main()
