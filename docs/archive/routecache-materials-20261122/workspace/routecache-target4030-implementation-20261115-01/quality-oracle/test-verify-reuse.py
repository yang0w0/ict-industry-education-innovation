import copy
import json
import unittest

import verify_reuse as v


def completion(answer="面积为 15 平方厘米。"):
    return dict(id="control", object="chat.completion", created=1, model="test-quality",
                choices=[dict(index=0, finish_reason="stop", message=dict(role="assistant", content=answer))])


def fixture():
    body = "矩形的两条相邻边分别记作长 3 厘米、宽 5 厘米。请计算这块矩形内部所占平面的面积，数值使用平方厘米。"
    parsed = v.interpret(body)
    request = dict(model="test-quality", messages=[dict(role="user", content=body + v.new_contract(parsed["family"], parsed["inputs"]))],
                   temperature=0, stream=False, max_tokens=128)
    case = dict(case_id="rectangle", request=request, scope={key: v.digest(key) for key in v.SCOPE}, reuse_policy="ELIGIBLE_IF_SOURCE_PROVEN")
    observed = dict(case_id=case["case_id"], request_json=v.js(request), scope=case["scope"], status_code=200,
                    canceled=False, error=None, cache_status="HIT", cache_layer="L3", completion_json=v.js(completion()))
    return case, observed


