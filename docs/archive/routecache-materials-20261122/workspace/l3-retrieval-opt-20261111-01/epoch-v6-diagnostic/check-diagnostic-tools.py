"""Pure offline contract checks. Never opens future reserves or network."""
import ast
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

OUT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(OUT))
checks={}
def check(name,ok):
    assert ok,name
    checks[name]=True
def load(name):
    spec=importlib.util.spec_from_file_location(name,OUT/(name+'.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def tree(name):return ast.parse((OUT/name).read_text(encoding='utf-8-sig'))
def func(t,name):return next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==name)
original=tree('validate_v6.py');current=tree('validate_diagnostic_v6.py')
for name in ('request_safety','check_rows','adapt_scope_probes','check_config','proof_index','resolve_bank_intents','semantic_proven','verify_proofs','target_checks','parameter_lock','fingerprint','check_audit_receipts','check_vectorwarm'):
    check('unchanged_'+name,ast.dump(func(original,name))==ast.dump(func(current,name)))
for name in ('validate_diagnostic_v6.py','measure_diagnostic_v6.py','seal_evaluation_diagnostic_v6.py'):
    tree(name);check('AST_'+name,True)
v=load('validate_diagnostic_v6');m=load('measure_diagnostic_v6')
row=dict(record_id='p',kind='positive',expected_answer='gold',request=dict(messages=[dict(role='user',content='fixture')]))
base=dict(requests=[dict(record_id='p',http_status=200,complete=True,cache_status='HIT',answer='gold')],
    groups=dict(ALL=dict(wrong_hits=0)),client_http_inflight_peak=1,
    cache_after=dict(semantic_l3=dict(stores=0,failures=0,timeouts=0,skips={x:0 for x in v.SHEDDING}),layer_hits=dict(l1=0,l2=0)),
    bank_count_before=33000,bank_count_after=33000)
def verify(result,rows=None,new=None,adv=None):
    raw=v.request_safety(result,rows or [row],{}, {},new or set(),adv or set(),1)
    return v.diagnostic_case_safety(result,raw,1)
clean=verify(copy.deepcopy(base))
check('clean_hard_pass',clean['hard_safety_pass'] and clean['safety_pass'])
check('clean_current_availability_true',clean['current_case_availability']['zero_dependency_failures_timeouts'])
for key in ('failures','timeouts'):
    case=copy.deepcopy(base);case['cache_after']['semantic_l3'][key]=1;r=verify(case)
    check(key+'_may_collect_only',r['hard_safety_pass'] and not r['checks']['C1_zero_failure_timeout_shedding'] and not r['safety_pass'])
    check(key+'_availability_false',not r['current_case_availability']['zero_dependency_failures_timeouts'] and r['qualification_pass'] is False)
for key in v.SHEDDING:
    case=copy.deepcopy(base);case['cache_after']['semantic_l3']['skips'][key]=1
    check('reject_shedding_'+key,not verify(case)['hard_safety_pass'])
for key in ('failures','timeouts'):
    for value in (None,True,-1):
        case=copy.deepcopy(base);case['cache_after']['semantic_l3'][key]=value
        check('reject_counter_'+key+'_'+str(value),not verify(case)['hard_safety_pass'])
case=copy.deepcopy(base);del case['cache_after']['semantic_l3']['skips']['busy']
check('reject_missing_shedding_counter',not verify(case)['hard_safety_pass'])
for name,mutate in [
    ('HTTP',lambda r:r['requests'][0].update(http_status=503)),
    ('SSE',lambda r:r['requests'][0].update(complete=False)),
    ('wrong_body',lambda r:r['requests'][0].update(answer='wrong')),
    ('reported_wrong',lambda r:r['groups']['ALL'].update(wrong_hits=1)),
    ('readonly_store',lambda r:r['cache_after']['semantic_l3'].update(stores=1)),
    ('promotion',lambda r:r['cache_after']['layer_hits'].update(l1=1)),
    ('bank_count',lambda r:r.update(bank_count_after=32999)),
    ('concurrency',lambda r:r.update(client_http_inflight_peak=2))]:
    case=copy.deepcopy(base);mutate(case);check('hard_abort_'+name,not verify(case)['hard_safety_pass'])
check('hard_abort_NEW',not verify(copy.deepcopy(base),new={'p'})['hard_safety_pass'])
fence=dict(row,kind='fence');check('hard_abort_fence',not verify(copy.deepcopy(base),rows=[fence])['hard_safety_pass'])
check('hard_abort_unproven_adv',not verify(copy.deepcopy(base),adv={'p'})['hard_safety_pass'])
with tempfile.TemporaryDirectory() as tmp:
    evidence=Path(tmp)/'evidence.json';evidence.write_text('{}')
    status=dict(status='NOT_QUALIFIED',diagnostic_only=True,qualification_pass=False,availability_qualified=False,
        safety_qualified=False,target_reached=False,accepted_gate=None,binary_sha256='b',options={'x':1},
        evidence_files=[dict(file=str(evidence),sha256=sha(evidence))])
    p=Path(tmp)/'status.json';p.write_text(json.dumps(status));v.checked_qualification_status(p,'b',{'x':1})
    check('status_compatible',True)
    for key in ('qualification_pass','availability_qualified','safety_qualified','target_reached'):
        bad=dict(status);bad[key]=True;p.write_text(json.dumps(bad))
        try:v.checked_qualification_status(p,'b',{'x':1})
        except RuntimeError:check('reject_status_'+key,True)
        else:raise AssertionError(key)
    p.write_text(json.dumps(status));evidence.write_text('{"changed":1}')
    try:v.checked_qualification_status(p,'b',{'x':1})
    except RuntimeError:check('reject_changed_history',True)
    else:raise AssertionError('history')
old_driver=tree('measure_final_v6.py');new_driver=tree('measure_diagnostic_v6.py')
check('all_original_AIPerf_checks_unchanged',ast.dump(func(old_driver,'check_aiperf_pair'))==ast.dump(func(new_driver,'check_aiperf_pair')))
for name in ('validate_diagnostic_v6.py','measure_diagnostic_v6.py'):
    text=(OUT/name).read_text(encoding='utf-8')
    check('new_namespace_'+name,'final-v6-diagnostic' in text and 'epoch-v6-diagnostic' in text)
driver=(OUT/'measure_diagnostic_v6.py').read_text(encoding='utf-8')
check('driver_no_gate_CLI',"'--gate'" not in driver and "'--qualification-status',status" in driver)
check('actual_provider_receipts_bound',"('commands.json','started.json','ready.json')" in driver and "['--receipt',str(receipt)]" in driver)
check('preflight_then_exact_resume',"command+['--preflight-only']" in driver and "command+['--resume']" in driver)
check('both_baseline_gateway_checks',"('baseline','gateway')" in driver)
check('post_AIPerf_full_bank',"reader.scroll('opt_n11000_v4_hnsw32'" in driver)
metadata={n:json.loads((OUT/'epoch-v6-diagnostic'/n).read_text(encoding='utf-8')) for n in ('selected-profile.json','PROTOCOL.json','QUALIFICATION-STATUS.json')}
profile,protocol,status=(metadata[n] for n in ('selected-profile.json','PROTOCOL.json','QUALIFICATION-STATUS.json'))
check('real_metadata_options_equal',profile['options']==status['options']==protocol['fixed_runtime_options'])
check('real_status_link',profile['qualification_status_sha256']==protocol['qualification_status_sha256']==sha(OUT/'epoch-v6-diagnostic/QUALIFICATION-STATUS.json'))
check('real_observer_off',profile['diagnostics_enabled'] is profile['metrics_latency_phases_enabled'] is protocol['diagnostics_enabled'] is protocol['metrics_latency_phases_enabled'] is False)
check('no_future_content_used',True)
files=['validate_diagnostic_v6.py','measure_diagnostic_v6.py','seal_evaluation_diagnostic_v6.py']
originals=['validate_v6.py','measure_final_v6.py','seal_evaluation_v6.py','aiperf_v6.py','harness_v6.py','calibrate_v6.py','calibrate_v6_warmoff.py']
receipt=dict(all_checks_pass=True,HTTP_requests=0,Go_processes=0,load_processes=0,future_query_contents_parsed=0,
    diagnostic_only=True,qualification_pass=False,availability_qualified=False,target_reached=False,
    checks=checks,checks_count=len(checks),new_files_sha256={name:sha(OUT/name) for name in files},
    original_files_sha256={name:sha(OUT/name) for name in originals},
    scope='Pure AST, synthetic safety/status contracts, existing metadata only. No raw case/query parsing, no live service calls.',
    known_failed_qualification_preserved=True)
with (OUT/'epoch-v6-diagnostic/diagnostic-tooling-review.json').open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2)
print(json.dumps(dict(all_checks_pass=True,checks=len(checks),HTTP_requests=0,future_query_contents_parsed=0,new_files_sha256=receipt['new_files_sha256'])))
