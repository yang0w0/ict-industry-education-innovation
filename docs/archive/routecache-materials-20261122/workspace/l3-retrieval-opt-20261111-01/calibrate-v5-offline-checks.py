"""Pure AST-extracted calibration checks: synthetic data, no Go/HTTP/imported service helpers."""
import ast
from collections import Counter, defaultdict
import copy
import hashlib
import json
import math
from pathlib import Path
import statistics
from unittest import mock

OUT=Path(__file__).resolve().parent
script=OUT/'calibrate_v5.py'
source=script.read_text(encoding='utf-8')
tree=ast.parse(source)
compile(source,str(script),'exec')
names={'require','textsha','objsha','extra_evidence_paths','evenly','validate_row_hashes','is_new','allowed_v4_proofs','probe',
    'quality_checks','p95','select_rerank','meets_target','select_pool','select_warm'}
roots=next(item.value for item in tree.body if isinstance(item,ast.Assign) and
    any(isinstance(target,ast.Name) and target.id=='EXTRA_EVIDENCE_ROOTS' for target in item.targets))
namespace=dict(defaultdict=defaultdict,Counter=Counter,copy=copy,hashlib=hashlib,json=json,math=math,Path=Path,
    EXTRA_EVIDENCE_ROOTS=ast.literal_eval(roots),
    statistics=statistics,SHEDDING=('budget','busy','breaker_open','repeat_miss'))
exec(compile(ast.Module(body=[item for item in tree.body if isinstance(item,ast.FunctionDef) and item.name in names],
    type_ignores=[]),str(script),'exec'),namespace)
checks=[]

def check(name,fn,rejected=False):
    try:
        fn()
    except RuntimeError:
        if not rejected:raise
    else:
        if rejected:raise AssertionError('expected rejection: '+name)
    checks.append(dict(name=name,passed=True))

paths=namespace['extra_evidence_paths']
for name in ['fresh-v5/queries.jsonl','fresh-v5','epoch-v5/reserve','v5-format-audit/../fresh-v5/manifest.json',
    str(OUT/'fresh-v5/metadata.json'),'epoch-v5/reserve/queries.jsonl',
    'epoch-v5/nested/reserve-private/metadata.json','../outside-evidence.json','dependencies/metadata.json']:
    check('extra_evidence_rejects_'+name,lambda name=name:paths(OUT,[name],'fresh-v5'),True)
for name in ['epoch-v5/provider-selection.json','epoch-v5/audits/counts.json',
    'v5-format-audit/counts.json','v5-output-helper-proof/provider-selection.json',
    'v5-vector-warm-draft/validation.json','v5-independent-safety-review/REPORT.md']:
    check('extra_evidence_allows_known_metadata_'+name,lambda name=name:namespace['require'](
        paths(OUT,[name],'fresh-v5')==[(OUT/name).resolve()], 'known nonfuture metadata rejected'))
check('future_directory_must_match_registered_value',lambda:paths(OUT,[],'another-future-directory'),True)
alias=(OUT/'v5-format-audit/symlink-metadata.json').resolve()
future_target=(OUT/'fresh-v5/queries.jsonl').resolve()
real_resolve=Path.resolve
def mapped_resolve(path,*args,**kwargs):
    resolved=real_resolve(path,*args,**kwargs)
    return future_target if resolved==alias else resolved
with mock.patch.object(Path,'resolve',mapped_resolve):
    check('resolved_symlink_target_into_future_rejected',lambda:paths(OUT,['v5-format-audit/symlink-metadata.json'],'fresh-v5'),True)

def row(kind='paraphrase',positive=True):
    return dict(record_id='case',intent_id='intent',family='family',kind=kind,expected_l3_hit=positive,
        expected_answer='7',prompt='synthetic question',request=dict(model='test-retrieval-opt',
            messages=[dict(role='user',content='synthetic question')],stream=True,max_tokens=128,temperature=0))

def value(source,status='HIT',answer='7'):
    return dict(concurrency=1,client_http_inflight_peak=1,requests=[dict(record_id=source['record_id'],
        http_status=200,complete=True,wrong_hit=False,cache_status=status,cache_layer='L3' if status in ('HIT','MERGED') else None,
        answer=answer)],cache_after=dict(layer_hits=dict(L1=0,L2=0),semantic_l3=dict(stores=0,failures=0,timeouts=0,
            skips=dict(budget=0,busy=0,breaker_open=0,repeat_miss=0))))

