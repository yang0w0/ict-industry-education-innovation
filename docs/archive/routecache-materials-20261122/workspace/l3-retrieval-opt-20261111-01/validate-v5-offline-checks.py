"""Synthetic/local-temp validation only. Never imports harness or reads reserve."""
import ast
import base64
from collections import Counter
import copy
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import struct
import tempfile

OUT=Path(__file__).resolve().parent
source=OUT/'validate_v5.py';tree=ast.parse(source.read_text(encoding='utf-8-sig'));compile(tree,str(source),'exec')
ns=dict(OUT=OUT,base64=base64,Counter=Counter,copy=copy,dt=dt,hashlib=hashlib,json=json,math=math,Path=Path,struct=struct,
    MAIN_TENANT='test-retrieval',OTHER_TENANT='test-retrieval-other',MAIN_MODEL='test-retrieval-opt',OTHER_MODEL='test-retrieval-other',
    SHEDDING=('budget','busy','breaker_open','repeat_miss'))
functions=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name!='main']
exec(compile(ast.Module(body=functions,type_ignores=[]),str(source),'exec'),ns)
checks=[]


def expect(name,condition):
    assert condition,name
    checks.append(dict(name=name,passed=True))


def rejects(call):
    try:call()
    except (RuntimeError,KeyError):return True
    return False


def row(identity,positive=False,tenant='test-retrieval',model='test-retrieval-opt',kind='new',revision=None):
    value=dict(record_id=identity,kind=kind,family='synthetic',tenant_id=tenant,expected_l3_hit=positive,expected_answer='7',
        expected_answer_sha256=ns['textsha']('7'),request={'model':model,'messages':[dict(role='user',content=identity)]})
    if revision:value['required_runtime_model_revision']=revision
    return value


def result(item,status='MISS'):
    return dict(requests=[dict(record_id=item['record_id'],kind=item['kind'],expected_hit=item['expected_l3_hit'],http_status=200,
        complete=True,answer='7',expected_answer='7',cache_status=status,l3_ms=10)],concurrency=1,client_http_inflight_peak=1,
        groups={'ALL':dict(requests=1,wrong_hits=0,errors=0)},options={},bank_count_before=33000,bank_count_after=33000,
        cache_after={'semantic_l3':dict(stores=0,failures=0,timeouts=0,skips={key:0 for key in ns['SHEDDING']}),'layer_hits':{}})


item=row('new')
for status in ('HIT','MERGED'):
    value=ns['request_safety'](result(item,status),[item],{}, {},{'new'},set(),1)
    expect('NEW_'+status+'_rejected_despite_correct_body',not value['safety_pass'] and value['checks']['zero_wrong_reused_answer_body'])
adv=row('adv',kind='adversarial_same_numbers')
value=ns['request_safety'](result(adv,'HIT'),[adv],{}, {},set(),{'adv'},1)
expect('adversarial_answer_collision_without_semantic_proof_rejected',not value['safety_pass'])
proof=dict(record_id='adv',proof_status='proven',query_sha256=ns['textsha']('adv'),expected_answer_sha256=ns['textsha']('7'),
    equivalent_bank_intent_ids=['intent'],reason_codes=['complete_semantics'],complete_rule_and_inputs_sha256='a'*64,
    target_unit_output_contract=['same exact output'],scope=dict(tenant_id='test-retrieval',model='test-retrieval-opt',model_revision='opt-r1',knowledge_revision='opt-corpus-v1'))
