"""Prepare without Go; run only after root confirms Go is idle."""
import hashlib
import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
from helpers import utc

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')

def binding():
    candidate_path=HERE/'candidate-v15.json';candidate=read(candidate_path)
    parent=read(HERE/'candidate-v14.json');build=read(HERE/'build-receipt-v15.json')
    source=Path(candidate['source_root'])
    current={name:sha(source/name) for name in candidate['source_files']}
    checks={
      'source30_current_matches_receipt':len(current)==30 and current==candidate['source_files'],
      'source30_archive_matches_receipt':all(sha(HERE/'source-v15'/name)==digest for name,digest in current.items()),
      'source21_matches_m8_freeze':all(current[name]==digest for name,digest in read(HERE/'m8-observer-freeze-v15.json')['complete_m8_source21_sha256'].items()),
      'candidate_receipt_identity':sha(candidate_path)=='063a8324d2b8290c92f9ae1e4d6e8e4339b05707928169e7853ce298935bc76e',
      'binary_matches_candidate':sha(candidate['binary']['path'])==candidate['binary']['sha256']=='c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e',
      'patch_and_chain_match':all(sha(item['path'])==item['sha256'] for item in [candidate['patch'],*candidate['patch_chain']]),
      'parent14_binding_matches':candidate['parent_candidate_receipt']['sha256']==sha(HERE/'candidate-v14.json'),
      'only_observer_and_test_changed_from_parent14':{name for name in current if current[name]!=parent['source_files'].get(name)}=={'internal/cache/semantic_observation.go','internal/cache/semantic_observation_test.go'},
      'fresh_build_source_before_after_equal':build['source_before']==build['source_after']==build['source_files']==current,
      'fresh_build_exit0_cgo0_gomax4':build['build']['exit_code']==0 and build['build']['environment']['CGO_ENABLED']=='0' and build['build']['environment']['GOMAXPROCS']=='4',
      'fresh_build_receipt_matches_candidate':build['candidate_receipt_sha256']==sha(candidate_path) and build['binary']==candidate['binary'],
      'fresh_build_receipt_exact_root_identity':sha(HERE/'build-receipt-v15.json')=='af1de18211084cfc4656d2d489f840b496f916ad61f22e2f47d46515ccf6d760',
      'root_validation_exact_identity':sha(HERE/'root-validation-v15.json')=='6906ee45b1808d064f8b53e69e6cef437a8a7c2a50fb3cbe8f26343ae9a42e4d',
      'v14_reject_retained':sha(HERE/'m8-source-review-v14.json')=='c2b159cccfa526dd2d20d56f9a2e13b731edc4a39b056ecfeb5edbef708d63e2',
    }
    assert all(checks.values()),checks
    return candidate,current,checks

def prepare():
    candidate,current,checks=binding()
    old=(HERE/'independent-observer-cache_test.go').read_text(encoding='utf-8')
    parts=[]
    for name in ('independent-v14-occupancy_test.go','independent-v15-additional_test.go'):
        raw=(HERE/name).read_text(encoding='utf-8');parts.append(raw[raw.index('func TestIndependent'):])
    combined=HERE/'independent-v15-combined_test.go'
    with combined.open('x',encoding='utf-8') as stream:stream.write(old+'\n'+'\n'.join(parts))
    overlay=HERE/'independent-v15-single-virtual-overlay.json'
    save(overlay,{'Replace':{str(Path(candidate['source_root'])/'internal/cache/independent_observer_review_test.go'):str(combined)}})
    save(HERE/'independent-v15-source-precheck.json',{'at_utc':utc(),'accepted':None,
         'status':'source_binding_verified_overlay_prepared_pending_explicit_Go_idle_signal',
         'source_sha256':current,'checks':checks,'combined_overlay_sha256':sha(combined),
         'note':'One virtual test file; no cache reset or separate GOCACHE. No Go execution during prepare.'})
    print(json.dumps({'prepared':True,'checks':checks}))

