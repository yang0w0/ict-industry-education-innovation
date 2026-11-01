import collections
from contextlib import contextmanager, ExitStack
import csv
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import semantic_perf as P


class SemanticPerformance(unittest.TestCase):
    def test_scroll_iterates_more_than_one_thousand_points_without_truncation(self):
        pages=[]
        for start in range(0,1301,256):
            stop=min(start+256,1301)
            pages.append(SimpleNamespace(raise_for_status=lambda:None,json=lambda start=start,stop=stop:
                {"result":{"points":[{"id":i}for i in range(start,stop)],"next_page_offset":stop if stop<1301 else None}}))
        with patch.object(P.requests,"post",side_effect=pages)as post:
            result=list(P.iter_points("http://unit.invalid","unit"))
        self.assertEqual([p["id"]for p in result],list(range(1301)))
        self.assertEqual(post.call_count,6)
        self.assertEqual([call.kwargs["json"].get("offset")for call in post.call_args_list],[None,256,512,768,1024,1280])

    def test_scroll_repeated_offset_is_failure_instead_of_silent_partial_data(self):
        response=SimpleNamespace(raise_for_status=lambda:None,json=lambda:{"result":{"points":[],"next_page_offset":256}})
        with patch.object(P.requests,"post",return_value=response)as post:
            with self.assertRaisesRegex(RuntimeError,"repeated.*offset"):
                list(P.iter_points("http://unit.invalid","unit"))
        self.assertEqual(post.call_count,2)

    def test_frozen_balanced_unique_not_exact_seed(self):
        seeds,rows=P.dataset()
        self.assertEqual(len(rows),10000)
        self.assertEqual(collections.Counter(r['kind'] for r in rows),{'semantic_rewrite':5000,'novel':5000})
        self.assertEqual(len({r['prompt']for r in rows}),10000)
        self.assertFalse({r['prompt']for r in rows}&{s['question']for s in seeds})
        self.assertEqual(rows,P.dataset()[1])
        self.assertEqual(len({r['expected_integer']for r in rows if r['kind']=='novel'}),5000)
        self.assertEqual(set(collections.Counter(r['base_variant']for r in rows if r['kind']=='semantic_rewrite').values()),{625})

    def test_compact_preserves_real_chain_and_fence_evidence_without_candidates_dump(self):
        counts=collections.Counter()
        raw=dict(msg='request',request_id='r',l3_diagnostic=dict(stages=[dict(stage='qdrant',status='completed',
            candidates=[dict(id='p',scope=dict(tenant=dict(match=True)))],filter=dict(tenant_scope='x'))]))
        result=json.loads(P.compact((json.dumps(raw)+'\n').encode(),counts))
        stage=result['l3_diagnostic']['stages'][0]
        self.assertEqual(stage['candidate_ids'],['p'])
        self.assertTrue(stage['scope_checks'][0]['tenant'])
        self.assertEqual(counts['input_lines'],counts['output_lines'])
        self.assertNotIn('candidates',stage)

    def test_direct_id_exemption_is_explicit_gateway_default_stays_strict(self):
        with tempfile.TemporaryDirectory()as tmp:
            path=Path(tmp)/'r.csv'
            row=dict(run_id='r',trace_index='1',request_id='',status_code='200',client_attempts='1',
                request_state='completed',response_complete='true',warmup='false',in_flight='false')
            with path.open('w',newline='')as f:
                writer=csv.DictWriter(f,fieldnames=list(row));writer.writeheader();writer.writerow(row)
            self.assertFalse(P.E.request_audit(path,[1])['auditable'])
            audit=P.E.request_audit(path,[1],require_response_ids=False)
            self.assertTrue(audit['auditable']);self.assertEqual(audit['unique_request_ids'],0)

    def test_non_json_line_accounted_and_partial_rejected_by_sink_contract(self):
        counts=collections.Counter();P.compact(b'plain\n',counts)
        self.assertEqual(counts['input_lines'],counts['output_lines'])
        P.compact(b'{broken',counts)
        self.assertEqual(counts['partial_lines'],1)
        self.assertEqual(counts['invalid_json_lines'],1)

    def test_storage_preflight_aborts_before_warm_or_measurement(self):
        with tempfile.TemporaryDirectory()as tmp,patch.object(P.E,'directory_bytes',return_value=481*1048576):
            root=Path(tmp)
            with self.assertRaisesRegex(RuntimeError,'storage budget'):P.checkpoint(root,'before_warm')
            event=json.loads((root/'budget-abort.json').read_text())
            self.assertEqual(event['stage'],'before_warm')
            self.assertLessEqual(event['scan_started_unix_ns'],event['scan_finished_unix_ns'])
            self.assertIsNone(event['dispatch_stop_unix_ns'])
            self.assertIsNone(event['service_exit_unix_ns'])

    def test_performance_client_keeps_independent_storage_clearance_gate(self):
        with patch.object(P.B,'run')as run:
            with self.assertRaisesRegex(RuntimeError,'storage budget'):
                P.run_load(None,None,None,None,None,None,None,None)
            with self.assertRaisesRegex(RuntimeError,'storage budget'):
                P.arm_run(None,None,None,None,None,None,None,None)
            run.assert_not_called()

    @contextmanager
    def mock_preflight(self, root, exit_code):
        previous, out = root/'previous', root/'owned'
        previous.mkdir();out.mkdir()
        binary = root/'qdrant-fixture.exe'
        binary.write_bytes(b'identity fixture; never executed')
        (previous/'protocol.json').write_text(json.dumps(dict(dependency_binaries=dict(qdrant=dict(sha256=P.B.sha256(binary))))))
        (previous/'qdrant.yaml').write_text('storage: {}\nservice: {}\n')
        proc = MagicMock(pid=12345)
        proc.poll.return_value = exit_code
        stack = MagicMock(qdrant_url='http://fixture.invalid')
        stack.group._procs = [('qdrant',proc)]
        stack.group.spawn.return_value = proc
        ports = SimpleNamespace(qdrant_http=1,qdrant_grpc=2,check_free=lambda:None)
        with ExitStack() as mocks:
            for obj,name,kwargs in ((P.H,'qdrant_binary',dict(return_value=binary)),
                    (P.H,'PortMap',dict(return_value=ports)),(P.B,'free_port',dict(return_value=1)),
                    (P.H,'L3Stack',dict(return_value=stack)),(P.H,'wait_http',{}),
                    (P.requests,'get',dict(return_value=SimpleNamespace(json=lambda:{}))),(P.time,'sleep',{})):
                mocks.enter_context(patch.object(obj,name,**kwargs))
            cleanup = mocks.enter_context(patch.object(P.H,'cleanup_runtime_storage',return_value=0))
            yield previous,out,cleanup

    def test_preflight_counts_runtime_and_sibling_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.mock_preflight(Path(tmp),0) as (previous,out,cleanup):
                (out/'evidence.txt').write_bytes(b'owned report')
                with patch.object(P,'checkpoint',wraps=P.checkpoint) as checkpoint:
                    result=P.storage_preflight(previous,out)
                self.assertEqual(checkpoint.call_args.args[0],out)
                self.assertTrue(all('evidence.txt' in {f['path'] for f in stage['files']} for stage in result['stages']))
                cleanup.assert_called_once_with(out/'runtime')

    def test_preflight_keeps_storage_when_owned_exit_is_unconfirmed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.mock_preflight(Path(tmp),None) as (previous,out,cleanup):
                with self.assertRaisesRegex(RuntimeError,'exit not confirmed'):
                    P.storage_preflight(previous,out)
                cleanup.assert_not_called()
                result=json.loads((out/'storage-preflight.json').read_text())
                self.assertIsNone(result['process_exits'][0]['exit_code'])
                self.assertIn('runtime retained',result['cleanup_skipped'])
                self.assertTrue((out/'runtime').is_dir())

    def test_inventory_only_counts_owned_tree_and_separates_allocation(self):
        with tempfile.TemporaryDirectory()as tmp:
            parent=Path(tmp);root=parent/'owned';root.mkdir()
            (root/'one.log').write_bytes(b'abc');(parent/'shared-model').write_bytes(b'x'*100)
            with patch.object(P,'allocated_file_bytes',return_value=(4096,None)):
                result=P.storage_inventory(root,'fixture')
            self.assertEqual(result['logical_bytes'],3)
            self.assertEqual(result['allocated_bytes'],4096)
            self.assertEqual(result['file_count'],1)

    def test_missing_allocation_is_not_filled_with_zero_or_logical_size(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);(root/'one').write_bytes(b'x')
            with patch.object(P,'allocated_file_bytes',return_value=(None,'unavailable')):
                self.assertIsNone(P.storage_inventory(root,'fixture')['allocated_bytes'])

    def test_old_failure_terminal_is_not_request_start_or_proven_stop_phase(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);previous=root/'previous';folder=previous/'C-probe40';(folder/'measured').mkdir(parents=True)
            rows=[dict(trace_index='1',request_id='r',status_code='200',output_units_valid='false',response_complete='true',
                started_at='2026-10-30T00:00:00+00:00',total_elapsed_ns='0',total_ms='2000')]
            path=folder/'measured/requests.csv'
            with path.open('w',newline='')as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
            (folder/'gateway.log').write_text(json.dumps(dict(request_id='r',status=502))+'\n')
            epoch=P.datetime.datetime.fromisoformat(rows[0]['started_at']).timestamp()
            (folder/'resources.jsonl').write_text(json.dumps(dict(t=epoch+1,bytes=536*1048576))+'\n')
            result=P.old_abort_audit(previous,root/'review')
            self.assertEqual(result['proxy_counts']['terminal_after_first_overlimit_sample'],1)
            self.assertEqual(result['strict_phase_counts']['unknown'],1)
            self.assertEqual(result['gateway_status_for_incomplete'],{'502':1})
            self.assertEqual(len(result['failures_by_request']),1)

if __name__=='__main__':unittest.main()
