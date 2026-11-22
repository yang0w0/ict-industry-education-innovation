"""Explicit immutable offline acceptance and stage receipt bindings; read only."""
from pathlib import Path
import hashlib,json

SUITE=Path(__file__).resolve().parent
BASE=SUITE.parent
ACCEPTANCE=BASE/'c32-inventory-offline-repair-20261106'
ORIGINAL=BASE/'c32-observation-contract2-20261106'
CONTRACT_SHA='9410d8b8e81fc10e1d2faee9521d7516654fd16fa306056b3ecef03c0070e6aa'
PINNED={
 'final_audit':(ACCEPTANCE/'FINAL-AUDIT.json','94ccfc8c897034fc9ef1c4e79039e9f5d5661b7da724d0d4e41245c4f7ce4d08'),
 'final_source_freeze':(ACCEPTANCE/'FINAL-SOURCE-FREEZE.json','78938c5f3501cde914fef3d1352a8283852f92b0b9bf790d8b928a29e1ef15d5'),
 'offline_unit':(ACCEPTANCE/'rounds/r01/bundle-result.json','5c2a17b76c1f8e2bbff7d905825c324d7cb2c800206d3c47620f32fe96680b83'),
 'offline_fullscope':(ACCEPTANCE/'fullscope/result.json','bb9f675f2620a432b27b3a43eb4e7d6314b48a01759578b67249ade0b610edf4'),
 'contract_freeze':(ORIGINAL/'CONTRACT-FREEZE.json',CONTRACT_SHA),
 'collector_binding':(ORIGINAL/'inventory-binding.json','5586bc728f870aae6ea6cfb3136d759e79edad0ded0dff22e2de3cf1082b7daf'),
 'offline_index':(ACCEPTANCE/'evidence-index.json','51065a6739aa0a01fbfd07811372cd13ef3ed3085c4fda22f3987ada3a1fa117'),
}

class EvidenceBindingError(RuntimeError):pass

def require(ok,message):
    if not ok:raise EvidenceBindingError(message)

def read(path):return json.loads(Path(path).read_text(encoding='utf8'))

def identity(path):
    path=Path(path)
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return dict(path=str(path),bytes=path.stat().st_size,sha256=digest)

def verify_receipt(row,expected_path=None):
    require(isinstance(row,dict) and {'path','bytes','sha256'}.issubset(row),'Complete receipt identity required')
    path=Path(row['path'])
    require(path.is_absolute() and '..' not in path.parts,'Explicit absolute receipt path required')
    if expected_path is not None:require(path==Path(expected_path),'Receipt absolute path differs: '+str(path))
    actual=identity(path)
    require(all(actual[k]==row[k] for k in ('path','bytes','sha256')),'Receipt SHA/length differs: '+str(path))
    return read(path)

