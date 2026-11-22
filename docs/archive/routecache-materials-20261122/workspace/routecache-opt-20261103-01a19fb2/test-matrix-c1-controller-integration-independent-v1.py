"""Independent C1 controller ordering/failure fixtures; no native/service/preflight/ledger."""
import contextlib
import json
from pathlib import Path
import shutil
import tempfile
import types
import unittest
from unittest.mock import patch

import matrix_timed_controller_v1 as c


class NativeFormat(unittest.TestCase):
    def test_actual_native_models_and_notice_formatter(self):
        from aiperf.common.models.credit_models import CreditPhaseStats
        from aiperf.timing.phase.runner import PhaseRunner
        import matrix_timed_verify_v1 as v
        stats = CreditPhaseStats(phase='profiling',phase_kind='profiling',phase_index=0,profiling_index=0,
            total_expected_requests=600,expected_duration_sec=60,expected_grace_period_sec=120,
            start_ns=100,requests_end_ns=60_100_000_100,sent_end_ns=60_000_000_100,
            requests_sent=3,requests_completed=3,sent_sessions=3,completed_sessions=3,
            final_requests_sent=3,final_requests_completed=3,final_requests_cancelled=0,
            final_request_errors=0,final_sent_sessions=3,final_completed_sessions=3,
            final_cancelled_sessions=0,timeout_triggered=True)
        lines = [PhaseRunner._format_phase_started(None,stats),
                 PhaseRunner._format_phase_sending_complete(None,stats),
                 PhaseRunner._format_phase_complete(None,stats)]
        self.assertIn('phase_index=0',lines[0])
        self.assertIn('profiling_index=0',lines[0])
        self.assertIn('sessions:',lines[1])
        self.assertIn('timeout_triggered=True',lines[1])
        result = v.notices('\n'.join(lines),600)
        self.assertEqual((result['issued'],result['completed_including_errors']),(3,3))
        self.assertEqual(result['duration_seconds'],60)
        self.assertEqual(result['elapsed_seconds_including_drain'],60.1)
        with self.assertRaises(ValueError):
            v.notices('\n'.join(lines).replace('in_flight=0','in_flight=1'),600)
        self.assertIsNone(v.native_count({},'error_request_count',optional=True))


