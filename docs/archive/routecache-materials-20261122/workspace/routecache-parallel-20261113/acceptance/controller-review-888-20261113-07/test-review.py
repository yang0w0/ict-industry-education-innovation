"""Focused invariants on the actual copied HostController and review refusal."""
import copy
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import review_controller as r

BUNDLE=Path(os.environ['REVIEW_BUNDLE'])


class ReviewControllerTests(unittest.TestCase):
    def run_case(self,scenario='pass'):
        # A failure here means the offline review unexpectedly tried a real activation.
        with patch('socket.socket',side_effect=AssertionError('network forbidden')), \
             patch('subprocess.Popen',side_effect=AssertionError('process forbidden')):
            return r.simulate(BUNDLE,scenario)

    def test_actual_legacy_controller_all_nine_serial(self):
        d=self.run_case();self.assertEqual(d['original_controller_result']['state'],'PASS_EXECUTION_ONLY')
        self.assertEqual([x['phase'] for x in d['trace'] if x['event']=='phase_start'],
                         ['diag01','c32-p1-d','c32-p1-g','c32-p2-g','c32-p2-d','c32-p3-d','c32-p3-g','c64-d','c64-g'])
        self.assertEqual(d['formal_admission'],'NO_GO')
        self.assertEqual(d['legacy_fee_counter_simulated'],9800)

    def test_six_C32_arms_fresh_and_primes_outside_measurement(self):
        d=self.run_case();states=[x for x in d['trace'] if x['event']=='fresh_state' and x['phase'].startswith('c32')]
        self.assertEqual(''.join(x['role'] for x in states),'DGGDDG')
        self.assertEqual(len({x['data'] for x in states}),6)
        primes=[x for x in d['trace'] if x['event']=='four_primes_simulated' and x['phase'].startswith('c32')]
        self.assertEqual(len(primes),6);self.assertTrue(all(x['count']==4 and not x['inside_measurement'] for x in primes))

    def test_worker_failure_stops_no_replacement_and_closes_once(self):
        d=self.run_case('worker:c32-p1-g');self.assertEqual(d['original_controller_result']['state'],'FAIL')
        started=[x['phase'] for x in d['trace'] if x['event']=='phase_start']
        self.assertEqual(started,['diag01','c32-p1-d','c32-p1-g'])
        self.assertEqual(sum(x['event']=='end_session' for x in d['trace']),1)
        self.assertEqual(sum(x['event']=='finance_close_simulated' for x in d['trace']),1)
        self.assertEqual(d['legacy_fee_counter_simulated'],230+650+1315*2)
        self.assertEqual(d['original_controller_result']['phase_results']['c32-p2-g']['state'],'NOT_RUN')

    def test_prearm_rejection_prevents_native_and_next_phase(self):
        d=self.run_case('prearm:c32-p1-d')
        self.assertEqual(d['original_controller_result']['state'],'FAIL')
        self.assertFalse(any(x['event']=='native_profile_simulated' for x in d['trace']))
        self.assertEqual(sum(x['event']=='end_session' for x in d['trace']),1)

    def test_pending_queue_rejects_even_with_process_exit_zero(self):
        d=self.run_case('pending:c32-p1-g')
        self.assertEqual(d['original_controller_result']['state'],'FAIL')
        self.assertFalse(any(x.get('phase')=='c32-p2-g' and x['event']=='phase_start' for x in d['trace']))

    def test_bad_RPC_sequence_never_resends(self):
        d=self.run_case('sequence');self.assertEqual(d['original_controller_result']['state'],'FAIL')
        self.assertEqual(sum(x['event']=='phase_start' for x in d['trace']),1)

    def test_review_cannot_execute_even_with_forged_approved_json(self):
        with patch('subprocess.Popen',side_effect=AssertionError('activation forbidden')):
            with self.assertRaisesRegex(PermissionError,'REVIEW_ONLY'):
                r.refuse_execute(BUNDLE)

    def test_actual_worker_rejects_PREP_envelope_on_execute(self):
        host,worker,profiles=r.load_legacy(BUNDLE);meta=r.read(BUNDLE/'BUNDLE.json')
        b=r.read(BUNDLE/'bindings/c32-p1-g.json')
        with patch('socket.socket',side_effect=AssertionError('network forbidden')):
            with self.assertRaises(RuntimeError):worker.validate_binding(b,'c32-p1-g',meta['review_nonce'],execute=True)

    def test_D_is_two_backends_G_is_same_backends_and_one_gateway(self):
        meta=r.read(BUNDLE/'BUNDLE.json');plan=r.read(BUNDLE/'PLAN.json')
        for phase in plan['phases']:
            if not phase['phase_id'].startswith('c32'):continue
            b=r.read(BUNDLE/phase['binding'])
            self.assertEqual(b['config']['sha256'],meta['G_config_sha256'])
            roles=set(b['roles'])
            if phase['role']=='D':self.assertEqual(roles,{'mock-a','mock-b'});self.assertEqual(len(b['native']['urls']),2)
            else:self.assertIn('gateway',roles);self.assertEqual(len(b['native']['urls']),1)
            self.assertEqual([b['roles'][k]['argv'] for k in ['mock-a','mock-b']],
                [r.read(BUNDLE/'bindings/c32-p1-d.json')['roles'][k]['argv'] for k in ['mock-a','mock-b']])

    def test_profiles_are_parsed_without_execution(self):
        d=r.read(BUNDLE/'PROFILE-RESOLUTION.json');self.assertEqual(len(d['profiles']),8)
        for row in d['profiles']:
            self.assertFalse(row['execute'])
            if row['phase'].startswith('c32'):
                self.assertEqual([row['resolved'][x] for x in ['concurrency','issue','grace','workers','record_processors','cap']],
                                 [32,600,120,4,2,48000])

    def test_static_tamper_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as temp:
            target=Path(temp)/'bundle';shutil.copytree(BUNDLE,target,
                ignore=shutil.ignore_patterns('process-env','*SIMULATION*','*.stdout.txt','*.stderr.txt'))
            p=target/'config/G-full.proposed.json';p.write_text('{}',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'bundle drift'):r.inspect(target)

    def test_legacy_stage_clock_offsets_are_not_restarted(self):
        _,worker,_=r.load_legacy(BUNDLE)
        for phase,offsets in [('c32-p1-d',{'startup':195,'native-full-profile':975,'actual-dual-drain':1265,'stop-shared40':1305}),
                              ('c64-d',{'startup':195,'native-full-profile':435,'actual-dual-drain':465,'stop-shared40':505})]:
            b=dict(phase_id=phase,phase_started_unix_ns=1,stage_deadlines_unix_ns={k:1+v*10**9 for k,v in offsets.items()},
                   deadline_unix_ns=1+offsets['stop-shared40']*10**9)
            worker.validate_stage_clock(b);b['stage_deadlines_unix_ns']['startup']+=60*10**9
            with self.assertRaises(RuntimeError):worker.validate_stage_clock(b)

    def test_actual_final888_drain_gate_refusals(self):
        good=dict(msg='semantic_shutdown_drained',http_drained=True,worker_joined=True,forced_cancel=False,
            pending_semantic_tasks=0,active_work_after_join=0,profile_failures_during_drain=0,
            drain_budget_ms=8000,elapsed_ms=24.3272)
        self.assertEqual(r.validate_drain_record(good),good)
        for key,value in [('pending_semantic_tasks',1),('pending_semantic_tasks',None),
                          ('active_work_after_join',1),('profile_failures_during_drain',1),
                          ('http_drained',False),('worker_joined',False),('forced_cancel',True),
                          ('elapsed_ms',8000.1),('drain_budget_ms',16000)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                r.validate_drain_record(dict(good,**{key:value}))

    def test_missing_duplicate_or_failed_closed_drain_log_rejected(self):
        good=dict(msg='semantic_shutdown_drained',http_drained=True,worker_joined=True,forced_cancel=False,
            pending_semantic_tasks=0,active_work_after_join=0,profile_failures_during_drain=0,
            drain_budget_ms=8000,elapsed_ms=1)
        requested=dict(msg='semantic_shutdown_drain_requested')
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as temp:
            p=Path(temp)/'gateway.log'
            for rows in [[requested],[requested,good,good],[requested,dict(msg='semantic_shutdown_failed')]]:
                p.write_text(''.join(json.dumps(x)+'\n' for x in rows),encoding='utf8')
                with self.assertRaises(ValueError):r.read_closed_drain_log(p)
            p.write_text(''.join(json.dumps(x)+'\n' for x in [requested,good]),encoding='utf8')
            self.assertEqual(r.read_closed_drain_log(p),good)

    def test_replay_four_existing_closed_final888_signal_logs(self):
        source=Path(__file__).resolve().parents[3]/'routecache-parallel-20261113/e2e/versions/final-drain-mock-v12-06/runs/public-run-all-01/RESULT.json'
        for case in r.read(source)['signal_fixture_receipts']:
            log=Path(case['path']).parent/'gateway.log'
            if case['case']=='success':self.assertEqual(r.read_closed_drain_log(log)['pending_semantic_tasks'],0)
            else:
                with self.subTest(case=case['case']),self.assertRaises(ValueError):r.read_closed_drain_log(log)

    def test_startup_banner_allowed_but_damaged_event_not_skipped(self):
        good=dict(msg='semantic_shutdown_drained',http_drained=True,worker_joined=True,forced_cancel=False,
            pending_semantic_tasks=0,active_work_after_join=0,profile_failures_during_drain=0,
            drain_budget_ms=8000,elapsed_ms=1)
        lines=[json.dumps(dict(msg='semantic_shutdown_drain_requested')),json.dumps(good)]
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as temp:
            p=Path(temp)/'gateway.log';p.write_text('[startup] config path\nRouteCache Gateway 启动\n'+'\n'.join(lines)+'\n',encoding='utf8')
            self.assertEqual(r.read_closed_drain_log(p),good)
            with p.open('a',encoding='utf8') as f:f.write('{"msg":"semantic_shutdown_failed"\n')
            with self.assertRaisesRegex(ValueError,'malformed'):r.read_closed_drain_log(p)


if __name__=='__main__':unittest.main(verbosity=2)
