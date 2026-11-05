"""Pure fixtures: no service, business request, fixture endpoint or temp files."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import unittest
from unittest import mock
import uuid

import bounded80_sources as S


WALL = 2000 * 10**9


def body(number=1):
    return {"id": "chatcmpl-mock-" + str(number), "object": "chat.completion", "created": 1000,
            "model": "test-model-a", "choices": [{"index": 0, "message": {"role": "assistant", "content": "完整答案" + str(number)}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5}}


def stream(value=None):
    value = value or body()
    metadata = {k: v for k, v in value.items() if k not in ("choices", "usage", "object")}
    metadata["object"] = "chat.completion.chunk"
    text = value["choices"][0]["message"]["content"]
    frames = [dict(metadata, choices=[{"index": 0, "delta": {"role": "assistant", "content": text[:2]}, "finish_reason": None}]),
              dict(metadata, choices=[{"index": 0, "delta": {"content": text[2:]}, "finish_reason": None}]),
              dict(metadata, choices=[{"index": 0, "delta": {}, "finish_reason": "stop"}], usage=value["usage"])]
    return ("".join("data: " + json.dumps(x, ensure_ascii=False) + "\n\n" for x in frames) + "data: [DONE]\n\n").encode("utf-8")


def point(number=1, value=None):
    payload = {k: "opaque-" + k for k in S.SCOPES}
    payload.update(entry_kind="routecache_semantic", profile_identity_version="v2", question="observed normalized question",
                   evidence="", session="", slots={}, content_type="application/json", stored_at=1000, expires_at=10000,
                   value=base64.b64encode(S.canonical(value or body(number))).decode("ascii"))
    return {"id": str(uuid.UUID(int=number)), "payload": payload, "vector": [1.0] + [0.0] * 511}


def row(phase="source", index=1, intent="S1", kind=None, arm="C"):
    return {"i": index, "intent_id": intent, "kind": kind or ("source_capture" if phase == "source" else "semantic_rewrite"),
            "prompt": "raw polite input", "identity": {"run_id": "unit", "arm": arm, "phase": phase,
            "stage_trace_index": index, "original_trace_i": None if phase == "source" else index, "intent_id": intent}}


def terminal(item):
    return {"run_id": "client-" + item["identity"]["arm"] + "-" + item["identity"]["phase"],
            "trace_index": item["i"], "dispatch_granted": True, "terminal_class": "success", "complete": True,
            "output_valid": True, "failed": False, "status": 200}


def complete(ledger, item, number=1, forward=10, status="MISS", layer="", freeze=True):
    if freeze:
        ledger.freeze_request(item, forward_ns=forward, wall_ns=WALL)
    parsed = S.parse_complete_sse(stream(body(number)))
    headers = {"X-Cache-Status": status, "X-Cache-Layer": layer}
    ledger.validate_reuse(item, parsed, headers=headers)
    return ledger.complete_request(item, parsed, headers=headers, completed_ns=forward + 10, wall_ns=WALL,
                                   proxy_upstream_complete_ns=forward + 5, client_terminal=terminal(item))


def inputs():
    data = {"schema": "li31_next_finite_mock_inputs_v1", "seed": 20261030,
            "source_capture_questions": [{"id": "S" + str(i), "question": "source question " + str(i)} for i in range(1, 5)], "phases": {}}
    original = 0
    for phase, count in (("warmup", 6), ("formal", 32)):
        rows = []
        for i in range(1, count + 1):
            original += 1
            kind = "novel" if i <= count // 2 else "semantic_rewrite"
            intent = "novel-" + str(original) if kind == "novel" else "S" + str((i % 4) + 1)
            rows.append({"i": i, "at_ms": (i - 1) * 1000, "phase": phase, "kind": kind, "intent_id": intent,
                "prompt": phase + " prompt " + str(i), "original_trace_i": original, "original_max_tokens": 512,
                "warmup": phase == "warmup", "stream": True, "max_tokens": 64,
                "expected_l3_hit": kind == "semantic_rewrite", "expected_answer_id": "ans-" + intent,
                "label": "reuse_allowed" if kind == "semantic_rewrite" else "reuse_forbidden"})
        data["phases"][phase] = rows
    return data


def updated_history_fixture(*, old_expiration=10000):
    source, update, hit = row(), row("warmup"), row("formal")
    ledger = S.SourceLedger([source, update, hit])
    complete(ledger, source)
    original = point()
    original["payload"]["expires_at"] = old_expiration
    first = ledger.observe_points([original], read_start_ns=21, read_end_ns=22, wall_ns=WALL)
    complete(ledger, update, number=2, forward=30)
    newer = point(1, body(2))
    newer["payload"]["stored_at"] += 1
    second = ledger.observe_points([newer], read_start_ns=41, read_end_ns=42, wall_ns=WALL)
    return ledger, hit, first["version_ids"][0], second["version_ids"][0]


class SourceTests(unittest.TestCase):
    def test_frozen_inputs_and_composite_ids(self):
        raw = S.canonical(inputs())
        with mock.patch.object(Path, "read_bytes", return_value=raw):
            bundle = S.load_frozen_inputs("fixture.json", hashlib.sha256(raw).hexdigest(), run_id="unit")
        self.assertEqual(len(bundle["rows"]), 80)
        self.assertEqual(len({S.request_key(x) for x in bundle["rows"]}), 80)
        self.assertEqual(len(bundle["arms"]["A"]["source"]), 0)
        self.assertTrue(all(x["identity"]["original_trace_i"] is None for x in bundle["arms"]["C"]["source"]))
        for phase in ("warmup", "formal"):
            a = bundle["arms"]["A"][phase]
            c = bundle["arms"]["C"][phase]
            self.assertEqual([x["prompt"] for x in a], [x["prompt"] for x in c])

    def test_input_hash_and_freeze_changes_rejected(self):
        for mutation in (lambda d: d["phases"]["formal"].pop(), lambda d: d["phases"]["formal"][0].update(stream=False),
                         lambda d: d["phases"]["formal"][0].update(at_ms=1), lambda d: d["phases"]["formal"][0].update(original_trace_i=1)):
            value = inputs()
            mutation(value)
            raw = S.canonical(value)
            with self.subTest(mutation=mutation), mock.patch.object(Path, "read_bytes", return_value=raw):
                with self.assertRaises(S.SourceError):
                    S.load_frozen_inputs("fixture", hashlib.sha256(raw).hexdigest(), run_id="unit")
        with mock.patch.object(Path, "read_bytes", return_value=b"{}"), self.assertRaises(S.SourceError):
            S.load_frozen_inputs("fixture", "wrong", run_id="unit")

    def test_ans_label_mapping_preserves_labels_without_http_id_assumption(self):
        raw = S.canonical(inputs())
        with mock.patch.object(Path, "read_bytes", return_value=raw):
            bundle = S.load_frozen_inputs("fixture", hashlib.sha256(raw).hexdigest(), run_id="unit")
        result = S.derive_client_trace(bundle["arms"]["C"]["formal"])
        for original, derived, audit in zip(bundle["arms"]["C"]["formal"], result["rows"], result["audit_mapping"]):
            self.assertEqual(derived["expected_answer_id"], "")
            self.assertEqual(audit["original_row"], original)
            self.assertEqual(audit["original_expected_answer_id"], original["expected_answer_id"])
            self.assertEqual(derived["prompt"], original["prompt"])
        self.assertNotEqual(body()["id"], result["audit_mapping"][0]["original_expected_answer_id"])

    def test_config_exact_switch_and_materialization(self):
        a = {"cache": {"enabled": False, "l3": {"enabled": False, "stage1": {"index_refresh_ms": 3000}}},
             "refs": {name: "${" + name + "}" for name in ("NEXT_QDRANT_HTTP_HOSTPORT", "NEXT_EMBEDDING_HOSTPORT", "NEXT_RERANKER_HOSTPORT", "NEXT_MOCK_HOSTPORT", "NEXT_GATEWAY_HOSTPORT", "NEXT_COLLECTION")}, "secret": "unit-secret"}
        c = copy.deepcopy(a)
        c["cache"]["enabled"] = c["cache"]["l3"]["enabled"] = True
        replacements = {arm: {key: ("unit_" + arm if key == "NEXT_COLLECTION" else "127.0.0.1:49901") for key in a["refs"]} for arm in ("A", "C")}
        aa, cc = copy.deepcopy(a), copy.deepcopy(c)
        aa["refs"], cc["refs"] = replacements["A"], replacements["C"]
        result = S.validate_config_pair(a, c, aa, cc, replacements)
        self.assertTrue(result["valid"])
        self.assertNotIn("unit-secret", json.dumps(result))
        cc["cache"]["l3"]["stage1"]["index_refresh_ms"] = 30000
        with self.assertRaises(S.SourceError):
            S.validate_config_pair(a, c, aa, cc, replacements)

    def test_sse_full_reassembly_and_native_fullbody(self):
        parsed = S.parse_complete_sse(stream())
        self.assertEqual(parsed["body"], body())
        self.assertEqual(parsed["usage_unit"], "mock_output_work_unit")
        native = S.inspect_native_point(point(), wall_ns=WALL)
        self.assertEqual(native["body_sha256"], parsed["body_sha256"])
        self.assertEqual(S.parse_complete_sse(stream().replace(b"\n", b"\r\n"))["body"], body())
        # Public OpenAI replay shapes, not claimed historical Gateway wire.
        value = body()
        metadata = {k: v for k, v in value.items() if k not in ("object", "choices", "usage")}
        metadata["object"] = "chat.completion.chunk"
        full = dict(metadata, choices=[{"index": 0, "delta": value["choices"][0]["message"], "finish_reason": "stop"}])
        usage = dict(metadata, choices=[], usage=value["usage"])
        role = dict(metadata, choices=[{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}])
        for frames in ([dict(full, usage=value["usage"])], [full, usage], [role, full, usage]):
            raw = ("".join("data: " + json.dumps(frame) + "\n\n" for frame in frames) + "data: [DONE]\n\n").encode()
            self.assertEqual(S.parse_complete_sse(raw)["body"], value)

    def test_sse_missing_done_finish_usage_and_incomplete_body(self):
        raw = stream()
        variants = (raw.replace(b"data: [DONE]\n\n", b""), raw[:-1], raw.replace(b'"finish_reason": "stop"', b'"finish_reason": null'),
                    raw.replace(b'"usage"', b'"unused"'), raw + b"data: [DONE]\n\n", raw.replace(b'"content": "', b'"content": null, "bad": "', 1), b"\xff\n\n")
        for value in variants:
            with self.subTest(raw=value[:40]), self.assertRaises(S.SourceError):
                S.parse_complete_sse(value)

    def test_sse_conflicting_metadata_usage_and_late_content(self):
        raw = stream()
        for value in (raw.replace(b'"id": "chatcmpl-mock-1"', b'"id": "other"', 1),
                      raw.replace(b'"total_tokens": 5', b'"total_tokens": 6'),
                      raw.replace(b'"prompt_tokens": 2', b'"prompt_tokens": true'),
                      raw.replace(b'"index": 0', b'"index": 1', 1),
                      raw.replace(b'"finish_reason": null', b'"finish_reason": "stop"', 1),
                      raw.replace(b'"index": 0', b'"index": 0, "index": 0', 1),
                      raw.replace(b'"created": 1000', b'"created": NaN', 1)):
            with self.subTest(raw=value[:30]), self.assertRaises(S.SourceError):
                S.parse_complete_sse(value)

    def test_native_fields_vector_ttl_marker_and_value_rejected(self):
        mutations = [lambda p: p.update(id="ans-S1"), lambda p: p["payload"].update(profile_identity_version=None),
                     lambda p: p["payload"].update(expires_at=1), lambda p: p["payload"].update(stored_at=True),
                     lambda p: p["payload"].update(value="missing"), lambda p: p["payload"].update(storage_source_id="replica"),
                     lambda p: p["payload"].pop("extra_scope"), lambda p: p["vector"].pop(),
                     lambda p: p["vector"].__setitem__(0, float("inf")), lambda p: p["vector"].__setitem__(0, True),
                     lambda p: p["vector"].__setitem__(0, 10**1000)]
        for mutate in mutations:
            value = point()
            mutate(value)
            with self.subTest(mutation=mutate), self.assertRaises(S.SourceError):
                S.inspect_native_point(value, wall_ns=WALL)

    def test_two_step_completion_and_prior_visible_reuse(self):
        source, hit = row(), row("warmup")
        ledger = S.SourceLedger([source, hit])
        ledger.freeze_request(source, forward_ns=10, wall_ns=WALL)
        parsed = S.parse_complete_sse(stream())
        ledger.validate_reuse(source, parsed, headers={"X-Cache-Status": "MISS"})
        self.assertFalse(ledger.completed)
        with self.assertRaises(S.SourceError):
            ledger.observe_points([point()], read_start_ns=16, read_end_ns=17, wall_ns=WALL)
        complete(ledger, source, freeze=False)
        observation = ledger.observe_points([point()], read_start_ns=21, read_end_ns=22, wall_ns=WALL)
        ledger.freeze_request(hit, forward_ns=30, wall_ns=WALL)
        decision = ledger.validate_reuse(hit, parsed, headers={"X-Cache-Status": "HIT", "X-Cache-Layer": "L3"})
        self.assertEqual(decision["point_id"], point()["id"])
        self.assertEqual(decision["source_version_id"], observation["version_ids"][0])
        self.assertFalse(any(p == "raw polite input" for p in [point()["payload"]["question"]]))

    def test_source_client_terminal_must_be_real_and_correlated(self):
        source = row()
        ledger = S.SourceLedger([source])
        ledger.freeze_request(source, forward_ns=10, wall_ns=WALL)
        for change in ({"complete": False}, {"terminal_class": "http_200_incomplete"}, {"trace_index": 2}, {"output_valid": False}):
            invalid = dict(terminal(source), **change)
            with self.subTest(change=change), self.assertRaises(S.SourceError):
                ledger.complete_request(source, S.parse_complete_sse(stream()), headers={"X-Cache-Status": "MISS"},
                    completed_ns=20, proxy_upstream_complete_ns=15, wall_ns=WALL, client_terminal=invalid)
        self.assertFalse(ledger.completed)

    def test_current_future_or_post_cutoff_cannot_backfill_hit(self):
        source, hit = row(), row("formal")
        ledger = S.SourceLedger([source, hit])
        ledger.freeze_request(hit, forward_ns=10, wall_ns=WALL)
        parsed = S.parse_complete_sse(stream())
        with self.assertRaises(S.SourceError):
            ledger.validate_reuse(hit, parsed, headers={"X-Cache-Status": "HIT", "X-Cache-Layer": "L3"})
        complete(ledger, source, forward=20)
        ledger.observe_points([point()], read_start_ns=31, read_end_ns=32, wall_ns=WALL)
        with self.assertRaises(S.SourceError):
            ledger.validate_reuse(hit, parsed, headers={"X-Cache-Status": "HIT", "X-Cache-Layer": "L3"})

    def test_same_id_update_preserves_past_version_and_rejects_future_answer(self):
        source, old_hit, update = row(), row("formal"), row("warmup")
        ledger = S.SourceLedger([source, old_hit, update])
        complete(ledger, source)
        first = ledger.observe_points([point()], read_start_ns=21, read_end_ns=22, wall_ns=WALL)
        ledger.freeze_request(old_hit, forward_ns=25, wall_ns=WALL)
        complete(ledger, update, number=2, forward=30)
        changed = point(1, body(2))
        changed["payload"]["stored_at"] += 1
        second = ledger.observe_points([changed], read_start_ns=41, read_end_ns=42, wall_ns=WALL)
        self.assertNotEqual(first["version_ids"], second["version_ids"])
        self.assertEqual(len(ledger.versions), 2)
        headers = {"X-Cache-Status": "HIT", "X-Cache-Layer": "L3"}
        self.assertTrue(ledger.validate_reuse(old_hit, S.parse_complete_sse(stream(body(1))), headers=headers)["valid"])
        with self.assertRaises(S.SourceError):
            ledger.validate_reuse(old_hit, S.parse_complete_sse(stream(body(2))), headers=headers)

    def test_novel_cached_reuse_all_layers_and_positive_miss(self):
        source, novel, positive = row(), row("formal", intent="novel-1", kind="novel"), row("warmup")
        ledger = S.SourceLedger([source, novel, positive])
        complete(ledger, source)
        ledger.observe_points([point()], read_start_ns=21, read_end_ns=22, wall_ns=WALL)
        ledger.freeze_request(novel, forward_ns=30, wall_ns=WALL)
        for status, layer in (("HIT", "L1"), ("HIT", "L2"), ("HIT", "L3"), ("MERGED", "")):
            with self.subTest(status=status, layer=layer), self.assertRaises(S.SourceError):
                ledger.validate_reuse(novel, S.parse_complete_sse(stream()), headers={"X-Cache-Status": status, "X-Cache-Layer": layer})
        ledger.freeze_request(positive, forward_ns=40, wall_ns=WALL)
        self.assertFalse(ledger.validate_reuse(positive, S.parse_complete_sse(stream(body(2))), headers={"X-Cache-Status": "MISS"})["reused"])

    def test_wrong_intent_body_usage_id_and_expired_source_rejected(self):
        source, other, hit = row(), row("formal", intent="S2"), row("warmup")
        ledger = S.SourceLedger([source, other, hit])
        complete(ledger, source)
        ledger.observe_points([point()], read_start_ns=21, read_end_ns=22, wall_ns=WALL)
        ledger.freeze_request(other, forward_ns=30, wall_ns=WALL)
        ledger.freeze_request(hit, forward_ns=31, wall_ns=10001 * 10**9)
        headers = {"X-Cache-Status": "HIT", "X-Cache-Layer": "L3"}
        for item in (other, hit):
            with self.assertRaises(S.SourceError):
                ledger.validate_reuse(item, S.parse_complete_sse(stream()), headers=headers)

    def test_native_cap_missing_duplicate_and_incomplete_observation(self):
        source = row()
        ledger = S.SourceLedger([source])
        complete(ledger, source)
        ledger.observe_points([point()], read_start_ns=21, read_end_ns=22, wall_ns=WALL)
        variants = [([], None), ([point(), point()], None), ([point(i) for i in range(1, 44)], None), ([point()], "next")]
        for points, offset in variants:
            with self.subTest(count=len(points)), self.assertRaises(S.SourceError):
                ledger.observe_points(points, read_start_ns=30, read_end_ns=31, wall_ns=WALL, next_page_offset=offset)
        self.assertEqual(len(ledger.current), 1)
        self.assertEqual(len(ledger.versions), 1)

    def test_completed_prefix_must_precede_read_start(self):
        source = row()
        ledger = S.SourceLedger([source])
        complete(ledger, source)
        with self.assertRaises(S.SourceError):
            ledger.observe_points([point()], read_start_ns=19, read_end_ns=22, wall_ns=WALL)

    def test_initial_four_freeze_and_normal_writeback_no_seed_reset(self):
        sources = [row(index=i, intent="S" + str(i)) for i in range(1, 5)]
        learned = row("formal", intent="novel-1", kind="novel")
        ledger = S.SourceLedger(sources + [learned])
        points = []
        for i, source in enumerate(sources, 1):
            forward = i * 30
            complete(ledger, source, number=i, forward=forward)
            points.append(point(i))
            ledger.observe_points(points, read_start_ns=forward + 11, read_end_ns=forward + 12, wall_ns=WALL)
        schema = {key: {"data_type": "keyword", "points": 4} for key in S.KEYWORDS}
        freeze = ledger.freeze_initial_sources(schema, wall_ns=WALL)
        self.assertEqual(len(freeze["versions"]), 4)
        self.assertEqual(freeze["distribution"]["answer_text_utf8_bytes"]["count"], 4)
        complete(ledger, learned, number=5, forward=150)
        points.append(point(5))
        ledger.observe_points(points, read_start_ns=161, read_end_ns=162, wall_ns=WALL)
        self.assertEqual(len(ledger.current), 5)
        self.assertEqual(len(ledger.export()["versions"]), 5)
        with self.assertRaises(S.SourceError):
            ledger.observe_points(points[:4], read_start_ns=170, read_end_ns=171, wall_ns=WALL)

    def test_cache_off_and_source_capture_cannot_reuse(self):
        for item in (row(), row("warmup", arm="A")):
            ledger = S.SourceLedger([item])
            ledger.freeze_request(item, forward_ns=10, wall_ns=WALL)
            with self.assertRaises(S.SourceError):
                ledger.validate_reuse(item, S.parse_complete_sse(stream()), headers={"X-Cache-Status": "HIT", "X-Cache-Layer": "L1"})

    def test_documented_disabled_is_cache_off_not_direct_none(self):
        item = row("warmup", arm="A")
        ledger = S.SourceLedger([item])
        ledger.freeze_request(item, forward_ns=10, wall_ns=WALL)
        result = ledger.validate_reuse(item, S.parse_complete_sse(stream()), headers={"X-Cache-Status": "DISABLED"})
        self.assertFalse(result["reused"])
        for status in ("NONE", "MISS", "ERROR", None):
            with self.subTest(status=status), self.assertRaises(S.SourceError):
                ledger.validate_reuse(item, S.parse_complete_sse(stream()), headers={"X-Cache-Status": status})

    def test_usage_cannot_precede_completion_or_exceed_max64(self):
        value = body()
        value["usage"] = {"prompt_tokens": 2, "completion_tokens": 65, "total_tokens": 67}
        with self.assertRaises(S.SourceError):
            S.parse_complete_sse(stream(value))
        early = {"id": "chatcmpl-mock-1", "object": "chat.completion.chunk", "created": 1000, "model": "test-model-a",
                 "choices": [], "usage": body()["usage"]}
        with self.assertRaises(S.SourceError):
            S.parse_complete_sse(("data: " + json.dumps(early) + "\n\n").encode() + stream())

    def test_local_trace_index_and_client_run_can_repeat_across_phases(self):
        first, second = row("warmup", arm="A"), row("formal", arm="A")
        ledger = S.SourceLedger([first, second])
        for i, item in enumerate((first, second)):
            forward = 10 + i * 30
            ledger.freeze_request(item, forward_ns=forward, wall_ns=WALL)
            live = terminal(item)
            live["run_id"] = "same-overall-client-run"
            ledger.complete_request(item, S.parse_complete_sse(stream(body(i + 1))), headers={"X-Cache-Status": "DISABLED"},
                completed_ns=forward + 10, proxy_upstream_complete_ns=forward + 5, wall_ns=WALL, client_terminal=live)
        self.assertEqual(len(ledger.completed), 2)
        self.assertNotEqual(S.request_key(first), S.request_key(second))

    def test_historical_exact_version_remains_legal_after_same_id_update(self):
        ledger, hit, old_version, new_version = updated_history_fixture()
        frozen = ledger.freeze_request(hit, forward_ns=50, wall_ns=WALL)
        self.assertEqual(frozen["version_ids"], [new_version])
        self.assertEqual(set(frozen["historical_version_ids"]), {old_version, new_version})
        for status, layer in (("HIT", "L1"), ("HIT", "L2"), ("MERGED", "")):
            with self.subTest(status=status, layer=layer):
                result = ledger.validate_reuse(hit, S.parse_complete_sse(stream()),
                    headers={"X-Cache-Status": status, "X-Cache-Layer": layer})
                self.assertEqual(result["source_version_id"], old_version)
                self.assertEqual(result["source_kind"], "historical_exact")
                self.assertFalse(result["source_was_current_at_cutoff"])

    def test_expired_or_future_historical_version_cannot_backfill_exact(self):
        ledger, hit, old_version, new_version = updated_history_fixture(old_expiration=2001)
        frozen = ledger.freeze_request(hit, forward_ns=50, wall_ns=2002 * 10**9)
        self.assertNotIn(old_version, frozen["historical_version_ids"])
        with self.assertRaises(S.SourceError):
            ledger.validate_reuse(hit, S.parse_complete_sse(stream()), headers={"X-Cache-Status": "HIT", "X-Cache-Layer": "L1"})
        source, past = row(), row("formal")
        future = S.SourceLedger([source, past])
        future.freeze_request(past, forward_ns=5, wall_ns=WALL)
        complete(future, source)
        future.observe_points([point()], read_start_ns=21, read_end_ns=22, wall_ns=WALL)
        with self.assertRaises(S.SourceError):
            future.validate_reuse(past, S.parse_complete_sse(stream()), headers={"X-Cache-Status": "HIT", "X-Cache-Layer": "L2"})

    def test_true_l3_uses_current_native_version_not_historical_exact(self):
        ledger, hit, old_version, new_version = updated_history_fixture()
        ledger.freeze_request(hit, forward_ns=50, wall_ns=WALL)
        headers = {"X-Cache-Status": "HIT", "X-Cache-Layer": "L3"}
        with self.assertRaises(S.SourceError):
            ledger.validate_reuse(hit, S.parse_complete_sse(stream()), headers=headers)
        result = ledger.validate_reuse(hit, S.parse_complete_sse(stream(body(2))), headers=headers)
        self.assertEqual(result["source_version_id"], new_version)
        self.assertEqual(result["source_kind"], "current_native")
        self.assertTrue(result["source_was_current_at_cutoff"])


if __name__ == "__main__":
    unittest.main()
