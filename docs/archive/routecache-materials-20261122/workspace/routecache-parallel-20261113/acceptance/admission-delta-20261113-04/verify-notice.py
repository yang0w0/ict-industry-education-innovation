"""Read-only 883/2af71 identity and corrected local accounting reconciliation."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
import independent_metrics as m
import prepare_acceptance as prior

ROUTE=ROOT.parents[2]/'routecache-origin-routing-goal-20261113-01'
OWNER=ROOT.parents[2]/'routecache-opt-20261103-01a19fb2'


def dump(path,value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def main():
    out=ROOT/('notice-'+str(time.time_ns()));out.mkdir()
    capsule=ROUTE/'handoff/qualified-memo-v10-combination-01'
    qualified=m.read(capsule/'QUALIFIED.json')
    before={str(p):prior.ref(p) for p in [OWNER/'load-ledger.jsonl',
        OWNER/'c32-final-restart-seal-r13/runs/invocation-b7e4c0a95d31f2687ac40e1b93d5f726.json',
        OWNER/'c32-final-restart-seal-r13/runs/actual-user-decision-record.json']}
    refs={}
    for name,wanted in qualified['bundle_map'].items():
        p=capsule/name
        m.require(m.sha(p)==wanted,'qualified bundle identity mismatch: '+name)
        refs[name]=prior.ref(p)
    source_map=m.read(capsule/'FILES-SHA256.json')
    with zipfile.ZipFile(capsule/'source.zip') as archive:
        names=[x.filename for x in archive.infolist() if not x.is_dir()]
    m.require(len(names)==len(set(names))==len(source_map)==qualified['source_files']==883,
              '883 source file count mismatch')
    m.require(set(names)==set(source_map),'883 ZIP/map member set mismatch')
    old=m.read(ROUTE/'handoff/sealed-answer-combination-01/FILES-SHA256.json')
    changed=[dict(path=k,before=old.get(k),after=source_map.get(k))
             for k in sorted(set(old)|set(source_map)) if old.get(k)!=source_map.get(k)]
    race=m.read(capsule/'RACE.json')
    m.require(race['exit_code']==0 and '-race' in race['command'] and race['samefile_verified'] is True,
              'narrow real race evidence missing')
    ledger_path=ROUTE/'analysis/local-arm-ledger.json'
    local=m.read(ledger_path);started=completed=dispatch=0;failed=[];records=[]
    for item in local['arms']:
        path=ROUTE/item['arm']/item['face']/'receipt.json'
        m.require(m.sha(path)==item['receipt_sha256'],'local receipt drift: '+str(path))
        receipt=m.read(path)
        did_start=receipt.get('aiperf_pid') is not None
        did_complete=(did_start and receipt.get('export_complete') is True and
                      receipt.get('aiperf_exit_code')==0 and receipt.get('finished_unix') is not None)
        m.require(did_start==item['native_started'] and
                  (receipt.get('export_complete') is True)==item['native_export_complete'],
                  'native attempt classification mismatch')
        started+=did_start;completed+=did_complete
        if did_complete:dispatch+=receipt['dispatch_seconds']
        if not did_start:failed.append(dict(receipt=prior.ref(path),error=receipt.get('error'),
            configured_seconds=receipt.get('dispatch_seconds'),completed_dispatch_seconds=0,
            total_charge_seconds='UNKNOWN; failed service warm/setup is not automatically free'))
        records.append(dict(receipt=prior.ref(path),native_started=did_start,native_complete=did_complete,
                            gateway_sha256=receipt['gateway_sha256']))
    m.require(len(local['arms'])==36 and started==completed==35 and dispatch==2100,
              'corrected accounting total differs from stated36/35/2100')
    m.require(local['native_started_attempts']==started and local['native_complete_attempts']==completed and
              local['nominal_completed_dispatch_seconds']==dispatch,'published local accounting mismatch')
    request_path=ROUTE/'WINDOW-REQUEST-routing-cap16-01.json'
    request=m.read(request_path)
    m.require(request['status']=='REQUEST_ONLY_NOT_A_GRANT','window request state changed: re-review before reporting')
    m.require(request['gateway_sha256']==qualified['binaries']['gateway.exe'] and
              request['source_zip_sha256']==qualified['source_zip_sha256'],'request/version binding mismatch')
    new_binary_native_receipts=[x for x in records if x['gateway_sha256']==qualified['binaries']['gateway.exe'] and x['native_started']]
    m.require(not new_binary_native_receipts,'2af71 native activity appeared; update admission scope')
    after={p:prior.ref(Path(p)) for p in before}
    m.require(before==after,'owner financial/authorization inputs changed concurrently')
    copies=out/'reference';copies.mkdir()
    for name in ['QUALIFIED.json','FILES-SHA256.json','BUILD.json','RACE.json']:
        shutil.copyfile(capsule/name,copies/name)
    shutil.copyfile(ledger_path,copies/'local-arm-ledger.json')
    shutil.copyfile(request_path,copies/request_path.name)
    receipt=dict(status='PASS_READ_ONLY_INCREMENTAL_RECONCILIATION',at_utc=datetime.now(timezone.utc).isoformat(),
        formal_admission='NO_GO',qualified=prior.ref(capsule/'QUALIFIED.json'),bundle_members=refs,
        source_files=883,source_changes_from881=changed,
        native_profile_entry_unchanged_from881=old.get('tools/final_acceptance/native_reproduce.py')==source_map.get('tools/final_acceptance/native_reproduce.py'),
        check_scope=dict(build_structure='PASS_PER_SEALED_RECEIPTS',race='NARROW_REAL_WINDOWS_PASS_PER_SEALED_RECEIPT',
            race_command=race['command'],full_Go_vet=qualified['full_Go_vet'],integer_HTTP=qualified['integer_HTTP'],
            E2E='NOT_ESTABLISHED_ON_THIS_BINARY',native_performance=qualified['native_performance']),
        corrected_local_accounting=dict(file=prior.ref(ledger_path),attempts=36,native_started=started,
            native_completed=completed,completed_dispatch_seconds=dispatch,failed_before_native=failed,
            agrees_with_prior_15_18_route2100_plus_cache720_total2820=True,
            exact_global_new_charge_seconds='UNKNOWN'),
        future_window=dict(request=prior.ref(request_path),status=request['status'],
            requested_arms=8,requested_dispatch_seconds=480,granted=False,
            requested_seconds_counted_as_executed=0,new_binary_native_receipts_seen=0,
            prerequisites=request['prerequisites']),
        budget=prior.ledger_audit(),owner_critical_before=before,owner_critical_after=after,
        services_started=0,load_started=0,ledger_writes=0,authorization_writes=0,
        statement='883/2af71 is a new runtime;881/909d E2E/native claims cannot be transferred. Local fourMock gatewayB remains separate from formal dual-directD. No realPPU/Qwen run.')
    dump(out/'RECEIPT.json',receipt)
    print(json.dumps(dict(status=receipt['status'],output=str(out),attempts=36,completed=completed,
        completed_dispatch_seconds=dispatch,future480='REQUEST_ONLY_NOT_SPENT',formal_admission='NO_GO'),ensure_ascii=False))


if __name__=='__main__':main()
