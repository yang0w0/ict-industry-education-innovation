"""V6 fixed-profile executor AST/synthetic checks; no HTTP/Go/future data."""
import ast
import copy
import hashlib
import json
from pathlib import Path
from unittest import mock

OUT=Path(__file__).resolve().parent
script=OUT/'calibrate_v6.py';source=script.read_text(encoding='utf-8');tree=ast.parse(source)
compile(source,str(script),'exec')
functions={'require','safe_path','fixed_options','fresh_v5_rows','full_rows','source_role_contracts'}
fixed=next(item for item in tree.body if isinstance(item,ast.Assign) and any(
    isinstance(target,ast.Name) and target.id=='FIXED' for target in item.targets))
ns=dict(Path=Path,hashlib=hashlib)
exec(compile(ast.Module(body=[fixed]+[item for item in tree.body if isinstance(item,ast.FunctionDef)
    and item.name in functions],type_ignores=[]),str(script),'exec'),ns)
checks=[]
def check(name,fn,rejected=False):
    try:fn()
    except RuntimeError:
        if not rejected:raise
    else:
        if rejected:raise AssertionError('expected rejection: '+name)
    checks.append(dict(name=name,passed=True))

protocol=dict(future_reserve_directory='fresh-v6',fixed_runtime_options=copy.deepcopy(ns['FIXED']),
    providers=dict(embedding_threads=4,reranker_threads=4,gpu_layers=0))
check('fixed_profile_accepted_without_tuning',lambda:ns['require'](ns['fixed_options'](protocol)==ns['FIXED'],'fixed profile changed'))
for key,value in [('max_concurrent_queries',16),('score.threshold',.65),('score.margin',.04),
    ('rerank_candidates',1),('disable_vector_snapshot_warm',True),('acquire_timeout_ms',50)]:
    changed=copy.deepcopy(protocol);changed['fixed_runtime_options'][key]=value
    check('fixed_profile_change_rejected_'+key,lambda changed=changed:ns['fixed_options'](changed),True)
changed=copy.deepcopy(protocol);changed['providers']['reranker_threads']=8
check('CPU8_provider_rejected',lambda:ns['fixed_options'](changed),True)
changed=copy.deepcopy(protocol);changed['future_reserve_directory']='fresh-v5'
check('wrong_future_namespace_rejected',lambda:ns['fixed_options'](changed),True)
quality=ns['source_role_contracts'](ns['FIXED'])
check('legacy_quality_mode_only_changes_coordinator',lambda:ns['require'](
    quality['execution_core']=='legacy' and {key for key in quality if quality[key]!=ns['FIXED'][key]}=={'execution_core'},'quality altered resources/scoring'))

for path in ['fresh-v6','fresh-v6/heldout-queries.jsonl','epoch-v6/reserve','epoch-v6/reserve/manifest.json',
    'epoch-v6/nested/reserve-private/questions.jsonl','../outside.json']:
    check('future_outside_rejected_'+path,lambda path=path:ns['safe_path'](OUT,path),True)
for path in ['fresh-v5/heldout-queries.jsonl','fresh-v5/semantic-proof.json','epoch-v6/dependencies-current.json',
    'epoch-v5/v5-cal-pool-queries.jsonl','epoch-v6/v6-cal-quality/result.json']:
    check('known_exposed_metadata_allowed_'+path,lambda path=path:ns['require'](
        ns['safe_path'](OUT,path)==(OUT/path).resolve(),'known exposed path rejected'))
alias=(OUT/'epoch-v6/metadata-alias.json').resolve();future=(OUT/'fresh-v6/heldout-queries.jsonl').resolve();resolve=Path.resolve
def mapped(path,*args,**kwargs):
    result=resolve(path,*args,**kwargs)
    return future if result==alias else result
with mock.patch.object(Path,'resolve',mapped):
    check('resolved_alias_into_fresh_v6_rejected',lambda:ns['safe_path'](OUT,'epoch-v6/metadata-alias.json'),True)

def row(identity,positive=False):
    return dict(record_id=identity,kind='paraphrase' if positive else 'hard_negative',expected_l3_hit=positive,
        expected_answer='7',prompt='synthetic statement',request=dict(model='test-retrieval-opt',
            messages=[dict(role='user',content='synthetic statement')],temperature=0,stream=True,max_tokens=128))

heldout=[row(f'p-{index}',True) for index in range(2000)]+[row(f'n-{index}') for index in range(1000)]
adversarial=[row(f'a-{index}') for index in range(1000)]
proof=dict(schema_version=1,records=[dict(record_id=item['record_id'],proof_status='not_equivalent',
    query_sha256=hashlib.sha256(item['prompt'].encode()).hexdigest(),expected_answer_sha256=hashlib.sha256(item['expected_answer'].encode()).hexdigest()) for item in adversarial])
