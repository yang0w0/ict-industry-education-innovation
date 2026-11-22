"""AST/synthetic operating-calibration checks only; no services, Go or future query data."""
import ast
import copy
import json
import math
from pathlib import Path
from unittest import mock
import hashlib

OUT=Path(__file__).resolve().parent
script=OUT/'operating_calibration_v5.py';source=script.read_text(encoding='utf-8');tree=ast.parse(source)
compile(source,str(script),'exec')
names={'require','safe_path','finite','metrics','audit_repeat_timing','latency','operating_target',
    'select_operating','candidate_options','demote_old_smoke'}
assignments={'TARGETS','GRID','METADATA_ROOTS'}
nodes=[item for item in tree.body if isinstance(item,ast.FunctionDef) and item.name in names or
    isinstance(item,ast.Assign) and any(isinstance(target,ast.Name) and target.id in assignments for target in item.targets)]
ns=dict(Path=Path,copy=copy,math=math)
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(script),'exec'),ns)
checks=[]
def check(name,fn,rejected=False):
    try:fn()
    except RuntimeError:
        if not rejected:raise
    else:
        if rejected:raise AssertionError('expected rejection: '+name)
    checks.append(dict(name=name,passed=True))

gate_call=next(node for node in ast.walk(tree) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name)
    and node.func.id=='dict' and {'prior_gate_file','prior_gate_sha256','prior_selected_options'}.issubset({kw.arg for kw in node.keywords}))
prior_options=next(kw.value for kw in gate_call.keywords if kw.arg=='prior_selected_options')
check('generic_validator_recursive_prior_gate_schema',lambda:ns['require'](
    ast.unparse(prior_options)=="original['options']",'prior gate must validate original selected smoke options'))

def item(pool=8,rate=.95,rps=40,p95=50,p99=100,qualified=True):
    return dict(pool=pool,repeat_correct_l3_hit_rate=rate,throughput_rps=rps,all_checks_pass=True,
        timing=dict(qualified=qualified,header_coverage=1 if qualified else .5,repeat_l3_ms=dict(p95=p95,p99=p99)))

check('goal_candidates_choose_highest_RPS',lambda:ns['require'](
    ns['select_operating']([item(8,rps=30),item(16,rps=45,p95=80),item(32,rps=40)])[0]['pool']==16,'wrong RPS selection'))
check('goal_tie_prefers_lower_P95',lambda:ns['require'](
    ns['select_operating']([item(8,rps=40,p95=80),item(16,rps=40,p95=50)])[0]['pool']==16,'wrong latency tie'))
check('goal_tie_then_lower_pool',lambda:ns['require'](
    ns['select_operating']([item(32),item(8)])[0]['pool']==8,'wrong pool tie'))
check('unmet_latency_with_recall_target_chooses_lowest_P95',lambda:ns['require'](
    ns['select_operating']([item(8,p95=150,rps=30),item(16,p95=200,rps=60)])[0]['pool']==8,'RPS hid missing latency target'))
check('unmet_recall_chooses_highest_hit',lambda:ns['require'](
    ns['select_operating']([item(8,rate=.8,p95=50),item(16,rate=.85,p95=500)])[0]['pool']==16,'wrong recall fallback'))
check('unqualified_missing_timing_never_wins',lambda:ns['require'](
    ns['select_operating']([item(8,rate=1,p95=0,p99=0,qualified=False),item(16)])[0]['pool']==16,'missing timing treated as zero'))
check('all_missing_timing_cannot_select',lambda:ns['select_operating']([item(8,qualified=False)]),True)
check('operating_target_false_for_missing_header',lambda:ns['require'](
    not ns['operating_target'](item(8,rate=1,p95=0,p99=0,qualified=False)),'invalid timing attained target'))

base={'score.threshold':.7,'score.margin':.06,'rerank_candidates':2,'vector_store.hnsw_ef':256,
    'disable_vector_snapshot_warm':False,'max_concurrent_queries':32,'acquire_timeout_ms':100,
    'execution_core':'staged','query_budget_ms':1000}
candidate=ns['candidate_options'](base,8,25)
check('only_pool_wait_change',lambda:ns['require'](
    {key for key in base if base[key]!=candidate[key]}=={'max_concurrent_queries','acquire_timeout_ms'} and
    candidate['disable_vector_snapshot_warm'] is False,'another option changed'))
check('original_options_not_mutated',lambda:ns['require'](base['max_concurrent_queries']==32,'parent options mutated'))
check('unregistered_pool_rejected',lambda:ns['candidate_options'](base,4,2),True)
bad=dict(base,rerank_candidates=1)
check('rerank1_still_forbidden',lambda:ns['candidate_options'](bad,8,25),True)

old=[dict(folder='quality',role='quality'),dict(folder='smoke',role='selected_c1_smoke')]
demoted=ns['demote_old_smoke'](old)
check('old_smoke_demoted_only_in_new_gate',lambda:ns['require'](
    old[1]['role']=='selected_c1_smoke' and demoted[1]['role']=='matrix' and demoted[0]['role']=='quality','old gate mutated'))

