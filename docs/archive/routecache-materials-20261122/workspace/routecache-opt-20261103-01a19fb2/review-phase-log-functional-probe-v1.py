"""Independent offline review only. Never invokes preflight, services or native load."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import phase_log_functional_probe_v1 as p
import test_phase_log_functional_probe_v1 as owner_tests


class IndependentProbe(unittest.TestCase):
    def test_frozen_sources_cli_and_actual_exact8(self):
        common = p.verify_common()
        protocol, _ = p.verify_frozen(p.ROOT)
        self.assertEqual(p.sha(p.COMMON), '80dc08b0bbe59dff0ad13a37130d4b87de1fd3833e53aeaab4e3a18b956890f3')
        self.assertEqual(p.sha(p.ROOT/'protocol.json'), '80b68a5b622d95933592a7e049d50040ddec1cd6b1c6759e30e5657e8f1b0105')
        expected, prefix = p.prefix_bytes()
        self.assertEqual((prefix['NEW'], prefix['REPEAT']), (4, 4))
        for name, content in zip(('requests.jsonl', 'labels.jsonl'), expected):
            self.assertEqual((p.ROOT/name).read_bytes(), content)
        cli = p.validate_cli(protocol['native_cli'])
        self.assertEqual((cli['phase']['requests'], cli['phase']['concurrency'], cli['workers'], cli['record_processors']), (8, 2, 2, 4))
        self.assertNotIn('--benchmark-duration', protocol['native_cli'])
        self.assertEqual((protocol['capacity'], protocol['acquire_timeout_ms'], protocol['pure_load_charge_seconds']), (1024, 2, 250))
        self.assertEqual(protocol['candidate']['diagnostic_binary']['sha256'], 'c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e')
        self.assertFalse(protocol['score_eligible']); self.assertFalse(protocol['formal_acceptance'])
        self.assertEqual((common['arm_prediction_bytes'], common['protected_hold_seconds']), (450*1024**2, 14640))

    def verify_chain(self, failure=None):
        calls=[]
        def phase(*args, **kwargs):
            calls.append('closed_PID_then_phase')
            self.assertEqual(kwargs, {'cap':8, 'duration':None})
            return {'passed':failure!='phase', 'parent_closure':{}, 'source_artifact_sha256':{}}
        def strict(*args, **kwargs):
            calls.append('strict_whole_SSE')
            self.assertEqual(args[1:], ('l3', 8))
            return {'passed':failure!='strict'}
        def marker(directory, expected, **kwargs):
            calls.append('marker_whole8')
            self.assertEqual(expected, {f'u{i}':i+1 for i in range(8)})
            self.assertEqual(kwargs, {'expected_count':8})
            return {'passed':failure!='marker'}
        def ownership(*args):
            calls.append('processor_ownership')
            if failure=='ownership': raise RuntimeError('ownership rejected')
            return {'passed':True}
        modules={
            'independent_verify':types.SimpleNamespace(verify=strict),
            'matrix_timed_verify_v2':types.SimpleNamespace(rows=lambda _:iter([
                {'metadata':{'x_request_id':f'u{i}'}, 'start_perf_ns':i+1} for i in range(8)])),
            'native_phase_log_gate_v1':types.SimpleNamespace(verify=phase),
            'record_end_observation_gate_v2':types.SimpleNamespace(verify=marker),
        }
        with patch.dict(sys.modules, modules), patch.object(p, 'write_new'), \
             patch.object(p.parent_gate, 'bind_parent_closure_to_gate', side_effect=lambda *_:calls.append('bind_parent_registry_bytes')), \
             patch.object(p, 'controller', return_value=types.SimpleNamespace(processor_links=ownership)):
            if failure:
                with self.assertRaises(RuntimeError):p.verify_closed(p.ROOT/'batches'/p.CASE, p.ROOT)
            else:p.verify_closed(p.ROOT/'batches'/p.CASE, p.ROOT)
        return calls

    def test_parent_phase_precedes_whole_SSE_marker_and_processor(self):
        self.assertEqual(self.verify_chain(), ['closed_PID_then_phase','strict_whole_SSE','marker_whole8','bind_parent_registry_bytes','processor_ownership'])

    def test_failed_phase_never_runs_strict_or_marker(self):
        self.assertEqual(self.verify_chain('phase'), ['closed_PID_then_phase'])

    def test_failed_whole_SSE_never_runs_marker(self):
        self.assertEqual(self.verify_chain('strict'), ['closed_PID_then_phase','strict_whole_SSE'])

    def test_failed_marker_never_binds_parent_or_processor(self):
        self.assertEqual(self.verify_chain('marker'), ['closed_PID_then_phase','strict_whole_SSE','marker_whole8'])

    def test_processor_failure_remains_fatal(self):
        self.assertEqual(self.verify_chain('ownership')[-1], 'processor_ownership')


def run():
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(IndependentProbe)
    for name in ('test_one_gateway_arm_charge_once_success_is_functional_only',
                 'test_native_failure_closes_only_owned_stack_and_retains_failure',
                 'test_phase_or_SSE_gate_failure_not_promoted_charge_retained',
                 'test_consumed_root_refused_before_preflight_or_charge'):
        suite.addTest(owner_tests.FunctionalPhaseProbe(name))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful(): raise SystemExit(1)
    protocol=p.read(p.ROOT/'protocol.json'); common=p.read(p.COMMON)
    receipt={
        'accepted':True, 'scope':'offline_controller_review_of_single_native8_C2_gateway_functional_probe_only',
        'at_utc':p.utc(), 'protocol_sha256':p.sha(p.ROOT/'protocol.json'),
        'common_source_plan_sha256':p.sha(p.COMMON),
        'source_sha256':p.sha(Path(p.__file__)), 'review_script_sha256':p.sha(Path(__file__)),
        'reviewed_source_sha256':{name:common['script_sha256'][name] for name in (
            'phase_log_functional_probe_v1.py','test_phase_log_functional_probe_v1.py',
            'matrix_timed_controller_v4.py','matrix_timed_verify_v4.py','native_phase_log_gate_v1.py')},
        'verified_source_bindings':{'scripts':len(common['script_sha256']),'native':len(common['native_source_sha256'])},
        'input_sha256':p.sha(p.ROOT/'requests.jsonl'), 'labels_sha256':p.sha(p.ROOT/'labels.jsonl'),
        'checks_passed':result.testsRun, 'real_native_CLI_parser_passed':True,
        'predeclared_population':{'requests':8,'NEW':4,'REPEAT':4,'client_concurrency':2,'workers':2,'record_processors':4,'Gateway_capacity':1024},
        'control_flow':'one Gateway arm;250s charge before setup; source and config checks; native closed PID witness before phase; strict full8 SSE/ID/provenance; exact UUID/start marker; parent registry byte binding; processor ownership; final resource checks; owned cleanup in finally',
        'resource_prediction_bytes':450*1024**2, 'charge_seconds':250, 'protected_formal_hold_seconds':14640,
        'runtime_sha256':protocol['candidate']['diagnostic_binary']['sha256'],
        'actual_preflight_or_load_executed':False, 'ledger_changed':False,
        'real_probe_qualified':False, 'performance_or_formal_qualified':False,
        'remaining_gate':'Root must pass fresh resource admission and independently verify the one actual native8 closed capture; read-marker scope is not full HTTP-return timing.',
        'fixtures_closed':True,
    }
    p.write_new(p.ROOT/'controller-review.json', receipt)
    print(json.dumps({'accepted':True,'review_sha256':p.sha(p.ROOT/'controller-review.json'),'checks_passed':result.testsRun}))


if __name__=='__main__':run()
