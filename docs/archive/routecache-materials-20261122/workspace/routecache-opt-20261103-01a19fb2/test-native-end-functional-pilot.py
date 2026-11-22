"""Offline64/C1024 CLI and controller fixtures. No services/profile/precharge."""
import copy
import gzip
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import native_end_functional_pilot as pilot


class FunctionalPilotFixtures(unittest.TestCase):
    def setUp(self):
        self.parent=pilot.BASE/'native-end-functional-pilot-fixtures';self.parent.mkdir(exist_ok=True)
        self.root=Path(tempfile.mkdtemp(prefix='pilot64-',dir=self.parent)).resolve()

    def tearDown(self):
        absolute=self.root.resolve()
        if absolute==self.parent.resolve() or self.parent.resolve() not in absolute.parents:raise RuntimeError('Unsafe fixture cleanup')
        shutil.rmtree(absolute)

    def prefix(self):
        return pilot.prefix_inputs(pilot.BASE/'requests.jsonl',pilot.BASE/'labels.jsonl',self.root/'requests.jsonl',self.root/'labels.jsonl')

    def test_native_offline_parser_accepts_count64_without_lowering_C1024_workers16(self):
        prefix=self.prefix();self.assertEqual(prefix['cohorts'],{'NEW':32,'REPEAT':32})
        argv=pilot.frozen_runner.command({'endpoint':'http://127.0.0.1:1/v1/chat/completions','api_key':'offline'},self.root,self.root/'requests.jsonl',64,1024,16)
        resolved=pilot.validate_native_cli(argv)
        self.assertEqual(resolved['phase']['requests'],64);self.assertEqual(resolved['phase']['concurrency'],1024)
        self.assertEqual(resolved['workers'],16)
        for flag in ('--export-http-trace','--export-level','--no-fixed-schedule','--request-timeout-seconds'):self.assertIn(flag,argv)

    def test_exact_original_binary_prefix_and_no_recycle_or_overwrite(self):
        self.prefix()
        with (pilot.BASE/'requests.jsonl').open('rb') as f:expected=b''.join(f.readline() for _ in range(64))
        self.assertEqual((self.root/'requests.jsonl').read_bytes(),expected)
        with self.assertRaises(FileExistsError):self.prefix()
        short=self.root/'short';short.write_bytes(expected.splitlines(keepends=True)[0])
        with self.assertRaisesRegex(ValueError,'incomplete'):pilot.prefix_inputs(short,pilot.BASE/'labels.jsonl',self.root/'no-write',self.root/'no-label')
        self.assertFalse((self.root/'no-write').exists())

    def test_fresh_runner_namespace_preserves_all_old_globals_and_sources(self):
        old_root=pilot.frozen_runner.ROOT;old_environment=pilot.frozen_runner.environment
        old_action=pilot.frozen_runner._action_root;before=pilot.sha(Path(pilot.frozen_runner.__file__))
        cloned=pilot.local_runner(self.root)
        self.assertIsNot(cloned.run_arm,pilot.frozen_runner.run_arm)
        self.assertIs(cloned.run_arm.__globals__,cloned.__dict__)
        self.assertIs(cloned.live_collectors.__globals__,cloned.__dict__)
        self.assertEqual(pilot.frozen_runner.ROOT,old_root);self.assertEqual(pilot.frozen_runner._action_root,old_action)
        self.assertIs(pilot.frozen_runner.environment,old_environment);self.assertEqual(pilot.sha(Path(pilot.frozen_runner.__file__)),before)
        source=pilot.adapted_runner_source()
        self.assertIn('count, concurrency, workers = (64, 1024, 16)',source)
        self.assertIn("'scope': 'nonscore_native_end_functional_pilot'",source)

    def test_observer_environment_preserves_original_shim_flags_without_global_mutation(self):
        before=dict(os.environ);out=self.root/'window';out.mkdir()
        original=pilot.frozen_runner.environment(out)
        overlaid=pilot.overlay_environment(pilot.frozen_runner.environment,out)
        self.assertEqual(os.environ,before)
        self.assertEqual(overlaid['ROUTECACHE_NATIVE_END_OBSERVER_V1'],'1')
        self.assertEqual(overlaid['PYTHONPATH'],str(pilot.PACKAGE)+os.pathsep+original['PYTHONPATH'])
        self.assertEqual({k:v for k,v in overlaid.items() if k not in ('PYTHONPATH','ROUTECACHE_NATIVE_END_OBSERVER_V1')},
                         {k:v for k,v in original.items() if k not in ('PYTHONPATH','ROUTECACHE_NATIVE_END_OBSERVER_V1')})

    def test_expected_UUIDs_only_after_closed_original_strict_pass_and_all64_IDs(self):
        batch=self.root/'batches'/pilot.CASE;(batch/'artifacts').mkdir(parents=True)
        planned=[('NEW' if i%2==0 else 'REPEAT')+f'-{i//2:05d}' for i in range(64)]
        (self.root/'labels.jsonl').write_text(''.join(json.dumps({'session_id':x})+'\n' for x in planned),encoding='utf-8')
        strict=batch/'independent-verification.json'
        strict.write_text(json.dumps({'passed':False}),encoding='utf-8')
        with self.assertRaises(RuntimeError):pilot.closed_expected_UUIDs(batch)
        strict.write_text(json.dumps({'passed':True,'expected_count':64,'counts':{'successful_complete':64}}),encoding='utf-8')
        raw=batch/'artifacts/profile_export_raw.jsonl.gz'
        def write(duplicate=False):
            with gzip.open(raw,'wt',encoding='utf-8') as f:
                for i,label in enumerate(planned):f.write(json.dumps({'metadata':{'x_request_id':'uuid-'+str(0 if duplicate else i),'conversation_id':label},'start_perf_ns':100+i})+'\n')
        write();expected=pilot.closed_expected_UUIDs(batch)
        self.assertEqual(len(expected),64);self.assertEqual(expected['uuid-63'],163)
        write(True)
        with self.assertRaisesRegex(RuntimeError,'population invalid'):pilot.closed_expected_UUIDs(batch)

    def test_consumed_or_wrong_root_never_preflights_or_charges(self):
        with self.assertRaises(ValueError):pilot.validate_root(self.root)
        with patch.object(pilot,'DEFAULT_ROOT',self.root),patch.object(pilot.bench,'event') as event:
            (self.root/'dispatch-lock.json').write_text('{}',encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError,'never repeated'):pilot.execute(self.root)
            event.assert_not_called()

    def test_resource_forecast_includes_unchanged_reserves_dependencies_and_worst_observer(self):
        self.assertEqual(pilot.PREDICTION,450*1024**2)
        self.assertEqual(pilot.PREDICTION_MIB['audit_reserve'],112);self.assertEqual(pilot.PREDICTION_MIB['finish_reserve'],64)
        self.assertEqual(pilot.PREDICTION_MIB['native_end_sidecars_and_metadata'],33)
        self.assertEqual((pilot.CHARGE,pilot.FORMAL_HOLD,pilot.INHERITED_CHARGED),(250,14640,32512))
        self.assertLess(pilot.PREDICTION,pilot.LIMITS['arm_early_bytes'])

    def closure_fixture(self):
        batch=self.root/'batches'/pilot.CASE;directory=batch/'artifacts/native-record-end-v1';directory.mkdir(parents=True)
        (batch/'window.json').write_text(json.dumps({'state':'complete','exit_code':0,'owned_children_still_alive':[],'aiperf_pid':100}),encoding='utf-8')
        (batch/'resources.jsonl').write_text(json.dumps({'processes':[{'role':'aiperf_client','pid':100,'create_time':1.0},{'role':'aiperf_client','pid':101,'create_time':2.0}]})+'\n',encoding='utf-8')
        registry=directory/'registry.json';registry.write_text(json.dumps({'valid':True,'writers':[{'pid':101,'create_time':2.0}]}),encoding='utf-8')
        return batch,registry

    def test_parent_closure_matches_real_writer_identity_and_absent_or_reused_process(self):
        batch,_=self.closure_fixture()
        with patch.object(pilot.psutil,'Process',side_effect=pilot.psutil.NoSuchProcess(100)):
            result=pilot.native_parent_closure(batch)
        self.assertTrue(result['passed']);self.assertEqual(len(result['actual_native_identities']),2)
        with patch.object(pilot.psutil,'Process') as process:
            process.return_value.create_time.return_value=999.0
            self.assertTrue(pilot.native_parent_closure(batch)['passed'])

    def test_parent_closure_rejects_missing_writer_alive_unknown_and_missing_root(self):
        batch,registry=self.closure_fixture();original=registry.read_bytes()
        registry.write_text(json.dumps({'valid':True,'writers':[{'pid':999,'create_time':2.0}]}),encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError,'actual native resource identity'):pilot.native_parent_closure(batch)
        registry.write_bytes(original)
        with patch.object(pilot.psutil,'Process') as process:
            process.return_value.create_time.return_value=1.0
            with self.assertRaisesRegex(RuntimeError,'still alive'):pilot.native_parent_closure(batch)
        with patch.object(pilot.psutil,'Process',side_effect=pilot.psutil.AccessDenied(100)):
            with self.assertRaisesRegex(RuntimeError,'unknown'):pilot.native_parent_closure(batch)
        value=json.loads((batch/'window.json').read_text());value['aiperf_pid']=888
        (batch/'window.json').write_text(json.dumps(value),encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError,'unique actual observed'):pilot.native_parent_closure(batch)

    def test_gate_registry_is_same_parsed_bytes_as_parent_closure(self):
        batch,registry=self.closure_fixture()
        with patch.object(pilot.psutil,'Process',side_effect=pilot.psutil.NoSuchProcess(100)):
            proof=pilot.native_parent_closure(batch)
        self.assertEqual(proof['registry_sha256'],pilot.hashlib.sha256(registry.read_bytes()).hexdigest())
        pilot.bind_parent_closure_to_gate(proof,{'source_artifact_sha256':{proof['registry_path']:proof['registry_sha256']}})
        with self.assertRaisesRegex(RuntimeError,'different registry'):
            pilot.bind_parent_closure_to_gate(proof,{'source_artifact_sha256':{proof['registry_path']:'0'*64}})

    def test_native_absolute_source_paths_are_verified_as_Path_without_rewriting_files(self):
        plan={'script_sha256':{},'native_observation_source_sha256':{str(self.root/'native.py'):'native'},
            'observer_plan_sha256':'observer','observer_review_sha256':'review','gate_review_sha256':'gate-review'}
        hashes={self.root/'native.py':'native',pilot.PACKAGE/'plan.json':'observer',pilot.PACKAGE/'independent-review.json':'review',
            pilot.BASE/'record_end_observation_gate_v2.py':pilot.EXPECTED_GATE_SHA,
            pilot.BASE/'record-end-observation-gate-v2-independent-review.json':'gate-review'}
        def digest(path):
            self.assertIsInstance(path,Path)
            return hashes[path]
        reads={pilot.PLAN_PATH:plan,pilot.PACKAGE/'independent-review.json':{'accepted':True},
            pilot.BASE/'record-end-observation-gate-v2-independent-review.json':{'accepted':True}}
        with patch.object(pilot,'sha',side_effect=digest),patch.object(pilot,'read',side_effect=lambda path:reads[path]):
            self.assertIs(pilot.verify_plan(),plan)


if __name__=='__main__':unittest.main(verbosity=2)
