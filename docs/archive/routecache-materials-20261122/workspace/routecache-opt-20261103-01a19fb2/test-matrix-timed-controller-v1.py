"""Offline source/CLI/ownership fixtures only, no preflight or processes."""
import copy
import json
import os
from pathlib import Path
import shutil
import tempfile
import types
import unittest
from contextlib import nullcontext
from unittest.mock import patch
import matrix_timed_controller_v1 as c
import native_stack
import acquire_timeout_diagnostic_runner_v4 as old


class ControllerFixtures(unittest.TestCase):
    def setUp(self):
        self.parent=c.BASE/'matrix-controller-v1-fixtures';self.parent.mkdir(exist_ok=True)
        self.root=Path(tempfile.mkdtemp(prefix='offline-',dir=self.parent)).resolve()
    def tearDown(self):
        path=self.root.resolve()
        if self.parent.resolve() not in path.parents or path==self.parent.resolve():raise RuntimeError('Unsafe fixture cleanup')
        shutil.rmtree(path)
    def test_native_C1_duration60_count600_C1_workers1(self):
        inp=c.ROOT/'data/c001/requests.jsonl'
        argv=c.timed_command({'endpoint':'http://127.0.0.1:1/v1/chat/completions','api_key':'offline'},self.root,inp)
        actual=c.validate_cli(argv);self.assertEqual(actual['phase']['duration'],60);self.assertEqual(actual['phase']['grace_period'],120)
        self.assertEqual(actual['phase']['requests'],600);self.assertEqual(actual['phase']['concurrency'],1)
        for flag in ('--export-http-trace','--use-server-token-count','--no-fixed-schedule'):self.assertIn(flag,argv)
        argv[argv.index('--benchmark-duration')+1]='600'
        with self.assertRaisesRegex(RuntimeError,'drift'):c.validate_cli(argv)
    def test_owned_graph_and_identity_do_not_modify_old_assets(self):
        assets=copy.deepcopy(native_stack.ASSETS);oldroot=old.ROOT;oldaction=old._action_root
        g=c.graph();identity=g.acquire.verify_identity(self.root)
        self.assertEqual(identity['diagnostic_binary']['sha256'],'c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e')
        self.assertEqual(native_stack.ASSETS,assets);self.assertEqual(old.ROOT,oldroot);self.assertEqual(old._action_root,oldaction)
        self.assertIsNot(g.native.NativeStack,native_stack.NativeStack)
    def test_runner_namespace_outer240_backend1024_unchanged(self):
        before=old.environment;root=old.ROOT;r=c.local_runner(self.root)
        self.assertIsNot(r.run_arm,old.run_arm);self.assertIs(r.run_arm.__globals__,r.__dict__)
        self.assertEqual(old.ROOT,root);self.assertIs(old.environment,before)
        source=c.runner_source();self.assertIn('elapsed > 240',source);self.assertIn("'capacity': 1024",source)
        self.assertIn('count, concurrency, workers = (600, 1, 1)',source)
    def test_observer_environment_keeps_native_flags_and_untouched_os(self):
        out=self.root/'out';out.mkdir();r=c.local_runner(self.root);before=dict(os.environ);env=r.environment(out)
        self.assertEqual(os.environ,before);self.assertEqual(env['ROUTECACHE_NATIVE_END_OBSERVER_V1'],'1')
        self.assertTrue(env['PYTHONPATH'].startswith(str(c.PACKAGE)+os.pathsep));self.assertEqual(env['AIPERF_HTTP_CONNECTION_LIMIT'],'384')
    def test_all_tier_schema_capped_but_only_initial_dispatch_allowed(self):
        self.assertEqual([c.tier(n)['cap'] for n in c.LEVELS],[600,2400,4800,6000,6000,6000])
        with self.assertRaises(ValueError):c.tier(True)
        with self.assertRaises(ValueError):c.paths(c.ROOT,4)
        with self.assertRaises(ValueError):c.paths(self.root)
        with self.assertRaises(ValueError):c.timed_command({},self.root,self.root/'x',600,1,16)
    def test_real_frozen_DATA_hash_contract_and_odd_actual_not_preselected(self):
        actual=c.data_binding(c.ROOT/'data/c001');self.assertEqual(actual['requests'],600);self.assertEqual(actual['cohorts'],{'NEW':300,'REPEAT':300})
        self.assertEqual(actual['files']['requests.jsonl'],'8f6d4f5034e250327bc4689d02511c3ac3bc9f163945a5847c3623ca6dd83241')
    def test_no_run_without_exact_review_or_repeated_dispatch(self):
        with patch.object(c,'paths',return_value=(self.root,self.root,self.root/'protocol-c001.json')):
            (self.root/'dispatch-c001.json').write_text('{}')
            with self.assertRaisesRegex(RuntimeError,'never repeated'):c.execute(self.root)
    def test_exclusive_protocol_write_preserves_first_bytes(self):
        p=self.root/'protocol.json';c.write_new(p,{'a':1});before=p.read_bytes()
        with self.assertRaises(FileExistsError):c.write_new(p,{'a':2})
        self.assertEqual(p.read_bytes(),before)
    def test_failed_D_integrity_preserves_charge_stops_O_and_finalizes(self):
        events=[];closed=[]
        class Stack:
            def __init__(self,root,capacity,base_name):
                self.base=root/base_name;self.capacity=capacity
            def start_dependencies(self):pass
        fakebench=types.SimpleNamespace(dispatch_guard=lambda scope:nullcontext(),charged=lambda:32762,
            event=lambda **row:events.append(row),live_arm_admission=lambda *args:None,final_resources=lambda *args:None)
        acq=types.SimpleNamespace(close_role_stack=lambda stack,role:closed.append((stack.capacity,role)),final_role_resources=lambda *args:None)
        g=types.SimpleNamespace(bench=fakebench,acquire=acq,Stack=Stack)
        def run_arm(stack,root,role,*args,**kw):(root/'batches'/('c001-'+role)).mkdir(parents=True)
        (self.root/'protocol-c001.json').write_text('{}')
        with patch.object(c,'paths',return_value=(self.root,self.root,self.root/'protocol-c001.json')),patch.object(c,'graph',return_value=g),\
             patch.object(c,'preflight',return_value={}),patch.object(c,'verify_frozen',return_value=({},g)),\
             patch.object(c,'local_runner',return_value=types.SimpleNamespace(run_arm=run_arm)),patch.object(c,'seal'),\
             patch('matrix_timed_verify_v1.verify',return_value={'passed':False}):
            with self.assertRaisesRegex(RuntimeError,'whole-population'):c.execute(self.root)
        charges=[x for x in events if x['event']=='LOAD_CHARGED_BEFORE_ACTIVATION']
        self.assertEqual(len(charges),1);self.assertEqual(charges[0]['charged_seconds'],250)
        self.assertEqual(closed,[(1024,'direct')]);self.assertFalse((self.root/'batches/c001-gateway').exists())
        state=json.loads((self.root/'checkpoint.json').read_text());self.assertEqual(state['state'],'incomplete');self.assertEqual(state['completed_windows'],0)
    def test_processor_link_full_ID_service_and_empty_writer_scope(self):
        batch=self.root/'batch';directory=batch/'artifacts/native-record-end-v1';directory.mkdir(parents=True)
        raw=batch/'artifacts/profile_export_raw.jsonl'
        raw.write_text(json.dumps({'metadata':{'x_request_id':'u','conversation_id':'s','record_processor_id':'p1'},'start_perf_ns':5})+'\n')
        writers=[{'pid':100,'create_time':1.0},{'pid':101,'create_time':2.0}]
        (directory/'registry.json').write_text(json.dumps({'writers':writers}))
        for pid,service,count in ((100,'p1',1),(101,'p2',0)):
            (directory/f'native-end-{pid}.status.json').write_text(json.dumps({'service_id':service,'records_written':count}))
            (directory/f'native-end-{pid}.jsonl').write_text(json.dumps({'client_uuid':'u','session_id':'s','start_perf_ns':5})+'\n' if count else '')
        marker={'source_artifact_sha256':{str(p.resolve()):c.sha(p) for p in directory.iterdir()}}
        integrity={'expected_UUID_start':{'u':5},'strict_result':{'inputs':{str(raw.resolve()):{'sha256':c.sha(raw)}}}}
        result=c.processor_links(batch,integrity,marker);self.assertTrue(result['passed']);self.assertFalse(result['writers'][1]['raw_processor_ownership_observed'])
        path=directory/'native-end-100.jsonl';path.write_text(json.dumps({'client_uuid':'u','session_id':'foreign','start_perf_ns':5})+'\n')
        marker['source_artifact_sha256'][str(path.resolve())]=c.sha(path)
        with self.assertRaisesRegex(RuntimeError,'ownership mismatch'):c.processor_links(batch,integrity,marker)


if __name__=='__main__':unittest.main()
