"""One final offline validation and immutable receipt; no native window requested."""
from pathlib import Path
import ast,hashlib,json,subprocess,sys
ROOT=Path(__file__).resolve().parent
CTRL=ROOT/'controller'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,x):
    assert not p.exists(),'preserve previous receipt: '+str(p)
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    validation=ROOT/'validation';validation.mkdir(exist_ok=False)
    parsed=[]
    for p in ROOT.rglob('*.py'):
        ast.parse(p.read_text(encoding='utf-8-sig'),filename=str(p));parsed.append(str(p.relative_to(ROOT)))
    command=[sys.executable,'-B','-m','unittest','test_sync_offline','-v']
    with (validation/'UNIT.stdout.log').open('xb') as out,(validation/'UNIT.stderr.log').open('xb') as err:
        process=subprocess.run(command,cwd=CTRL,stdout=out,stderr=err,check=False,timeout=30)
    save(validation/'UNIT-RESULT.json',{'command':command,'cwd':str(CTRL),'actual_exit_code':process.returncode,
        'scope':'12 pure Python contracts, including fault rejection and sparse sample rules. No Go/build/HTTP/service/benchmark.',
        'initial10_test_run':'Prior actual toolchunk635967 exit0; final adds2 partition cases.',
        'stdout_sha256':sha(validation/'UNIT.stdout.log'),'stderr_sha256':sha(validation/'UNIT.stderr.log')})
    assert process.returncode==0,(validation/'UNIT.stderr.log').read_text(encoding='utf-8-sig')
    assert 'Ran 12 tests' in (validation/'UNIT.stderr.log').read_text(encoding='utf-8-sig')
    # Immutable controller payload, ticket request kept out to avoid a manifest/request hash cycle.
    files={p.relative_to(CTRL).as_posix():sha(p) for p in CTRL.rglob('*') if p.is_file()
        and p.name not in ('FILES-SHA256.json','NATIVE-TICKET-REQUEST.json') and '__pycache__' not in p.parts}
    save(CTRL/'FILES-SHA256.json',files)
    request=read(CTRL/'NATIVE-TICKET-REQUEST.json')
    request.update(plan_sha256=sha(CTRL/'PLAN.json'),bindings_sha256=sha(CTRL/'BINDINGS.json'),
        package_manifest_sha256=sha(CTRL/'FILES-SHA256.json'))
    (CTRL/'NATIVE-TICKET-REQUEST.json').write_text(json.dumps(request,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    sys.path.insert(0,str(CTRL));sys.path.insert(0,str(CTRL/'controller-kernel'))
    sys.path.insert(0,str(CTRL/'controller-kernel/support'))
    from sync_contract import verify_package
    binding,plan,gates=verify_package(CTRL)
    assert gates['entry_admitted'] is False and binding['gateway']['path'] is None
    # The read-only kernel copy, configuration base and historical records remain bound.
    provenance=read(ROOT/'CONTROLLER-REUSE.json')
    for name,ref in provenance['reused'].items():
        if name.startswith('controller-kernel/'):
            assert sha(CTRL/name)==ref['sha256_before_adaptation']==sha(Path(ref['source']))
    historical=read(ROOT/'evidence/INPUTS-SHA256.json')
    for ref in historical.values():assert sha(Path(ref['path']))==ref['sha256']
    save(validation/'OFFLINE-RESULT.json',{'status':'PASS_OFFLINE_ONLY','Python_AST_files':parsed,
        'unit_tests':12,'unit_actual_exit_code':process.returncode,'controller_payload_files':len(files),
        'controller_entry_gates':gates,'historical_inputs_rechecked':len(historical),
        'source_bridge':'900zip memberSHA verified/899same/one test-only delta, no dynamic transfer',
        'Go_gofmt_build_HTTP_services_benchmark':{'Go':0,'gofmt':0,'build':0,'HTTP':0,'services':0,'benchmark':0},
        'functional_gate':'NOT_RUN','native_integration':'NOT_RUN','benefit':'UNKNOWN','adoption':'NONE'})
    index={p.relative_to(ROOT).as_posix():sha(p) for p in ROOT.rglob('*') if p.is_file()
        and '__pycache__' not in p.parts and p.name not in ('REVIEW-RECEIPT.json','PACKAGE-SEAL.json')
        and p!=ROOT/'FILES-SHA256.json'}
    save(ROOT/'FILES-SHA256.json',index)
    receipt={'status':'SINGLE_SYNC400_CANDIDATE_OFFLINE_READY_NATIVE_NOT_ADMITTED',
        'source_zip_sha256':binding['source_zip_sha256'],'source_map_sha256':binding['source_map_sha256'],
        'gateway':'NOT_BOUND_HERE_NEW90002_QUALIFICATION_PENDING','old90001':'PUBLIC_FAIL_RETAINED',
        'factor':plan['factor'],'configs':plan['configs'],'raw_records':5012,'tail_records':51,
        'target_timeout_records':16,'correct_L3_hits':1725,'late_correct_hit_opportunity_risks':2,
        'historical_fixed_others_zero_target_P99_reduction_percent':[.870053086261319,2.043778919189842,0],
        'counterfactual_scope':'Historical attribution only; not new measured gain/formalD-G upper bound; indirect system effects not modelled.',
        'validation':{'path':str(validation/'OFFLINE-RESULT.json'),'sha256':sha(validation/'OFFLINE-RESULT.json')},
        'controller_manifest_sha256':sha(CTRL/'FILES-SHA256.json'),
        'package_files':len(index),'package_manifest_sha256':sha(ROOT/'FILES-SHA256.json'),
        'functional_and_native':'NOT_RUN','next':'Cache lead merges into existing scheduling; require actual new90002 public/candidate gate/precise admission/resources and fresh coordinator ticket. No new task/author/round requested.',
        'goal_complete':False,'product_source_writes':0,'product_default_writes':0,'adoption':'NONE'}
    save(ROOT/'REVIEW-RECEIPT.json',receipt)
    save(ROOT/'PACKAGE-SEAL.json',{'receipt_sha256':sha(ROOT/'REVIEW-RECEIPT.json'),
        'files_manifest_sha256':sha(ROOT/'FILES-SHA256.json'),'files':len(index),'scope':'All owned package payload; receipt/seal excluded from recursive manifest to avoid circular hashes.'})
    print(json.dumps({'status':receipt['status'],'unit_tests':12,'package_files':len(index),
        'receipt_sha256':sha(ROOT/'REVIEW-RECEIPT.json'),'manifest_sha256':sha(ROOT/'FILES-SHA256.json'),'entry_admitted':False}))

if __name__=='__main__':main()
