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
        cfg = json.loads((__import__('pathlib').Path(__file__).resolve().parents[4]/"routecache-final-engineering-20261106/config/config.final.acceptance.yaml").read_text(encoding="utf-8"))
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


if __name__ == "__main__":
    unittest.main()
