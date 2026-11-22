"""Narrow offline contracts; fixtures are not new performance measurements."""
from pathlib import Path
from unittest.mock import patch
import copy
import importlib.util
import json
import tempfile

HERE=Path(__file__).resolve().parent
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
e=load('parser_pair_evaluator_test',HERE/'evaluate.py')
r=load('parser_pair_report_test',HERE/'report.py')


def arm(index,configuration):
    return {'index':index,'configuration':configuration,'native_TTFT_ms':{'p99':100,'p50':70,'p95':90},
      'first_body_TTFT_ms':{'p99':110},'groups':{'ALL':{'delivery_TPOT_ms_per_Mock_unit':{'avg':10 if configuration=='O' else 9.8}}},
      'native_request_throughput':{'avg':20},'work_units_throughput':500,'gateway_cpu_seconds_per_success':1,
      'gateway_peak_rss_bytes':100,'actual_correct_HIT':{'verified':10 if configuration=='O' else 20,'rate_all_issued':.1 if configuration=='O' else .2},
      'acceptance_checks':dict.fromkeys(e.REQUIRED,True)}


def main():
    summary={'order':list(e.ORDER),'arms':[arm(i,c) for i,c in enumerate(e.ORDER,1)]}
    assert e.evaluate(summary)['both_pairs_incremental_gain_supported']
    checks=[]
    for name,change in (
      ('UNKNOWN_provenance',lambda s:s['arms'][1]['acceptance_checks'].update(HIT_answer_provenance_correct=None)),
      ('missing_native_P99',lambda s:s['arms'][1]['native_TTFT_ms'].update(p99=None)),
      ('baseline_noise',lambda s:s['arms'][3]['native_TTFT_ms'].update(p99=112)),
      ('reverse_pair_regression',lambda s:s['arms'][2]['native_TTFT_ms'].update(p99=101)),
      ('CPU_relative_gate',lambda s:s['arms'][1].update(gateway_cpu_seconds_per_success=1.11)),
      ('RSS_relative_gate',lambda s:s['arms'][2].update(gateway_peak_rss_bytes=116)),
      ('RPS_relative_gate',lambda s:s['arms'][1].update(native_request_throughput={'avg':19})),
    ):
        altered=copy.deepcopy(summary);change(altered)
        assert not e.evaluate(altered)['both_pairs_incremental_gain_supported'],name
        checks.append(name)
    assert not e.evaluate({'order':list(e.ORDER),'arms':[]})['both_pairs_valid']
    with tempfile.TemporaryDirectory(prefix='pair-contract-',dir=HERE) as directory:
        root=Path(directory);assert root.resolve().is_relative_to(HERE.resolve())
        def row(label,body='same'):
            return {'label_id':label,'text_sha256':label,'cohort':'REPEAT','frozen_payload_sha256':body,
               'response_request_id':'rid-'+label,'cache_status':'MISS','layer':'NONE','provenance_verdict':'NOT_A_HIT',
               'correct_HIT':False,'actual_Do_calls':1,'native_TTFT_ms':100,'first_body_TTFT_ms':110,
               'delivery_TPOT_ms_per_Mock_unit':10}
        common=r.paired_common(root,{}, {1:[row('a'),row('b'),row('c')],2:[row('a'),row('b','changed'),row('d')]},
                               lambda xs:{'count':sum(type(v) in (int,float) for v in xs)})
        assert common[0]['common_issued_identical_input_denominator']==1
        assert common[0]['O_full_issued']==common[0]['P_full_issued']==3 and common[0]['unmatched_union_count']==3
        plan=root/'plan.json';plan.write_text(json.dumps({'order':list(e.ORDER),'campaign_root':str(root/'absent-campaign'),
          'concurrency':30,'workers':4,'record_processors':2,'issue_seconds':60}),'utf-8')
        result,verdict=r.generate(plan,root/'zero-arm-report')
        assert result['arms']==[] and not verdict['both_pairs_valid']
    # The native provenance verifier's semantic relation is independent of
    # either Go parser. Exercise it against every real recovered function HIT.
    v=load('retained_actual_native_hit_relation_test',r.BASE/'dg22-cache-c30-followup-20261105/review/verify-hit-provenance.py')
    functional=r.BASE/'pf30v2/patched/go/requests.jsonl.gz'
    proof_rows=list(v.lines(functional));grammar=v.wording.grammar_read();validated=0;ids=set()
    protocol=v.read(r.BASE/'dg22-cache-c30-followup-20261105/parser/function-protocol.json')
    cases={c['input_id']:c for c in protocol['opportunities']}
    for row in proof_rows:
        if not row['semantic_hit']:continue
        assert v.semantic_relation(row['query'],cases[row['input_id']]['source_question'],grammar)['equivalent'] is True
        validated+=1;ids.add(row['input_id'])
    assert validated==318 and len(ids)==169
    assert v.semantic_relation('unreviewed question',protocol['prime_questions'][0],grammar)['equivalent'] is None
    result={'passed':True,'negative_verdict_cases':checks,'zero_arm_report_PASS':True,
            'common_issued_exact_identity_mismatch_excluded_without_trimming_global_denominators':True,
            'all318_real_functional_HITs_accepted_by_unchanged_native_offline_relation':True,'unique_functional_HIT_IDs':169,
            'unreviewed_wording_remains_UNKNOWN':True,'new_business_requests':0,'services_started':0,
            'scope':'Evaluator/zero-arm/matching and independent question applicability checks only; no new native performance or patched native-HIT proof.'}
    (HERE/'report-validation.json').write_text(json.dumps(result,indent=2)+'\n','utf-8')
    print(json.dumps(result))


if __name__=='__main__':main()