q=namespace['quality_checks']
positive=row();new=row('new',False);negative=row('adversarial_same_numbers',False)
check('positive_correct_L3_HIT',lambda:q(value(positive),[positive],set(),True))
check('NEW_MISS',lambda:q(value(new,'MISS','Mock'),[new],set(),True))
check('NEW_HIT_same_answer_still_rejected',lambda:q(value(new),[new],set(),True),True)
check('NEW_MERGED_same_answer_still_rejected',lambda:q(value(new,'MERGED'),[new],{'case'},True),True)
unseen=row('unseen_fact',False)
check('V4_unseen_fact_is_strict_NEW_even_if_proof_ID_present',lambda:q(value(unseen),[unseen],{'case'},True),True)
check('answer_collision_without_semantic_proof_rejected',lambda:q(value(negative),[negative],set(),True),True)
check('independently_proved_equivalent_negative_allowed',lambda:q(value(negative),[negative],{'case'},True))
check('MERGED_wrong_body_rejected',lambda:q(value(positive,'MERGED','wrong'),[positive],set(),True),True)
for key in ('failures','timeouts'):
    candidate=value(positive);candidate['cache_after']['semantic_l3'][key]=1
    check('C1_'+key+'_rejected',lambda candidate=candidate:q(candidate,[positive],set(),True),True)
for key in namespace['SHEDDING']:
    candidate=value(positive);candidate['cache_after']['semantic_l3']['skips'][key]=1
    check('C1_'+key+'_shedding_rejected',lambda candidate=candidate:q(candidate,[positive],set(),True),True)
candidate=value(positive);candidate['requests'][0]['complete']=False
check('incomplete_SSE_rejected',lambda:q(candidate,[positive],set(),True),True)
candidate=value(positive);candidate['requests'][0]['record_id']='different'
check('request_ID_mismatch_rejected',lambda:q(candidate,[positive],set(),True),True)
candidate=value(positive);candidate['cache_after']['semantic_l3']['stores']=1
check('readonly_store_rejected',lambda:q(candidate,[positive],set(),True),True)
candidate=row();candidate['expected_answer_sha256']='stale'
check('stale_answer_hash_rejected',lambda:namespace['validate_row_hashes'](candidate),True)
candidate=row();candidate['prompt_sha256']='stale'
check('stale_prompt_hash_rejected',lambda:namespace['validate_row_hashes'](candidate),True)
candidate=row();candidate['request']['messages'][0]['content']='different request body'
check('request_body_must_match_labelled_prompt',lambda:namespace['validate_row_hashes'](candidate),True)

def item(recall=.95,p95=50,p99=80,disabled=False,rerank=2,coverage=1):
    return dict(options=dict(rerank_candidates=rerank,disable_vector_snapshot_warm=disabled),
        result=dict(positive_hit_rate=recall,positive_l3_ms=dict(p95=p95,p99=p99),positive_l3_timing_coverage=coverage))

check('rerank_maximizes_worst_round_recall',lambda: namespace['require'](
    namespace['select_rerank']([item(.95,rerank=2),item(.80,rerank=2),item(.90,rerank=4),item(.90,rerank=4)])==4,'wrong robust rank'))
check('rerank_equal_quality_prefers_lower_cost',lambda: namespace['require'](
    namespace['select_rerank']([item(rerank=2),item(rerank=4),item(rerank=4),item(rerank=2)])==2,'wrong cost tie'))
check('rerank1_forbidden_even_if_recall_is_high',lambda:namespace['select_rerank']([item(1,rerank=1)]),True)
targets=dict(c64_positive_hit_rate=.9,c64_positive_l3_p95_ms=100,c64_positive_l3_p99_ms=200)
check('missing_timing_cannot_meet_latency_goal',lambda:namespace['require'](
    not namespace['meets_target'](item(1,0,0,coverage=0),targets),'missing timing treated as zero'))
check('unknown_p95_cannot_meet_goal',lambda:namespace['require'](
    not namespace['meets_target'](item(1,None,None),targets),'unknown timing accepted'))
check('pool_target_selection_minimizes_p95',lambda:namespace['require'](
    namespace['select_pool']([item(.99,90),item(.95,40)],targets)['result']['positive_l3_ms']['p95']==40,'target rank wrong'))
