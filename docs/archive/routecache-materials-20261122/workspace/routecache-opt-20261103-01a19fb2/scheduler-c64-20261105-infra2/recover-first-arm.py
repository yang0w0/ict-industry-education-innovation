"""Offline full revalidation and continuation binding, without replaying arm one."""
import gzip
import hashlib
import importlib.util
import json
import msvcrt
from pathlib import Path
import sys
import types

HERE=Path(__file__).resolve().parent;BASE=HERE.parent
spec=importlib.util.spec_from_file_location('_infra2_preserved',HERE/'run.py')
parent=importlib.util.module_from_spec(spec);spec.loader.exec_module(parent)
run=parent.run
spec=importlib.util.spec_from_file_location('_actual_dual_quiescence',HERE/'quiescence-validator-v2.py')
drain=importlib.util.module_from_spec(spec);spec.loader.exec_module(drain)
old=parent.prior.gates
source=old.cost_source
begin=source.index("    qpath=bind(batch/'backend-quiescence.json')")
end=source.index('    value=analyze(',begin)
source=source[:begin]+"    actual_dual=_ACTUAL_DUAL(batch,bind)\n    quiescent=actual_dual['passed']\n"+source[end:]
source=source.replace("    value['source_sha256']=sources","    value['actual_dual_quiescence_v2']=actual_dual\n    value['source_sha256']=sources")
cost=types.ModuleType('_actual_disabled_dual_cost_v2');cost.__file__=old.cost.__file__
cost._READ_DUAL=old.prior.read_dual;cost._ACTUAL_DUAL=drain.validate_evidence
exec(compile(source,__file__+'::actual-dual-drain-contract','exec'),cost.__dict__)
raw_verify=cost.verify
def verify_cost_actual(batch,result,role):
    if role!='treatment':raise ValueError('Unexpected historical wrapper role')
    return raw_verify(batch,result,'control')
cost.verify=verify_cost_actual
old.prior.cost=cost
run.engine.cost.verify=old.prior.cost_verify
FIX=HERE/'validator-amendment-v2.json'


def gzsave(path,value):
    with gzip.open(path,'xt',encoding='utf-8',compresslevel=6) as f:json.dump(value,f,ensure_ascii=False,separators=(',',':'))


def freeze():
    if FIX.exists():raise FileExistsError('Amendment is immutable')
    result=drain.selftest()
    run.save(HERE/'quiescence-fixtures-v2.json',result)
    run.save(FIX,{'schema':'actual_dual_quiescence_contract_v2','source_only_validator_change':True,
        'original_plan_sha256':run.sha(run.PLAN),'original_native_and_failed_receipts_preserved':True,
        'failed_arm_not_reissued':True,'remaining_order':['S1','S1','B24'],'remaining_budget_seconds':750,
        'files':{str(p):run.sha(p) for p in (Path(__file__),HERE/'quiescence-validator-v2.py',HERE/'quiescence-fixtures-v2.json')},
        'change':'Read actual dual pre-stop receipt with identity/time/count checks, replacing obsolete single-node filename expectation.'})


def verify_binding():
    plan,g=run.verify_frozen();amend=run.read(FIX)
    assert amend['original_plan_sha256']==run.sha(run.PLAN)
    for name,digest in amend['files'].items():
        assert run.sha(Path(name))==digest
    return plan,g


