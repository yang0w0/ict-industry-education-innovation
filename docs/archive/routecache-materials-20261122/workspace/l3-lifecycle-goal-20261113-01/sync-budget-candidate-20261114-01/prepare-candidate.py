"""Prepare one configuration candidate and owned controller; never start native work."""
from pathlib import Path
import copy,hashlib,json,shutil,zipfile
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent/'joint-diagnostic-review-plan-20261114-01/controller-draft-v02'
JOINT=ROOT.parent.parent/'routecache-parallel-20261113/answer/joint-candidate-891-893-892-c07-02'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def ref(p):return {'path':str(p),'sha256':sha(p)}
def main():
    dest=ROOT/'controller';dest.mkdir(exist_ok=False)
    manifest=read(BASE/'FILES-SHA256.json')
    reused=['performance_controller.py','native_engine.py','performance_runtime.py','performance_contract.py',
        'measurement.py','diagnostic_metrics.py','PYTHON-NATIVE-DEPENDENCIES.json']
    reused += [n for n in manifest if n.startswith('controller-kernel/')]
    provenance={}
    for name in reused:
        src=BASE/name;assert sha(src)==manifest[name],name
        target=dest/name;target.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(src,target)
        provenance[name]={'source':str(src),'sha256_before_adaptation':sha(src)}
    oldmap=read(BASE/'BINDINGS.json')['source_map']
    parentmap=read(Path(oldmap['path']));newmap=read(JOINT/'delivery/FILES-SHA256.json')
    assert len(parentmap)==len(newmap)==900 and set(parentmap)==set(newmap)
    changed=[k for k in newmap if parentmap[k]!=newmap[k]]
    assert changed==['internal/routing/amplification_guard_test.go'],changed
    assert sha(JOINT/'delivery/source.zip')=='724d72ab934febe7a2ec2c73d1b0faf4f4082e240cfc1c156cd663454f997985'
    assert sha(JOINT/'delivery/FILES-SHA256.json')=='6014f354ad1a205d908a41f817be00ae1a0de1d3ba81452dbb19284dd09baa1f'
    with zipfile.ZipFile(JOINT/'delivery/source.zip') as z:
        assert set(z.namelist())==set(newmap)
        for name,want in newmap.items():assert hashlib.sha256(z.read(name)).hexdigest()==want,name
    save(ROOT/'SOURCE-90002-BRIDGE.json',{'state':'STATIC_SOLE_TEST_DELTA_VERIFIED_NO_DYNAMIC_TRANSFER',
        'source':ref(JOINT/'delivery/source.zip'),'source_map':ref(JOINT/'delivery/FILES-SHA256.json'),
        'author_delta':ref(JOINT/'SOURCE-DELTA.json'),'author_receipt':ref(JOINT/'FINAL-CANDIDATE-RECEIPT.json'),
        'source_files_verified':900,'unchanged':899,'changed':changed,
        'production_L3_execution_guard_files':'Byte-identical to900-01; bounded static review reusable only at same static scope.',
        'old90001_gateway_sha256':'9e0eafd2d05f7e123b0a7506833bd56cc682d389a97722ce72bb2d9b25196b6b',
        'old90001_status':'PUBLIC_FAIL','new90002_gateway':'NOT_BUILT_NOT_BOUND',
        'new90002_public':'NOT_RUN','static_review':str(ROOT.parent/'joint-diagnostic-review-plan-20261114-01/final900-l3-static-review-01/REVIEW-RECEIPT.json'),
        'w1_correction':ref(ROOT.parent/'joint-diagnostic-review-plan-20261114-01/w1-public-fail-addendum-01/ADDENDUM.json')})
    configs=dest/'configs';configs.mkdir()
    shutil.copyfile(BASE/'configs/OFF.json',configs/'CONTROL.json')
    cfg=read(configs/'CONTROL.json');assert cfg['cache']['l3']['sync_budget_ms']==1000
    cfg['cache']['l3']['sync_budget_ms']=400;save(configs/'EXPERIMENT.json',cfg)
    plan=read(BASE/'PLAN.json')
    plan.update(state='OFFLINE_SINGLE_FACTOR_READY_PENDING_NEW90002_BUILD_PUBLIC_FUNCTIONAL_GATE_AND_TICKET',
        run_kind='same_build_l3_sync_budget_single_factor',run_id='cache-joint-sync400-abba-01',
        arm_order=['CONTROL','EXPERIMENT','EXPERIMENT','CONTROL'],diagnostic_modes=['off']*4,
        configs={n:ref(configs/(n+'.json')) for n in ('CONTROL','EXPERIMENT')},
        only_variable='cache.l3.sync_budget_ms CONTROL1000 vs EXPERIMENT400. Diagnostic OFF, Memo OFF, all other complete G0 values and actual launch conditions fixed.',
        complete_status='SYNC400_ENGINEERING_ABBA_COMPLETE_NOT_ADOPTED',
        claim_limits='One fixed-Mock single-factor engineering ABBA, not formal40/30, realmodel, optimum eviction D/L/weights or adoption.',
        source_target=str(JOINT),source_map_sha256=sha(JOINT/'delivery/FILES-SHA256.json'),
        source_zip_sha256=sha(JOINT/'delivery/source.zip'),new_gateway_sha256=None,
        fullCFG_state='G0_DERIVED_PAIR_FROZEN_SINGLE_FACTOR_PENDING_ACTUAL_FUNCTIONAL_GATE',
        factor={'path':'/cache/l3/sync_budget_ms','CONTROL':1000,'EXPERIMENT':400},
        hypothesis='End L3 lookup priority wait earlier; reuse already-dispatched upstream. Header readiness is not body readiness. No claim of earlier RPC launch.',
        rollback='Select CONTROL1000 or omit experimental override. Do not change product default.',
        metric_contract=ref(BASE/'METRICS-CONTRACT.json'))
    plan['metric_contract_scope']='Base raw-denominator/CPU/TPOT definitions only; diagnostic switch design superseded by local SYNC-METRICS-CONTRACT.json.'
    save(dest/'PLAN.json',plan)
    binding=read(BASE/'BINDINGS.json')
    binding.update(source_zip_sha256=plan['source_zip_sha256'],source_map_sha256=plan['source_map_sha256'],
        source_zip=ref(JOINT/'delivery/source.zip'),source_map=ref(JOINT/'delivery/FILES-SHA256.json'),
        joint_source_state='FROZEN90002_NEW_BUILD_PENDING',joint_qualification=None,engineering_admission=None,
        fullCFG_state=plan['fullCFG_state'],admission_missing='New exact90002 build and public qualification, candidate400 actual functional gate, exact G0/pool/bank admission and fresh coordinator one-use ticket; W1_01 PUBLIC_FAIL retained.',
        native_path='Owned adapted draft only; no new native execution.',
        historical_failed_build={'source90001':read(BASE/'BINDINGS.json')['source_zip_sha256'],
            'gateway_sha256':'9e0eafd2d05f7e123b0a7506833bd56cc682d389a97722ce72bb2d9b25196b6b','state':'PUBLIC_FAIL'},
        sync_qualification=None)
    binding.pop('preliminary_joint_map',None)
    # The consumed893 certificate remains ancestry only, never a new admission.
    save(dest/'BINDINGS.json',binding)
    driver=(BASE/'study_driver.py').read_text(encoding='utf-8-sig')
    driver=driver.replace('bind_runtime_gateway\n','bind_runtime_gateway\nfrom sync_contract import bind_runtime_policy,runtime_arm_binding\n')
    driver=driver.replace("'SAME_BUILD_DIAGNOSTIC_SWITCH_ONLY'","'SAME_BUILD_SYNC_BUDGET_ONLY'")
    driver=driver.replace("active_mode={'value':'off'}","active_mode={'value':'off'}\n    active_policy={'value':'CONTROL'}")
    driver=driver.replace("bind_runtime_gateway(argv,a.GATEWAY,plan['configs'][active_mode['value'].upper()],output,kwargs['env'],active_mode['value'])",
        "bind_runtime_policy(argv,a.GATEWAY,plan,active_policy['value'],output,kwargs['env'])")
    driver=driver.replace("active_mode['value']=plan.get('diagnostic_modes',['off']*len(plan['arm_order']))[number-1]",
        "policy,mode=runtime_arm_binding(plan,number-1)\n            require(policy==name,'actual policy order drift')\n            active_policy['value'],active_mode['value']=policy,mode")
    driver=driver.replace('actual893-same-build-diagnostics-public-c32-v1','joint90002-sync400-public-c32-v1')
    driver=driver.replace("'diagnostic_switch_observed'","'diagnostics_remain_OFF'")
    (dest/'study_driver.py').write_text(driver,encoding='utf-8')
    controller=(dest/'performance_controller.py').read_text(encoding='utf-8-sig').replace('from joint_contract import verify_package','from sync_contract import verify_package')
    controller=controller.replace('Same-build handler/full-CFG admission pending; no window may start','New90002 public/candidate400/full-CFG admission pending; no window may start')
    (dest/'performance_controller.py').write_text(controller,encoding='utf-8')
    measurement=(dest/'measurement.py').read_text(encoding='utf-8-sig')
    measurement=measurement.replace("sys.path.insert(0,str(Path(__file__).resolve().parent.parent))",
        "_binding=json.loads((Path(__file__).resolve().parent/'BINDINGS.json').read_text(encoding='utf-8-sig'))\nsys.path.insert(0,_binding['legacy_root'])")
    (dest/'measurement.py').write_text(measurement,encoding='utf-8')
    save(ROOT/'CONTROLLER-REUSE.json',{'reused':provenance,
        'adapted':['performance_controller.py','study_driver.py','measurement.py'],
        'new_contract':'sync_contract.py replaces diagnostic OFF/ON validator; policy selection independent of always-OFF diagnostic mode.',
        'measurement_import_fix':'Resolve original benchlib from bound legacy_root; no reliance on newly nested directory parent.',
        'kernel':'Byte-exact consumed component registration/Job kernel. Native performance integration NOT_RUN.',
        '96c_reuse':'Kernel registration/nonce/finalize, reset/readiness, complete TPOT and creation-bound CPU only. Do not reuse sync400 factor/CFG gate for QueryMemo or change QueryMemo in this experiment.'})
    request=read(BASE/'NATIVE-TICKET-REQUEST.json')
    for k in ('state','run_kind','run_id','source_zip_sha256','source_map_sha256','arm_order','diagnostic_modes'):
        request[k]=plan[k]
    request.update(owner=plan['run_id'],scope=[plan['run_id']],full_cfg_sha256={k:v['sha256'] for k,v in plan['configs'].items()},
        plan_sha256=None,bindings_sha256=None,package_manifest_sha256=None,
        not_submitted='DRAFT_NOT_REQUESTED. Existing machine author/new90002 public/candidate gate first. Rebind and reseal from actual receipts, then cache lead schedules fresh coordinator grant; no old ticket or new task.')
    request['entry']=[str(x).replace(str(BASE),str(dest)) for x in request['entry']]
    request['finalize_after_actual_actor_exit']=[str(x).replace(str(BASE),str(dest)) for x in request['finalize_after_actual_actor_exit']]
    save(dest/'NATIVE-TICKET-REQUEST.json',request)
    print(json.dumps({'source_files':900,'production_changes':0,'configs':{k:v['sha256'] for k,v in plan['configs'].items()},'native':'NOT_RUN'}))

if __name__=='__main__':main()