check('V5_exposed_4000_all_adversaries_nonequivalent',lambda:ns['require'](
    len(ns['fresh_v5_rows'](heldout,adversarial,proof)[0])==4000 and len(ns['fresh_v5_rows'](heldout,adversarial,proof)[1])==2000,'V5 partition lost'))
changed=copy.deepcopy(proof);changed['records'][0]['proof_status']='proven'
check('V5_proven_exception_forbidden',lambda:ns['fresh_v5_rows'](heldout,adversarial,changed),True)
changed=copy.deepcopy(proof);changed['records'][0]['query_sha256']='wrong'
check('V5_adversary_query_proof_hash_bound',lambda:ns['fresh_v5_rows'](heldout,adversarial,changed),True)
changed=copy.deepcopy(proof);changed['records'][0]['expected_answer_sha256']='wrong'
check('V5_adversary_truth_hash_bound',lambda:ns['fresh_v5_rows'](heldout,adversarial,changed),True)
old=[row(f'old-{index}',index<5600) for index in range(20400)]
new=heldout+adversarial
check('full_24400_and_7600_positive_count',lambda:ns['require'](len(ns['full_rows'](old,new))==24400,'full regression count wrong'))
changed=copy.deepcopy(new);changed[0]['record_id']=old[0]['record_id']
check('cross_epoch_request_ID_collision_rejected',lambda:ns['full_rows'](old,changed),True)
changed=copy.deepcopy(new);changed[0]['expected_l3_hit']=False
check('positive_count_change_rejected',lambda:ns['full_rows'](old,changed),True)

# Reuse the exact immutable old checker by extracting only its pure AST functions.
old_tree=ast.parse((OUT/'calibrate_v5.py').read_text(encoding='utf-8'))
old_ns=dict(SHEDDING=('budget','busy','breaker_open','repeat_miss'))
exec(compile(ast.Module(body=[item for item in old_tree.body if isinstance(item,ast.FunctionDef)
    and item.name in {'require','is_new','quality_checks'}],type_ignores=[]),'old-checker-pure','exec'),old_ns)
def outcome(source,status='HIT'):
    return dict(concurrency=1,client_http_inflight_peak=1,requests=[dict(record_id=source['record_id'],http_status=200,
        complete=True,wrong_hit=False,cache_status=status,cache_layer='L3',answer=source['expected_answer'])],
        cache_after=dict(layer_hits=dict(L1=0,L2=0),semantic_l3=dict(stores=0,failures=0,timeouts=0,
            skips=dict(budget=0,busy=0,breaker_open=0,repeat_miss=0))))
negative=row('fresh-v5-negative')
check('fresh_V5_same_answer_negative_not_whitelisted',lambda:old_ns['quality_checks'](outcome(negative),[negative],{'old-v4-proven'},True),True)
negative=row('fresh-v5-new');negative['kind']='new'
check('NEW_MERGED_never_authorized_by_answer_collision',lambda:old_ns['quality_checks'](outcome(negative,'MERGED'),[negative],set(),True),True)
positive=row('positive',True);bad=outcome(positive);bad['cache_after']['semantic_l3']['timeouts']=1
check('C1_timeout_still_rejected',lambda:old_ns['quality_checks'](bad,[positive],set(),True),True)
bad=outcome(positive);bad['cache_after']['semantic_l3']['skips']['busy']=1
check('C1_shedding_still_rejected',lambda:old_ns['quality_checks'](bad,[positive],set(),True),True)

gate_call=next(node for node in ast.walk(tree) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name)
    and node.func.id=='dict' and {'quality_file','runtime_cases','evidence_files'}.issubset({kw.arg for kw in node.keywords}))
strict=next(kw.value for kw in gate_call.keywords if kw.arg=='target_reached')
check('unmeasured_strict_C64_not_claimed_by_minute',lambda:ns['require'](
    isinstance(strict,ast.Constant) and strict.value is False,'minute substituted for strict C64 qualification'))

result=dict(state='PASS_AST_SYNTHETIC_ONLY',script_sha256=hashlib.sha256(script.read_bytes()).hexdigest(),
    checks=checks,count=len(checks),HTTP_requests=0,Go_commands=0,future_query_contents_parsed=0,
    source_or_V5_modified=False,service_helpers_imported=False)
(OUT/'epoch-v6/calibrate-v6-static-checks.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(dict(state=result['state'],checks=len(checks),HTTP_requests=0,Go_commands=0,future_query_contents_parsed=0)))
