"""Offline semantic preservation and start-wrapper tests; no runtime launch."""
import copy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

sys.dont_write_bytecode = True
import prepare_margin_diagnostic as diagnostic


class PreparationTests(unittest.TestCase):
    def test_model_only_projection_preserves_full_values_and_types(self):
        original = {"session_id": "REPEAT-01", "unknown_outer": [True, 1, 1.0, None], "payload": {
            "model": diagnostic.MODEL, "messages": [{"role": "user", "content": "100 ms，不是200 ms；保留否定。"}],
            "temperature": 0, "max_tokens": 128, "stream": True,
            "extra_unknown": {"integer": 9007199254740993, "float": 1.0, "null": None}}}
        with tempfile.TemporaryDirectory(prefix="margin-prepare-test-", dir=diagnostic.HERE) as name:
            folder = Path(name).resolve()
            self.assertTrue(folder.is_relative_to(diagnostic.HERE.resolve()))
            source, target = folder / "source.jsonl", folder / "derived.jsonl"
            source.write_text(json.dumps(original, ensure_ascii=False) + "\n", encoding="utf-8")
            frozen = source.read_bytes()
            proof = diagnostic.projection(source, target)
            value = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(value["payload"].pop("model"), diagnostic.ALIAS)
            expected = copy.deepcopy(original)
            expected["payload"].pop("model")
            self.assertTrue(diagnostic.strict_equal(value, expected))
            self.assertEqual(source.read_bytes(), frozen)
            self.assertTrue(proof["per_row_full_json_values_and_types_except_model_equal"])
            self.assertFalse(diagnostic.strict_equal(True, 1))
            self.assertFalse(diagnostic.strict_equal(1, 1.0))
            self.assertFalse(diagnostic.strict_equal([1, 2], [2, 1]))

    def test_unexpected_source_model_fails_closed(self):
        with tempfile.TemporaryDirectory(prefix="margin-prepare-test-", dir=diagnostic.HERE) as name:
            folder = Path(name).resolve()
            self.assertTrue(folder.is_relative_to(diagnostic.HERE.resolve()))
            source, target = folder / "source.jsonl", folder / "derived.jsonl"
            source.write_text('{"payload":{"model":"different"}}\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                diagnostic.projection(source, target)

    def test_config_projection_keeps_safety_and_backend_model(self):
        config = {"models": [{"name": diagnostic.MODEL, "backend_model": diagnostic.MODEL}],
                  "auth": {"key_tenants": {"secret-unit-key": "short5050"}},
                  "logging": {"level": "warn", "access_log": False}, "metrics": {"enabled": False},
                  "cache": {"l3": {"enabled": True, "mode": "enforce", "score": {"threshold": .92, "margin": .08},
                      "max_concurrent_queries": 16, "vector_store": {"search_concurrency": 16}, "sync_budget_ms": 100,
                      "canonical_rerank_order": False, "coalesce_profiles": False}}}
        frozen = copy.deepcopy(config)
        projected, changes = diagnostic.config_projection(config)
        self.assertTrue(diagnostic.strict_equal(config, frozen))
        self.assertTrue(diagnostic.strict_equal(projected["cache"], frozen["cache"]))
        self.assertEqual(projected["models"][0]["backend_model"], diagnostic.MODEL)
        self.assertEqual(projected["auth"]["key_tenants"]["secret-unit-key"], "test-short5050")
        self.assertNotIn("secret-unit-key", json.dumps(changes))
        self.assertTrue(projected["metrics"]["latency_phases"]["enabled"])
        self.assertFalse(projected["metrics"]["enabled"])

    def test_start_wrapper_corrects_only_mock_model_and_gateway_env(self):
        class Arm:
            def __init__(self):
                self.env, self.calls, self.writes = {}, [], []

            def start(self, role, command):
                self.calls.append((role, list(command), dict(self.env)))
                return object()

            def write(self, name, value):
                self.writes.append((name, value))

        runner = SimpleNamespace(Arm=Arm)
        manifest = dict(diagnostic_model_alias=diagnostic.ALIAS, mock_model_name=diagnostic.MODEL,
                        original_input_sha256="original", inputs_sha256="derived")
        bound, _, _ = diagnostic.bind_diagnostic_modules(None, lambda *unused: (runner, None, None), None, manifest)
        arm = Arm()
        arm.start("mock-1", ["mock.exe", "-model-name", diagnostic.ALIAS])
        arm.start("gateway", ["gateway.exe", "-config", "diagnostic.json"])
        arm.start("aiperf", ["aiperf.exe", "--model", diagnostic.ALIAS])
        self.assertEqual(bound.MODEL, diagnostic.ALIAS)
        self.assertEqual(arm.calls[0][1][-1], diagnostic.MODEL)
        self.assertEqual(arm.calls[1][2], diagnostic.GATEWAY_ENV)
        self.assertEqual(arm.calls[0][2], {})
        self.assertEqual(arm.calls[2][2], {})
        self.assertEqual(arm.calls[2][1][-1], diagnostic.ALIAS)
        self.assertEqual(arm.env, {})
        with self.assertRaises(ValueError):
            arm.start("mock-1", ["mock.exe", "-model-name", "unexpected"])

    def test_run_without_explicit_execute_never_loads_runtime(self):
        with mock.patch.object(diagnostic, "module_v2", side_effect=AssertionError("runtime must remain untouched")):
            with self.assertRaises(ValueError):
                diagnostic.run(SimpleNamespace(execute=False))


if __name__ == "__main__":
    unittest.main(verbosity=2)