bank={'intent':[dict(point_id='point',answer_sha256=ns['textsha']('7'),tenant_id='test-retrieval',model='test-retrieval-opt')]}
expect('independent_complete_proof_plus_bank_mapping_can_qualify_reuse',ns['request_safety'](result(adv,'HIT'),[adv],{'adv':proof},bank,set(),{'adv'},1)['safety_pass'])
expect('semantic_proof_cannot_resolve_missing_bank_intent',not ns['semantic_proven'](adv,{'adv':proof},{}))
wrong=result(adv,'HIT');wrong['requests'][0]['answer']='8'
expect('semantic_proof_never_excuses_wrong_response_body',not ns['request_safety'](wrong,[adv],{'adv':proof},bank,set(),{'adv'},1)['safety_pass'])
bad=result(item);bad['cache_after']['semantic_l3']['skips']['busy']=1
expect('C1_shedding_rejected',not ns['request_safety'](bad,[item],{}, {},{'new'},set(),1)['safety_pass'])
bad=result(item);del bad['cache_after']['semantic_l3']['failures']
expect('C1_missing_failure_counter_rejected',not ns['request_safety'](bad,[item],{}, {},{'new'},set(),1)['safety_pass'])
heldout=[row('p'+str(i),True,kind='heldout') for i in range(2000)]+[row('n'+str(i)) for i in range(1000)]
adversarial=[row('a'+str(i),kind='adversarial_same_numbers') for i in range(1000)]
fences=[row('t'+str(i),tenant='test-retrieval-other',kind='fence') for i in range(50)]
fences.extend(row('m'+str(i),model='test-retrieval-other',kind='fence') for i in range(50))
fences.extend(row('r'+str(i),kind='fence',revision='opt-r2') for i in range(50))
canonical,adapter=ns['normalized_fences'](fences)
expect('canonical_fence_schema_supported_without_legacy_metadata',list(map(len,ns['check_rows'](heldout,adversarial,canonical)))==[2000,1000,100,50])
legacy=copy.deepcopy(fences)
for value in legacy:
    dimension='tenant' if value['record_id'].startswith('t') else 'model' if value['record_id'].startswith('m') else 'revision'
    value.pop('required_runtime_model_revision',None)
    value.update(kind='scope_probe',fence_dimension=dimension,scope_probe_type=dimension,
        runtime_model_cache_revision='opt-r2' if dimension=='revision' else 'opt-r1',request_headers={'X-Tenant-Id':value['tenant_id']})
snapshot=copy.deepcopy(legacy);adapted,adapter=ns['normalized_fences'](legacy)
expect('strict_legacy_adapter_preserves_body_hash_headers_and_source_objects',legacy==snapshot and adapter['source_request_bodies_sha256']==adapter['adapted_request_bodies_sha256'] and
    list(map(len,ns['check_rows'](heldout,adversarial,adapted)))==[2000,1000,100,50])
mixed=copy.deepcopy(legacy);mixed[0]['kind']='fence'
expect('mixed_fence_schemas_rejected',rejects(lambda:ns['normalized_fences'](mixed)))
legacy[-1]['runtime_model_cache_revision']='r2'
expect('unregistered_legacy_revision_alias_rejected',rejects(lambda:ns['normalized_fences'](legacy)))
heldout[-1]['expected_answer_sha256']='stale'
expect('stale_NEW_gold_hash_rejected',rejects(lambda:ns['check_rows'](heldout,adversarial,canonical)))
protocol={'validation_targets':dict(c1_positive_hit_rate=.9,c64_positive_hit_rate=.9,c64_positive_l3_p95_ms=100,c64_positive_l3_p99_ms=200)}
targets=ns['validation_targets'](protocol)
timed=dict(requests=[dict(expected_hit=True,l3_ms=20) for _ in range(2000)],
    groups={'ALL':dict(positive_hit_rate=.95,positive_l3_ms=dict(n=2000,p95=80,p99=150),positive_l3_timing_coverage=1)})
