"""Closed tiny fixtures only; no service, driver or native workload activation."""
import copy
from pathlib import Path
import tempfile
import unittest

from test_miss_diagnostic import fixture_closed_scalar_pair, write_fixture_jsonl
import miss_diag_verify as captured_v1
import miss_diag_verify_v3 as offline_v3


def empty_snapshot(snapshot):
    result = copy.deepcopy(snapshot)
    for section in ('admission', 'embedding', 'vector', 'rerank'):
        for key, value in result[section].items():
            result[section][key] = '' if isinstance(value, str) else None
    return result


class OfflineV3(unittest.TestCase):
    def test_joined_hit_l3_missing_slot_keeps_original_any_facts_gate(self):
        for mutation in ('empty', 'absent', 'invalid_version'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path, logs = fixture_closed_scalar_pair(root)
                self.assertEqual((logs[1]['cache_status'], logs[1]['cache_layer']), ('HIT', 'L3'))
                snapshot = empty_snapshot(logs[1]['semantic_observation'])
                if mutation == 'absent': snapshot = None
                elif mutation == 'invalid_version': snapshot['v'] = 2
                logs[1].update(semantic_reason='missing_slot', semantic_observation=snapshot)
                write_fixture_jsonl(path, logs)
                before = captured_v1.verify_pair(root, expected=2)
                after = offline_v3.verify_pair(root, expected=2)
                self.assertFalse(before['passed'])
                self.assertFalse(after['passed'])
                if mutation == 'empty':
                    self.assertIn('scalar_schema:semantic_observation:no_observed_facts_on_known_semantic_path', after['issues'])
                self.assertFalse(after['arms']['l3']['rows'][1]['empty_missing_slot_snapshot_allowed'])
                self.assertEqual(before['issues'], after['issues'])

    def test_only_valid_empty_missing_slot_gets_narrow_exception(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path, logs = fixture_closed_scalar_pair(root)
            logs[0].update(semantic_reason='missing_slot', semantic_observation=empty_snapshot(logs[0]['semantic_observation']))
            write_fixture_jsonl(path, logs)
            before = captured_v1.verify_pair(root, expected=2)
            after = offline_v3.verify_pair(root, expected=2)
            self.assertFalse(before['passed'])
            self.assertTrue(after['passed'], after['issues'])
            row = after['arms']['l3']['rows'][0]
            self.assertTrue(row['empty_missing_slot_snapshot_allowed'])
            self.assertEqual(row['semantic_observation']['v'], 1)
            for section in ('admission', 'embedding', 'vector', 'rerank'):
                for value in row['semantic_observation'][section].values():
                    self.assertTrue(value is None or value == '')
            fields = after['arms']['l3']['coverage']['fields']
            for name in ('semantic.admission.site', 'semantic.admission.wait_ns', 'semantic.embedding.rpc_started'):
                self.assertGreaterEqual(fields[name]['eligible_unknown'], 1)
            self.assertEqual(after['scalar_schema'], captured_v1.SCALAR_SCHEMA)

    def test_missing_snapshot_and_invalid_v1_still_fail(self):
        for mutation in ('absent', 'version', 'bad_duration', 'bad_enum'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path, logs = fixture_closed_scalar_pair(root)
                snapshot = empty_snapshot(logs[0]['semantic_observation'])
                if mutation == 'absent': snapshot = None
                elif mutation == 'version': snapshot['v'] = 2
                elif mutation == 'bad_duration': snapshot['embedding']['caller_ns'] = False
                else: snapshot['embedding']['mode'] = 'unrecognized'
                logs[0].update(semantic_reason='missing_slot', semantic_observation=snapshot)
                write_fixture_jsonl(path, logs)
                result = offline_v3.verify_pair(root, expected=2)
                self.assertFalse(result['passed'])
                self.assertFalse(result['arms']['l3']['rows'][0]['empty_missing_slot_snapshot_allowed'])

    def test_hit_low_margin_admission_and_whole_arm_gates_remain(self):
        for reason in ('HIT', 'low_margin', 'admission_rejected', 'stage2_admission_rejected', 'whole_arm'):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path, logs = fixture_closed_scalar_pair(root)
                index = 1 if reason == 'HIT' else 0
                logs[index]['semantic_observation'] = empty_snapshot(logs[index]['semantic_observation'])
                logs[index]['semantic_reason'] = 'missing_slot' if reason == 'whole_arm' else reason
                if reason == 'whole_arm':
                    logs[1].update(cache_status='MISS', cache_layer='', semantic_reason='missing_slot',
                                   semantic_observation=empty_snapshot(logs[1]['semantic_observation']))
                write_fixture_jsonl(path, logs)
                result = offline_v3.verify_pair(root, expected=2)
                self.assertFalse(result['passed'])
                if reason == 'whole_arm': self.assertIn('semantic_observer_snapshots_have_no_observed_facts', result['issues'])
                else: self.assertIn('scalar_schema:semantic_observation:no_observed_facts_on_known_semantic_path', result['issues'])

    def test_worker_constraints_and_request_id_chain_remain(self):
        for mutation in ('worker', 'join'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path, logs = fixture_closed_scalar_pair(root)
                if mutation == 'worker':
                    logs[0]['semantic_observation']['embedding'].update(mode='speculative', rpc_started=False, rpc_done=False)
                else: logs[0]['request_id'] = 'unjoined-id'
                write_fixture_jsonl(path, logs)
                result = offline_v3.verify_pair(root, expected=2)
                self.assertFalse(result['passed'])

    def test_other_reasons_keep_v1_verdict_without_new_exception(self):
        for reason in ('slot_conflict', 'no_key', 'unrecognized_private_entry'):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path, logs = fixture_closed_scalar_pair(root)
                logs[0].update(semantic_reason=reason, semantic_observation=empty_snapshot(logs[0]['semantic_observation']))
                write_fixture_jsonl(path, logs)
                before = captured_v1.verify_pair(root, expected=2)
                after = offline_v3.verify_pair(root, expected=2)
                self.assertEqual(before['passed'], after['passed'])
                self.assertEqual(before['issues'], after['issues'])
                self.assertFalse(after['arms']['l3']['rows'][0]['empty_missing_slot_snapshot_allowed'])


if __name__ == '__main__':
    unittest.main()
