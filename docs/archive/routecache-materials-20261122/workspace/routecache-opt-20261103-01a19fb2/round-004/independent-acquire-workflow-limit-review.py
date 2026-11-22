"""Freeze and exercise only tiny synthetic closed pairs; no HTTP or load."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import types
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))

def sha(raw):return hashlib.sha256(raw).hexdigest()

def main():
    names=('acquire_timeout_diagnostic_runner','acquire_timeout_diag_verify',
           'acquire_timeout_diagnostic','test_acquire_timeout_diagnostic')
    snapshot={name:(BASE/(name+'.py')).read_bytes() for name in names}
    folder=HERE/'acquire-workflow-limit-prechange'
    folder.mkdir()
    for name,raw in snapshot.items():
        with (folder/(name+'.py')).open('xb') as stream:stream.write(raw)
        module=types.ModuleType(name);module.__file__=str(BASE/(name+'.py'))
        sys.modules[name]=module
        exec(compile(raw,module.__file__,'exec'),module.__dict__)
    driver=sys.modules['acquire_timeout_diagnostic']
    verifier=sys.modules['acquire_timeout_diag_verify']
    fixture=sys.modules['test_acquire_timeout_diagnostic']
    with driver.native_stack.ASSETS['business_template'][0].open(encoding='utf-8') as stream:
        cfg=driver.YAML(typ='safe').load(stream)['cache']['l3']
    observed=[]
    for label,limit,memo,want in [('cold_model_limit',4,False,True),
                                  ('hot_memo_limit',1024,True,True),
                                  ('vector_capacity_is_not_workflow',32,False,False)]:
        with tempfile.TemporaryDirectory(prefix='review-workflow-limit-') as temporary:
            root=Path(temporary);fixture.dual_pair(root)
            for role in driver.ROLES:
                path=root/'batches'/('acquire-'+role)/'native/gateway.stdout.log.gz'
                with gzip.open(path,'rt',encoding='utf-8') as stream:logs=[json.loads(line) for line in stream]
                for record in logs:
                    record['semantic_observation']['workflow'].update(selected_limit=limit,memo_hit=memo)
                fixture.write_fixture_jsonl(path,logs)
            with patch.object(verifier,'OBSERVATION_CONTRACT_READY',True):
                result=verifier.verify_pair(root,expected=2)
            observed.append({'case':label,'selected_limit':limit,'memo_hit':memo,
                             'expected_passed':want,'actual_passed':result['passed'],
                             'issues':result['issues']})
    path=HERE/'independent-acquire-workflow-limit-review.json'
    result={'scope':'independent_tiny_workflow_capacity_contract_review','accepted':False,
            'source_sha256':{name+'.py':sha(raw) for name,raw in snapshot.items()},
            'exact_tested_source_copies':str(folder),
            'real_frozen_template':{'model_limit':cfg['max_concurrent_queries'],
                                    'profile_queue_capacity':cfg['profile_queue_capacity'],
                                    'vector_limit':cfg['vector_store']['search_concurrency']},
            'cases':observed,'services_or_load_started':False,
            'required':'Use actual model and profile-queue limits for cold/hot workflow selection; vector capacity is a separate resource. Preserve this rejection and rerun final frozen controller review.'}
    with path.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print(json.dumps({'path':str(path),'sha256':sha(path.read_bytes()),'cases':observed},ensure_ascii=False))

if __name__=='__main__':main()
