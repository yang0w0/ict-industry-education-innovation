"""Verify exact archive completion and freeze prepared tools before admission."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent


def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def identity(p):
    p=Path(p)
    with p.open('rb') as stream:sha=hashlib.file_digest(stream,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=sha)


def verify(row):
    actual=identity(row['path'])
    assert actual['bytes']==row['bytes'] and actual['sha256']==row['sha256'],row['path']


def save(name,value):
    with (HERE/name).open('w',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.flush();os.fsync(stream.fileno())


def main():
    ar=read(HERE/'archive-tool/readiness.json');rr=read(HERE/'runner/offline-readiness.json');pr=read(HERE/'reporter/report-readiness.json')
    assert ar['passed'] and rr['passed'] and pr['passed']
    for row in ar['artifacts']+pr['tools']+pr['retained_helpers']:verify(row)
    assert pr['reserved_bytes']==201326592 and pr['boundbytes']<=201326592
    plan_path=ROOT/'c32-online-epochs-space-plan-20261106/file-plan.json'
    assert identity(plan_path)['sha256']=='665d72da8d2f683b73e052bfb9a96a759182d706b3dc5e26b7e9f50b46f55e69'
    plan=read(plan_path);batch=read(HERE/'archive-tool/state/batch-receipt.json')
    assert batch['passed'] and len(batch['files'])==16
    assert [r['rank'] for r in batch['files']]==[r['rank'] for r in plan['execution_order']]
    module_path=HERE/'archive-tool/archive_exact.py'
    spec=importlib.util.spec_from_file_location('_archive_readonly_geometry',module_path)
    archive=importlib.util.module_from_spec(spec);spec.loader.exec_module(archive)
    indexed={r['rank']:r for r in batch['files']};rows=[]
    for e in plan['files']:
        j=indexed[e['rank']]
        assert j['stage']=='COMMITTED' and not Path(e['source']).exists()
        actual=identity(e['archive'])
        assert actual['bytes']==e['archive_bytes'] and actual['sha256']==e['archive_sha256']
        with archive.Locked(e['archive'],'archive') as locked:geometry=locked.info()
        assert all(geometry[k]==j['archive_identity'][k] for k in ('volume_serial','file_index','hardlink_count'))
        assert geometry['hardlink_count']==1
        folder=HERE/'archive-tool/state'/f'{e["rank"]:02d}'
        assert identity(folder/'restore-map.json')['sha256']==j['restore_map_sha256']
        assert identity(folder/'delete-ready.json')['sha256']==j['ready_receipt_sha256']
        original=j['source_identity_actual']
        assert original['source_bytes']==e['source_bytes']
        logical=original['source_bytes']-geometry['source_bytes']
        allocated=original['allocated_bytes']-geometry['allocated_bytes']
        rows.append(dict(rank=e['rank'],source=e['source'],archive=actual,
            original_actual=original,archive_actual_after_close=geometry,
            archive_actual_before_close=j['archive_identity_actual'],
            actual_logical_savings_bytes=logical,actual_allocated_savings_bytes=allocated,
            actual_safe_savings_bytes=min(logical,allocated),
            restore_map=identity(folder/'restore-map.json'),delete_ready=identity(folder/'delete-ready.json')))
    save('archive-completion.json',dict(passed=True,files=rows,originals_removed=16,extra_historical_files_processed=0,
        logical_savings_bytes=sum(r['actual_logical_savings_bytes'] for r in rows),
        allocated_savings_bytes=sum(r['actual_allocated_savings_bytes'] for r in rows),
        safe_savings_bytes=sum(r['actual_safe_savings_bytes'] for r in rows),
        note='Exact per-file savings exclude newly created tool/receipt bytes; full post-preparation inventory determines actual admission. Live pre-close NTFS allocation can exceed ceil(gzip/4096); both geometries retained, no guessed allocation.',
        archive_controller=identity(HERE/'controller-processes/archive.json')))
    source=read(ROOT/'c32-online-epochs-candidate-20261106/source-identity.json')
    for row in source['source_inputs']+[source['binary']]:verify(row)
    runner_plan=read(HERE/'runner/plan.json')
    for path,sha in runner_plan['files'].items():assert identity(path)['sha256']==sha,path
    # All existing preparation artifacts are immutable during the campaign.
    excluded={'preparation-readiness.json','resource-admission.json','post-preparation-stock.json'}
    frozen=[identity(p) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in excluded and p.suffix!='.lock' and '__pycache__' not in p.parts]
    frozen += source['source_inputs']+[source['binary']]
    frozen += [identity(r['archive']) for r in plan['files']]
    save('preparation-readiness.json',dict(schema='archive_runner_reporter_final_preparation_v1',
        at_utc=datetime.now(timezone.utc).isoformat(),passed=True,archives_verified_and_originals_removed=16,
        runner_offline_passed=True,bounded_reporter_passed=True,forecast_group_bytes=2924431086,
        report_budget_bytes=201326592,report_calculated_bytes=pr['boundbytes'],
        scope=runner_plan['scope'],plan_sha256=identity(HERE/'runner/plan.json')['sha256'],
        frozen_artifacts=frozen,performance='NOT_RUN',new_reservation_seconds=0,new_charge_seconds=0))
    print(json.dumps({'archived':16,'safe_savings':sum(r['actual_safe_savings_bytes'] for r in rows),'frozen_artifacts':len(frozen),'report_bytes':pr['boundbytes']}))


if __name__=='__main__':main()
