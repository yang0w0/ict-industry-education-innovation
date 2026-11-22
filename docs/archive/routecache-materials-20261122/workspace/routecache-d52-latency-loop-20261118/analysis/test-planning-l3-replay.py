import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from planning_l3_replay import bridge_checks, comparison, deadline_rejection, digest, F312_SHA, payload_hash, replay, sha


POLICY = "Use the given operands. Return JSON ordered reason,result with two integer equations."
QUESTION = "规则1：此处只做存储预算的给定条件算术，单位按题目，禁止猜测额外负载。\n"
TASK = "每天产生80GB日志，保留2天，保存1份副本，总共需要多少GB存储？"
ANSWER = '{"reason":"80*2=160,160*1=160","result":160}'


def write_rows(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def fixture(root, bridge, scenario):
    inputs = [{"model": "model", "messages": [{"role": "system", "content": POLICY},
              {"role": "user", "content": QUESTION + intro + TASK}]} for intro in ("", "请计算：", "按题目条件算一下：")]
    labels = [{"index": i, "answer": 160, "kind": "semantic", "payload_sha256": payload_hash(payload)}
              for i, payload in enumerate(inputs)]
    answer = [ANSWER, ANSWER if scenario != "wrong_reason" else '{"reason":"40*4=160,160*1=160","result":160}', ANSWER]
    audited = [{"session_num": i, "ok": True, "truncated": False, "cache_status": "MISS" if i < 2 else "HIT",
                "cache_layer": None if i < 2 else "L3", "oracle_ok": True, "kind": "semantic", "finish_reasons": ["stop"],
                "request_id": f"gw{i}", "client_request_id": f"cl{i}", "payload_sha256": labels[i]["payload_sha256"],
                "answer_sha256": digest(answer[i]), "start_ns": 10 + 20 * i, "end_ns": 20 + 20 * i} for i in range(3)]
    raw = []
    for i, payload in enumerate(inputs[:2]):
        envelope = {"id": f"c{i}", "object": "chat.completion.chunk", "model": "model"}
        if i == 1:
            envelope["prompt_text"] = None
        events = [dict(envelope, choices=[{"index": 0, "delta": {"role": "assistant", "content": answer[i]},
                   "finish_reason": None}]), dict(envelope, choices=[{"index": 0, "delta": {}, "finish_reason": "stop"}])]
        done = [] if scenario == "missing_done" and i == 1 else [{"text": "[DONE]"}]
        raw.append({"status": 200, "payload": payload, "responses": [{"text": json.dumps(event)} for event in events] + done,
                    "metadata": {"benchmark_phase": "profiling", "session_num": i, "x_request_id": f"cl{i}"}})
    artifacts = root / "native" / "artifacts"
    artifacts.mkdir(parents=True)
    write_rows(artifacts / "profile_export_raw.jsonl", raw)
    checked, _ = bridge_checks(bridge, inputs, digest(POLICY), root, dict(enumerate(audited)), labels)
    assert checked[0]["answers"]["strict"]["valid"] is True
    assert "strict" not in checked[1]["answers"]
    points = [{"point_id": f"point{i}", "version": digest(f"v{i}"), "source_request": digest(f"proof{i}"),
               "source_prompt": checked[i]["prompt"], "source_context": checked[i]["context"], "scope": digest("scope"),
               "stored_ns": 1, "expires_ns": 10000, "answer_sha256": digest(answer[i]), "answer_id": digest(f"c{i}"),
               "answer_model": digest("model")} for i in range(2)]
    if scenario == "duplicate":
        points[1]["source_request"] = points[0]["source_request"]
    if scenario == "expired":
        points[1]["expires_ns"] = 19
    if scenario == "unknown_field":
        del points[1]["source_context"]
    schema = 2 if scenario.startswith("v3_") else 1
    events = [{"schema": schema, "kind": "run_start", "seq": 0, "ns": 1, "policy_sha256": digest(POLICY)}]

    def append(kind, ns, index, **fields):
        events.append({"schema": schema, "kind": kind, "seq": len(events), "ns": ns, "lookup_id": f"gw{index}", **fields})

    for i, point in enumerate(points):
        append("lookup_return", 4 * i + 2, i, hit=scenario == "earlier_hit" and i == 1, reason="low_margin")
        append("origin_collector", 4 * i + 3, i, strict=True, raw_terminal=True,
               parser="strict" if i == 0 else "origin_metadata", answer_sha256=point["answer_sha256"],
               answer_id=point["answer_id"], answer_model=point["answer_model"])
        append("qdrant_ack", 4 * i + 4, i, collection="scope", point=point, acknowledged=True)
        append("stage1_publish", 4 * i + 5, i, collection="scope", point=point)
    cutoff = 9 if scenario == "publication_late" else 15
    hybrid_budget, confirm_budget = dict(budget_ns=0 if scenario == "legacy_zero" else 100), {}
    if schema == 2:
        bounded = scenario != "v3_unbounded"
        common = dict(deadline_present=bounded, deadline_ns=118 if bounded else None,
                      deadline_elapsed=False, context_err="none")
        hybrid_budget = dict(common, budget_ns=100 if bounded else None)
        confirm_budget = dict(common, budget_ns=98 if bounded else None)
        if scenario == "v3_expired":
            confirm_budget.update(budget_ns=-1, deadline_elapsed=True, context_err="deadline_exceeded")
    append("hybrid", 18, 2, candidates=points, candidate_count=2, scope=digest("scope"), collection="scope",
           stage1_ns=cutoff, stage1_enabled=True, planning=True, truncated=False, **hybrid_budget)
    reread = deepcopy(points)
    if scenario == "overwrite":
        reread[1]["version"] = digest("changed")
    append("confirm", 20, 2, path="planning", selected=points, reread=reread, accepted=True, collection="scope",
           elapsed_ns=2, truncated=False, **confirm_budget)
    append("lookup_return", 21, 2, hit=True, reason="verified_planning")
    total = len(events) - 1
    events.append({"schema": 1 if scenario == "v3_mixed_schema" else schema, "kind": "run_end", "seq": len(events), "seen": total, "written": total,
                   "dropped": int(scenario == "trace_loss"), "ns": 22})
    args = argparse.Namespace(case=root, bridge=bridge, expected_requests=3, policy_sha256=digest(POLICY),
                              input=root / "input.jsonl", input_labels=root / "labels.jsonl", events=root / "events.jsonl",
                              rows=root / "rows.safe.jsonl", output=root / "summary.safe.json", baseline_rows=None,
                              baseline_summary=None)
    write_rows(args.input, inputs)
    write_rows(args.input_labels, labels)
    write_rows(args.events, events)
    if scenario == "seed_source":
        audited[1]["request_id"] = "different_gw1"
        seed_label = dict(labels[1], index=0, intent_id="fixture")
        write_rows(root / "seed.labels.jsonl", [seed_label])
        write_rows(root / "seed.jsonl", [inputs[1]])
        seed_sse = "".join(f"data: {item['text']}\n\n" for item in raw[1]["responses"])
        (root / "cache-seeds.json").write_text(json.dumps([dict(intent_id="fixture", expected=160, answer=ANSWER,
            status=200, done=True, oracle_ok=True, finish_reasons=["stop"], raw_sse=seed_sse)]), encoding="utf-8")
    write_rows(root / "requests-audited.jsonl", audited)
    write_rows(root / "manifest.json", [{"role": "G", "concurrency": 64, "gateway_sha256": F312_SHA,
                                         "input_sha256": sha(args.input)}])
    return args


class ReplayTest(unittest.TestCase):
    def test_deadline_evidence(self):
        legacy = {"schema": 1, "ns": 18, "budget_ns": 100}
        later = {"schema": 1, "ns": 20}
        self.assertIsNone(deadline_rejection(legacy, later))
        with self.subTest("legacy deadline boundary"):
            self.assertEqual(deadline_rejection(dict(legacy, budget_ns=2), later), "planning_deadline_expired")
        with self.subTest("legacy negative"):
            self.assertEqual(deadline_rejection(dict(legacy, budget_ns=-1), later, sealed_v2_no_deadline=True),
                             "planning_deadline_expired")
        with self.subTest("legacy absent"):
            self.assertEqual(deadline_rejection({"schema": 1, "ns": 18}, later), "planning_deadline_evidence_missing")
        with self.subTest("legacy invalid type"):
            self.assertEqual(deadline_rejection(dict(legacy, budget_ns=True), later), "planning_deadline_evidence_missing")
        hybrid = dict(schema=2, ns=18, deadline_present=True, deadline_ns=118,
                      deadline_elapsed=False, context_err="none", budget_ns=100)
        confirm = dict(hybrid, ns=20, budget_ns=98)
        mutations = (
            (dict(confirm, budget_ns=0), "planning_deadline_expired"),
            (dict(confirm, deadline_elapsed=True), "planning_deadline_expired"),
            (dict(confirm, context_err="deadline_exceeded"), "planning_deadline_expired"),
            (dict(confirm, context_err="canceled"), "planning_context_canceled"),
            (dict(confirm, context_err="other"), "planning_context_error"),
            (dict(confirm, deadline_ns=119), "planning_deadline_evidence_inconsistent"),
            (dict(confirm, budget_ns=101), "planning_deadline_evidence_inconsistent"),
            (dict(confirm, budget_ns=None), "planning_deadline_evidence_invalid"),
            (dict(confirm, deadline_present=False), "planning_deadline_evidence_invalid"),
            (dict(confirm, deadline_present=1), "planning_deadline_evidence_invalid"),
            ({key: value for key, value in confirm.items() if key != "deadline_present"}, "planning_deadline_evidence_missing"),
        )
        for event, expected in mutations:
            with self.subTest(event=event):
                self.assertEqual(deadline_rejection(hybrid, event), expected)
        unbounded = dict(hybrid, deadline_present=False, deadline_ns=None, budget_ns=None)
        self.assertEqual(deadline_rejection(unbounded, dict(unbounded, context_err="canceled")), "planning_context_canceled")
        self.assertEqual(deadline_rejection(unbounded, dict(unbounded, budget_ns=-1)), "planning_deadline_evidence_invalid")
        missing_budget = {key: value for key, value in unbounded.items() if key != "budget_ns"}
        self.assertEqual(deadline_rejection(unbounded, missing_budget), "planning_deadline_evidence_missing")

    def test_transitions(self):
        hit = dict(ok=True, cache_status="HIT", cache_layer="L3", oracle_ok=True, truncated=False)
        miss = dict(hit, cache_status="MISS")
        self.assertEqual(comparison(miss, hit, "verified", True), "proven_added")
        self.assertEqual(comparison(hit, hit, "verified", True), "proven_retained")
        self.assertEqual(comparison(hit, miss, "observed_original_path", True), "proven_degraded")
        self.assertEqual(comparison(miss, hit, "planning_reread_unavailable", True), "unknown")
        self.assertEqual(comparison(miss, hit, "verified", False), "unknown")

    def test_private_fixture(self):
        bridge = Path(os.environ["ROUTECACHE_PLANNING_REPLAY_TEST_BINARY"])
        scenarios = {"normal": "verified", "seed_source": "verified", "duplicate": "source_independence_rejected", "wrong_reason": "source_reason_or_result_unproved",
                     "expired": "source_stale_or_future", "overwrite": "reread_version_changed", "unknown_field": "selected_point_fields_unknown",
                     "earlier_hit": "prior_miss_unproved_or_reused", "publication_late": "publication_order_unproved",
                     "missing_done": "source_reason_or_result_unproved", "trace_loss": "diagnostic_timeline_incomplete",
                     "legacy_zero": "legacy_zero_budget_ambiguous", "v3_unbounded": "verified", "v3_bounded": "verified",
                     "v3_expired": "planning_deadline_expired", "v3_mixed_schema": "diagnostic_timeline_incomplete"}
        for scenario, expected in scenarios.items():
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temporary:
                args = fixture(Path(temporary), bridge, scenario)
                report = replay(args)
                rows = [json.loads(line) for line in args.rows.read_text().splitlines()]
                self.assertEqual(rows[2]["reason"], expected)
                self.assertEqual(report["strict_sources_proven"], int(expected == "verified"))
                if expected == "verified":
                    self.assertEqual(report["verified_source_parsers"], {"strict": 1, "origin_metadata": 1})
                    self.assertIs(rows[2]["deadline_present"], scenario != "v3_unbounded")
                self.assertTrue(all(row["classification"] == "unknown" for row in rows))
                self.assertNotIn("gw2", args.rows.read_text())

    def test_sealed_legacy_v2_requires_config_and_unique_access(self):
        bridge = Path(os.environ["ROUTECACHE_PLANNING_REPLAY_TEST_BINARY"])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            args = fixture(root / "case", bridge, "legacy_zero")
            config = {"cache": {"l3": {"complete_lookup": True}}}
            root_config = root / "active.yaml"
            root_config.write_text(json.dumps(config), encoding="utf-8")
            (args.case / "gateway.yaml").write_text(json.dumps(config), encoding="utf-8")
            log = args.case / "gateway.log"
            access = dict(msg="request", request_id="gw2", path="/v1/chat/completions", semantic_query_observed=True,
                          semantic_reason="verified_planning", semantic_complete_lookup=True, semantic_performance_budget_ms=0)
            write_rows(log, [access])
            frozen = replay(args)
            self.assertEqual(frozen["strict_sources_proven"], 0)
            seal = root / "legacy-seal.safe.json"
            frozen["seed_archive"].update(input_sha256=None, labels_sha256=None, archive_sha256=None)
            seal.write_text(json.dumps(frozen), encoding="utf-8")
            args.legacy_v2_seal = seal
            config_sha = digest(json.dumps(config, sort_keys=True, separators=(",", ":")))

            def restored(label):
                args.rows, args.output = root / f"rows-{label}.jsonl", root / f"summary-{label}.json"
                report = replay(args)
                row = json.loads(args.rows.read_text().splitlines()[2])
                return report, row

            with patch("planning_l3_replay.SEALED_V2_REPLAY_SHA", sha(seal)), patch("planning_l3_replay.SEALED_V2_CONFIG_SHA", config_sha):
                report, row = restored("verified")
                self.assertEqual(report["verified_deadline_sources"], {"sealed_v2_complete_lookup": 1})
                self.assertIs(row["deadline_present"], False)
                self.assertIsNone(row["remaining_budget_ns"])
                write_rows(log, [access, access])
                self.assertEqual(restored("duplicate")[1]["reason"], "legacy_zero_budget_ambiguous")
                write_rows(log, [access])
                root_config.write_text("{}", encoding="utf-8")
                self.assertEqual(restored("changed-config")[1]["reason"], "legacy_zero_budget_ambiguous")
                with args.events.open("a", encoding="utf-8") as events:
                    events.write("\n")
                with self.assertRaisesRegex(ValueError, "does not match the v2 seal"):
                    restored("changed-events")


if __name__ == "__main__":
    unittest.main()
