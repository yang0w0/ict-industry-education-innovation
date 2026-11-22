"""Seal existing v14 evidence without rerunning tests or changing source."""
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
from helpers import utc

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def main():
    candidate=read(HERE/'candidate-v14.json')
    freeze=read(HERE/'m8-observer-freeze-v14.json')
    source=Path(candidate['source_root'])
    current={name:sha(source/name) for name in candidate['source_files']}
    assert current==candidate['source_files']
    assert all(sha(HERE/'source-v14'/name)==digest for name,digest in current.items())
    assert sha(HERE/'candidate-v14.json')=='7c42ea7b4268535a827166824186f0f345357c34822ec4ed93ee4f243a28e897'
    assert sha(candidate['binary']['path'])==candidate['binary']['sha256']=='2638db7fac6bc8bb2147029bdf88daaa8c3163b3d83ed9a2d80ff69cb0def684'
    assert sha(candidate['patch']['path'])==candidate['patch']['sha256']
    assert all(current[name]==digest for name,digest in freeze['complete_m8_source21_sha256'].items())
    negative_path=HERE/'independent-v14-first-call-negative-002.jsonl'
    negative=[json.loads(line) for line in negative_path.read_text(encoding='utf-8').splitlines()]
    failures=[row for row in negative if row.get('Action')=='fail' and row.get('Test')]
    proof=[row['Output'].strip() for row in negative if 'first_call_not_earliest' in row.get('Output','')]
    assert len(failures)==1 and proof
    inputs={name:{'path':str(HERE/name),'sha256':sha(HERE/name)} for name in (
        'independent-v14-occupancy-tests.jsonl','independent-v14-occupancy-tests-002.jsonl',
        'independent-v14-first-call-negative.jsonl','independent-v14-first-call-negative-002.jsonl',
        'independent-v14-first-call_test.v1-before-distinct-stamp.go','independent-v14-first-call_test.go',
        'independent-v14-first-call-instrumented-002.go','independent-v14-first-call-overlay-002.json',
        'm8-observer-freeze-v14.json','build-receipt-v14.json')}
    result={
        'schema':'independent_m8_source_review_v14','at_utc':utc(),'accepted':False,
        'acceptance_scope':'offline_source_correctness_screening_only',
        'source_sha256_before':current,'source_sha256_after':current,
        'binary_binding':{'candidate_receipt':{'path':str(HERE/'candidate-v14.json'),'sha256':sha(HERE/'candidate-v14.json')},
                          'binary':candidate['binary'],'patch':candidate['patch'],'current_source_sha256':current,
                          'checks':{'source30_and_archive_match':True,'m8_source21_matches_freeze':True,
                                    'binary_and_patch_hash_match':True,'earliest_call_observation_correct':False}},
        'findings':[{'priority':2,'path':'internal/cache/semantic_observation.go','line':246,
                     'issue':'firstCall CAS(0,stamp) keeps first publisher rather than minimum sampled acquire time',
                     'proof':proof,'required':'Atomic-min and a new frozen source/build/receipt; preserve v14 reject'}],
        'negative_method':'Evidence-only overlay inserts a pause immediately after original monotonic stamp acquisition and a hook variable. Frozen CAS publication statements are unchanged. Earlier sampled stamp is delayed until a distinct later stamp is published. This is an instrumented scheduling proof, not candidate executable execution.',
        'validation':{
            'deterministic_earliest_stamp_negative':'FAIL as required to reject v14; one failed test, source unchanged',
            'ordinary_overlay':'NOT EXECUTED: both attempts failed setup opening the same shared Go cache artifact with Access denied; retained, not counted as source failures or passing tests',
            'first_harness_attempt':'Had equal Windows monotonic stamps and therefore passed without exposing the interleaving; retained. Second fixture explicitly requires clock advancement before later sampling; correctness expectation unchanged.',
            'lifecycle_static':'Two independent reviewers found no additional blocker in release order, one-class ownership, shared/spec/profile marker inheritance, Reset isolation, immutable snapshots, strict unknown/signed values, or default-off no counter/timer path',
            'model_input_and_strategy':'M8 delta contains observation plumbing and wrappers; query/profile identities, payload builders, thresholds, sem4/vector32 capacities, configured timers and existing cancellation decisions unchanged by source inspection. Actual HTTP/parity overlay remains unexecuted on v14 due setup failure.',
            'owner_tests':'Frozen owner narrow22 and fullcache782 pass/17 skip receipt retained; not called independent rerun'},
        'evidence':inputs,'full_performance_or_final_acceptance':False,
        'limitations':['observer_workers_only, independently sampled atomics, no full pool completeness',
                       'Finished hold means have cross-window lifetimes and unfinished right censoring; not occupancy integrals',
                       'No race detector execution; no new native load, benchmark services or candidate build',
                       'M11 bridge evidence used via public contract and owner receipt; M11 source not inspected']}
    path=HERE/'m8-source-review-v14.json'
    with path.open('x',encoding='utf-8') as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print(json.dumps({'path':str(path),'sha256':sha(path),'accepted':False,'proof':proof}))

if __name__=='__main__':main()
