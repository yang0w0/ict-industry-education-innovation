"""Offline only: recover existing closed D evidence; never dispatch or alter old failure."""
from __future__ import annotations
import json
from pathlib import Path
import traceback
import matrix_timed_controller_v1 as original
import matrix_timed_verify_v2 as verifier
from record_end_observation_gate_v2 import verify as marker_verify

BASE=Path(__file__).resolve().parent
ROOT=BASE/'matrix-001'
RECEIPT=ROOT/'c001-direct-offline-recovery-v1.json'
REVIEW=ROOT/'c001-direct-offline-recovery-v1-independent-review.json'
OLD_PROTOCOL='64050c4a84efef13ce98fd32b6a895f5762e354081c27b8cbbb6ad632dd8592e'
OLD_PLAN='e635750d0e2ebf100621f5c1c862c6c017bdc0a1138f3acee175a770e4385adc'
COMPONENT=BASE/'matrix-c1-direct-closed-independent-audit-v1.json'
COMPONENT_SHA='fb7195c3e1d5225852dbdeb3894a048b99063757836b25ad5e74b796f4f2bd38'


def recover(root=ROOT):
    root=Path(root).resolve()
    if root!=ROOT.resolve() or RECEIPT.exists():raise ValueError('Only one new offline receipt, exact current Goal')
    batch=root/'batches/c001-direct'
    if (root/'batches/c001-gateway').exists() or (root/'nt').exists():raise RuntimeError('Original O activation cannot be silently reused')
    paths=[root/'protocol-c001.json',BASE/'matrix-C1-plan.json',root/'checkpoint.json',root/'dispatch-c001.json',
        root/'controller-review-c001.json',batch/'matrix-integrity-verification.json',batch/'window.json',batch/'resources.jsonl',
        batch/'artifacts/profile_export_raw.jsonl.gz',batch/'artifacts/profile_export.jsonl.gz',batch/'artifacts/profile_export_aiperf.json',
        batch/'artifacts/logs/aiperf.log',batch/'aiperf.stdout.log',batch/'aiperf.stderr.log',BASE/'load-ledger.jsonl']
    before={str(p.resolve()):original.sha(p) for p in paths}
    result={'schema':'C1_direct_existing_window_offline_recovery_v1','scope':'offline_recovery_of_existing_C1_direct_only',
        'passed':False,'formal_acceptance':False,'new_native_windows':0,'new_load_charge_seconds':0,'pair_completed':False,
        'recovery_source_sha256':original.sha(Path(__file__)),'verifier_v2_sha256':original.sha(Path(verifier.__file__)),
        'original_protocol_sha256':OLD_PROTOCOL,'original_plan_sha256':OLD_PLAN,'original_artifact_sha256':before,
        'original_failed_checkpoint_retained':True,'original_failed_verifier_retained':True,'old_dispatch_lock_retained':True,
        'timing_limit':'Native60 source-bound issuance from frozen perf-clock implementation plus normal duration stop. Logger wall59.982s retained, not exact monotonic sent_end; complete elapsed60.57s includes drain.'}
    try:
        if before[str((root/'protocol-c001.json').resolve())]!=OLD_PROTOCOL or original.sha(BASE/'matrix-C1-plan.json')!=OLD_PLAN:
            raise RuntimeError('Original source/protocol binding changed')
        protocol,_=original.verify_frozen(root)
        failed=original.read(batch/'matrix-integrity-verification.json');checkpoint=original.read(root/'checkpoint.json')
        if failed.get('passed') is not False or failed.get('issues')!=['ValueError: Missing/ambiguous native profiling NOTICE events']:
            raise RuntimeError('Offline exception limited to original sole NOTICE reader failure')
        if checkpoint.get('state')!='incomplete' or checkpoint.get('completed_windows')!=0 or checkpoint.get('expected_windows')!=2:
            raise RuntimeError('Original failure checkpoint changed')
        if original.sha(COMPONENT)!=COMPONENT_SHA or original.read(COMPONENT).get('component_audit_passed') is not True:
            raise RuntimeError('Actual108 independent component evidence missing')
        integrity=verifier.verify(batch,root/'data/c001/labels.jsonl',cap=600,concurrency=1,arm='baseline',protocol=root/'protocol-c001.json')
        result['integrity']=integrity
        if integrity.get('passed') is not True or integrity.get('issued_count')!=108:raise RuntimeError('Actual closed108 whole-population verification failed')
        closure=original.parent_gate.native_parent_closure(batch)
        marker=marker_verify(batch/'artifacts/native-record-end-v1',integrity['expected_UUID_start'],expected_count=108)
        original.parent_gate.bind_parent_closure_to_gate(closure,marker)
        result.update(native_parent_closure=closure,marker_gate=marker)
        if marker.get('passed') is not True:raise RuntimeError('Actual native marker closure/coverage failed')
        result['processor_links']=original.processor_links(batch,integrity,marker)
        for name in ('final-resource-check.json','final-role-resource-check.json'):
            check=original.read(batch/name)
            if check.get('passed') is not True or check.get('failures')!=[]:raise RuntimeError('Original final resource gate not passed')
        closed=original.read(root/'nc/role-closed.json')
        if closed.get('closed') is not True or closed.get('error') is not None or closed.get('surviving_owned_pids')!=[]:
            raise RuntimeError('Original baseline backend closure incomplete')
        original.verify_frozen(root)
        if any(original.sha(Path(p))!=digest for p,digest in before.items()):raise RuntimeError('Original failed/complete evidence or ledger changed')
        immutable={path:digest for path,digest in before.items() if Path(path).name!='load-ledger.jsonl'}
        immutable.update({path:binding['sha256'] for path,binding in integrity['strict_result']['inputs'].items()})
        immutable.update(marker['source_artifact_sha256'])
        plan=original.read(BASE/'matrix-C1-plan.json')
        immutable.update({str((BASE/path).resolve()):digest for path,digest in plan['script_sha256'].items()})
        immutable.update(plan['native_source_sha256'])
        for path in [root/'nc/role-closed.json',batch/'final-resource-check.json',batch/'final-role-resource-check.json',
                     *(batch/'native/prime').glob('*')]:
            if path.is_file():immutable[str(path.resolve())]=original.sha(path)
        if any(original.sha(Path(p))!=digest for p,digest in immutable.items()):raise RuntimeError('Original immutable component/source evidence changed')
        result.update(passed=True,component_independent_audit_sha256=COMPONENT_SHA,
            original_checkpoint_sha256=before[str((root/'checkpoint.json').resolve())],
            original_dispatch_sha256=before[str((root/'dispatch-c001.json').resolve())],immutable_original_sha256=immutable,
            actual_issued_requests=108,actual_cohorts=integrity['actual_issued_cohorts'],unused_master_requests=integrity['unused_master_count'],
            candidate=protocol['candidate'],original_artifacts_unchanged=True)
    except Exception as error:
        result.update(error=repr(error),traceback=traceback.format_exc())
    original.write_new(RECEIPT,result)
    if result['passed'] is not True:raise RuntimeError('Offline recovery failed; retain new rejected receipt')
    return result


if __name__=='__main__':
    result=recover()
    print(json.dumps({'passed':result['passed'],'actual_issued':result['actual_issued_requests'],'receipt':str(RECEIPT),
                      'receipt_sha256':original.sha(RECEIPT),'no_new_load':True}))
