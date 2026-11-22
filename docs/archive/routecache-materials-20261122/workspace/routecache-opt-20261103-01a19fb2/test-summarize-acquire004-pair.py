"""Narrow report safety and pre-registered decision checks; no live artifacts."""
from pathlib import Path
import tempfile
import shutil
import unittest
from unittest.mock import patch
import summarize_acquire004_pair as target


class ReportSemantics(unittest.TestCase):
    def test_missing_time_remains_unknown_and_true_replay_zero_survives(self):
        result=target.stats([None,0,2])
        self.assertEqual(result['n'],2);self.assertEqual(result['missing'],1)
        self.assertEqual(result['mean'],1);self.assertEqual(result['p99'],2)
        group=target.group([{'cohort':'REPEAT','client_timing':{'tpot_ms':None},'semantic_observation':None}],8192)
        self.assertIsNone(group['TPOT_ms']['mean']);self.assertIsNone(group['ideal_TPOT_zero_contribution_ms'])
        self.assertEqual(group['phases']['embedding']['unknown'],1)
        self.assertEqual(group['occupancy']['rerank_pool']['unknown'],1)

    def candidate(self,tpot=26,ttft=1700,throughput=400,new=29.5,hits=100,timeouts=100):
        return {'main':{'TTFT_P99_ms':ttft,'TPOT_mean_ms':tpot,'NEW_window_P99_ms':new,'requests_per_second':throughput},
            'expected_requests':8192,'cache':{'real_L3_hits':hits},'gate_groups':{'rerank/acquire_timeout':{'requests':timeouts}}}

    def test_preregistered_selection_requires_all_endpoint_guards(self):
        control=self.candidate()
        passed=target.selection(control,self.candidate(tpot=24.9,hits=101,timeouts=80))
        self.assertTrue(passed['hypothesis_supported']);self.assertTrue(passed['eligible_only_to_consider_full_screen'])
        self.assertFalse(passed['performance_acceptance']);self.assertEqual(passed['formal_pairs_added'],0)
        shallow=target.selection(control,self.candidate(tpot=25.7,hits=101,timeouts=79))
        self.assertTrue(shallow['hypothesis_supported']);self.assertFalse(shallow['eligible_only_to_consider_full_screen'])
        for kw in ({'ttft':1720},{'throughput':390},{'new':29.7}):
            treatment=self.candidate(tpot=24.9,hits=101,timeouts=79,**kw)
            self.assertFalse(target.selection(control,treatment)['hypothesis_supported'])
        self.assertFalse(target.selection(self.candidate(timeouts=0),self.candidate(timeouts=0,hits=200,tpot=24))['hypothesis_supported'])

    def test_same_request_signed_residual_and_unknown_retry_are_not_clipped(self):
        row={'cohort':'NEW','segments_ns':{'upstream_to_downstream_visible_ns':-17},
            'gateway_observation':{'attempts':[{'adapter_dispatch':{'elapsed_ns':100}}],
                                   'upstream_first_visible':{'elapsed_ns':80}}}
        result=target.local_new_phases([row])
        self.assertLess(result['stages']['upstream_to_downstream_visible_ns']['mean'],0)
        self.assertLess(result['stages']['dispatch_to_upstream_first_visible_ms']['mean'],0)
        self.assertIsNone(result['stages']['handler_to_dispatch_ns']['mean'])

    def test_slots_require_same_epoch_and_preserve_unfinished_owner(self):
        before={'epoch':1,'coverage':'observer_workers_only','classes':[{'class':'profile','pool':'model',
            'acquire_calls':4,'hold_started':4,'hold_finished':4,'active':0,'hold_ns':40,
            'first_acquire_call_elapsed_ns':10,'last_acquire_call_elapsed_ns':20}]}
        after={'epoch':1,'coverage':'observer_workers_only','classes':[{'class':'profile','pool':'model',
            'acquire_calls':6,'hold_started':6,'hold_finished':5,'active':1,'hold_ns':50,
            'first_acquire_call_elapsed_ns':10,'last_acquire_call_elapsed_ns':100}]}
        result=target.slots({'before':before,'after':after})['classes'][0]
        self.assertEqual(result['after']['active'],1);self.assertEqual(result['delta']['hold_finished'],1)
        self.assertIsNone(result['actual_capture_arrival_rate']);self.assertIsNone(result['time_weighted_occupancy'])
        after['epoch']=2;self.assertFalse(target.slots({'before':before,'after':after})['same_epoch'])

    def test_invalid_checkpoint_never_reads_exports_or_computes_comparison(self):
        parent=Path(target.__file__).parent/'owned-acquire004-report-fixtures';parent.mkdir(exist_ok=True)
        base=Path(tempfile.mkdtemp(prefix='closed-',dir=parent)).resolve();root=base/'diagnostic-acquire-004';root.mkdir()
        try:
            with patch.object(target,'BASE',base),patch.object(target,'read',return_value={'state':'incomplete','completed_windows':1,'expected_windows':2}) as reader:
                result=target.build(root)
            self.assertEqual(reader.call_count,1);self.assertFalse(result['pair_valid'])
            self.assertNotIn('arms',result);self.assertNotIn('selection',result)
            self.assertNotIn('treatment/control',target.render(result))
        finally:
            resolved=base.resolve()
            if parent.resolve() not in resolved.parents or resolved==parent.resolve():raise RuntimeError('Fixture cleanup outside owned root')
            shutil.rmtree(resolved)


if __name__=='__main__':unittest.main(verbosity=2)