def verify_latest_offline(records=None):
    actual={}
    for role,(path,digest) in PINNED.items():
        row=identity(path)
        require(row['sha256']==digest,'Frozen offline identity changed: '+role)
        actual[role]=row
    if records is not None:
        require(set(records)==set(actual),'Offline receipt role set differs')
        for key in actual:require(records[key]==actual[key],'Explicit latest offline receipt differs: '+key)
    audit=read(actual['final_audit']['path']);frozen=read(actual['final_source_freeze']['path'])
    unit=read(actual['offline_unit']['path']);full=read(actual['offline_fullscope']['path'])
    require(audit.get('passed') is True and audit.get('status')=='OFFLINE_ACCEPTANCE_PASS_STOPPED','Latest final audit has not passed')
    require(unit.get('passed') is True and unit.get('development_round')==1
            and unit.get('planned_tests')==65 and unit.get('tests_run')==65
            and unit.get('counts')==dict(PASS=65,FAIL=0,NOT_RUN=0),'Actual65-case development acceptance required')
    cases=unit.get('cases',[])
    require(len(cases)==65 and all(c.get('status')=='PASS' for c in cases)
            and sum(c.get('baseline_case') is not None for c in cases)==54,'Actual case denominator/status differs')
    require(frozen.get('stage')=='FINAL_SOURCE_FROZEN_AFTER_DEVELOPMENT_PASS'
            and frozen.get('contract_freeze_sha256')==CONTRACT_SHA
            and frozen.get('development_result')==actual['offline_unit'],'Final source freeze does not bind the actual passing round')
    require(audit.get('final_source_freeze')==actual['final_source_freeze']
            and audit.get('fullscope',{}).get('result')==actual['offline_fullscope'],'Final audit evidence cross-binding differs')
    for row in frozen['artifacts']:verify_receipt_file(row)
    require(full.get('passed') is True and full.get('stage')=='complete'
            and full.get('real_services')=='NOT_RUN' and full.get('new_charge_seconds')==0,'Actual formal full-scope acceptance missing')
    mixed=full.get('mixed',{});stopped=full.get('stopped_validation',{})
    require(full.get('static',{}).get('passed') is True and full['static'].get('root_rows')==16
            and mixed.get('fresh_full_complete') is True and mixed.get('writer_wave_count')==1
            and mixed.get('writer_retry') is False and 1<=mixed.get('retry_attempts',0)<=3
            and mixed.get('collect_common_deadline_seconds')==45
            and 0<mixed.get('collect_with_snapshot_persistence_elapsed_seconds',46)<45
            and stopped.get('full_original_scope_parity') is True and stopped.get('root_rows')==16,
            'Original single-wave/full-scope/time/parity gates did not pass')
    index=read(actual['offline_index']['path']);indexed={Path(r['path']):r for r in index['files']}
    for name in ('mixed.json','closed-v5-fullscope.json','independent-v3-fullscope.json','history.jsonl'):
        path=ACCEPTANCE/'fullscope'/name
        require(path in indexed,'Offline index omits '+name);verify_receipt_file(indexed[path])
    raw=read(ACCEPTANCE/'fullscope/mixed.json');closed=read(ACCEPTANCE/'fullscope/closed-v5-fullscope.json')
    reference=read(ACCEPTANCE/'fullscope/independent-v3-fullscope.json')
    require(raw['live_final_inventory']['errors']==[] and raw['live_final_inventory']['complete'] is True,
            'Fresh full inventory is not complete')
    invalid=raw['scan_history'][0]
    require(invalid['errors'] and all(invalid[k] is None for k in ('logical_bytes','allocated_bytes','gate_bytes')),
            'Original invalid snapshot/null fields not retained')
    require(closed['errors']==[] and closed['complete'] is True and reference['errors']==[]
            and len(closed['roots'])==16 and len({r['root'] for r in closed['roots']})==14
            and closed['roots']==reference['roots'],'Full original root population/row parity differs')
    for key in ('logical_bytes','allocated_bytes','gate_bytes','hardlink_alias_count','hardlink_alias_logical_bytes'):
        require(closed[key]==reference[key],'Independent inventory differs: '+key)
    require((ACCEPTANCE/'fullscope/history.jsonl').stat().st_size<=8388608,'Formal history cap exceeded')
    binding=read(actual['collector_binding']['path'])
    require(binding['schema']=='inventory_v5_source_binding_contract2_v1' and len(binding['artifacts'])==12
            and binding['contract_freeze']==actual['contract_freeze'],'Frozen complete production collector binding differs')
    for row in binding['artifacts']:verify_receipt_file(row)
    old=read(ORIGINAL/'unit-result.json')
    require(old.get('passed') is False and old.get('tests_run')==20,'Historical FAIL was changed')
    return actual

def verify_receipt_file(row):
    require(identity(row['path'])==row,'Frozen file identity differs: '+row['path'])
    return row

def verify_offline(records=None):return verify_latest_offline(records)

def verify_single_qdrant(row,expected_path=None):
    value=verify_receipt(row,expected_path or SUITE/'qdrant-check/result.json')
    require(value.get('passed') is True and value.get('state')=='complete'
            and value.get('new_charge_seconds')==250 and value.get('charged_total_seconds')==64912
            and value.get('background_log_errors')==[] and value.get('HTTP_calls')==101
            and value.get('HTTP_business_calls')==100 and value.get('data_retained') is True
            and value.get('physical_owner')==str(BASE/'iv32/d01'),
            'One actual passed and charged Qdrant diagnostic required')
    records=value.get('processes')
    require(isinstance(records,list) and len(records)==1
            and records[0].get('stopped') is True and records[0].get('forced') is False,
            'Exact diagnostic process closure missing')
    return value
