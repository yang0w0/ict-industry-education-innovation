"""Offline adversarial fixtures: zero HTTP, zero services, zero native pressure."""
from pathlib import Path
import ast
import copy
import inspect
import unittest
from unittest.mock import patch

import standalone_gateway_probe as probe
import wrapper_verifier as wrapper
import veto_scalar_gate as scalar
import acquire_timeout_diag_verify_v4 as original_scalar


def snapshot(mode='mixed_veto'):
    observed = scalar.observed
    result = {'v': 1, 'admission': {'site': '', 'subgate': '', 'wait_ns': None, 'remaining_ns': None}}
    for name in observed.DEPENDENCIES:
        result[name] = {'mode': '', 'status': '', 'gate': '',
                        **{key: None for key in (*observed.DURATION_FIELDS, *observed.RPC_FIELDS)}}
    for name in observed.SELECTED_OBJECTS:
        result[name] = None
    result['rerank']['mode'] = mode
    return result


class Standalone(unittest.TestCase):
    def test_only_one_gateway_and_original_windows_gates_retained(self):
        self.assertEqual(probe.c.LEVELS, (64,))
        self.assertEqual(probe.c.roles(64), ('gateway',))
        self.assertEqual(probe.c.tier(64), {'C': 64, 'workers': 8, 'record_processors': 4,
                                          'cap': 6000, 'duration': 60, 'grace': 120})
        self.assertEqual((probe.c.CHARGE, probe.c.HOLD, probe.c.ARM_PREDICTION),
                         (250, 14640, 450 * 1024**2))
        self.assertNotEqual(probe.ROOT, probe.sealed.ROOT)
        with self.assertRaises(ValueError):
            probe.c.tier(32)
        with self.assertRaises(ValueError):
            probe.c.paths(probe.sealed.ROOT, 64)
        source = probe.adapted_source()
        self.assertEqual(source.count("'expected_windows':1"), 2)
        self.assertIn("'performance_valid':False", source)
        self.assertEqual(probe.runner_source(64).count('_NATIVE_START_HEADROOM(root, out / "native-start-headroom.json")'), 1)
        self.assertIn("sample['available_memory_bytes'] < LIMITS['memory_floor_bytes'] + LIMITS['next_action_memory_reserve_bytes']", probe.runner_source(64))
        for name in ('processor_links', 'validate_cli', 'preflight'):
            def body(text):
                node = next(x for x in ast.parse(text).body if isinstance(x, ast.FunctionDef) and x.name == name)
                return ast.dump(node)
            self.assertEqual(body(probe.sealed.adapted_source()), body(source))
        self.assertFalse(probe.headroom_value(probe.HEADROOM - 1)['admitted'])
        self.assertTrue(probe.headroom_value(probe.HEADROOM)['admitted'])

    def test_real_native_CLI_and_changed_workers_or_duration_rejected(self):
        c = probe.c
        argv = c.timed_command({'endpoint': 'http://127.0.0.1:1/v1/chat/completions', 'api_key': 'offline'},
                               probe.ROOT / 'preview', probe.sealed.ROOT / 'data/c064/requests.jsonl', 6000, 64, 8)
        self.assertTrue(c.validate_cli(argv, 64)['passed'])
        for flag, value in (('--workers-max', '16'), ('--benchmark-duration', '59'), ('--concurrency', '32')):
            changed = argv.copy()
            changed[changed.index(flag) + 1] = value
            with self.assertRaisesRegex(RuntimeError, 'CLI drift'):
                c.validate_cli(changed, 64)

    def test_veto_exact_unknown_shape_only_rerank(self):
        self.assertNotIn('mixed_veto', original_scalar.MODES)
        for mode in scalar.VETO_MODES:
            clean, issues = scalar.observed.validate_semantic(snapshot(mode))
            self.assertEqual(issues, [])
            self.assertIsNone(clean['rerank']['rpc_started'])
        invalid = []
        for field, value in (('caller_ns', 0), ('work_ns', 1), ('rpc_started', False), ('rpc_done', False),
                             ('status', 'ok'), ('gate', 'model')):
            value_snapshot = snapshot()
            value_snapshot['rerank'][field] = value
            invalid.append(value_snapshot)
        value_snapshot = snapshot()
        value_snapshot['rerank_pool'] = {'used': 0, 'limit': 4, 'continuations': 0}
        invalid.append(value_snapshot)
        value_snapshot = snapshot()
        value_snapshot['embedding']['mode'] = 'mixed_veto'
        invalid.append(value_snapshot)
        for value_snapshot in invalid:
            self.assertTrue(scalar.observed.validate_semantic(value_snapshot)[1])
        self.assertTrue(original_scalar.validate_semantic(snapshot())[1])

    def test_whole_verifier_cloned_import_only_and_missing_terminal_fails(self):
        expected = inspect.getsource(wrapper.sealed.prior.gateway_observations).replace(
            'import acquire_timeout_diag_verify_v4 as observed', 'from veto_scalar_gate import observed')
        actual = wrapper.GATE.prior.gateway_observations
        self.assertIsNot(actual, wrapper.sealed.prior.gateway_observations)
        self.assertEqual(actual.__code__.co_names, compile(expected, '<fixture>', 'exec').co_consts[0].co_names)
        for args in ({'concurrency': 32}, {'arm': 'baseline'}, {'cap': 5999}):
            with self.assertRaises(ValueError):
                wrapper.verify(probe.ROOT / 'missing', probe.sealed.ROOT / 'data/c064/labels.jsonl', **args)
        with patch.object(wrapper.GATE.phase_gate, 'verify', return_value={'passed': False, 'failures': ['missing terminal fixture']}):
            result = wrapper.verify(probe.ROOT / 'missing', probe.sealed.ROOT / 'data/c064/labels.jsonl')
        self.assertFalse(result['passed'])
        self.assertFalse(result['performance_valid'])
        self.assertIn('native phase LogRecord', result['issues'][0])

    def test_zero_mode_is_stop_positive_is_coverage_only(self):
        empty = wrapper.mechanism_coverage({'gateway_scalar_observations': {'scalar_records': []}})
        self.assertFalse(empty['coverage_established'])
        result = {'gateway_scalar_observations': {'scalar_records': [
            {'semantic_observation': snapshot('mixed_veto')}, {'semantic_observation': snapshot('shortlist_veto')}]}}
        coverage = wrapper.mechanism_coverage(result)
        self.assertEqual(coverage['foreground_veto_count'], 2)
        self.assertTrue(coverage['coverage_established'])
        self.assertFalse(coverage['causal_latency_benefit_established'])
        self.assertIsNone(coverage['background_RPC_started_or_completed'])
        ordinary = {'passed': True, 'issues': [], 'issued_count': 1,
                    'gateway_scalar_observations': {'scalar_records': [{'semantic_observation': snapshot('')}]}}
        with patch.object(wrapper.GATE, 'verify', return_value=ordinary), patch.object(Path, 'read_text', return_value='{}'):
            negative = wrapper.verify(probe.ROOT / 'missing', Path('unused'))
        self.assertTrue(negative['passed'])
        self.assertTrue(negative['inherited_capture_integrity_passed'])
        self.assertFalse(negative['mechanism_success'])
        self.assertTrue(negative['mechanism_stopped'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