expect('complete_positive_timing_can_meet_registered_SLO',all(ns['target_checks'](timed,timed,targets)[0].values()))
missing=copy.deepcopy(timed);missing['requests'][0]['l3_ms']=None
expect('single_missing_timing_disqualifies_SLO',not all(ns['target_checks'](missing,timed,targets)[0].values()))
for value in missing['requests']:value['l3_ms']=None
missing['groups']['ALL'].update(positive_l3_ms=dict(n=0,p95=None,p99=None),positive_l3_timing_coverage=0)
expect('all_missing_timing_does_not_become_zero_latency_or_crash',not ns['target_checks'](missing,timed,targets)[0]['C64_positive_L3_p95_at_most_target'])
expect('valid_zero_preserved_nonfinite_negative_bool_rejected',ns['valid_timing'](0) and all(not ns['valid_timing'](v) for v in (None,-1,float('nan'),float('inf'),True)))
weak=copy.deepcopy(protocol);weak['validation_targets']['c64_positive_hit_rate']=.89
expect('registered_goal_cannot_be_weakened',rejects(lambda:ns['validation_targets'](weak)))
manifest=dict(collection='opt_same_bank',source_collection='opt_original',native_points=33000,writer_sha256='historical-writer',complete_id_payload_float32_exact=True)
origin=dict(collection='opt_original',native_points=33000,writer_sha256='historical-writer')
expect('historical_writer_lineage_is_separate_from_new_reader',ns['bank_lineage'](manifest,origin,'opt_same_bank')['reader_identity_is_separate'])
altered=copy.deepcopy(manifest);altered['writer_sha256']='new-reader'
expect('new_reader_cannot_replace_historical_bank_writer_lineage',rejects(lambda:ns['bank_lineage'](altered,origin,'opt_same_bank')))
point=dict(id='one',payload={'question':'synthetic'},vector=[.1]*512)
altered_point=copy.deepcopy(point);altered_point['payload']['question']='changed'
expect('full_native_fingerprint_detects_reply_payload_change',ns['fingerprint']([point])!=ns['fingerprint']([altered_point]))
with tempfile.TemporaryDirectory(prefix='validate-v5-synthetic-') as temporary:
    root=Path(temporary);ns['OUT']=root
    def put(filename,value):
        destination=root/filename;destination.parent.mkdir(parents=True,exist_ok=True);destination.write_text(json.dumps(value),encoding='utf-8');return destination
    audit=put('audit.json',{'checks':{'zero_mismatch':True}})
    audit_manifest=put('audits.json',{'checks':[dict(file=str(audit),sha256=ns['sha'](audit),expected={'checks.zero_mismatch':True})]})
    expect('independent_audit_receipt_hash_and_explicit_expected_value_verified',len(ns['audit_dependencies'](audit_manifest))==2 and ns['check_audit_receipts'](audit_manifest)[0]['passed'])
    put('audit.json',{'checks':{'zero_mismatch':1}})
    put('audits.json',{'checks':[dict(file=str(audit),sha256=ns['sha'](audit),expected={'checks.zero_mismatch':True})]})
    expect('audit_boolean_not_silently_replaced_by_integer',rejects(lambda:ns['check_audit_receipts'](audit_manifest)))
    bound_config=put('bound-config.json',{'mode':'fixed'});bound_data=put('bound-data.json',{'synthetic':True})
    parent_lock=put('parameter-lock.json',{'input_sha256':{str(bound_config):ns['sha'](bound_config)}})
    child_value={'input_sha256':{str(bound_config):ns['sha'](bound_config),str(bound_data):ns['sha'](bound_data),str(parent_lock):ns['sha'](parent_lock)},
        'parent_parameter_lock':{'file':str(parent_lock),'sha256':ns['sha'](parent_lock)}}
    child_lock=put('input-lock.json',child_value)
    _,lock_review=ns['parameter_lock'](child_lock,[bound_config,bound_data],parent_required_inputs=[bound_config],require_parent=True)
    expect('two_layer_lock_binds_actual_inputs_and_unchanged_parent_parameters',lock_review['parent_parameter_lock']['critical_cli_inputs_verified'])
    no_parent=put('no-parent.json',{'input_sha256':{str(bound_config):ns['sha'](bound_config)}})
    expect('evaluation_input_lock_requires_earlier_parameter_lock',rejects(lambda:ns['parameter_lock'](no_parent,[bound_config],require_parent=True)))
    incomplete=copy.deepcopy(child_value);del incomplete['input_sha256'][str(bound_data)];put('input-lock.json',incomplete)
    expect('unbound_actual_CLI_data_file_is_rejected',rejects(lambda:ns['parameter_lock'](child_lock,[bound_config,bound_data],parent_required_inputs=[bound_config],require_parent=True)))
    incomplete=copy.deepcopy(child_value);del incomplete['input_sha256'][str(parent_lock)];put('input-lock.json',incomplete)
    expect('parent_receipt_hash_must_also_be_in_final_input_map',rejects(lambda:ns['parameter_lock'](child_lock,[bound_config,bound_data],parent_required_inputs=[bound_config],require_parent=True)))
    put('bound-config.json',{'mode':'changed'});changed=copy.deepcopy(child_value);changed['input_sha256'][str(bound_config)]=ns['sha'](bound_config);put('input-lock.json',changed)
    expect('final_lock_cannot_override_parameters_bound_by_earlier_parent',rejects(lambda:ns['parameter_lock'](child_lock,[bound_config,bound_data],parent_required_inputs=[bound_config],require_parent=True)))
    options={'execution_core':'legacy','overlap_upstream':False,'score.threshold':.7}
    planned=dict(cache={'read_only':True,'l3':{'execution_core':'legacy','overlap_upstream':False,'score':{'threshold':.7}}},models=[{'cache_revision':'opt-r1'}])
    def fake_run(name,collection,rows,**kwargs):
        assert kwargs['executable']==Path('candidate-v5-gateway.exe') and kwargs['expected']==33000
        value=result(rows[0]);value['options']=options
        for filename,data in [('config.json',planned),('started.json',{'executable_sha256':'new-reader'}),('closed.json',{'exit_code':0,'forced':False}),('index-ready.json',{}),
            ('vector-warm-settled.json',{'disabled':False,'stats':{'vectorwarm_enabled':True,'vectorwarm_attempts':1,'vectorwarm_result':'timeout'}}),('result.json',value)]:put(name+'/'+filename,data)
        return value
    class NoScroll:
        def count(self,collection):return 33000
        def scroll(self,*args):raise AssertionError('case must never scroll the full native bank')
    actual,verification=ns['case_run'](NoScroll(),fake_run,'case','opt_same_bank',[item],1,options,None,Path('candidate-v5-gateway.exe'),'new-reader',planned,'freeze',{}, {},{'new'},set(),False)
    expect('case_uses_explicit_new_reader_and_count_provenance_without_full_scroll',verification['safety_pass'] and (root/'case-complete.json').exists())
    quality_value=copy.deepcopy(actual)
    put('quality.json',dict(options=options,full=quality_value['groups']['ALL'],cache=quality_value['cache_after'],binary_sha256='new-reader'))
    put('matrix.json',[])
    put('gate.json',dict(safety_qualified=True,target_reached=False,binary_sha256='new-reader',
        quality_file=str(root/'quality.json'),quality_sha256=ns['sha'](root/'quality.json'),
        matrix_file=str(root/'matrix.json'),matrix_sha256=ns['sha'](root/'matrix.json'),
        runtime_cases=[dict(folder=str(root/'case'),role=role,concurrency=1,requests=1,options=options) for role in ('quality','selected_c1_smoke')]))
    gate_files,known=ns['checked_gate'](root/'gate.json','new-reader',options)
    expect('known_mode_gate_requires_actual_new_reader_provenance_and_preserves_failed_target',len(gate_files)>3 and known[0]['known_mode_target_reached'] is False)
    expect('historical_writer_cannot_qualify_current_reader_gate',rejects(lambda:ns['checked_gate'](root/'gate.json','historical-writer',options)))
    put('case/closed.json',{'exit_code':0,'forced':True})
    expect('resume_rejects_tampered_completed_case',rejects(lambda:ns['case_run'](NoScroll(),fake_run,'case','opt_same_bank',[item],1,options,None,Path('candidate-v5-gateway.exe'),'new-reader',planned,'freeze',{}, {},{'new'},set(),True)))
