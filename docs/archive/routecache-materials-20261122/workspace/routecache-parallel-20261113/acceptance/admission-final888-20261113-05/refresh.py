"""Lightweight final888 admission snapshot, reusing existing read-only audit code."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
import independent_metrics as metrics
import prepare_acceptance as audit

ROUTE=ROOT.parents[2]/'routecache-origin-routing-goal-20261113-01'
OWNER=ROOT.parents[2]/'routecache-opt-20261103-01a19fb2'
R13=OWNER/'c32-final-restart-seal-r13'
R14=OWNER/'c32-final-restart-seal-r14-20261108'


def dump(path,value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def main():
    out=ROOT/('snapshot-'+str(time.time_ns()));out.mkdir()
    capsule=ROUTE/'handoff/qualified-final-v12-01'
    qualified=metrics.read(capsule/'QUALIFIED.json')
    metrics.require(metrics.sha(capsule/'QUALIFIED.json')=='b096b47183c7bf46b3757ab657f5ca5d56ea0ab2daf440644a7a6b7d0e29863b',
                    'pinned final888 QUALIFIED identity changed')
    critical=[OWNER/'load-ledger.jsonl',R13/'runs/invocation-b7e4c0a95d31f2687ac40e1b93d5f726.json',
        R13/'runs/actual-user-decision-record.json',R14/'runs/PENDING-APPROVAL-GRANT.json',
        R14/'runs/PLAN.json',R14/'runs/pending-entry-index.json']
    before={str(p):audit.ref(p) for p in critical}
    members={}
    for name,want in qualified['files_sha256'].items():
        p=capsule/name
        metrics.require(metrics.sha(p)==want,'final888 sealed member drift: '+name)
        members[name]=audit.ref(p)
    mapping=metrics.read(capsule/'FILES-SHA256.json')
    with zipfile.ZipFile(capsule/'source.zip') as archive:
        names=[x.filename for x in archive.infolist() if not x.is_dir()]
    metrics.require(len(names)==len(set(names))==len(mapping)==qualified['source_files']==888,
                    'final888 source count drift')
    metrics.require(set(names)==set(mapping),'final888 ZIP/map members differ')
    ledger=audit.ledger_audit()
    local_path=ROUTE/'analysis/local-arm-ledger.json';local=metrics.read(local_path)
    started=completed=seconds=0
    for item in local['arms']:
        p=ROUTE/item['arm']/item['face']/'receipt.json'
        metrics.require(metrics.sha(p)==item['receipt_sha256'],'known local receipt drift')
        d=metrics.read(p);did_start=d.get('aiperf_pid') is not None
        did_complete=did_start and d.get('export_complete') is True and d.get('aiperf_exit_code')==0
        started+=did_start;completed+=did_complete
        if did_complete:seconds+=d['dispatch_seconds']
    metrics.require((len(local['arms']),started,completed,seconds)==(36,35,35,2100),
                    'local accounting changed; review new activity')
    r14_grant=metrics.read(R14/'runs/PENDING-APPROVAL-GRANT.json')
    r14_index=metrics.read(R14/'runs/pending-entry-index.json')
    r14_application=metrics.read(R14/'runs/NEXT-GROUP-FORMAL-APPLICATION.json')
    r14_marker=Path(r14_index['invocation_marker'])
    metrics.require(r14_grant.get('is_template') is True and r14_grant.get('test_only') is True and
                    not r14_marker.exists(),'R14 state changed; do not assume no actual approval')
    r13_binding=metrics.read(R13/'runs/bindings/c32-p1-g.json')
    r14_bindings=dict(input_identity=audit.ref(R14/'INPUT-IDENTITY.json'),grant=audit.ref(R14/'runs/PENDING-APPROVAL-GRANT.json'),
        grant_is_template=r14_grant['is_template'],test_only=r14_grant['test_only'],grant_status=r14_grant['status'],
        application=audit.ref(R14/'runs/NEXT-GROUP-FORMAL-APPLICATION.json'),application_status=r14_application['status'],
        pending_index=audit.ref(R14/'runs/pending-entry-index.json'),
        derived_entry_status=metrics.read(R14/'ENTRY-DERIVATION-PLAN.json')['status'],
        old_entry_reference=r14_index['entry_source'],old_binding_reference=r14_index['binding'],
        referenced_formal_config=r13_binding['config'],marker_exists=False,
        old_application_budget=r14_application['budget'],old_inventory=r14_application['measured_inventory'],
        effective_888_controller=None,actual_888_once_only_authorization='NOT_PRESENT_IN_REVIEWED_OWNER_CHAIN')
    e2e=ROOT.parents[1]/'e2e/versions/final-drain-mock-v12-06'
    e2e_binding=metrics.read(e2e/'BINDING.json');e2e_frozen=metrics.read(e2e/'SOURCE-FROZEN.json')
    metrics.require(e2e_binding['qualified_sha256']==metrics.sha(capsule/'QUALIFIED.json') and
                    e2e_frozen['source_zip_sha256']==qualified['source_zip_sha256'] and
                    e2e_frozen['binaries']['gateway.exe']==qualified['gateway_sha256'] and
                    e2e_frozen['binaries']['mock-backend.exe']==qualified['mock_sha256'],'E2E is not bound to final888')
    metrics.require(metrics.read(e2e/'FILES-SHA256.json')==mapping,'final888 E2E source map differs')
    local_operations=dict(route_AIPerf_attempts=36,route_started=started,route_complete=completed,
        route_completed_dispatch_seconds=seconds,route_ledger=audit.ref(local_path),
        prior_cached_service_dispatch_seconds=720,
        root01_export=audit.ref(capsule/'ROOT01-EXPORT.json'),root01_scope=metrics.read(capsule/'ROOT01-EXPORT.json')['native'],
        native03_protocol=audit.ref(capsule/'NATIVE03-PROTOCOL.json'),native03_result=audit.ref(capsule/'NATIVE03-RESULT.json'),
        native03_cases=[dict(case=x['case'],actual_point_count=x.get('actual_point_count'),
            empty_role_packets=x.get('empty_role_packets')) for x in metrics.read(capsule/'NATIVE03-RESULT.json')['observations']],
        settlement='All seven-line real work, setups, primes, failures and cleanup still require owning global reconciliation; 2100 is not a charge total')
    preflight=metrics.read(R13/'runs/live-b7e4c0a95d31f2687ac40e1b93d5f726/provision/fresh-preflight.json')
    free=shutil.disk_usage(OWNER).free
    resources=dict(disk_free_bytes=free,legacy_guard_min_bytes=preflight['disk_free_min_bytes'],
        shortfall_against_legacy_guard_bytes=max(0,preflight['disk_free_min_bytes']-free),
        current_group_guard='UNKNOWN until final layout/growth frozen',memory_point=audit.memory_point(),
        current_complete_inventory='NOT_RUN',stable_30s_memory='NOT_RUN',continuous_bounds='UNKNOWN',
        root_requirement='Retain original roots/backings; include cache/routing/all parallel lines, E2E/final888 build/native fixtures and newly frozen input/results',
        shared_window='Engineering window tickets do not authorize a formal one-shot invocation; no message or live process scan by this line')
    prepared=ROOT.parent/'admission-delta-20261113-03/delta-1794554323996367600'
    existing_binding=metrics.read(prepared/'FROZEN-NATIVE-BINDING.json')
    for key in ['requests','labels']:
        metrics.require(metrics.sha(existing_binding[key]['path'])==existing_binding[key]['sha256'],'existing formal48k input drift')
    native_member='tools/final_acceptance/native_reproduce.py'
    reusable=dict(formal_requests=existing_binding['requests'],formal_labels=existing_binding['labels'],
        rows=existing_binding['rows'],existing_profile_entry=existing_binding['native_entry'],
        profile_entry_matches_888=mapping.get(native_member)==existing_binding['native_entry']['sha256'],
        prior_dry_profiles='C32/600/120 already resolved on exact native entry; not rerun in this lightweight refresh',
        new_gateway=members['gateway.exe'],new_mock=members['mock-backend.exe'],source=members['source.zip'],
        final_effective_G_config=None,admitted_controller=None,formal_live_command=None)
    after={str(p):audit.ref(p) for p in critical}
    metrics.require(before==after,'owning budget/authorization changed concurrently')
    result=dict(status='NO_GO_FOR_FORMAL_EXECUTION',at_utc=datetime.now(timezone.utc).isoformat(),
        qualified=audit.ref(capsule/'QUALIFIED.json'),source_files=888,sealed_members=members,
        current_check_scope=qualified['limitations'],ledger=ledger,R14_prepared_only=r14_bindings,
        local_operations=local_operations,resources=resources,reusable_preparation=reusable,
        E2E=dict(binding=audit.ref(e2e/'BINDING.json'),source_frozen=audit.ref(e2e/'SOURCE-FROZEN.json'),
            eligibility=metrics.read(e2e/'RUN-ELIGIBILITY.json'),source_and_binaries_bound=True,
            final_runtime_verdict='Pending coordinator receipt; no inference from oldv11PASS or a window ticket'),
        engineering_remaining=['Receive final888 fullGo/vet/publicE2E terminal evidence separately from v11 and scopednative01/03',
            'Freeze one complete final G config/model/backend/cache/observability binding with the same two-upstream set used directly by D',
            'Reconcile all seven-line real local work with owner ledger; prepare exact finite plan, source/config/workload/controller/new-group bindings',
            'Prepare actual executable controller and targeted composition proof before asking for final one-shot user decision; R14 has only deferred derivation metadata'],
        real_gate_remaining=['Fresh full inventory and frozen future growth; positive actual disk/RAM/continuous limits in the authorized exclusive window',
            'Existing ordinary-token/volume/business/stop gates and independent restart closure for all six formal arms'],
        authorization_remaining=['Actual new one-shot user decision tied to complete current group/nonce/seal/ledger; R13 consumed, R14 template is not approval',
            'Exact transfer/quota change only after current accounting and resource measurement; old230seconds/30GiB are not current approval'],
        exact_global_budget_deficit_seconds='UNKNOWN',real_PPU_Qwen='NOT_RUN; inherited excluded scope unchanged',
        formal_order=['D','G','G','D','D','G'],concurrency=32,issue_seconds_per_arm=600,
        per_pair_minimum=dict(native_TTFT_P99_reduction=.4,all_request_mean_TPOT_reduction=.3),
        per_pair_stretch=dict(native_TTFT_P99_reduction=.5,all_request_mean_TPOT_reduction=.4),
        read_only=dict(before=before,after=after,unchanged=True,Go_jobs=0,native_jobs=0,HTTP_requests=0,
            load_started=0,ledger_writes=0,authorization_writes=0,other_line_messages=0))
    copies=out/'reference';copies.mkdir()
    for p in [capsule/'QUALIFIED.json',capsule/'FILES-SHA256.json',R14/'runs/PLAN.json',
              R14/'runs/PENDING-APPROVAL-GRANT.json',R14/'runs/NEXT-GROUP-FORMAL-APPLICATION.json']:
        label=('R14-' if p.is_relative_to(R14) else '')+p.name
        shutil.copyfile(p,copies/label)
    dump(out/'ADMISSION-888.json',result)
    print(json.dumps(dict(status=result['status'],out=str(out),source_888_bound=True),ensure_ascii=False))


if __name__=='__main__':main()
