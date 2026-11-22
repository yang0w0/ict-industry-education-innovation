"""Offline recovery of the fourth existing arm, with no load execution entrypoint."""
import hashlib
import importlib.util
import inspect
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
v2=load('_retained_arm01_recovery_v2',HERE/'recover-first-arm.py')
v3=load('_resolution_quiescence_v3',HERE/'quiescence-validator-v3.py')
run=v2.run
FIX=HERE/'validator-amendment-v3.json'
v2.cost._ACTUAL_DUAL=v3.validate_evidence


def verify_binding():
    plan,g=v2.verify_binding()
    amendment=run.read(FIX)
    assert amendment['parent_v2_amendment_sha256']==run.sha(v2.FIX)
    assert amendment['original_plan_sha256']==run.sha(run.PLAN)
    for path,digest in amendment['files'].items():assert run.sha(Path(path))==digest
    return plan,g


def freeze():
    if FIX.exists():raise FileExistsError('Never replace validator amendment')
    assert run.read(HERE/'quiescence-clock-fixtures-v3.json')['passed']
    run.save(FIX,{'schema':'dual_quiescence_resolution_contract_v3','parent_v2_amendment_sha256':run.sha(v2.FIX),
        'original_plan_sha256':run.sha(run.PLAN),'native_raw_and_failed_v2_receipts_preserved':True,
        'arm4_not_reissued':True,'new_loads':0,'new_charge_seconds':0,
        'difference':'Cross-clock interval uses independently recorded clock resolution, exact UTC integer conversion; actual same-clock and source-order checks unchanged.',
        'files':{str(p):run.sha(p) for p in (Path(__file__),HERE/'quiescence-validator-v3.py',HERE/'clock-environment-v3.json',
            HERE/'test-quiescence-clock-v3.py',HERE/'quiescence-clock-fixtures-v3.json')}})


source=inspect.getsource(v2.recover)
changes={"arm=run.CAMPAIGN/'a01'":"arm=run.CAMPAIGN/'a04'",'revalidation-v2':'revalidation-v3',
    '-revalidated-v2':'-revalidated-v3','verification-v2':'verification-v3','closure-v2':'closure-v3',
    "forecast=plan['active_prediction_bytes']+2*plan['closed_arm_bound_bytes']+plan['report_reserve_bytes']":"forecast=plan['report_reserve_bytes']",
    'reserved_seconds=750+14640':'reserved_seconds=14640',"'remaining_seconds':750":"'remaining_seconds':0",
    "'schema':'scheduler_first_arm_full_offline_revalidation_v2'":"'schema':'scheduler_fourth_arm_full_offline_revalidation_v3'",
    "'role':'original first B24 arm of existing ABBA'":"'role':'original fourth B24 arm of existing ABBA'",
    "'remaining_pre_registered_seconds':750":"'remaining_pre_registered_seconds':0",'revalidated-v2.json':'revalidated-v3.json'}
for old,new in changes.items():
    if old not in source:raise RuntimeError('Recovery adaptation anchor missing: '+old)
    source=source.replace(old,new)
context=dict(v2.__dict__);context.update(verify_binding=verify_binding,FIX=FIX)
exec(compile(source,__file__+'::same-full-revalidation-arm04','exec'),context)
recover=context['recover']

if __name__=='__main__':
    if sys.argv[1]=='freeze':freeze()
    elif sys.argv[1]=='recover':recover()
    elif sys.argv[1]=='verify':
        plan,g=verify_binding();print(json.dumps({'passed':True,'charged':g.bench.charged()}))
    else:raise ValueError('Offline only: no load entrypoint')