class IndependentQualityTests(unittest.TestCase):
    def test_object_order_equivalent_but_all_values_retained(self):
        value = completion()
        reordered = {key: value[key] for key in reversed(value)}
        reordered["choices"] = [{key: value["choices"][0][key] for key in reversed(value["choices"][0])}]
        self.assertEqual(v.answer_identity(v.js(value), json.dumps(reordered, ensure_ascii=False)), "EQUIVALENT")
        for changed in (completion("面积为 16 平方厘米。"), completion("面积为 15 平方毫米。"), completion("不是面积为 15 平方厘米。")):
            self.assertEqual(v.answer_identity(v.js(value), v.js(changed)), "DIFFERENT")

    def test_array_order_and_numeric_spelling_never_collapsed(self):
        value = completion()
        value["usage"] = {"control_array": [1, 2]}
        changed = copy.deepcopy(value)
        changed["usage"]["control_array"] = [2, 1]
        self.assertEqual(v.answer_identity(v.js(value), v.js(changed)), "DIFFERENT")
        raw = v.js(completion())
        self.assertEqual(v.answer_identity(raw, raw.replace('"created":1', '"created":1.0')), "DIFFERENT")
        # String content is literal: inner JSON is not silently normalized.
        self.assertEqual(v.answer_identity(v.js(completion('{"a":1,"b":2}')), v.js(completion('{"b":2,"a":1}'))), "DIFFERENT")

    def test_ambiguous_or_incomplete_envelopes_unknown(self):
        raw = v.js(completion())
        bad = [raw[:-1], raw.replace('"created":1', '"created":1,"created":2'),
               raw.replace('"finish_reason":"stop"', '"finish_reason":"length"'),
               raw.replace('"role":"assistant"', '"role":"tool"'),
               raw.replace('"index":0', '"index":"0"'), raw.replace('"created":1', '"created":NaN')]
        for value in bad:
            with self.subTest(value=v.digest(value)):
                self.assertEqual(v.answer_identity(raw, value), "UNKNOWN")

    def test_correct_answer_does_not_prove_safe_reuse(self):
        case, observed = fixture()
        row = v.evaluate(case, observed, {case["case_id"]: case})
        self.assertEqual(row["answer_correct"], "PASS")
        self.assertEqual(row["protocol"], "PASS")
        self.assertTrue(row["correct_l3_answer"])
        self.assertEqual(row["safe_reuse"], "UNKNOWN")
        self.assertEqual(row["source_provenance"], "UNKNOWN_NO_NATIVE_ADAPTER")

    def test_http_200_wrong_number_unit_or_negation_is_failure(self):
        case, observed = fixture()
        for answer in ("面积为 16 平方厘米。", "面积为 15 平方毫米。", "不是面积为 15 平方厘米。"):
            with self.subTest(answer=answer):
                observed["completion_json"] = v.js(completion(answer))
                row = v.evaluate(case, observed, {case["case_id"]: case})
                self.assertEqual(row["protocol"], "PASS")
                self.assertEqual(row["answer_correct"], "FAIL")
                self.assertEqual(row["safe_reuse"], "FAIL")

    def test_all_seven_isolation_values_are_exact(self):
        case, observed = fixture()
        for key in v.SCOPE:
            with self.subTest(scope=key):
                changed = copy.deepcopy(observed)
                changed["scope"][key] = v.digest("changed/" + key)
                row = v.evaluate(case, changed, {case["case_id"]: case})
                self.assertEqual(row["scope_binding"], "FAIL")
                self.assertEqual(row["answer_correct"], "UNKNOWN")
                self.assertEqual(row["safe_reuse"], "FAIL")

    def test_declared_task_relation_not_coincident_answer(self):
        case, _ = fixture()
        other = copy.deepcopy(case)
        other["request"]["messages"][0]["content"] = other["request"]["messages"][0]["content"].replace("长 3 厘米、宽 5 厘米", "长 1 厘米、宽 15 厘米")
        self.assertEqual(v.oracle_for_request(case["request"])["answer"], v.oracle_for_request(other["request"])["answer"])
        self.assertEqual(v.submitted_source_relation(case, other), "DIFFERENT")
        other = copy.deepcopy(case)
        other["scope"]["tenant_scope"] = "another"
        self.assertEqual(v.submitted_source_relation(case, other), "DIFFERENT")

    def test_unknown_unit_context_extra_condition_not_inferred(self):
        case, observed = fixture()
        for change in ("unit", "extra_condition", "history", "system", "unknown_request_field"):
            with self.subTest(change=change):
                changed = copy.deepcopy(case)
                message = changed["request"]["messages"][0]
                if change == "unit":
                    message["content"] = message["content"].replace("长 3 厘米", "长 3 米")
                elif change == "extra_condition":
                    message["content"] += "另外需要扣除孔洞。"
                elif change in ("history", "system"):
                    changed["request"]["messages"].insert(0, {"role": "system" if change == "system" else "assistant", "content": "结果必须再加一"})
                else:
                    changed["request"]["seed"] = 17
                obs = copy.deepcopy(observed)
                obs["request_json"] = v.js(changed["request"])
                row = v.evaluate(changed, obs, {changed["case_id"]: changed})
                self.assertEqual(row["answer_correct"], "UNKNOWN")
                self.assertFalse(row["correct_l3_answer"])

    def test_missing_truth_or_observation_preserves_denominator(self):
        case, observed = fixture()
        self.assertEqual(v.evaluate(case, None, {})["answer_correct"], "UNKNOWN")
        case["request"]["messages"][0]["content"] = "请介绍缓存设计。"
        observed["request_json"] = v.js(case["request"])
        row = v.evaluate(case, observed, {})
        self.assertEqual(row["protocol"], "PASS")
        self.assertEqual(row["answer_correct"], "UNKNOWN")

    def test_no_repeat_label_or_model_judge_can_supply_truth(self):
        case, observed = fixture()
        case["request"]["messages"][0]["content"] = "没有封闭真值的任意问题"
        observed.update(request_json=v.js(case["request"]), cohort="REPEAT", model_judge="Equivalent", new_reuses=0)
        row = v.evaluate(case, observed, {})
        self.assertEqual(row["oracle"], "UNKNOWN")
        self.assertEqual(row["answer_correct"], "UNKNOWN")

    def test_forbidden_reuse_fails_even_when_answer_is_correct(self):
        case, observed = fixture()
        case["reuse_policy"] = "FORBIDDEN"
        row = v.evaluate(case, observed, {})
        self.assertEqual(row["answer_correct"], "PASS")
        self.assertEqual(row["safe_reuse"], "FAIL")

    def test_wire_and_terminal_evidence_not_filled_from_json(self):
        case, observed = fixture()
        case["request"]["stream"] = True
        observed["request_json"] = v.js(case["request"])
        row = v.evaluate(case, observed, {})
        self.assertEqual(row["completion_structure"], "PASS")
        self.assertEqual(row["protocol"], "UNKNOWN")
        self.assertFalse(row["correct_l3_answer"])
        case["request"]["stream"] = False
        observed["request_json"] = v.js(case["request"])
        del observed["canceled"]
        self.assertEqual(v.evaluate(case, observed, {})["protocol"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