def recover():
    plan,g=verify_binding();arm=run.CAMPAIGN/'a01';batch=arm/'batches/c064-gateway';out=arm/'revalidation-v2'
    if out.exists():raise FileExistsError('Never overwrite a revalidation attempt')
    out.mkdir()
    with (BASE/'dispatch.global.lock').open('r+b') as guard:
        guard.seek(0);msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        try:
            assert run.read(BASE/'dispatch-owner.json')['state']=='closed'
            ledger_before=run.sha(BASE/'load-ledger.jsonl');charge=g.bench.charged()
            original_failure=run.read(arm/'result.json');assert original_failure['state']=='failed'
            protocol=run.read(arm/'protocol.json');assert protocol['plan_sha256']==run.sha(run.PLAN)
            assert protocol['runtime_binary_sha256']==plan['runtime']['control']['sha256']
            assets=run.read(arm/'c064/nt/asset-verification.json')['assets']
            assert assets['gateway']['sha256']==plan['runtime']['control']['sha256'] and all(v['match'] for v in assets.values())
            config=run.read(batch/'configuration-verification.json')
            assert config['passed'] and config['normalized_sha256']==plan['normalized_config_sha256']
            prime=run.read(batch/'native/prime/result.json');assert prime['success'] and prime['source_requests']==4 and prime['convergence']['not_applicable']
            result=old.verify(batch,run.CAMPAIGN/'data/labels.jsonl',cap=6000,concurrency=64,arm='l3',protocol=arm/'protocol.json')
            gzsave(out/'matrix-integrity-verification-v2.json.gz',result)
            if not result['passed']:raise RuntimeError('Full native revalidation: '+repr(result['issues']))
            closure=run.c.parent_gate.native_parent_closure(batch)
            run.save(out/'native-observer-parent-closure-v2.json',closure)
            from record_end_observation_gate_v2 import verify as marker_verify
            marker=marker_verify(batch/'artifacts/native-record-end-v1',result['expected_UUID_start'],expected_count=result['issued_count'])
            run.c.parent_gate.bind_parent_closure_to_gate(closure,marker)
            run.save(out/'record-end-observation-verification-v2.json',marker)
            if not marker['passed']:raise RuntimeError('Native marker revalidation failed')
            processors=run.c.processor_links(batch,result,marker)
            run.save(out/'native-processor-ownership-verification-v2.json',processors)
            physical=run.engine.cost.verify(batch,result,'gateway')
            gzsave(out/'backend-cost-verification-v2.json.gz',physical)
            if not physical['passed'] or not physical['count_complete']:raise RuntimeError('Actual work closure: '+repr(physical['issues']))
            q=physical['actual_dual_quiescence_v2']
            if q['initialization_completed']!=4 or q['total_completed_including_initialization']!=result['issued_count']+4:
                raise RuntimeError('Dual backend total differs from all native requests plus initialization')
            for name in ('final-resource-check.json','final-role-resource-check.json'):
                prior_resource=run.read(batch/name)
                assert prior_resource['passed'] and not prior_resource['failures']
            # Same original final-resource functions, redirecting new receipts and
            # any failed-window projection so no original native file is written.
            for module in (g.bench,g.acquire):
                old_save=module.save
                module.save=lambda path,value: run.save(out/(Path(path).stem+'-revalidated-v2.json'),value)
                try:
                    if module is g.bench:module.final_resources(batch)
                    else:module.final_role_resources(batch,arm/'c064/nt')
                finally:module.save=old_save
            # Complete the omitted closed-only postprocessing. This new canonical
            # cost file did not previously exist; the old failed result remains.
            assert not (batch/'backend-cost-verification.json').exists()
            run.save(batch/'backend-cost-verification.json',physical)
            run.archive_own_closed(arm,arm/'c064/nt')
            actual=sum(p.stat().st_size for p in arm.rglob('*') if p.is_file())
            assert actual<=plan['closed_arm_bound_bytes']
            from admission import check
            stock=run.inventory(run.frozen_roots(BASE/'constraints-audit.json'))
            forecast=plan['active_prediction_bytes']+2*plan['closed_arm_bound_bytes']+plan['report_reserve_bytes']
            import psutil
            verdict=check(logical_bytes=stock['logical_bytes'],allocated_bytes=stock['allocated_bytes'],projected_bytes=forecast,
                available_memory_bytes=psutil.virtual_memory().available,free_disk_bytes=psutil.disk_usage(BASE.anchor).free,
                charged_seconds=g.bench.charged(),reserved_seconds=750+14640,candidate_slots_consumed=2,candidate_slot=3)
            run.save(out/'fresh-remaining-resource-admission.json',{'verdict':verdict,'inventory':stock,'forecast':forecast,'remaining_seconds':750,'protected_seconds':14640})
            assert not stock['errors'] and verdict['admitted']
            assert g.bench.charged()==charge and run.sha(BASE/'load-ledger.jsonl')==ledger_before
            receipt={'schema':'scheduler_first_arm_full_offline_revalidation_v2','passed':True,'state':'complete',
                'original_failed_result_preserved':True,'original_failed_result_sha256':run.sha(arm/'result.json'),
                'role':'original first B24 arm of existing ABBA','new_business_requests':0,'new_load_charge_seconds':0,
                'issued':result['issued_count'],'closed_bytes':actual,'total_backend_completed_including_initialization':q['total_completed_including_initialization'],
                'complete_work_accounting':True,'native_errors_timeouts_cancels':0,'actual_dual_quiescence':q,
                'binary_sha256':plan['runtime']['control']['sha256'],'config_normalized_sha256':plan['normalized_config_sha256'],
                'charged_seconds':charge,'remaining_pre_registered_seconds':750,'protected_seconds':14640,
                'amendment_sha256':run.sha(FIX),'files':{str(p):run.sha(p) for p in out.iterdir() if p.is_file()},'at_utc':run.utc()}
            run.save(arm/'revalidated-v2.json',receipt)
            print(json.dumps({k:receipt[k] for k in ('passed','issued','closed_bytes','charged_seconds','new_load_charge_seconds')}))
        except BaseException as error:
            run.save(out/'revalidation-failure.json',{'failure':repr(error),'new_loads':0})
            raise
        finally:
            guard.seek(0);msvcrt.locking(guard.fileno(),msvcrt.LK_UNLCK,1)


if __name__=='__main__':
    if sys.argv[1]=='freeze':freeze()
    elif sys.argv[1]=='recover':recover()
    elif sys.argv[1]=='verify':
        plan,g=verify_binding();print(json.dumps({'passed':True,'charged':g.bench.charged()}))
    else:
        index=int(sys.argv[1]);assert index in (2,3,4),'Arm 1 must never be replayed'
        verify_binding();assert run.read(run.CAMPAIGN/'a01/revalidated-v2.json')['passed']
        run.execute_one(index)
