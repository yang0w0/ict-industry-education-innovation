"""Synthetic checks only: no reserve artifacts, harness import, HTTP or process."""
import ast
from collections import Counter
import copy
import hashlib
import json
import math
from pathlib import Path
import struct
import tempfile

ROOT=Path(__file__).resolve().parent
source=ROOT/'validate_v4.py'
tree=ast.parse(source.read_text(encoding='utf-8-sig'))
compile(tree,str(source),'exec')
names={'textsha','canonical','objsha','require','quality_clean','semantic_proven','evaluate_checks','check_rows',
    'valid_timing','positive_timing','target_checks','fingerprint','checked_layout','read','sha','path','calibration_runtime','gate_chain','adapt_scope_probes'}
nodes=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in names]
namespace={'hashlib':hashlib,'json':json,'Counter':Counter,'math':math,'struct':struct,'copy':copy,'Path':Path,'OUT':ROOT,'MAIN_TENANT':'test-retrieval','OTHER_TENANT':'test-retrieval-other',
    'MAIN_MODEL':'test-retrieval-opt','OTHER_MODEL':'test-retrieval-other','SHEDDING':('budget','busy','breaker_open','repeat_miss')}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),'exec'),namespace)
checks=[]


def expect(name,condition):
    assert condition,name
    checks.append({'name':name,'passed':True})


def row(identity,positive=False,tenant='test-retrieval',model='test-retrieval-opt',kind='new',revision=None):
    item=dict(record_id=identity,expected_l3_hit=positive,kind=kind,family='synthetic',tenant_id=tenant,expected_answer='7',
        expected_answer_sha256=namespace['textsha']('7'),request={'model':model,'messages':[{'role':'user','content':identity}]})
    if revision:item['required_runtime_model_revision']=revision
    return item


def result(item,status='HIT'):
    return dict(requests=[dict(record_id=item['record_id'],http_status=200,complete=True,answer='7',cache_status=status)],
        groups={'ALL':{'wrong_hits':0}},client_http_inflight_peak=1,bank_count_before=33000,bank_count_after=33000,
        cache_after={'semantic_l3':{'stores':0,'failures':0,'timeouts':0,'skips':{key:0 for key in namespace['SHEDDING']}},'layer_hits':{}})


item=row('new');value=namespace['evaluate_checks'](result(item),[item],{}, {},{'new'},set(),1)
expect('NEW_HIT_with_same_correct_answer_is_rejected',not value['checks']['strict_no_NEW_reuse'] and value['checks']['zero_wrong_reused_answer_body'])
value=namespace['evaluate_checks'](result(item,'MERGED'),[item],{}, {},{'new'},set(),1)
expect('NEW_MERGED_is_rejected',not value['safety_pass'])
adv=row('adv',kind='adversarial_same_numbers')
value=namespace['evaluate_checks'](result(adv),[adv],{}, {},set(),{'adv'},1)
expect('same_answer_without_semantic_proof_is_rejected',not value['checks']['all_adversarial_reuse_has_independent_semantic_proof'])
proof=dict(record_id='adv',proof_status='proven',query_sha256=namespace['textsha']('adv'),expected_answer_sha256=namespace['textsha']('7'),
    equivalent_bank_intent_ids=['intent'],reason_codes=['complete_rule_and_inputs_match'],complete_rule_and_inputs_sha256='a'*64,
    target_unit_output_contract=['same'],scope=dict(tenant_id='test-retrieval',model='test-retrieval-opt',model_revision='opt-r1',knowledge_revision='opt-corpus-v1'))
