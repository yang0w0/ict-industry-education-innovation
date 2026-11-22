"""No semantic activity is permitted when the actual cache is disabled."""
import importlib.util
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_legal_min_dependency_group',HERE/'execute-min-v3.py')
v3=importlib.util.module_from_spec(spec)
spec.loader.exec_module(v3)
run=v3.run
whole=v3.v2.whole
source=v3.v2.source
old="""    if not any(observed.semantic_has_facts(r['semantic_observation']) for r in records.values()):audit.bad('semantic_whole_arm_unobserved')
    if not any(r['semantic_observation'] is not None and r['semantic_observation']['workflow'] is not None for r in records.values()):audit.bad('workflow_whole_arm_unobserved')"""
new="""    if any(r['semantic_observation'] is not None for r in records.values()):audit.bad('disabled_cache_unexpected_semantic_activity')"""
if source.count(old)!=1:
    raise RuntimeError('Original whole-arm semantic requirement changed')
source=source.replace(old,new)
source=source.replace("eligibility=observed.semantic_eligibility(record)","eligibility='not_applicable_cache_disabled'")
namespace=dict(whole.__dict__)
exec(compile(source,str(__file__)+'::disabled-must-have-no-semantic-activity','exec'),namespace)
whole.gateway_observations=namespace['gateway_observations']


def binding(root):
    files=(Path(__file__),HERE/'execute-min-v3.py',HERE/'execute-min-v2.py',HERE/'execute.py')
    value={'at_utc':run.utc(),'parent_plan_sha256':run.sha(run.PLAN),
           'files':{str(p):run.sha(p) for p in files},
           'scope':'Strict DISABLED headers and no semantic observations; cache debug false; unchanged native/transport/scalar/backend gates',
           'original_rejection_preserved':True,'recovery_does_not_reissue_traffic':True}
    run.save(root/'disabled-verifier-v4-binding.json',value)
    return value


def recover():
    root=run.CAMPAIGN/'a06'
    assert run.read(root/'result.json')['state']=='failed'
    batch=root/'batches/c064-gateway'
    binding(root)
    from matrix_timed_verify_v5 import verify
    result=verify(batch,run.CAMPAIGN/'data/labels.jsonl',cap=6000,concurrency=64,arm='l3',protocol=root/'protocol.json')
    run.save(batch/'matrix-integrity-verification-recovered-v4.json',result)
    if not result['passed']:
        raise RuntimeError(repr(result.get('issues')))
    closure=run.c.parent_gate.native_parent_closure(batch)
    run.save(batch/'native-observer-parent-closure.json',closure)
    from record_end_observation_gate_v2 import verify as marker_verify
    marker=marker_verify(batch/'artifacts/native-record-end-v1',result['expected_UUID_start'],expected_count=result['issued_count'])
    run.save(batch/'record-end-observation-verification.json',marker)
    run.c.parent_gate.bind_parent_closure_to_gate(closure,marker)
    assert marker['passed']
    run.save(batch/'native-processor-ownership-verification.json',run.c.processor_links(batch,result,marker))
    physical=v3.extension.disabled_cost.verify(batch,result,'control')
    run.save(batch/'backend-cost-verification.json',physical)
    if not physical.get('passed') or not physical.get('count_complete'):
        raise RuntimeError('Backend work gate: '+repr(physical.get('issues')))
    run.archive_own_closed(root,root/'c064/nt')
    actual=sum(p.stat().st_size for p in root.rglob('*') if p.is_file())
    if actual>28*run.MIB:
        raise RuntimeError('Retained failed and recovered gate records exceed closed reserve')
    state={'state':'complete','kind':'min','index':6,'issued':result['issued_count'],
           'recovery':'offline verifier-only; original rejected postgate and all raw retained',
           'new_loads':0,'new_charge_seconds':0,'closed_bytes':actual,'finished':run.utc()}
    run.save(root/'result-recovered-v4.json',state)
    print(json.dumps(state))


if __name__=='__main__':
    if sys.argv[1]=='recover':
        # The import-time strict header extension selects min by actual arm.
        whole.strict_source=v3.extension.disabled_strict_source
        recover()
    else:
        index=int(sys.argv[1]);assert index==7 and v3.extension.kind=='min'
        binding(run.CAMPAIGN/'a07')
        run.execute_one(index)
