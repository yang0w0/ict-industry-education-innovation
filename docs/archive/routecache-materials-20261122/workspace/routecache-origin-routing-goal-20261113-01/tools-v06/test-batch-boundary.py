"""Offline counterexamples for stopping a batch before starting services/arms."""
import unittest
from unittest.mock import patch
import hashlib
import json
from pathlib import Path
import tempfile
import time
import bench


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.grant=dict(not_before_unix=1000,expires_unix=5000,max_seconds=2100)
        self.request=dict(boundary_limits=dict(first_arm_min_free_GiB=30,reserve_GiB=10,
            next_arm_max_growth_GiB=2.5,next_arm_budget_seconds=900,return_margin_seconds=120))

    def decide(self,index,free=40,now=1100):
        return bench.boundary_decision(self.grant,self.request,index,1000,now=now,
            free_bytes=int(free*bench.GIB),return_requested=False)

    def test_space_drops_between_arms(self):
        self.assertTrue(self.decide(1,30)['allowed'])
        self.assertFalse(self.decide(1,29.99)['allowed'])
        self.assertTrue(self.decide(2,12.5)['allowed'])
        d=self.decide(2,12.49)
        self.assertEqual(d['reasons'],['insufficient_free_space'])
        self.assertEqual(d['actual_free_bytes'],int(12.49*bench.GIB))

    def test_max_duration_and_expiry_both_limit_start(self):
        self.assertTrue(self.decide(8,now=2080)['allowed'])  # exactly1020 seconds left
        self.assertFalse(self.decide(8,now=2080.001)['allowed'])
        self.grant['expires_unix']=2000
        d=self.decide(1,now=1100)
        self.assertEqual(d['effective_deadline_unix'],2000)
        self.assertEqual(d['reasons'],['insufficient_remaining_window'])

    def test_operator_return_prevents_next_arm(self):
        d=bench.boundary_decision(self.grant,self.request,3,1000,now=1100,
            free_bytes=40*bench.GIB,return_requested=True)
        self.assertFalse(d['allowed'])
        self.assertIn('RETURN-WINDOW',d['reasons'])

    def test_partial_results_are_retained_without_full_pass(self):
        completed=['first','second']
        d=bench.completion_record(True,completed,list(range(8)),{'embedding':True},True)
        self.assertEqual(d['arms'],completed)
        self.assertEqual(d['state'],'STOPPED_AT_BOUNDARY')
        self.assertFalse(d['all_checks_pass'])
        self.assertFalse(d['all_planned_arms_completed'])
        failed=bench.completion_record(True,list(range(8)),list(range(8)),{'embedding':False},False)
        self.assertEqual(failed['state'],'FAILED')
        self.assertFalse(failed['all_checks_pass'])

    def test_missing_ticket_never_starts_dependencies(self):
        with patch.object(bench,'start_dependencies') as start:
            with self.assertRaisesRegex(RuntimeError,'explicit --grant and --request'):
                bench.run_batch('must-not-start', ['G-R0'])
            start.assert_not_called()

    def test_changed_inputs_and_invalid_ticket_never_starts_services(self):
        with tempfile.TemporaryDirectory(dir=bench.ROOT/'runtime/temp') as folder:
            root=Path(folder);(root/'input').write_bytes(b'changed')
            request=dict(order=['G-R0'],batch_name='must-not-start',runner_hashes={},time_estimate={'maximum_requested_minutes':35},
                frozen_artifacts_sha256={'input':hashlib.sha256(b'original').hexdigest()})
            req=root/'request.json';req.write_text(json.dumps(request),encoding='utf-8')
            grant=dict(state='GRANTED',owner_thread='01a1d27a-5d9d-7303-9ee8-a0c26b83976a',
                granted_by_thread='01a1d26f-bfb4-7330-a17d-5cbcddcda329',request_sha256=bench.a.sha(req),
                not_before_unix=time.time()-10,expires_unix=time.time()+1000)
            ticket=root/'grant.json'
            for seconds,reason in [(900,'input'),(0,'grant duration'),(2101,'grant duration'),(True,'grant duration')]:
                with self.subTest(max_seconds=seconds):
                    grant['max_seconds']=seconds;ticket.write_text(json.dumps(grant),encoding='utf-8')
                    with patch.object(bench,'ROOT',root),patch.object(bench,'start_dependencies') as start:
                        with self.assertRaisesRegex(AssertionError,reason):
                            bench.run_batch('must-not-start',['G-R0'],grant_path=ticket,request_path=req)
                        start.assert_not_called()
            self.assertFalse((root/'runs').exists())

    def test_matching_but_changed_config_pair_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=bench.ROOT/'runtime/temp') as folder:
            root=Path(folder);path=root/'G-R0.json'
            path.write_text(json.dumps({'normalizer':3000}),encoding='utf-8')
            request=dict(configs_directory='.',configs_sha256={'G-R0':bench.a.sha(path)})
            changed={'normalizer':3001};path.write_text(json.dumps(changed),encoding='utf-8')
            with patch.object(bench,'ROOT',root),patch.object(bench,'configure',return_value=changed):
                with self.assertRaisesRegex(AssertionError,'signed config SHA mismatch'):
                    bench.verify_config_binding('G-R0',request)


if __name__=='__main__':unittest.main()
