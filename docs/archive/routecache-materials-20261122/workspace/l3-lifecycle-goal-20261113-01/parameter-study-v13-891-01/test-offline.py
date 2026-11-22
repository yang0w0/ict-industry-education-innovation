"""No subprocesses, Job construction, endpoint probes or benchmark services."""
import argparse
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace

import controller
from runtime_safety import Budget,cleanup_created_root,exhaust_cleanup
from owned_job import Engine
from protocol import (OWNER, SIGNER, check_bank_payloads, full_request_tpot,
                      readiness, sha, validate_ticket,bind_diagnostic_mode)


class Contract(unittest.TestCase):
    def setUp(self):
        base = Path(__file__).resolve().parent / 'offline-test-temp'
        base.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=base)
        self.root = Path(self.temp.name).resolve()
        assert self.root.is_relative_to(base.resolve())
        self.addCleanup(self.temp.cleanup)
        for name in ('PLAN.json', 'BINDINGS.json', 'FILES-SHA256.json', 'NATIVE-TICKET-REQUEST.json'):
            self.write(name, {})
        self.request = dict(run_id='one', scope=['one'], source_zip_sha256='zip', source_map_sha256='map',
            binaries={'gateway.exe': 'gw', 'mock-backend.exe': 'mock'}, arm_order=['G0', 'Gref', 'Gref', 'G0'],
            concurrency=32, dispatch_seconds_per_arm=60, request_drain_seconds=120, gateway_stop_seconds=8,
            limits={'wall_seconds': 2400}, ports=[28090], full_cfg_sha256={'G0': 'cfg'})
        self.ticket = dict(self.request, state='GRANTED', granted_by_thread=SIGNER, owner_thread=OWNER,
            single_use=True, no_concurrent_heavy_jobs=True, nonce='unit-only', not_before_unix=0, expires_unix=2600)
        for key, name in [('plan_sha256', 'PLAN.json'), ('bindings_sha256', 'BINDINGS.json'),
                          ('package_manifest_sha256', 'FILES-SHA256.json'), ('request_sha256', 'NATIVE-TICKET-REQUEST.json')]:
            self.ticket[key] = sha(self.root / name)

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding='utf-8')

    def validate(self):
        return validate_ticket(self.ticket, self.request, self.root, 100)

    def test_exact_ticket(self):
        self.assertTrue(self.validate())

    def test_diagnostic_on_overrides_old_harness_zero_only_for_gateway(self):
        env={'MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS':'0','GOMAXPROCS':'4'}
        result=bind_diagnostic_mode([str(self.root/'gateway.exe')],self.root/'gateway.exe',env,'on')
        self.assertIs(result,env);self.assertEqual(env['MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS'],'1')
        bind_diagnostic_mode([str(self.root/'llama.exe')],self.root/'gateway.exe',env,'off')
        self.assertEqual(env['MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS'],'1')

    def test_ticket_rejects_wrong_scope_owner_source_budget_and_120s_gateway(self):
        mutations = [('state', 'REQUESTED'), ('granted_by_thread', OWNER), ('owner_thread', SIGNER),
                     ('scope', ['extra']), ('binaries', {'gateway.exe': 'old'}),
                     ('gateway_stop_seconds', 120), ('concurrency', 64), ('arm_order', ['G0']),
                     ('nonce', None), ('expires_unix', float('inf')), ('expires_unix', 2499),
                     ('plan_sha256', 'stale')]
        for key, value in mutations:
            with self.subTest(key=key):
                saved = self.ticket[key]
                self.ticket[key] = value
                with self.assertRaises(ValueError): self.validate()
                self.ticket[key] = saved

    def test_claim_nonce_cannot_be_reused_for_another_ticket(self):
        with patch.object(controller, 'ROOT', self.root):
            controller.claim_once(self.ticket, 'first', self.root / 'out', 'manifest')
            with self.assertRaises(FileExistsError):
                controller.claim_once(self.ticket, 'another', self.root / 'out2', 'manifest')

    def test_run_without_ticket_never_imports_or_starts_engine(self):
        with patch.object(controller, 'verify_package') as verify:
            with self.assertRaisesRegex(ValueError, 'explicit grant'):
                controller.run(argparse.Namespace(grant=None, grant_sha256=None))
            verify.assert_not_called()

    def test_live_actor_cannot_release_lease_even_with_job0(self):
        self.write('NATIVE-TICKET-REQUEST.json', {'run_id': 'one', 'ports': []})
        self.write('BINDINGS.json', {'root_lease': str(self.root / 'lease.json')})
        self.write('runs/one/CLAIM.json', {'actor_pid': 123, 'actor_create_time': 10, 'ticket_sha256': 't'})
        self.write('runs/one/RESULT.json', {'ticket_sha256': 't', 'runtime': {'all_job_processes_terminal': True}})
        self.write('lease.json', {'state': 'HELD_FOR_CONTROLLER_EXIT', 'run_id': 'one',
                                'result_sha256': sha(self.root / 'runs/one/RESULT.json')})
        with patch.object(controller, 'ROOT', self.root), patch('psutil.Process') as process, \
                patch.object(controller, 'free_ports') as ports:
            process.return_value.create_time.return_value = 10
            process.return_value.is_running.return_value = True
            with self.assertRaisesRegex(ValueError, 'still alive'):
                controller.finalize(argparse.Namespace(grant_sha256='t'))
            ports.assert_not_called()
            self.assertFalse((self.root / 'runs/one/WINDOW-RETURN.json').exists())

    @staticmethod
    def point(group='g', expiry=1000, owner='own', stored=1):
        return {'id': group, 'payload': {'lifecycle_group': group, 'lifecycle_owner': owner,
            'expires_at': expiry, 'stored_at': stored, 'lifecycle_last_hit_ms': 0,
            'lifecycle_frequency': 0, 'lifecycle_frequency_at_ms': 0}}

    def test_valid_bank_reports_cold_weights_unidentifiable(self):
        result = check_bank_payloads([self.point('a'), self.point('b')], 'own', 10, 20, expected=2)
        self.assertFalse(result['weights_identifiable_from_this_scan'])

    def test_expired_foreign_duplicate_and_future_bank_are_rejected(self):
        for rows in ([self.point(expiry=19)], [self.point(owner='foreign')],
                     [self.point(stored=11)], [self.point(expiry=float('nan'))]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                check_bank_payloads(rows, 'own', 10, 20, expected=1)
        with self.assertRaises(ValueError):
            check_bank_payloads([self.point(), self.point()], 'own', 10, 20, expected=2)

    def test_warm_timeout_is_never_logical_readiness_substitute(self):
        stats = {'semantic_l3': {'stage1_index': {'ready': True, 'entries': 33000},
            'vectorwarm_result': 'timeout', 'vectorwarm_errors': 1, 'lifecycle': {'ready': True}}}
        result = readiness(stats, 33000, True)
        self.assertTrue(result['logical_ready'])
        self.assertFalse(result['admit_load'])
        stats['semantic_l3'].update(vectorwarm_result='ready', vectorwarm_errors=0)
        self.assertTrue(readiness(stats, 33000, True)['admit_load'])
        stats['semantic_l3']['stage1_index']['ready'] = False
        self.assertFalse(readiness(stats, 33000, True)['admit_load'])

    def test_full_tpot_retains_replay_zeros_and_excludes_failed_business(self):
        rows = [{'success': True, 'cache_status': 'HIT', 'x': 999},
                {'success': True, 'cache_status': 'MERGED', 'x': None},
                {'success': True, 'cache_status': 'MISS', 'x': 12},
                {'success': False, 'cache_status': 'MISS', 'x': 1000}]
        result = full_request_tpot(rows, 'x')
        self.assertEqual((result['successful_business_requests'], result['mean_ms']), (3, 4))
        rows[2]['x'] = None
        self.assertIsNone(full_request_tpot(rows, 'x')['mean_ms'])

    def test_monotonic_and_wall_deadlines_each_independently_bound_work(self):
        clocks={'wall':100,'mono':100}
        budget=Budget(100,100,10,200,lambda:clocks['wall'],lambda:clocks['mono'])
        clocks.update(wall=50,mono=111)
        self.assertLess(budget.remaining(),0) # backward wall jump cannot extend work
        clocks.update(wall=111,mono=101)
        self.assertLess(budget.remaining(),0) # early wall expiry cannot be ignored

    def test_unassigned_root_waits_for_real_exit_before_terminal_fact(self):
        live={'value':True,'requested':False};calls=[]
        thread=Mock()
        record={'hp':'retained','ht':thread,'pid':42,'assigned':False}
        def terminate(h):calls.append('process');live['requested']=True
        def wait(h,s):
            calls.append('wait');self.assertTrue(live['requested']);live['value']=False
        result=cleanup_created_root(record,terminate,lambda:calls.append('job'),wait,
            lambda r:None if live['value'] else 125,lambda:10)
        self.assertEqual(calls,['process','wait'])
        self.assertTrue(result['terminal']);thread.Close.assert_called_once()

    def test_assigned_failed_spawn_terminates_job_and_unknown_wait_stays_unknown(self):
        record={'hp':'retained','ht':Mock(),'pid':42,'assigned':True};calls=[]
        result=cleanup_created_root(record,lambda h:calls.append('process'),lambda:calls.append('job'),
            Mock(side_effect=OSError('wait unavailable')),lambda r:None,lambda:0)
        self.assertEqual(calls,['job']);self.assertFalse(result['terminal'])
        self.assertTrue(result['errors'])

    def test_engine_close_diagnostic_failure_still_cleans_root_job_and_handles(self):
        engine=Engine.__new__(Engine)
        hp,ht,job,port=Mock(),Mock(),Mock(),Mock()
        live={'value':True,'requested':False}
        engine.created_roots=[{'hp':hp,'ht':ht,'pid':42,'assigned':False}]
        engine._close=Mock(side_effect=RuntimeError('diagnostic failed'))
        engine.budget=Budget(0,0,100,100,lambda:1,lambda:1)
        engine.actor={};engine.steps=[];engine.job=job;engine.port=port;engine.job_forced=False
        engine.watchdog=Mock();engine.finished=Mock();engine.monitor=Mock()
        engine.process=Mock();engine.jobs=Mock();engine.event=Mock()
        engine.jobs.QueryInformationJobObject.side_effect=OSError('query unavailable')
        engine.process.TerminateProcess.side_effect=lambda h,c:live.update(requested=True)
        engine.event.WaitForSingleObject.side_effect=lambda h,ms:live.update(value=False) if live['requested'] else None
        engine.poll=lambda r:None if live['value'] else 125
        result=engine.close()
        self.assertTrue(result['all_started_roots_terminal'])
        self.assertIsNone(result['all_job_processes_terminal'])
        engine.jobs.TerminateJobObject.assert_called_once()
        for h in (hp,ht,job,port):h.Close.assert_called_once()
        engine.watchdog.cancel.assert_called_once();engine.finished.set.assert_called_once()

    def test_post_create_writer_close_failure_cleans_actual_unassigned_handle(self):
        engine=Engine.__new__(Engine);live={'value':True,'kill':False}
        hp,ht=Mock(),Mock();reader1,reader2,writer1,writer2=Mock(),Mock(),Mock(),Mock()
        writer1.Close.side_effect=[OSError('close failed'),None]
        engine.failure=None;engine.budget=Mock();engine.budget.remaining.return_value=100
        engine.security=SimpleNamespace(SECURITY_ATTRIBUTES=lambda:SimpleNamespace())
        engine.pipe=SimpleNamespace(CreatePipe=Mock(side_effect=[(reader1,writer1),(reader2,writer2)]))
        engine.api=SimpleNamespace(SetHandleInformation=Mock())
        engine.file=SimpleNamespace(CreateFile=Mock(return_value=Mock()))
        engine.con=SimpleNamespace(HANDLE_FLAG_INHERIT=1,GENERIC_READ=1,FILE_SHARE_READ=1,FILE_SHARE_WRITE=2,OPEN_EXISTING=1,STARTF_USESHOWWINDOW=2)
        engine.process=SimpleNamespace(STARTUPINFO=lambda:SimpleNamespace(),STARTF_USESTDHANDLES=1,
            STARTF_USESHOWWINDOW=2,CREATE_SUSPENDED=4,CREATE_NEW_CONSOLE=8,CREATE_UNICODE_ENVIRONMENT=16,
            CreateProcess=Mock(return_value=(hp,ht,42,1)),
            TerminateProcess=Mock(side_effect=lambda h,c:live.update(kill=True)))
        engine.jobs=Mock();engine.event=Mock();engine.job=Mock();engine.out=self.root
        engine.created_roots=[];engine.env={}
        engine.event.WaitForSingleObject.side_effect=lambda h,ms:live.update(value=False) if live['kill'] else None
        engine.poll=lambda r:None if live['value'] else 125
        with self.assertRaisesRegex(RuntimeError,'post-Create'):
            engine.spawn('unit',['none.exe'],self.root)
        self.assertEqual(len(engine.created_roots),1)
        self.assertTrue(engine.created_roots[0]['failed_spawn_cleanup']['terminal'])
        engine.jobs.AssignProcessToJobObject.assert_not_called()
        engine.process.TerminateProcess.assert_called_once();hp.Close.assert_not_called() # retained until final audit
        # Same actual spawn function, failure after assignment: terminate the Job subtree.
        live.update(value=True,kill=False);writer1.Close.side_effect=None
        engine.pipe.CreatePipe.side_effect=[(reader1,writer1),(reader2,writer2)]
        engine.identify=Mock(side_effect=OSError('identity query failed after assignment'))
        engine.jobs.TerminateJobObject.side_effect=lambda j,c:live.update(kill=True)
        with self.assertRaisesRegex(OSError,'identity query'):
            engine.spawn('assigned-unit',['none.exe'],self.root)
        self.assertTrue(engine.created_roots[-1]['assigned'])
        self.assertTrue(engine.created_roots[-1]['failed_spawn_cleanup']['terminal'])
        engine.jobs.TerminateJobObject.assert_called_once()

    def test_actual_return_writes_crossing_deadline_are_not_reported_within(self):
        self.write('NATIVE-TICKET-REQUEST.json',{'run_id':'one','ports':[]})
        self.write('BINDINGS.json',{'root_lease':str(self.root/'lease.json')})
        self.write('runs/one/CLAIM.json',{'actor_pid':123,'actor_create_time':10,'ticket_sha256':'t'})
        result={'ticket_sha256':'t','runtime':{'all_job_processes_terminal':True,'all_started_roots_terminal':True},
            'controller_native_start_count':1,'status':'MEASURED_ENGINEERING_ABBA',
            'budget_origin':{'wall_start':100,'mono_start':100,'seconds':10,'wall_expiry':110}}
        self.write('runs/one/RESULT.json',result)
        self.write('lease.json',{'state':'HELD_FOR_CONTROLLER_EXIT','run_id':'one',
            'result_sha256':sha(self.root/'runs/one/RESULT.json')})
        clocks={'wall':109,'mono':109};original_save=controller.save;crossed=[]
        def save_and_cross(path,data):
            original_save(path,data)
            if path.name=='WINDOW-RETURN.json' and not crossed:
                crossed.append(True);clocks.update(wall=111,mono=111)
        import psutil
        def process_for_return(pid=None):
            if pid is not None:raise psutil.NoSuchProcess(pid)
            return SimpleNamespace(cpu_times=lambda:SimpleNamespace(user=0,system=0))
        with patch.object(controller,'ROOT',self.root),patch('psutil.Process',side_effect=process_for_return),\
             patch.object(controller,'require_no_foreign_heavy'),patch.object(controller,'free_ports'),\
             patch.object(controller,'save',side_effect=save_and_cross),patch('builtins.print'),\
             patch.object(controller,'Budget',side_effect=lambda *args:Budget(*args,wall=lambda:clocks['wall'],mono=lambda:clocks['mono'])):
            controller.finalize(argparse.Namespace(grant_sha256='t'))
        returned=json.loads((self.root/'runs/one/WINDOW-RETURN.json').read_text(encoding='utf-8'))
        self.assertFalse(returned['within_signed_total_budget'])
        self.assertEqual(returned['measurement_result'],'FAIL_TOTAL_BUDGET')


if __name__ == '__main__':
    unittest.main()
