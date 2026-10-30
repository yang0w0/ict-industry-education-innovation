import collections
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import semantic_perf as P


class SemanticPerformance(unittest.TestCase):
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
            self.assertEqual(json.loads((root/'budget-abort.json').read_text())['stage'],'before_warm')

if __name__=='__main__':unittest.main()
