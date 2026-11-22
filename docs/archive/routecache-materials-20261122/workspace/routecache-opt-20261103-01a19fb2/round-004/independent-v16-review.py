"""Read-only identity/contract review; reuse byte-identical v15 runtime tests."""
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
from helpers import utc

def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def binding(path):return {'path':str(path),'sha256':sha(path)}

def main():
    candidate_path=HERE/'candidate-v16.json';candidate=read(candidate_path)
    parent=read(HERE/'candidate-v15.json');build=read(HERE/'build-receipt-v16.json')
    source=Path(candidate['source_root'])
    before={name:sha(source/name) for name in candidate['source_files']}
    m11_path=BASE/'m11-v16-auth-contract-review.json';m11=read(m11_path)
    root_validation=HERE/'root-validation-v16.json'
    old_review=HERE/'independent-review-v15.json'
    go_names=[name for name in before if name.endswith('.go')]
    checks={
       'source30_current_matches_receipt':len(before)==30 and before==candidate['source_files'],
       'source30_archived_bytes_match':all(sha(HERE/'source-v16'/name)==digest for name,digest in before.items()),
       'only_api_contract_doc_changed':{name for name in before if before[name]!=parent['source_files'].get(name)}=={'docs/interfaces/api.md'},
       'all28_go_files_byte_identical_to_v15':len(go_names)==28 and all(before[name]==parent['source_files'][name] for name in go_names),
       'candidate_receipt_exact_identity':sha(candidate_path)=='0bfdd2dc27e4d8cee6d16f939c0adcd2e26fa06afcf6f0a695ae45eff7646dcb',
       'binary_matches_candidate_and_v15_actual_tested_bytes':sha(candidate['binary']['path'])==candidate['binary']['sha256']==sha(parent['binary']['path'])==parent['binary']['sha256']=='c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e',
       'build_receipt_exact_identity':sha(HERE/'build-receipt-v16.json')=='2a09328497555c144a77fe3cfe75df00188b36f3dbe74a1812b16cbae536bc10',
       'root_validation_exact_identity':sha(root_validation)=='ff4a7a7408dd07fc3f890b46322e2c80f5bfa0c335476c0ad123d1d056391584',
       'build_source_before_after_equal':build['source_before']==build['source_after']==build['source_files']==before,
       'fresh_build_exit0_cgo0_gomax4':build['build']['exit_code']==0 and build['build']['environment']['CGO_ENABLED']=='0' and build['build']['environment']['GOMAXPROCS']=='4',
       'build_bound_to_candidate':build['candidate_receipt_sha256']==sha(candidate_path) and build['binary']==candidate['binary'],
       'parent15_receipt_binding':candidate['parent_candidate_receipt']['sha256']==sha(HERE/'candidate-v15.json'),
       'patch_and_complete_chain_match':all(sha(item['path'])==item['sha256'] for item in [candidate['patch'],*candidate['patch_chain']]),
       'prior43_actual_overlay_receipt_retained':sha(old_review)=='a6c93ff394b83fdf654db2b55876de1fb6efda8d8bce19071c082b96d5ce426e' and read(old_review)['accepted'] is True,
       'm11_auth_review_identity':sha(m11_path)=='de608f5771ad57ce23902852949fb19602f5bb8884171ac11338f4476cf61ef6',
       'api_contract_matches_owner_review':before['docs/interfaces/api.md']==m11['document']['after_sha256'],
       'auth_overlay_log_matches_owner_binding':sha(m11['validation'][0]['log'])==m11['validation'][0]['log_sha256'],
       'auth_overlay_source_and_mapping_match_owner_binding':sha(m11['overlay']['source'])==m11['overlay']['source_sha256'] and sha(m11['overlay']['config'])==m11['overlay']['config_sha256'],
    }
    matrix={(row['method'],row['credential_class']):row['status'] for row in m11['actual_auth']['result_matrix']}
    checks['documented_GET_and_reset_auth_matches_actual_router_evidence']=(matrix[('GET','business')]==200 and matrix[('GET','admin_only')]==401 and matrix[('GET','invalid')]==401 and matrix[('POST','business')]==403 and matrix[('POST','admin')]==200)
    after={name:sha(source/name) for name in candidate['source_files']}
    checks['source_unchanged_during_review']=before==after
    assert all(checks.values()),checks
    result={'schema':'independent_contract_identity_review_v16','at_utc':utc(),'accepted':True,
       'acceptance_scope':'offline_source_correctness_screening_only','findings':[],
       'source_sha256_before':before,'source_sha256_after':after,'source_checks':checks,
       'binary_binding':{'candidate_receipt':binding(candidate_path),'binary':candidate['binary'],'patch':candidate['patch'],
           'build_receipt':binding(HERE/'build-receipt-v16.json'),'current_source_sha256':after,'checks':checks},
       'change_review':'Only docs/interfaces/api.md changes: GET /debug/cache uses existing business authorization; POST reset remains admin. No production auth, allowlist, fallback, timer, policy, observation, payload or binary byte changed.',
       'reused_validation':{'independent43':{**binding(old_review),'scope':'Actual v15 overlay43 pass reused for identical28 Go files and identical runtime bytes; not rerun on v16'},
           'root2190':{**binding(HERE/'root-validation-v15.json'),'scope':'Root-executed2190 pass/21skip reused by unchanged Go source, not independently rerun'},
           'auth7_plus15':{**binding(m11_path),'scope':'Owner actual Server.Handler router7 top tests/15 subtests; log/source/mapping hashes and status matrix independently bound; Go not rerun'},
           'root_v16':binding(root_validation)},
       'collector_separation':'Old diagnostic-acquire-001/controller-review.json is not inherited as new controller acceptance. Its admin-only GET collection assumption failed with401 before AIPerf startup; original incomplete0/2 and charged500 are retained. New business-GET collector/probe, newroot002 controller review and fresh resource admission are required independently.',
       'limits':['No new Go tests/build, service, HTTP or native pressure during this review',
           'This is source/contract identity acceptance, not collector admission, performance, fullscreen or formal acceptance',
           'Neither 001 failure nor prior rejected review iteration is promoted to successful capture'],
       'performance_measured':False,'formal_acceptance':False}
    path=HERE/'independent-review-v16.json'
    with path.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2);stream.write('\n')
    import bench
    verified=bench.verify_candidate(HERE,16)
    print(json.dumps({'accepted':True,'path':str(path),'sha256':sha(path),'bench_verify_candidate':bool(verified)}))

if __name__=='__main__':main()