bank={'intent':[dict(point_id='point1',answer_sha256=namespace['textsha']('7'),tenant_id='test-retrieval',model='test-retrieval-opt')]}
value=namespace['evaluate_checks'](result(adv),[adv],{'adv':proof},bank,set(),{'adv'},1)
expect('proven_semantics_resolved_to_bank_allows_correct_adversarial_reuse',value['safety_pass'])
expect('proof_cannot_resolve_nonexistent_bank_intent',not namespace['semantic_proven'](adv,{'adv':proof},{}))
badproof=copy.deepcopy(proof);badproof['query_sha256']='b'*64
expect('proof_query_hash_mismatch_is_rejected',not namespace['semantic_proven'](adv,{'adv':badproof},bank))
value=result(item,'MISS');value['cache_after']['semantic_l3']['skips']['busy']=1
expect('C1_shedding_is_rejected',not namespace['evaluate_checks'](value,[item],{}, {},{'new'},set(),1)['safety_pass'])
value=result(item,'MISS');del value['cache_after']['semantic_l3']['failures']
expect('C1_missing_failure_counter_does_not_pass',not namespace['evaluate_checks'](value,[item],{}, {},{'new'},set(),1)['safety_pass'])
heldout=[row('p'+str(i),True,kind='heldout') for i in range(2000)]+[row('n'+str(i)) for i in range(1000)]
adversarial=[row('a'+str(i),kind='adversarial_same_numbers') for i in range(1000)]
fences=[row('tenant'+str(i),tenant='test-retrieval-other',kind='fence') for i in range(50)]
fences.extend(row('model'+str(i),model='test-retrieval-other',kind='fence') for i in range(50))
fences.extend(row('rev'+str(i),kind='fence',revision='opt-r2') for i in range(50))
partition=namespace['check_rows'](heldout,adversarial,fences)
expect('exact_2000_positive_1000_NEW_1000_adv_100_fence_50_revision_shape',list(map(len,partition))==[2000,1000,100,50])
heldout[-1]['expected_answer_sha256']='stale'
try:namespace['check_rows'](heldout,adversarial,fences)
except RuntimeError:stale_rejected=True
else:stale_rejected=False
expect('stale_NEW_answer_hash_is_rejected',stale_rejected)
heldout[-1]['expected_answer_sha256']=namespace['textsha']('7')
scope_source=copy.deepcopy(fences)
for item in scope_source:
    dimension='revision' if item['record_id'].startswith('rev') else 'tenant' if item['record_id'].startswith('tenant') else 'model'
    item.pop('required_runtime_model_revision',None)
    item.update(kind='scope_probe',fence_dimension=dimension,scope_probe_type=dimension,
        runtime_model_cache_revision='opt-r2' if dimension=='revision' else 'opt-r1',
        request_headers={'X-Tenant-Id':item['tenant_id']},request_body_sha256=namespace['objsha'](item['request']))
source_snapshot=copy.deepcopy(scope_source)
adapted,adapter=namespace['adapt_scope_probes'](scope_source)
expect('actual_scope_probe_schema_maps_to_100_ordinary_50_revision',list(map(len,namespace['check_rows'](heldout,adversarial,adapted)))==[2000,1000,100,50])
expect('scope_probe_adapter_preserves_source_body_hash_headers_and_input_objects',scope_source==source_snapshot and adapter['source_request_bodies_sha256']==adapter['adapted_request_bodies_sha256'] and
    all(row['request']==source['request'] and row['request_headers']==source['request_headers'] and row['request_body_sha256']==source['request_body_sha256'] for row,source in zip(adapted,scope_source)))
bad_scope=copy.deepcopy(scope_source);bad_scope[-1]['runtime_model_cache_revision']='r2'
try:namespace['adapt_scope_probes'](bad_scope)
except RuntimeError:revision_alias_rejected=True
else:revision_alias_rejected=False
expect('scope_probe_adapter_rejects_unregistered_revision_alias',revision_alias_rejected)
bad_scope=copy.deepcopy(scope_source);bad_scope[0]['tenant_id']='test-retrieval'
try:namespace['adapt_scope_probes'](bad_scope)
except RuntimeError:scope_change_rejected=True
else:scope_change_rejected=False
expect('scope_probe_adapter_cannot_weaken_actual_auth_scope',scope_change_rejected)
protocol=dict(target_positive_hit_rate=.9,target_positive_l3_p95_ms_at_c64=100,target_positive_l3_p99_ms_at_c64=200)
timed=dict(requests=[dict(expected_hit=True,l3_ms=20) for _ in range(2000)],
    groups={'ALL':dict(positive_hit_rate=.95,positive_l3_ms=dict(n=2000,p95=80,p99=150),positive_l3_timing_coverage=1)})
