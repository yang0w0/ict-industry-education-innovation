"""Seal concrete existing-W2 subrequest after pure offline checks only."""
from pathlib import Path
import ast,hashlib,json,subprocess,sys
ROOT=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,x):
    assert not p.exists(),'preserve prior result: '+str(p)
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')

def main():
    validation=ROOT/'validation-03';validation.mkdir(exist_ok=False)
    for p in ROOT.glob('*.py'):ast.parse(p.read_text(encoding='utf-8-sig'),filename=str(p))
    checks=[('unit',[sys.executable,'-X','utf8','-B','-m','unittest','test_offline','-v'],0),
        ('inspect',[sys.executable,'-X','utf8','-I','-B',str(ROOT/'wire_fixture.py'),'inspect'],0),
        ('missing-binding-denial',[sys.executable,'-X','utf8','-I','-B',str(ROOT/'wire_fixture.py'),'run'],1)]
    actual=[]
    for name,command,want in checks:
        with (validation/(name+'.stdout.log')).open('xb') as out,(validation/(name+'.stderr.log')).open('xb') as err:
            process=subprocess.run(command,cwd=ROOT,stdout=out,stderr=err,timeout=30,check=False)
        actual.append({'name':name,'argv':command,'actual_exit_code':process.returncode,'expected_exit_code':want})
        assert process.returncode==want,(name,(validation/(name+'.stderr.log')).read_text(encoding='utf-8-sig'))
    assert 'Ran 12 tests' in (validation/'unit.stderr.log').read_text(encoding='utf-8-sig')
    assert 'new existing-W2 runner binding' in (validation/'missing-binding-denial.stderr.log').read_text(encoding='utf-8-sig')
    inspect=json.loads((validation/'inspect.stdout.log').read_text(encoding='utf-8-sig'));assert inspect['entry_admitted'] is False
    b=read(ROOT/'BINDINGS.json');request=read(ROOT/'REQUEST.json')
    for record in [b['gateway'],b['mock_reference_only_not_launched_by_fixture'],b['BUILD'],b['W1R2_coordinator_return'],
            b['W1R2_result'],b['W1R2_external_return'],b['author_qualification'],b['lead_new_public_binding'],b['python']]:
        assert sha(Path(record['path']))==record['sha256']
    for record in list(b['configs'].values())+list(b['verified_current_source_files'].values()):
        assert sha(Path(record['path']))==record['sha256']
    assert request['BINDINGS_sha256']==sha(ROOT/'BINDINGS.json') and request['CASES_sha256']==sha(ROOT/'CASES.json')
    old=ROOT.parent/'sync-budget-candidate-20261114-01'
    assert sha(old/'REVIEW-RECEIPT.json')=='0838483f6dec1565682c6c46d91a08fb52b33af99d97b73872dfbab695248c6e'
    assert sha(old/'FILES-SHA256.json')=='36651d6db15bb6281fa93df8ecac3ad9737ac66f18358131342fa2314256f1cb'
    save(validation/'RESULT.json',{'status':'PASS_OFFLINE_ONLY','pure_unit_tests':12,'AST':'PASS','commands':actual,
        'entry_admitted':False,'fresh_public_prerequisite':'ACTUAL90002_W1R2_PASS_CONSUMED',
        'actual_current_build_source_files_checked':len(b['verified_current_source_files']),
        'function_wire_leaves_executed':0,'HTTP_listener_Go_build_Job_service_benchmark':0,
        'old49_package_seal':'UNCHANGED','new_qualification':'NOT_GRANTED','Memo':'OFF','performance_benefit':'UNKNOWN'})
    excluded={'FIXTURE-FILES-SHA256.json','REQUEST.json','DELIVERY-RECEIPT.json','FILES-SHA256.json','PACKAGE-SEAL.json'}
    fixture={p.relative_to(ROOT).as_posix():sha(p) for p in ROOT.rglob('*') if p.is_file()
        and '__pycache__' not in p.parts and p.name not in excluded}
    save(ROOT/'FIXTURE-FILES-SHA256.json',fixture)
    request['fixture_manifest_sha256']=sha(ROOT/'FIXTURE-FILES-SHA256.json')
    (ROOT/'REQUEST.json').write_text(json.dumps(request,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    index={**fixture,'FIXTURE-FILES-SHA256.json':sha(ROOT/'FIXTURE-FILES-SHA256.json'),'REQUEST.json':sha(ROOT/'REQUEST.json')}
    save(ROOT/'FILES-SHA256.json',index)
    receipt={'status':'EXECUTABLE_WIRE_FIXTURE_AND_PRECISE_W2_SUBREQUEST_OFFLINE_READY_NOT_EXECUTED',
        'root':str(ROOT),'request_sha256':sha(ROOT/'REQUEST.json'),'fixture_manifest_sha256':sha(ROOT/'FIXTURE-FILES-SHA256.json'),
        'delivery_manifest_sha256':sha(ROOT/'FILES-SHA256.json'),'files':len(index),'pure_unit_tests':12,
        'expected_wire_leaves':16,'actual_wire_leaves':0,'new_Go_roots':0,'new_product_files':0,
        'source_zip_sha256':b['source_zip_sha256'],'source_map_sha256':b['source_map_sha256'],
        'gateway_sha256':b['gateway']['sha256'],'new90002_public':'PASS_ACTUAL_W1R2_CONSUMED',
        'functional400':'NOT_RUN','G0_physical_bank_performance_CFG_admission':'PENDING',
        'new_resource_and_ticket':'PENDING_EXISTING_W2_RUNNER_MERGE_NO_REQUEST_SENT_TO_COORDINATOR',
        'state_bounds':'Targeted16wire scope + source/public references only; GATE-MAPPING contains uncovered/UNKNOWN strongerclaims, not automatic old10certificate.',
        'native_performance':'NOT_RUN','benefit':'UNKNOWN','adoption':'NONE','goal_complete':False,
        'validation':{'path':str(validation/'RESULT.json'),'sha256':sha(validation/'RESULT.json')},
        'handoff':'Cachelead and a285 review;9a61 soleexistingrunner/composition writer. No newcontroller/Job/ticket/window author; fixture only validates parent binding and actualnewgrant.'}
    save(ROOT/'DELIVERY-RECEIPT.json',receipt)
    save(ROOT/'PACKAGE-SEAL.json',{'files':len(index),'files_manifest_sha256':sha(ROOT/'FILES-SHA256.json'),
        'receipt_sha256':sha(ROOT/'DELIVERY-RECEIPT.json'),'request_sha256':sha(ROOT/'REQUEST.json'),
        'fixture_manifest_sha256':sha(ROOT/'FIXTURE-FILES-SHA256.json'),'scope':'Receipt/seal outside recursive payload manifest; exactrequest additionally signed byexistingW2grant.'})
    print(json.dumps({'state':receipt['status'],'files':len(index),'unit_tests':12,
        'request_sha256':sha(ROOT/'REQUEST.json'),'fixture_manifest_sha256':sha(ROOT/'FIXTURE-FILES-SHA256.json'),
        'receipt_sha256':sha(ROOT/'DELIVERY-RECEIPT.json'),'index_sha256':sha(ROOT/'FILES-SHA256.json'),'actual_wire_leaves':0}))

if __name__=='__main__':main()
