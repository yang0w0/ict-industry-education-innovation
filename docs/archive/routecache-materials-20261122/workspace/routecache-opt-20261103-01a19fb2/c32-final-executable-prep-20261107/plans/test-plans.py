import base64
import copy
import json
import unittest

from assertion_driver import (AssertionFailure, LOG_DEPENDENT_OPS, evaluate_step, expected_scopes,
                              materialize_body, parse_state, points_recipe, visible, sha)
from validate_plans import load, validate


def payload(text):
    return ("data: "+json.dumps({"choices": [{"delta": {"content": text}}]})+"\n\ndata: [DONE]\n\n").encode()


def step(rules, name="case"):
    return {"id": name, "request": {"request_uuid": "client-uuid", "body": None}, "assertions": rules}


def response(raw=b"{}", content_type="application/json", request=b"{}", request_id="server-uuid"):
    return {"status": 200, "headers": {"Content-Type": content_type, "X-Request-Id": request_id}, "raw_response": raw, "raw_request": request, "complete": True}


class Plans(unittest.TestCase):
    def test_current_plans_and_every_operator_implemented(self):
        self.assertTrue(validate(*load())["passed"])

    def test_plan_negative_cost_profile_retries_and_unknown_operator(self):
        cases = []
        d,p,c,b = load();d["stages"][0]["seconds"] = 0;cases.append((d,p,c,b))
        d,p,c,b = load();d["functional_steps"][4]["max_attempts"] = 2;cases.append((d,p,c,b))
        d,p,c,b = load();c["profile"]["workers"] = 4;cases.append((d,p,c,b))
        d,p,c,b = load();b["default_B"]["minimum_transfer_from_protected"] = 2202;cases.append((d,p,c,b))
        d,p,c,b = load();d["functional_steps"][0]["assertions"][0]["op"] = "assume_pass";cases.append((d,p,c,b))
        d,p,c,b = load();c["numeric_reporting"]["release_numerical_gate"] = True;cases.append((d,p,c,b))
        for values in cases:
            with self.subTest(case=len(cases)):
                with self.assertRaises(AssertionFailure): validate(*values)

    def test_full18_provision_targets_bound_and_old_two_volume_plan_rejected(self):
        d,p,c,b = load()
        result = validate(d,p,c,b)
        self.assertEqual((result["phases"], result["volumes"], result["virtual_mib"]), (9,18,3630))
        old = json.loads((__import__('pathlib').Path(__file__).resolve().parent/"revision02/provision-plan.json").read_text(encoding="utf-8"))
        with self.assertRaises(AssertionFailure): validate(d,old,c,b)
        for change in ("two_targets", "alter_target", "missing_phase", "bad_digest", "diagnostic_gate", "formal_gate", "double_cleanup", "consume_cleanup_before_phase"):
            bad = copy.deepcopy(p)
            if change == "two_targets": bad["targets"] = bad["targets"][:2]
            if change == "alter_target": bad["targets"][-1]["virtual_mib"] = 31
            if change == "missing_phase": bad["phase_order"].pop()
            if change == "bad_digest": bad["layout_binding"]["sha256"] = "0"*64
            if change == "diagnostic_gate": bad["capacity_gates"]["diagnostic"]["data_bytes"] *= 2
            if change == "formal_gate": bad["capacity_gates"]["formal_each_phase"]["combined_early_stop_bytes"] *= 2
            if change == "double_cleanup": bad["deferred_group_cleanup"]["total_invocations_max"] = 2
            if change == "consume_cleanup_before_phase": bad["deferred_group_cleanup"]["on_successful_provision"] = "spent"
            with self.subTest(change=change):
                with self.assertRaises(AssertionFailure): validate(d,bad,c,b)

    def test_prearm_charged_once_and_native180_not_extended(self):
        d,p,c,b=load()
        self.assertEqual((d['charge_seconds'],b['default_B']['all_new_charge'],b['default_B']['minimum_transfer_from_protected']),(605,9635,2787))
        self.assertEqual((c['arm_charge_seconds'],c['total_charge_seconds']),(500,1000))
        for change in ('old-budget','free-diagnostic','serial-prearm','C64-extra-charge','C32-outside180','component','A-conditional'):
            dd,pp,cc,bb=load()
            if change=='old-budget':bb['default_B']['minimum_transfer_from_protected']=2742
            if change=='free-diagnostic':dd['stages'].pop(0);dd['charge_seconds']=560
            if change=='serial-prearm':dd['prearm']['execution']='sequential75'
            if change=='C64-extra-charge':cc['arm_charge_seconds']=545
            if change=='C32-outside180':cc['C32_unchanged']['prearm_inside_original_startup180']=False
            if change=='component':bb['default_B']['real_diagnostic']=560
            if change=='A-conditional':pp['external_A']['minimum_transfer_if_explicitly_selected']=2512
            with self.subTest(change=change):
                with self.assertRaises(AssertionFailure):validate(dd,pp,cc,bb)

    def test_original_recipe_and_dynamic_ids_fail_closed(self):
        d = load()[0]
        recipe = d["qdrant"]["steps"][10]["request"]["body"]
        out = materialize_body(recipe, {})["points"]
        self.assertEqual((len(out), out[0]["id"], len(out[0]["vector"]), sum(out[0]["vector"])), (256, 1, 512, 1))
        self.assertTrue(out[0]["payload"]["diagnostic_synthetic"])
        with self.assertRaises(AssertionFailure): points_recipe(dict(recipe, start=2048, count=256))
        raw = json.dumps({"result": {"points": [{"id": "real-point"}], "next_page_offset": None}}).encode()
        self.assertEqual(materialize_body({"ids": {"$ref": "semantic-scroll.exact_point_ids"}}, {"responses": {"semantic-scroll": {"body_bytes": raw}}}), {"ids": ["real-point"]})
        with self.assertRaises(AssertionFailure): materialize_body({"$ref": "unknown.exact_point_ids"}, {})

    def test_SSE_meaning_is_not_raw_stored_JSON(self):
        origin = payload("answer")
        stored = b'{"choices":[{"message":{"content":"answer"},"finish_reason":"stop"}]}'
        self.assertEqual(visible(origin)["text"], visible(stored, "application/json")["text"])
        self.assertNotEqual(sha(origin), sha(stored))
        good = step([{"op": "single_complete_sse_done"}, {"op": "nonempty_visible_content"}])
        self.assertEqual(len(evaluate_step(good, response(origin, "text/event-stream"), {})["assertions"]), 2)
        for raw in (origin[:-1], origin+b"data: [DONE]\n\n", origin+b'data: {"choices":[]}\n\n'):
            with self.assertRaises(AssertionFailure): evaluate_step(good, response(raw, "text/event-stream"), {})

    def test_unsupported_or_missing_evidence_never_passes(self):
        with self.assertRaises(AssertionFailure): evaluate_step(step([{"op": "assume_true"}]), response(), {})
        with self.assertRaises(AssertionFailure): evaluate_step(step([{"op": "physical_mock_execution_count", "value": 0}]), response(), {})
        with self.assertRaises(AssertionFailure): evaluate_step(step([{"op": "bound_real_asset_identity", "role": "embedding"}]), response(), {"asset_bindings": {"embedding": True}})

    def test_physical_checks_explicitly_deferred_then_all_required(self):
        rule = {"op": "physical_mock_execution_count", "value": 0}
        s = step([{"op": "http_status", "value": 200}, rule])
        deferred = evaluate_step(s, response(), {"defer_log_checks": True})
        self.assertEqual(deferred["deferred"][0]["status"], "DEFERRED_NOT_PASS")
        self.assertEqual([x["op"] for x in deferred["assertions"]], ["http_status"])
        coverage = {"complete": True, "request_ids": ["server-uuid"], "source_sha256": ["a"*64, "b"*64, "c"*64]}
        ctx = {"defer_log_checks": False, "log_coverage": coverage, "mock_stage_rows": [], "gateway_access_rows": [{"request_id": "server-uuid"}]}
        self.assertNotIn("deferred", evaluate_step(s, response(), ctx))
        ctx["mock_stage_rows"] = [{"request_id": "server-uuid"}]
        with self.assertRaises(AssertionFailure): evaluate_step(s, response(), ctx)

    def test_cancel_requires_real_positive_work_and_never_complete_generation(self):
        rules = [{"op": "mock_executed_units_positive"}, {"op": "mock_terminal_canceled_or_incomplete"}, {"op": "gateway_client_cancel_terminal"}, {"op": "real_work_eventually_zero"}]
        ctx = {"log_coverage": {"complete": True, "request_ids": ["server-uuid"], "source_sha256": ["a"*64]*3},
               "mock_stage_rows": [{"request_id": "server-uuid", "status": "cancelled_or_incomplete", "output_work_units": 1}], "gateway_access_rows": [{"request_id": "server-uuid", "terminal": "client_canceled"}],
               "work_snapshots": [{"instance_id": id, "source_sha256": "a"*64, "inflight": 0, "reserved": 0, "tokens_inflight": 0, "active_decode": 0} for id in ("a", "b")]}
        self.assertEqual(len(evaluate_step(step(rules), response(b"partial", "text/event-stream"), ctx)["assertions"]), 4)
        for field, value in (("output_work_units", 0), ("status", "completed")):
            bad = copy.deepcopy(ctx);bad["mock_stage_rows"][0][field] = value
            with self.assertRaises(AssertionFailure): evaluate_step(step(rules), response(), bad)

    def test_real_profile_scope_base64_and_visible_source(self):
        d = load()[0]
        definitions = {s["id"]: s for s in d["functional_steps"]}
        cfg = json.loads((__import__('pathlib').Path(__file__).resolve().parents[3]/"routecache-final-engineering-20261106/config/config.final.acceptance.yaml").read_text(encoding="utf-8"))
        ctx = {"config": cfg, "config_binding": {"verified": True, "sha256": "a"*64}, "tenant_id": "test-a", "steps": {}}
        rows = []
        refs = ["chat-base-miss", "chat-model-isolation", "chat-parameter-isolation"]
        for n, ref in enumerate(refs):
            body = definitions[ref]["request"]["body"];raw_request = json.dumps(body, ensure_ascii=False).encode()
            ctx["steps"][ref] = parse_state(definitions[ref], response(payload("answer"+str(n)), "text/event-stream", raw_request, request_id=ref))
            content = json.dumps({"choices": [{"message": {"content": "answer"+str(n)}, "finish_reason": "stop"}]}).encode()
            p = dict(expected_scopes(body, ctx), entry_kind="routecache_semantic", profile_identity_version="v2", value=base64.b64encode(content).decode(), content_type="application/json")
            rows.append({"id": "point-"+str(n), "payload": p, "vector": [0.0]*511+[1.0]})
        checks = [{"op": "semantic_three_scoped_records"}, {"op": "vectors_finite", "dimensions": 512}, {"op": "record_values_visible_payload_equal_origins", "references": refs}, {"op": "save_exact_point_ids_for_next_read"}]
        good = evaluate_step(step(checks), response(json.dumps({"result": {"points": rows, "next_page_offset": None}}).encode()), ctx)
        self.assertEqual(good["exact_point_ids"], ["point-0", "point-1", "point-2"])
        self.assertNotEqual(good["stored_value_evidence"][0]["stored_value_sha256"], good["stored_value_evidence"][0]["origin_SSE_raw_sha256"])
        rows[0]["payload"]["model_scope"] = "DeepSeek33BV3"
        with self.assertRaises(AssertionFailure): evaluate_step(step(checks), response(json.dumps({"result": {"points": rows}}).encode()), ctx)

    def test_visibility_requires_successful_stores_and_ready_entries(self):
        d = load()[0];s = next(s for s in d["functional_steps"] if s["id"] == "wait-first-profile")
        stats = {"semantic_l3": {"stores": 1, "stage1_index": {"ready": True, "entries": 1}, "failures": 0, "timeouts": 0, "dropped_profiles": 0}}
        self.assertTrue(evaluate_step(s, response(json.dumps(stats).encode()), {})["assertions"])
        stats["semantic_l3"]["stores"] = 0
        with self.assertRaises(AssertionFailure): evaluate_step(s, response(json.dumps(stats).encode()), {})

    def test_Qdrant_operations_exact_readbacks_schema_and_finite_dependencies(self):
        def evaluate(doc, rules, context=None):
            return evaluate_step(step(rules), response(json.dumps(doc).encode()), context or {})
        evaluate({"status": "ok", "result": True}, [{"op": "qdrant_result_true"}])
        evaluate({"status": "ok", "result": {"status": "completed"}}, [{"op": "qdrant_operation_completed"}])
        rows = [{"id": 1, "payload": {"key": "value", "diagnostic_synthetic": True}}]
        evaluate({"result": rows}, [{"op": "qdrant_exact_ids_payload", "ids": [1], "payload": {"key": "value"}}])
        rows = [{"id": i, "vector": [1.0 if j == (i-1)%512 else 0.0 for j in range(512)]} for i in range(1025, 1057)]
        evaluate({"result": rows}, [{"op": "qdrant_original_vectors"}])
        info = {"payload_schema": {"key": {"data_type": "keyword"}}, "config": {"params": {"vectors": {"size": 512}}, "optimizer_config": {"a": 1}}, "status": "green", "optimizer_status": "ok"}
        rule = {"op": "qdrant_schema_optimizer_exact", "indexes": ["key"], "vectors": {"size": 512}, "optimizer": {"a": 1}, "status": "green", "optimizer_status": "ok"}
        evaluate({"result": info}, [rule])
        info["config"]["optimizer_config"]["a"] = 2
        with self.assertRaises(AssertionFailure): evaluate({"result": info}, [rule])
        evaluate({"data": [{"embedding": [0.1]*512}]}, [{"op": "embedding_finite_vector", "dimensions": 512}, {"op": "bound_real_asset_identity", "role": "embedding"}],
                 {"asset_bindings": {"embedding": {"actual_sha256": "a"*64, "expected_sha256": "a"*64, "pid": 123, "create_time": 1.0, "listener_owned": True}}})
        evaluate({"results": [{"index": 0, "relevance_score": -2.0}, {"index": 1, "relevance_score": 3.0}]}, [{"op": "rerank_finite_scores_exact_indices", "indices": [0, 1]}])
        with self.assertRaises(AssertionFailure): evaluate({"results": [{"index": 0, "relevance_score": "3"}]}, [{"op": "rerank_finite_scores_exact_indices", "indices": [0]}])

    def test_replay_model_cache_state_and_exact_retrieve_assertions(self):
        d = load()[0];cfg_path = __import__('pathlib').Path(__file__).resolve().parents[3]/"routecache-final-engineering-20261106/config/config.final.acceptance.yaml"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        ctx = {"config": cfg, "config_binding": {"verified": True, "sha256": "a"*64}, "steps": {}}
        stats = {"enabled": True, "semantic_l3": {"enabled": True, "shadow": False, "failures": 0, "timeouts": 0, "dropped_profiles": 0, "false_positives": 0, "false_positive_samples": []}}
        for ref, layer in (("chat-L2", "L2"), ("chat-L1", "L1"), ("chat-L3-rewrite", "L3")):
            ctx["steps"][ref] = {"headers": {"x-cache-status": "HIT", "x-cache-outcome": "STORED_HIT", "x-cache-layer": layer}}
        evaluate_step(step([{"op": "cache_enabled_full_memory_L2"}, {"op": "semantic_failures_timeouts_zero"}, {"op": "no_false_positive_samples"}, {"op": "three_stored_hits_layers_L2_L1_L3"}]), response(json.dumps(stats).encode()), ctx)
        evaluate_step(step([{"op": "model_ids_contain", "values": ["DeepSeek33BV3", "test-model-b"]}]), response(b'{"data":[{"id":"DeepSeek33BV3"},{"id":"test-model-b"}]}'), {})
        origin = parse_state(step([], "origin"), response(payload("answer"), "text/event-stream", b'{"messages":[1]}', "origin-id"))
        ctx["steps"]["origin"] = origin
        current = response(payload("answer"), "text/event-stream", b'{"messages":[2]}')
        current["headers"].update({"X-Cache-Status": "HIT", "X-Cache-Outcome": "STORED_HIT", "X-Cache-Layer": "L3"})
        rules = [{"op": "header_equal", "name": "X-Cache-Layer", "value": "L3"}, {"op": "stored_hit_not_merge_waiter"}, {"op": "raw_request_sha_differs", "reference": "origin"}, {"op": "visible_payload_equal", "reference": "origin"}, {"op": "semantic_not_exact_backfill"}, {"op": "record_server_request_id_and_bind_client_uuid"}]
        evaluate_step(step(rules), current, ctx)
        evaluate_step(step([{"op": "openai_nonempty_message"}]), response(b'{"choices":[{"message":{"content":"answer"}}]}'), {})
        points = [{"id": "id", "payload": {"value": "AA=="}, "vector": [1.0]}]
        ctx["steps"]["semantic-scroll"] = {"point_rows": points}
        evaluate_step(step([{"op": "all_selected_ids_payload_vectors_equal_previous_read", "reference": "semantic-scroll"}]), response(json.dumps({"result": [dict(points[0], ignored_metadata="optional")]}).encode()), ctx)
        work = [{"instance_id": n, "source_sha256": "a"*64, "inflight": 0, "reserved": 0, "tokens_inflight": 0, "active_decode": 0} for n in ("a", "b")]
        evaluate_step(step([{"op": "all_real_work_zero"}]), response(), {"work_snapshots": work})
        work[1]["tokens_inflight"] = 1
        with self.assertRaises(AssertionFailure): evaluate_step(step([{"op": "all_real_work_zero"}]), response(), {"work_snapshots": work})


if __name__ == "__main__":
    unittest.main()