class Integration(unittest.TestCase):
    def setUp(self):
        self.parent = c.BASE / 'matrix-c1-independent-fixtures'
        self.parent.mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix='flow-', dir=self.parent)).resolve()
        self.addCleanup(self.cleanup)
        self.data = self.root / 'data'
        self.data.mkdir()
        (self.data / 'requests.jsonl').write_text('{}\n')
        (self.data / 'labels.jsonl').write_text('{}\n')
        (self.root / 'protocol-c001.json').write_text('{}\n')
        self.events = []
        self.charge = 32762
        self.fail_gate = None
        self.stacks = []
        test = self

        def event(**row):
            self.events.append(('event', row))
            if row['event'] == 'LOAD_CHARGED_BEFORE_ACTIVATION':
                self.charge += row['charged_seconds']

        class Stack:
            def __init__(self, root, capacity, base_name):
                self.base = root / base_name
                self.base.mkdir()
                self.capacity = capacity
                self.index = len(test.stacks)
                self.closed = False
                test.stacks.append(self)
                test.events.append(('new_stack', self.index, capacity, base_name))
            def start_dependencies(self):
                test.events.append(('dependencies', self.index))

        def close(stack, role):
            self.events.append(('close', stack.index, role))
            stack.closed = True

        def mark(name, *args):
            self.events.append((name, *args))
            if self.fail_gate == name:
                raise RuntimeError('forced independent gate failure: ' + name)

        def run_arm(stack, root, role, inputs, state, pilot):
            self.assertTrue(pilot)
            self.assertEqual(stack.capacity, 1024)
            if stack.index:
                self.assertTrue(self.stacks[stack.index - 1].closed)
            self.events.append(('run', stack.index, role, str(inputs)))
            batch = root / 'batches' / ('c001-' + role)
            batch.mkdir(parents=True)
            state['case'] = batch.name

        self.graph = types.SimpleNamespace(
            Stack=Stack,
            bench=types.SimpleNamespace(dispatch_guard=lambda _: contextlib.nullcontext(), event=event,
                charged=lambda:self.charge, live_arm_admission=lambda *a:mark('live_resource', *map(str,a)),
                final_resources=lambda *a:mark('final_resource', *map(str,a))),
            acquire=types.SimpleNamespace(close_role_stack=close,
                verify_actual_config=lambda *a:mark('config', *map(str,a)) or {'passed':True},
                final_role_resources=lambda *a:mark('deps_resource', *map(str,a))))
        self.runner = types.SimpleNamespace(run_arm=run_arm)
        def frozen(root):
            mark('source')
            return {}, self.graph
        def strict(*args, **kwargs):
            mark('strict', str(args[0]))
            return {'passed':True,'issued_count':1,'expected_UUID_start':{'uuid':1},
                    'performance_passed':False,'strict_result':{'performance_passed':False}}
        def closure(batch):
            mark('parent_closed', str(batch))
            return {'passed':True}
        def marker(*args, **kwargs):
            mark('marker', str(args[0]))
            return {'passed':True}
        def processors(*args):
            mark('processor_links', str(args[0]))
            return {'passed':True}
        replacements = [
            patch.object(c,'paths',return_value=(self.root,self.data,self.root/'protocol-c001.json')),
            patch.object(c,'graph',return_value=self.graph),
            patch.object(c,'verify_frozen',side_effect=frozen),
            patch.object(c,'preflight',side_effect=lambda *a:mark('preflight',len(a))),
            patch.object(c,'local_runner',return_value=self.runner),
            patch.object(c,'seal',side_effect=lambda batch:mark('seal',str(batch))),
            patch('matrix_timed_verify_v1.verify',side_effect=strict),
            patch.object(c.parent_gate,'native_parent_closure',side_effect=closure),
            patch.object(c.parent_gate,'bind_parent_closure_to_gate',side_effect=lambda *a:mark('bind_registry')),
            patch('record_end_observation_gate_v2.verify',side_effect=marker),
            patch.object(c,'processor_links',side_effect=processors),
        ]
        for item in replacements:
            item.start()
            self.addCleanup(item.stop)

    def cleanup(self):
        from archive_replace import reject_reparse
        root, parent = self.root.resolve(), self.parent.resolve()
        if root == parent or parent not in root.parents or not parent.is_relative_to(c.BASE.resolve()):
            raise RuntimeError('Unsafe independent fixture cleanup')
        reject_reparse(root)
        shutil.rmtree(root)

    def test_serial_fresh_states_all_gates_and_performance_failure_keeps_both_arms(self):
        result = c.execute(self.root)
        self.assertEqual((result['state'],result['completed_windows'],result['formal_acceptance']),('complete',2,False))
        self.assertEqual([x[2] for x in self.events if x[0]=='run'],['direct','gateway'])
        self.assertEqual(len({id(x) for x in self.stacks}),2)
        self.assertTrue(all(x.closed for x in self.stacks))
        charges = [x[1] for x in self.events if x[0]=='event' and x[1]['event']=='LOAD_CHARGED_BEFORE_ACTIVATION']
        self.assertEqual([x['charged_seconds'] for x in charges],[250,250])
        self.assertEqual([x['charged_total_seconds'] for x in charges],[33012,33262])
        self.assertEqual([x[1] for x in self.events if x[0]=='new_stack'],[0,1])
        self.assertEqual([x[3] for x in self.events if x[0]=='new_stack'],['nc','nt'])
        for role in ('direct','gateway'):
            p = self.root / 'batches' / ('c001-' + role)
            self.assertTrue((p/'matrix-integrity-verification.json').is_file())
            self.assertTrue((p/'native-observer-parent-closure.json').is_file())
            self.assertTrue((p/'record-end-observation-verification.json').is_file())
            self.assertTrue((p/'native-processor-ownership-verification.json').is_file())
        names = [x[0] for x in self.events]
        for name in ('strict','parent_closed','marker','bind_registry','processor_links'):
            self.assertEqual(names.count(name),2)
        a = names.index('strict')
        self.assertLess(names.index('close'),a)
        self.assertLess(a,names.index('parent_closed'))
        self.assertLess(names.index('parent_closed'),names.index('marker'))
        self.assertLess(names.index('marker'),names.index('processor_links'))
        self.assertEqual(self.charge,33262)

    def test_processor_ownership_failure_preserves_first_charge_and_stops_second_arm(self):
        self.fail_gate = 'processor_links'
        with self.assertRaisesRegex(RuntimeError,'processor_links'):
            c.execute(self.root)
        state = json.loads((self.root/'checkpoint.json').read_text())
        self.assertEqual((state['state'],state['completed_windows']),('incomplete',0))
        self.assertEqual(self.charge,33012)
        self.assertEqual(len(self.stacks),1)
        self.assertTrue(self.stacks[0].closed)
        self.assertTrue((self.root/'dispatch-c001.json').exists())
        self.assertTrue((self.root/'batches/c001-direct/matrix-integrity-verification.json').exists())

    def test_setup_resource_failure_keeps_charge_without_starting_dependencies(self):
        self.fail_gate = 'live_resource'
        with self.assertRaisesRegex(RuntimeError,'live_resource'):
            c.execute(self.root)
        self.assertEqual(self.charge,33012)
        self.assertEqual(self.stacks,[])
        self.assertEqual(json.loads((self.root/'checkpoint.json').read_text())['state'],'incomplete')

    def test_marker_failure_cannot_complete_or_dispatch_other_arm(self):
        self.fail_gate = 'marker'
        with self.assertRaisesRegex(RuntimeError,'marker'):
            c.execute(self.root)
        self.assertEqual(self.charge,33012)
        self.assertEqual(len(self.stacks),1)
        self.assertTrue(self.stacks[0].closed)
        self.assertEqual(json.loads((self.root/'checkpoint.json').read_text())['completed_windows'],0)

    def test_dispatch_is_one_shot_and_preflight_denial_not_consumed(self):
        self.fail_gate = 'preflight'
        with self.assertRaisesRegex(RuntimeError,'preflight'):
            c.execute(self.root)
        self.assertFalse((self.root/'dispatch-c001.json').exists())
        self.assertEqual(self.charge,32762)
        (self.root/'dispatch-c001.json').write_text('original consumed marker')
        with self.assertRaisesRegex(RuntimeError,'never repeated'):
            c.execute(self.root)
        self.assertEqual((self.root/'dispatch-c001.json').read_text(),'original consumed marker')


if __name__ == '__main__':
    unittest.main(verbosity=2)
