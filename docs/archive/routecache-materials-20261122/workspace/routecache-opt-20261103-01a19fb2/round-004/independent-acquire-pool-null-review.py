"""Pure scalar validation against the retained prechange controller snapshot."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
source=HERE/'acquire-workflow-limit-prechange/acquire_timeout_diag_verify.py'
spec=importlib.util.spec_from_file_location('independent_retained_acquire_verifier',source)
verifier=importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)

def main():
    dep={'mode':'','status':'','gate':'',**{key:None for key in (*verifier.DURATION_FIELDS,*verifier.RPC_FIELDS)}}
    base={'v':1,'admission':{'site':'','subgate':'','wait_ns':None,'remaining_ns':None},
          **{name:copy.deepcopy(dep) for name in verifier.DEPENDENCIES},
          'workflow':None,'workflow_pool':None,'rerank_pool':{'used':0,'limit':4,'continuations':-1}}
    results=[]
    for mode in ('','memo','speculative','refresh_retry','join'):
        snapshot=copy.deepcopy(base)
        snapshot['rerank'].update(mode=mode,status='completed' if mode else '',caller_ns=1 if mode else None)
        if mode=='memo':snapshot['rerank'].update(rpc_started=False,rpc_done=False)
        _,issues=verifier.validate_semantic(snapshot)
        results.append({'mode':mode,'unobserved_rpc':mode!='memo','non_null_pool':snapshot['rerank_pool'],
                        'expected_rejected':True,'actual_rejected':bool(issues),'issues':issues})
    snapshot=copy.deepcopy(base)
    snapshot['rerank'].update(mode='direct',status='canceled',gate='acquired',caller_ns=1,
        gate_wait_ns=0,work_ns=1,remaining_ns=-1,rpc_started=True,rpc_done=True)
    _,issues=verifier.validate_semantic(snapshot)
    results.append({'mode':'direct_canceled_real_facts','expected_rejected':False,'actual_rejected':bool(issues),'issues':issues})
    result={'scope':'strict_unknown_pool_contract_tiny_review','accepted':False,
            'source':str(source),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
            'cases':results,'services_or_load_started':False}
    path=HERE/'independent-acquire-pool-null-review.json'
    with path.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print(json.dumps({'path':str(path),'cases':results},ensure_ascii=False))

if __name__=='__main__':main()
