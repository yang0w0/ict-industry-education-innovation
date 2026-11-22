"""Pure input/oracle/authorization fault tests; never open a listener or run a gateway."""
import copy,json,os,unittest,hashlib
from pathlib import Path
from unittest.mock import patch
import admission
from fixture_protocol import matches,sse
from wire_oracles import parse_sse,primary_oracle

ROOT=Path(__file__).resolve().parent
read=admission.read
def paths(a,b,p=''):
    if type(a)!=type(b):return [p]
    if isinstance(a,dict):return [v for k in sorted(a.keys()|b.keys()) for v in ([p+'/'+k] if k not in a or k not in b else paths(a[k],b[k],p+'/'+k))]
    if isinstance(a,list):
        if len(a)!=len(b):return [p]
        return [v for i,(x,y) in enumerate(zip(a,b)) for v in paths(x,y,p+'/'+str(i))]
    return [] if a==b else [p]

class OfflineGate(unittest.TestCase):
    def test_full_wire_and_empty_headers_are_distinct(self):
        self.assertEqual(parse_sse(sse('known answer','test-m','id').splitlines()),'known answer')
        with self.assertRaisesRegex(ValueError,'incomplete'):parse_sse([])

    def test_missing_done_and_wrong_role_rejected(self):
        raw=sse('answer','test-m','id')
        for broken in (raw.replace(b'data: [DONE]\n\n',b''),raw.replace(b'assistant',b'user')):
            with self.assertRaises(ValueError):parse_sse(broken.splitlines())

    def test_duplicate_done_and_truncated_finish_rejected(self):
        raw=sse('answer','test-m','id')
        for broken in (raw+b'data: [DONE]\n\n',raw.replace(b'"stop"',b'"length"')):
            with self.assertRaises(ValueError):parse_sse(broken.splitlines())

    def test_actual_scope_filter_cannot_synthesize_match(self):
        point={'id':'real-profile-id','payload':{'tenant_scope':'real-a','entry_kind':'routecache_semantic'}}
        flt={'must':[{'key':'tenant_scope','match':{'value':'real-a'}},{'has_id':['real-profile-id']}]}
        self.assertTrue(matches(point,flt))
        flt['must'][0]['match']['value']='real-b';self.assertFalse(matches(point,flt))
        self.assertEqual(point['payload']['tenant_scope'],'real-a')

    def test_full_G0_pair_only_one_policy_factor(self):
        a=read(ROOT/'configs/CONTROL.json');b=read(ROOT/'configs/EXPERIMENT.json')
        self.assertEqual(paths(a,b),['/cache/l3/sync_budget_ms'])
        d=read(ROOT/'CFG-DIFF.json');base=read(d['origin']['path'])
        self.assertEqual(sorted(paths(base,a)),sorted(x['path'] for x in d['functional_common_diff']))
        for c in (a,b):
            l3=c['cache']['l3'];self.assertEqual(l3['query_budget_ms'],1000)
            self.assertTrue(l3['overlap_upstream']);self.assertEqual(l3['execution_core'],'staged')
            self.assertEqual(l3['reuse_shadow']['mode'],'enforce');self.assertFalse(l3['query_memo']['enabled'])
            self.assertEqual(l3['score']['threshold'],.7);self.assertEqual(l3['score']['margin'],.06)
            self.assertEqual(len(c['routing']['weights']),6)

    def test_exact_case_and_business_denominators(self):
        data=read(ROOT/'CASES.json');cases=data['cases']
        self.assertEqual(len(cases),8);self.assertEqual(len({x['id'] for x in cases}),8)
        self.assertEqual(sum(c['expected'][p]=='CANCEL' for c in cases for p in ('CONTROL','EXPERIMENT')),2)
        self.assertEqual(sum(c['expected'][p]=='MISS' for c in cases for p in ('CONTROL','EXPERIMENT')),10)
        self.assertEqual(data['total_business_attempts_expected'],26)

    def base(self):
        case=read(ROOT/'CASES.json')['cases'][1]
        wire={'status':200,'complete':True,'answer':case['origin_answer'],
            'headers':{'X-Request-Id':'req','X-Cache-Status':'MISS'},'client_content_TTFT_ms':450}
        row={'request_execution_staged_overlap':True,'semantic_sync_budget_ms':400,
            'request_execution_lookup_joined':True,'request_id':'req','request_execution_selected_outcome':'upstream',
            'semantic_overlap_do_return_elapsed_ns':100,'semantic_overlap_lookup_done_elapsed_ns':400,
            'semantic_timeout':True}
        events=[{'event':'origin_Do_received'},{'event':'armed_vector_query','returned_anchor_ids':['real'] }]
        return case,wire,row,events

    def test_late_fallback_same_body_and_request_proven(self):
        case,wire,row,events=self.base();primary_oracle(case,'EXPERIMENT',wire,row,events)
        wire['answer']=case['cached_answer']
        with self.assertRaisesRegex(ValueError,'mixed final wire'):primary_oracle(case,'EXPERIMENT',wire,row,events)

    def test_HIT_headers_cannot_override_wrong_body(self):
        case,wire,row,events=self.base();wire['headers']['X-Cache-Status']='HIT'
        with self.assertRaisesRegex(ValueError,'late hit'):primary_oracle(case,'EXPERIMENT',wire,row,events)

    def test_header_chronology_and_real_timeout_required(self):
        for key,value in [('semantic_timeout',False),('semantic_overlap_do_return_elapsed_ns',500)]:
            case,wire,row,events=self.base();row[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):primary_oracle(case,'EXPERIMENT',wire,row,events)

    def test_HIT_requires_same_query_actual_verifier_request(self):
        case=read(ROOT/'CASES.json')['cases'][0]
        wire={'status':200,'complete':True,'answer':case['cached_answer'],
            'headers':{'X-Request-Id':'req','X-Cache-Status':'HIT','X-Cache-Layer':'L3'}}
        row={'request_execution_staged_overlap':True,'semantic_sync_budget_ms':400,
            'request_execution_lookup_joined':True,'request_id':'req','request_execution_selected_outcome':'cache'}
        h=lambda x:hashlib.sha256(json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        events=[{'event':'origin_Do_received'},{'event':'judge_full_verifier_HTTP','armed':True,
            'current_question_sha256':h(case['query_question']),'cached_answer_sha256':h(case['cached_answer'])}]
        primary_oracle(case,'EXPERIMENT',wire,row,events)
        events[1]['current_question_sha256']=h('unrelated query')
        with self.assertRaisesRegex(ValueError,'same-question'):primary_oracle(case,'EXPERIMENT',wire,row,events)

    def test_new_outer_binding_is_required_before_any_native(self):
        with patch.object(admission,'sha',return_value='unit-only'),patch.dict(os.environ,{},clear=True):
            with self.assertRaisesRegex(ValueError,'outer binding'):admission.admit('unused','unit-only',0,0)

    def test_W1R2_qualified_at_exact_source_without_feature_inference(self):
        b=read(ROOT/'BINDINGS.json');r=read(admission.checked(b['W1R2_coordinator_return']))
        self.assertEqual(r['actual_result'],'PASS');self.assertEqual(r['job_active'],0)
        self.assertFalse(r['forced']);self.assertEqual(r['source_zip_sha256'],admission.SOURCE)
        self.assertEqual(b['gateway']['sha256'],r['fresh_binaries']['gateway.exe'])

if __name__=='__main__':unittest.main(verbosity=2)
