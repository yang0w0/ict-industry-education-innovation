import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from types import SimpleNamespace
from unittest.mock import Mock, patch
import threading
from server import Demo, epoch, percentile, statistics, redact, live_row
from package_source import allowed, sanitize, build_package


def sample(i,**updates):
    row={'trace_index':i,'kind':'new','warmup':False,'failed':False,'scheduled_at':'2026-10-11T00:00:00Z','finished_at':f'2026-10-11T00:00:{i:02d}Z','ttft_ms':20,'tpot_ms':3,'decode_tpot_ms':2,'cache_status':'MISS','cache_layer':'','backend_id':'node','dispatch_lag_ms':1,'output_valid':True,'output_units':32}
    row.update(updates);return row


class MetricsTests(unittest.TestCase):
    def test_loadgen_parallelism_override_is_scoped_to_loadgen(self):
        with tempfile.TemporaryDirectory() as temp,patch('server.REPO',Path(temp)),patch('server.SHOWCASE',{'loadgen_go_procs':4,'workload':'semantic'}),patch('server.subprocess.Popen') as launch:
            launch.return_value.pid=42
            demo=Demo(SimpleNamespace(rps=3000,seconds=60,go_procs=16))
            demo.binaries={'loadgen':Path('loadgen.exe')}
            demo.spawn(['loadgen.exe'],'loadgen')
            self.assertEqual(launch.call_args.kwargs['env']['GOMAXPROCS'],'4')
            demo.spawn(['gateway.exe'],'gateway')
            self.assertEqual(launch.call_args.kwargs['env']['GOMAXPROCS'],'16')
            self.assertEqual(demo.env['GOMAXPROCS'],'16')

    def test_selected_build_experiment_is_applied_without_mutating_environment(self):
        with tempfile.TemporaryDirectory() as temp,patch('server.REPO',Path(temp)),patch('server.SHOWCASE',{'go_experiment':'nojsonv2','workload':'semantic'}),patch.dict('server.os.environ',{'GOEXPERIMENT':'inherited'}):
            demo=Demo(SimpleNamespace(rps=3000,seconds=60))
            self.assertEqual(demo.env['GOEXPERIMENT'],'nojsonv2')
            import os
            self.assertEqual(os.environ['GOEXPERIMENT'],'inherited')

    def test_prepared_live_times_preserve_complete_and_window_statistics(self):
        rows=[sample(i,failed=i==5,warmup=i==6,kind='repeat' if i%3==0 else 'new') for i in range(1,20)]
        prepared=[live_row(json.dumps(row)) for row in rows]
        now=epoch('2026-10-11T00:00:20Z')
        for elapsed in [None,20]:
            expected=statistics(rows,now=now,elapsed=elapsed)
            with patch('server.epoch',side_effect=AssertionError('timestamps were reparsed')):
                self.assertEqual(statistics(prepared,now=now,elapsed=elapsed),expected)

    def test_semantic_recall_counts_failures_and_only_real_l3_hits(self):
        rows=[sample(1,kind='repeat',cache_status='HIT',cache_layer='L3'),
              sample(2,kind='repeat',failed=True),
              sample(3,kind='repeat',cache_status='HIT',cache_layer='L1'),
              sample(4,kind='repeat',cache_status='MERGED'),sample(5),
              sample(6,kind='repeat',warmup=True,cache_status='HIT',cache_layer='L3')]
        result=statistics(rows)
        self.assertEqual(result['semantic_repeat_requests'],4)
        self.assertEqual(result['semantic_repeat_hits'],1)
        self.assertEqual(result['semantic_repeat_recall_pct'],25)

    def test_collection_names_stay_short_and_isolate_runs(self):
        names=[]
        for run,label in [('run-a','preview'),('run-a','round-1'),('run-b','preview')]:
            demo=Demo.__new__(Demo);demo.root=Path(tempfile.gettempdir())/'deep'/'delivery'/run
            demo.gateways={};demo.qport=12345;demo.collections=[]
            with patch('server.request',side_effect=RuntimeError('stop before spawning')) as create:
                self.assertRaises(RuntimeError,demo.start_gateways,label)
                names.append(create.call_args.args[0].rsplit('/',1)[-1])
        self.assertEqual(len(set(names)),3)
        self.assertTrue(all(len(name)==19 for name in names))

    def test_warm_index_requires_distinct_unexpired_anchors(self):
        for failure in [None,'duplicate','expired','local_index']:
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as temp:
                folder=Path(temp)
                (folder/'warm.jsonl').write_text('\n'.join(json.dumps({'prompt':q}) for q in ['first','second','first']),encoding='utf-8')
                demo=Demo.__new__(Demo);demo.args=SimpleNamespace(profile_settle=0,warm_count=32)
                demo.qport=12345;demo.collections=['isolated'];demo.closed=threading.Event()
                demo.debug=lambda _: {'semantic_l3':{'stage1_index':{'entries':1 if failure=='local_index' else 2}}}
                points=[{'payload':{'question':'first','expires_at':9999999999}},{'payload':{'question':'first' if failure=='duplicate' else 'second','expires_at':0 if failure=='expired' else 9999999999}}]
                with patch('server.request',return_value={'result':{'points':points}}):
                    if failure:self.assertRaises(RuntimeError,demo.wait_profiles,folder)
                    else:
                        demo.wait_profiles(folder)
                        self.assertEqual(json.loads((folder/'warm-index-proof.json').read_text())['expected'],2)

    def test_source_export_without_git(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'go.mod').write_text('module example\n')
            (root/'.source-files.json').write_text(json.dumps(['go.mod']))
            with patch('package_source.subprocess.check_output',side_effect=AssertionError('Git must not be required')):
                archive=zipfile.ZipFile(io.BytesIO(build_package(root)))
                self.assertIn('routecache/go.mod',archive.namelist())

    def test_source_export_keeps_launcher_profiles_and_governance(self):
        profiles = [
            'config/config.dev.yaml',
            'config/config.cache-l1l2-only.yaml',
            'config/config.l1l2-baseline.demo.yaml',
            '.github/copilot-instructions.md',
            '.cursor/rules/module-boundaries.mdc',
            '.editorconfig',
        ]
        for path in profiles:
            self.assertTrue(allowed(path), path)

    def test_source_export_preserves_workflow_event_keys(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workflow = root/'.github/workflows/check.yml'
            workflow.parent.mkdir(parents=True)
            content = 'on: [push]\njobs: {}\n'
            workflow.write_bytes(content.encode('utf-8'))
            (root/'.source-files.json').write_text(json.dumps(['.github/workflows/check.yml']))
            archive = zipfile.ZipFile(io.BytesIO(build_package(root)))
            self.assertEqual(archive.read('routecache/.github/workflows/check.yml').decode(), content)

    def test_no_cached_zeros_and_no_warmup(self):
        rows=[sample(1),sample(2,kind='repeat',cache_status='HIT',cache_layer='L3',tpot_ms=None,decode_tpot_ms=None,ttft_ms=2),sample(3,kind='repeat',cache_status='MERGED',tpot_ms=None),sample(4,warmup=True,ttft_ms=999),sample(5,failed=True,ttft_ms=999)]
        m=statistics(rows,now=epoch('2026-10-11T00:00:05Z'))
        self.assertEqual((m['success'],m['errors'],m['ttft_samples'],m['tpot_samples']),(3,1,3,1))
        self.assertEqual(m['tpot_mean'],3);self.assertEqual(m['layers']['L3'],1)
        self.assertAlmostEqual(m['hit_pct'],100/3);self.assertEqual(m['merged'],1)
        self.assertAlmostEqual(m['throughput'],1);self.assertAlmostEqual(m['qps'],.6)

    def test_empty_and_cancelled(self):
        self.assertIsNone(statistics([])['ttft_mean'])
        self.assertIsNone(percentile([]))
        self.assertEqual(percentile([1,2,3]),2.98)
        m=statistics([sample(1,failed=True,finished_at='0001-01-01T00:00:00Z')],now=epoch('2026-10-11T00:00:05Z'))
        self.assertEqual(m['errors'],1);self.assertEqual(m['qps'],0)

    def test_steady_completion_bins(self):
        m=statistics([sample(i) for i in range(1,20)],elapsed=20)
        self.assertEqual(m['steady_qps'],1)

    def test_evidence_and_source_filter(self):
        self.assertEqual(redact({'auth':{'api_keys':['secret']}})['auth']['api_keys'],'<redacted>')
        self.assertEqual(sanitize({'api_keys':['secret']})['api_keys'],['${ROUTECACHE_API_KEY}'])
        for path in ['tmp/a.json','tools/live-demo/__pycache__/server.py','config/private.yaml','config/config.private.local.yaml','deploy/.env','tools/l3/models/a.gguf']:
            self.assertFalse(allowed(path),path)
        for path in ['tools/live-demo/app.js','cmd/gateway/main.go','internal/cache/semantic.go','deploy/Dockerfile','go.mod']:
            self.assertTrue(allowed(path),path)

    def test_two_jobs_order_and_failure(self):
        demo=Demo.__new__(Demo)
        demo.closed=threading.Event();demo.lock=threading.RLock();demo.state={}
        demo.campaign=Mock(return_value=True)
        demo.run_jobs({'rps':200,'seconds':15,'workload':'both'})
        calls=demo.campaign.call_args_list
        self.assertEqual([c.args[0]['workload'] for c in calls],['exact','semantic'])
        self.assertEqual([c.kwargs['final'] for c in calls],[False,True])
        demo.campaign=Mock(return_value=False)
        demo.run_jobs({'rps':200,'seconds':15,'workload':'both'})
        self.assertEqual(demo.campaign.call_count,1)

    def test_exports_keep_version_namespaces(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);demo=Demo.__new__(Demo);demo.root=root
            demo.snapshot=lambda:{'results':{'exact':{'valid':True},'semantic':{'valid':True}}}
            (root/'backend-parameters.json').write_text('{}')
            demo.latest={}
            for mode in ['exact','semantic']:
                folder=root/mode;folder.mkdir();(folder/'load.csv').write_text('trace_index\n1\n');(folder/'snapshot.json').write_text('{}')
                demo.latest[mode]=folder
            names=zipfile.ZipFile(io.BytesIO(demo.export())).namelist()
            self.assertEqual(len(names),len(set(names)))
            self.assertIn('exact/load.csv',names);self.assertIn('semantic/load.csv',names)
            single=zipfile.ZipFile(io.BytesIO(demo.export('semantic'))).namelist()
            self.assertIn('semantic/load.csv',single);self.assertNotIn('exact/load.csv',single)


if __name__=='__main__':unittest.main()