for value in [None,'','NaN','inf','-1','not-a-number',True]:
    record=dict(cohort='REPEAT',client_request_id='c',l3_ms=None,correct_l3_hit=True)
    headers={} if value is None else {'X-Semantic-Query-Ms':value}
    native=[dict(metadata=dict(x_request_id='c'),trace_data=dict(response_headers=headers))]
    audit=ns['audit_repeat_timing']([record],native,ns['metrics']([]))
    check('header_missing_invalid_not_zero_'+str(value),lambda audit=audit:ns['require'](
        not audit['qualified'] and audit['header_coverage']==0,'bad header became valid timing'))
record=dict(cohort='REPEAT',client_request_id='c',l3_ms=0.0,correct_l3_hit=True)
native=[dict(metadata=dict(x_request_id='c'),trace_data=dict(response_headers={'X-Semantic-Query-Ms':'0'}))]
audit=ns['audit_repeat_timing']([record],native,ns['metrics']([0]))
check('measured_zero_is_valid',lambda:ns['require'](audit['qualified'] and audit['repeat_l3_ms']['n']==1,'real zero lost'))
record=dict(cohort='REPEAT',client_request_id='c',l3_ms=11,correct_l3_hit=True)
native=[dict(metadata=dict(x_request_id='c'),trace_data=dict(response_headers={'x-semantic-query-ms':'10'}))]
audit=ns['audit_repeat_timing']([record],native,ns['metrics']([10]))
check('header_metric_mismatch_rejected',lambda:ns['require'](not audit['qualified'],'metric mismatch accepted'))
record=dict(cohort='REPEAT',client_request_id='c',l3_ms=10,correct_l3_hit=True)
audit=ns['audit_repeat_timing']([record],native,ns['metrics']([11]))
check('group_metric_mismatch_rejected',lambda:ns['require'](not audit['qualified'],'group mismatch accepted'))
records=[dict(cohort='REPEAT',client_request_id='hit',l3_ms=10,correct_l3_hit=True),
    dict(cohort='REPEAT',client_request_id='miss',l3_ms=900,correct_l3_hit=False)]
native=[dict(metadata=dict(x_request_id=row['client_request_id']),trace_data=dict(response_headers={'x-semantic-query-ms':str(row['l3_ms'])})) for row in records]
audit=ns['audit_repeat_timing'](records,native,ns['metrics']([10,900]))
check('headline_includes_all_repeat_not_just_HIT',lambda:ns['require'](
    audit['qualified'] and audit['repeat_l3_ms']['p95']==900 and audit['correct_hit_l3_ms']['p95']==10,'HIT-only latency used as headline'))
check('duplicate_native_ID_rejected',lambda:ns['audit_repeat_timing'](records,native+[native[0]],ns['metrics']([10,900])),True)

for path in ['fresh-v5','fresh-v5/queries.jsonl','epoch-v5/reserve','epoch-v5/reserve/manifest.json',
    'epoch-v5/nested/reserve-private/metadata.json','../outside.json']:
    check('future_outside_path_rejected_'+path,lambda path=path:ns['safe_path'](OUT,path),True)
for path in ['epoch-v5/provider-selection.json','v5-format-audit/counts.json','v5-output-helper-proof/REPORT.md']:
    check('known_metadata_path_allowed_'+path,lambda path=path:ns['require'](
        ns['safe_path'](OUT,path,True)==(OUT/path).resolve(),'known metadata rejected'))
check('authenticated_old_runtime_path_allowed',lambda:ns['require'](
    ns['safe_path'](OUT,'v5-cal-full-quality/result.json')==(OUT/'v5-cal-full-quality/result.json').resolve(),'old runtime evidence rejected'))
check('unregistered_metadata_root_rejected',lambda:ns['safe_path'](OUT,'dependencies/config.json',True),True)
alias=(OUT/'epoch-v5/symlink-audit.json').resolve();future=(OUT/'fresh-v5/queries.jsonl').resolve();resolve=Path.resolve
def mapped(path,*args,**kwargs):
    result=resolve(path,*args,**kwargs)
    return future if result==alias else result
with mock.patch.object(Path,'resolve',mapped):
    check('resolved_alias_into_future_rejected',lambda:ns['safe_path'](OUT,'epoch-v5/symlink-audit.json',True),True)

result=dict(state='PASS_AST_SYNTHETIC_ONLY',script_sha256=hashlib.sha256(script.read_bytes()).hexdigest(),
    checks=checks,count=len(checks),HTTP_requests=0,Go_commands=0,future_query_contents_parsed=0,
    source_or_old_cal_modified=False,service_helpers_imported=False)
(OUT/'epoch-v5/operating-calibration-v5-static-checks.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(dict(state=result['state'],checks=len(checks),HTTP_requests=0,Go_commands=0,future_query_contents_parsed=0)))