def run():
    candidate,before,checks=binding()
    prepared=read(HERE/'independent-v15-source-precheck.json')
    assert sha(HERE/'independent-v15-combined_test.go')==prepared['combined_overlay_sha256']
    spec=importlib.util.spec_from_file_location('review_harness',HERE/'independent-v14-source-review.py')
    harness=importlib.util.module_from_spec(spec);spec.loader.exec_module(harness)
    result=harness.run('independent-v15-existing-target-tests-003',HERE/'independent-v15-existing-target-overlay-003.json',
         '^(TestSemanticObservation|TestIndependentScalar|TestIndependentOccupancy)')
    _,after,after_checks=binding()
    assert before==after
    passed=result['exit_code']==0 and not result['owned_remaining'] and result['pass_events']>=35
    actual_buildinfo=subprocess.run([str(BASE.parent/'tools/go127/bin/go.exe'),'version','-m',candidate['binary']['path']],
         capture_output=True,text=True,encoding='utf-8',check=True,creationflags=subprocess.CREATE_NO_WINDOW).stdout
    checks.update(source_unchanged_during_overlay=before==after,
        actual_buildinfo_matches_receipt=actual_buildinfo==candidate['build']['buildinfo'],
        independent_actual_source_overlay_pass=passed)
    review={'schema':'independent_observer_validation_review_v15','at_utc':utc(),'accepted':bool(passed and all(checks.values())),
        'acceptance_scope':'offline_source_correctness_screening_only','findings':[] if passed else ['Independent overlay did not execute successfully; see retained result'],
        'source_sha256_before':before,'source_sha256_after':after,'source_checks':checks,
        'binary_binding':{'candidate_receipt':{'path':str(HERE/'candidate-v15.json'),'sha256':sha(HERE/'candidate-v15.json')},
             'binary':{**candidate['binary'],'buildinfo':actual_buildinfo},'patch':candidate['patch'],
             'build_receipt':{'path':str(HERE/'build-receipt-v15.json'),'sha256':sha(HERE/'build-receipt-v15.json')},
             'current_source_sha256':after,'checks':checks},'independent_overlay':result,
        'coverage':['New atomic-min late-earlier publication using actual v15 private publisher',
          'Actual HTTP embedding/rerank payload equality with observation off/on and real sem4/vector32 admission',
          'Private full lookup outcomes, IDs, writeback fingerprints and unsafe output boundary parity',
          'Release cleanup ordering, unfinished right censoring, immutable snapshots and Reset epoch isolation',
          'Unobserved first-owner shared work stays unknown; failed acquisitions do not become completed holds',
          'Signed pool anomaly, true zero, overflow null and default-off no observation allocation/counter',
          'Owner exact-profile/spec-single-worker tests rerun with narrow set'],
        'evidence_reuse':{'v13':{'path':str(HERE/'independent-review-v13.json'),'sha256':sha(HERE/'independent-review-v13.json'),
            'scope':'Unchanged M11 runtime/test files and M14 test-only source; no new full API/tools rerun claimed'},
          'v14_reject':{'path':str(HERE/'m8-source-review-v14.json'),'sha256':sha(HERE/'m8-source-review-v14.json'),
            'scope':'Static lifecycle review inherited only for unchanged files; firstCall rejected result retained, not reused as a pass'}},
        'limits':['Source correctness only; native performance, diagnosis admission and final score not accepted',
          'Observer workers only; atomic fields sampled independently, not occupancy integral or unique RPC totals',
          'Pool and RPC facts remain independently nullable for direct/new/join under owner public contract; no reverse inference',
          'No race detector execution under CGO0; v14 Go-cache setup failures remain retained'],
        'load_or_benchmark_services_started':False}
    review['failed_iterations_retained']={name:{'path':str(HERE/name),'sha256':sha(HERE/name)} for name in (
        'independent-review-v15-attempt001.reject.json','independent-review-v15-attempt002.reject.json',
        'independent-v15-existing-target_test.go','independent-v15-fixture-refinement.json')}
    review['fixture_refinement']='Attempt002 release closure had a legitimate true-zero hold at Windows clock resolution. Same >0 assertion retained; attempt003 now first guarantees the clock advances while physical cleanup is still blocked. Source/binary unchanged. Original failed receipt/log/external test bytes preserved.'
    review['root_full_validation']={'path':str(HERE/'root-validation-v15.json'),'sha256':sha(HERE/'root-validation-v15.json'),'independently_rerun':False}
    path=HERE/'independent-review-v15.json';save(path,review)
    print(json.dumps({'path':str(path),'sha256':sha(path),'accepted':review['accepted'],'overlay':result},ensure_ascii=False))

if __name__=='__main__':
    {'prepare':prepare,'run':run}[sys.argv[1]]()
