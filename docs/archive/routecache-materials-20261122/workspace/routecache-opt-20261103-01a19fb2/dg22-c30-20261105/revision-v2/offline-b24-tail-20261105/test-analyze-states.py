import unittest
import gzip
import json
import tempfile
from pathlib import Path
from analyze_states import iso_ns, dispatch_context, prior_completed, candidate_state, unique, jsonl


class ReconstructionTests(unittest.TestCase):
    def event(self, rid, node, start, terminal):
        return dict(request_id=rid, label_id=rid, backend_id=node, dispatch_ns=start,
                    terminal_ns=terminal, finalize_ns=terminal, gateway_ttft_ms=1,
                    service_curve_tpot_ms=2, service_curve_tpot_valid=True, output_work_units=3)

    def test_100ns_and_offsets(self):
        a = iso_ns('2026-11-05T15:01:52.5863298+08:00')
        b = iso_ns('2026-11-05T07:01:52.5863299Z')
        self.assertEqual(b-a, 100)

    def test_future_and_equal_dispatches_not_in_prior_run(self):
        events = [self.event('a','mock-a',1,4),self.event('b','mock-b',2,8),
                  self.event('c','mock-b',3,9),self.event('target','mock-b',4,10),
                  self.event('future','mock-b',5,11)]
        result = dispatch_context(events,4,'mock-b')
        self.assertEqual(result['consecutive_chosen_before_snapshot_nominal'],2)
        self.assertEqual(result['same_snapshot_dispatch_ids_order_unknown'],['target'])
        self.assertEqual(result['prior_dispatches'],3)

    def test_tied_dispatch_order_is_marked(self):
        events = [self.event('a','mock-a',1,3),self.event('b','mock-b',1,4)]
        self.assertTrue(dispatch_context(events,2,'mock-b')['last_prior_dispatch_timestamp_tie'])

    def test_future_completed_request_is_not_feedback(self):
        events = [self.event('old','mock-a',1,4),self.event('future','mock-a',2,8),
                  self.event('other','mock-b',3,4)]
        self.assertEqual([e['request_id'] for e in prior_completed(events,5,'mock-a')],['old'])

    def test_unavailable_zero_stays_invalid_and_no_feedback_identity_invented(self):
        decision = {'candidate_scores':[{'backend_id':'mock-a','cost':.3}],
                    'fields':[{'candidate_backend_id':'mock-a','field':'queue_depth','value':0,
                               'valid':False,'source':'backend_scrape'}]}
        state = candidate_state(decision,'mock-a',[],10)
        self.assertFalse(state['recorded_fields']['queue_depth']['valid'])
        self.assertIsNone(state['sample_freshness_and_completion_proxies']['ewma_ttft_ms']['feedback_request_id'])

    def test_duplicate_input_rejected(self):
        with self.assertRaises(ValueError):
            unique([{'label':'x'},{'label':'x'}],'label')

    def test_plain_startup_header_retained_but_later_malformed_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'log.gz'
            with gzip.open(path,'wt',encoding='utf-8') as f:
                f.write('startup\n{"event":"ok"}\n')
            skipped=[]
            self.assertEqual(list(jsonl(path,True,skipped)),[(2,{'event':'ok'})])
            self.assertEqual(len(skipped),1)
            with gzip.open(path,'wt',encoding='utf-8') as f:
                f.write('startup\n{"event":"ok"}\nbad later record\n')
            with self.assertRaises(json.JSONDecodeError):
                list(jsonl(path,True,[]))

    def test_same_time_terminal_is_not_definitely_prior(self):
        events=[self.event('same','mock-a',1,4)]
        self.assertEqual(prior_completed(events,4,'mock-a'),[])

    def test_native_run_excludes_initialization(self):
        init=self.event('init','mock-a',1,2)
        init['label_id']=None
        events=[init,self.event('native','mock-a',3,8)]
        self.assertEqual(dispatch_context(events,4,'mock-a')['consecutive_chosen_before_snapshot_nominal'],2)
        self.assertEqual(dispatch_context([e for e in events if e['label_id']],4,'mock-a')['consecutive_chosen_before_snapshot_nominal'],1)


if __name__ == '__main__':
    unittest.main()