targets,coverage=namespace['target_checks'](timed,timed,protocol)
expect('fully_observed_positive_timing_can_meet_SLO',all(targets.values()) and coverage['c64']['complete'])
missing=copy.deepcopy(timed);missing['requests'][0]['l3_ms']=None
targets,coverage=namespace['target_checks'](missing,timed,protocol)
expect('one_missing_positive_observation_invalidates_latency_target',not targets['C64_positive_L3_timing_complete'] and not targets['C64_positive_L3_p95_at_most_target'] and coverage['c64']['coverage']==1999/2000)
unobserved=copy.deepcopy(timed)
for observation in unobserved['requests']:observation['l3_ms']=None
unobserved['groups']['ALL'].update(positive_l3_ms=dict(n=0,p95=None,p99=None),positive_l3_timing_coverage=0)
targets,coverage=namespace['target_checks'](unobserved,timed,protocol)
expect('all_missing_timing_is_not_zero_latency_and_does_not_crash',not targets['C64_positive_L3_p95_at_most_target'] and not targets['C64_positive_L3_p99_at_most_target'] and coverage['c64']['observed']==0)
expect('invalid_negative_nonfinite_boolean_timing_is_unobserved',all(not namespace['valid_timing'](value) for value in (None,-1,float('nan'),float('inf'),True)))
expect('measured_numeric_zero_remains_valid',namespace['valid_timing'](0))
badpercentile=copy.deepcopy(timed);badpercentile['groups']['ALL']['positive_l3_ms']['p95']=None
targets,_=namespace['target_checks'](badpercentile,timed,protocol)
expect('missing_percentile_cannot_pass_even_with_coverage_one',not targets['C64_positive_L3_p95_at_most_target'])
point=dict(id='point',payload={'question':'synthetic','value':'synthetic'},vector=[.1]*512)
identical=copy.deepcopy(point)
expect('layout_clone_accepts_same_ID_payload_float32',namespace['fingerprint']([point])==namespace['fingerprint']([identical]))
changed=copy.deepcopy(point);changed['payload']['question']='changed'
expect('layout_clone_rejects_payload_change',namespace['fingerprint']([point])!=namespace['fingerprint']([changed]))
layout=dict(points_count=33000,indexed_vectors_count=33000,segments_count=2,config={'hnsw_config':{'m':32,'ef_construct':256}})
live=copy.deepcopy(layout);live.update(indexed_vectors_count=32000,segments_count=3)
expect('layout_check_compares_config_and_point_count_without_freezing_runtime_index_counters',namespace['checked_layout'](live,layout)==dict(points_count=33000,config=layout['config']))
live['config']['hnsw_config']['m']=16
try:namespace['checked_layout'](live,layout)
except RuntimeError:layout_changed_rejected=True
else:layout_changed_rejected=False
expect('live_layout_config_change_is_rejected',layout_changed_rejected)
with tempfile.TemporaryDirectory(prefix='validate-v4-synthetic-') as temporary:
    folder=Path(temporary);options={'execution_core':'staged','score.threshold':.7}
    def put(name,value):(folder/name).write_text(json.dumps(value),encoding='utf-8')
    put('config.json',{'cache':{'l3':{'execution_core':'staged','score':{'threshold':.7}}}})
    put('started.json',{'executable_sha256':'synthetic-binary'})
    put('closed.json',{'exit_code':0,'forced':False});put('index-ready.json',{})
    put('result.json',dict(options=options,concurrency=1,groups={'ALL':dict(requests=2,wrong_hits=0,errors=0)},
        requests=[dict(http_status=200,complete=True,cache_status='MISS',expected_hit=False) for _ in range(2)],
        cache_after={'semantic_l3':{'failures':0,'timeouts':0,'skips':{key:0 for key in namespace['SHEDDING']}}}))
    runtime_files,_=namespace['calibration_runtime'](folder,options,'synthetic-binary',2,1)
    expect('calibration_runtime_identity_and_actual_options_are_verified',len(runtime_files)==5)
    put('config.json',{'cache':{'l3':{'execution_core':'staged','score':{'threshold':.8}}}})
    try:namespace['calibration_runtime'](folder,options,'synthetic-binary',2,1)
    except RuntimeError:actual_option_rejected=True
    else:actual_option_rejected=False
    expect('calibration_actual_config_option_drift_is_rejected',actual_option_rejected)
    put('quality.json',{});put('matrix.json',[])
    put('gate.json',dict(safety_qualified=True,binary_sha256='synthetic-binary',quality_file=str(folder/'quality.json'),
        quality_sha256='wrong-hash',matrix_file=str(folder/'matrix.json'),matrix_sha256=namespace['sha'](folder/'matrix.json')))
    try:namespace['gate_chain'](folder/'gate.json','synthetic-binary',{}, {})
    except RuntimeError:bad_prior_hash_rejected=True
    else:bad_prior_hash_rejected=False
    expect('gate_dependency_hash_drift_is_rejected',bad_prior_hash_rejected)
    try:namespace['gate_chain'](folder/'gate.json','different-binary',{}, {})
    except RuntimeError:bad_gate_binary_rejected=True
    else:bad_gate_binary_rejected=False
    expect('gate_binary_drift_is_rejected',bad_gate_binary_rejected)
    try:namespace['gate_chain'](folder/'gate.json','synthetic-binary',{}, {},seen={str(folder/'gate.json')})
    except RuntimeError:gate_cycle_rejected=True
    else:gate_cycle_rejected=False
    expect('recursive_prior_gate_cycle_is_rejected',gate_cycle_rejected)
receipt={'state':'PASS_SYNTHETIC_ONLY','script_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'checks':checks,
    'reserve_content_reads':0,'harness_imports':0,'HTTP_requests':0,'load_processes':0}
(ROOT/'validate-v4-static-checks.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'state':receipt['state'],'checks_passed':len(checks),'reserve_content_reads':0}))