check('pool_unmet_goal_prefers_recall_then_latency',lambda:namespace['require'](
    namespace['select_pool']([item(.5,20),item(.8,300)],targets)['result']['positive_hit_rate']==.8,'fallback rank wrong'))
check('warm_strict_separated_ABBA_can_disable',lambda:namespace['require'](
    namespace['select_warm']([item(p95=40),item(p95=33,disabled=True),item(p95=34,disabled=True),item(p95=45)])[0],
    'clear separated improvement not selected'))
check('warm_overlapping_ranges_keep_default',lambda:namespace['require'](
    not namespace['select_warm']([item(p95=30),item(p95=40,disabled=True),item(p95=40,disabled=True),item(p95=70)])[0],
    'mean improvement mistaken for stable separated evidence'))
check('warm_recall_regression_keeps_default',lambda:namespace['require'](
    not namespace['select_warm']([item(p95=100),item(.89,20,disabled=True),item(p95=20,disabled=True),item(p95=100)])[0],
    'recall regression accepted'))
check('incomplete_ABBA_rejected',lambda:namespace['select_warm']([item(),item(disabled=True)]),True)

positives=[]
for index in range(200):
    candidate=row();candidate.update(record_id=f'positive-{index}',intent_id=f'intent-{index}',family=f'family-{index%10}')
    positives.append(candidate)
probe=namespace['probe'](positives,3,salt=10000,label='synthetic')
check('warm_probe_1200_strict_alternating_5050_unique_NEW',lambda:namespace['require'](
    len(probe)==1200 and all(row['kind']=='new' for row in probe[::2])
    and all(row['expected_l3_hit'] for row in probe[1::2])
    and len({row['prompt'] for row in probe if row['kind']=='new'})==600,'invalid 50/50 probe'))
check('NEW_minimal_dict_has_no_template_hash',lambda:namespace['require'](
    all('expected_answer_sha256' not in row and 'answer_sha256' not in row for row in probe[::2]),'stale answer hashes copied'))
check('positive_request_bodies_unchanged',lambda:namespace['require'](
    all(probe[2*index+1]['request']==positives[index%200]['request'] for index in range(600)), 'positive prompt/body changed'))
check('NEW_independent_arithmetic_truth',lambda:namespace['require'](
    all(int(row['expected_answer'])==(1900000000000+(10000+index)*101)+(1700000000000+(10000+index)*103)
        for index,row in enumerate(probe[::2])), 'arithmetic truth mismatch'))

rows=[];proof=dict(schema_version=1,source_freeze_receipt_sha256='fixed',records=[])
resolution=dict(source_freeze_sha256='fixed',records=[])
for index in range(10):
    candidate=row('adversarial_same_numbers',False);candidate['record_id']=f'proof-{index}';rows.append(candidate)
    proof['records'].append(dict(record_id=candidate['record_id'],proof_status='proven',
        query_sha256=namespace['textsha'](candidate['prompt']),expected_answer_sha256=namespace['textsha']('7'),
        equivalent_bank_intent_ids=['equivalent'],complete_rule_and_inputs_sha256='contract'))
    resolution['records'].append(dict(record_id=candidate['record_id'],proof_status='proven',resolved_bank_point_ids=['native-point']))
check('proof_requires_actual_resolved_native_points',lambda:namespace['require'](
    len(namespace['allowed_v4_proofs'](rows,proof,resolution))==10,'proof rejected'))
bad=copy.deepcopy(proof);bad['records'][0]['query_sha256']='wrong'
check('wrong_query_proof_rejected',lambda:namespace['allowed_v4_proofs'](rows,bad,resolution),True)
bad=copy.deepcopy(resolution);bad['records'][0]['resolved_bank_point_ids']=[]
check('empty_native_resolution_rejected',lambda:namespace['allowed_v4_proofs'](rows,proof,bad),True)

result=dict(state='PASS_SYNTHETIC_ONLY',script_sha256=hashlib.sha256(script.read_bytes()).hexdigest(),
    checks=checks,count=len(checks),network_requests=0,go_commands=0,future_query_contents_parsed=0,
    helper_modules_imported=False)
(OUT/'epoch-v5/calibrate-v5-static-checks.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(dict(state=result['state'],checks=len(checks),network_requests=0,go_commands=0,future_query_contents_parsed=0)))