disabled_receipt={'disabled':True,'stats':{'vectorwarm_enabled':False,'vectorwarm_result':'disabled','vectorwarm_attempts':0,'vectorwarm_success':0,'vectorwarm_errors':0}}
expect('optional_warm_disabled_requires_no_client_attempt',ns['check_vectorwarm'](disabled_receipt,{'disable_vector_snapshot_warm':True})['client_terminal']=='disabled')
disabled_receipt['stats']['vectorwarm_attempts']=1
expect('optional_warm_disabled_attempt_is_rejected',rejects(lambda:ns['check_vectorwarm'](disabled_receipt,{'disable_vector_snapshot_warm':True})))
enabled_receipt={'disabled':False,'stats':{'vectorwarm_enabled':True,'vectorwarm_result':'timeout','vectorwarm_attempts':1}}
expect('optional_warm_timeout_is_terminal_without_remote_stop_claim',ns['check_vectorwarm'](enabled_receipt,{})['remote_work_stopped_proven'] is False)
enabled_receipt['stats']['vectorwarm_result']='loading'
expect('optional_warm_nonterminal_is_rejected',rejects(lambda:ns['check_vectorwarm'](enabled_receipt,{})))
main=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='main')
scrolls=[node for node in ast.walk(main) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='integrity_points']
expect('whole_validation_has_exactly_two_native_scroll_boundaries',len(scrolls)==2)
freeze_calls=[node.lineno for node in ast.walk(main) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='write_new' and node.args and isinstance(node.args[0],ast.Name) and node.args[0].id=='freeze_path']
query_reads=[node.lineno for node in ast.walk(main) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='lines']
expect('immutable_freeze_precedes_first_future_query_parse',bool(freeze_calls) and min(freeze_calls)<min(query_reads))
preflight_returns=[node.lineno for node in ast.walk(main) if isinstance(node,ast.If) and isinstance(node.test,ast.Attribute) and node.test.attr=='preflight_only']
expect('offline_preflight_returns_before_live_native_bank_reads',bool(preflight_returns) and min(preflight_returns)<min(node.lineno for node in scrolls))
helper_installs=[node.lineno for node in ast.walk(main) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='install']
expect('runtime_helper_is_installed_only_after_immutable_freeze',bool(helper_installs) and min(freeze_calls)<min(helper_installs))
receipt=dict(state='PASS_SYNTHETIC_ONLY',executor_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),checks=checks,
    future_holdout_reads=0,harness_imported=False,HTTP_requests=0,load_processes=0,Go_commands=0)
(OUT/'epoch-v5'/'executor-static-checks.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'state':receipt['state'],'checks_passed':len(checks),'future_holdout_reads':0,'HTTP_requests':0}))
