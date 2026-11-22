"""Postprocess only: close D/G receipts, then separately seal final evidence index.

Never launches, stops, alters, archives or deletes any performance process/file.
"""
from datetime import datetime, timezone
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import sys

import psutil

SUITE=Path(__file__).resolve().parents[1]
BASE=SUITE.parent
CAMPAIGN=BASE/'l32fx'
GIB=1024**3
MIB=1024**2
# Publication receipts can bind the already sealed core index SHA. Including
# their later commit/package identities in that index would create a hash cycle.
# These exact paths are publication metadata only; core evidence remains indexed.
PUBLICATION_RECEIPTS=tuple(
    SUITE/directory/name
    for directory in ('delivery','.')
    for name in ('package-receipt.json','git-push-receipt.json','final-package-verification.json'))


def now():
    return datetime.now(timezone.utc).isoformat()


def artifact(path):
    path=Path(path)
    plain=Path(str(path).removesuffix('.gz'))
    choices=[p for p in (plain,Path(str(plain)+'.gz')) if p.is_file()]
    if len(choices)!=1:
        raise RuntimeError('Expected exactly one plain/archive file: '+str(path))
    return choices[0]


def opened(path):
    path=artifact(path)
    with path.open('rb') as stream:
        compressed=stream.read(2)==b'\x1f\x8b'
    return gzip.open(path,'rt',encoding='utf-8-sig') if compressed else path.open(encoding='utf-8-sig')


def lines(path):
    with opened(path) as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def read(path):
    with opened(path) as stream:
        return json.load(stream)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def save(path,value):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def describe(path,kind):
    path=Path(path).resolve(strict=True)
    return {'path':str(path),'bytes':path.stat().st_size,'sha256':sha(path),'kind':kind}


def require(condition,reason):
    if not condition:
        raise RuntimeError(reason)


def identity_key(row):
    return int(row['pid']),float(row['create_time'])


def resource_arm(batch,index,kind):
    samples=list(lines(batch/'resources.jsonl'))
    require(bool(samples),'No resource samples for '+kind)
    identities={};owned_peak=0;gateway_peak=0;cpu_by_identity={};inventory_errors=[]
    owned_cpu_peak=0.;previous=None
    for sample in samples:
        processes={identity_key(row):row for row in sample['processes']}
        identities.update(processes)
        owned_peak=max(owned_peak,sum(row['rss'] for row in processes.values()))
        gateway_peak=max(gateway_peak,max((row['rss'] for row in processes.values() if row['role']=='gateway'),default=0))
        inventory_errors.extend(sample.get('inventory_errors',[]))
        for key,row in processes.items():
            cpu_by_identity.setdefault(key,[]).append((row['role'],row.get('cpu_seconds',0)))
        if previous is not None:
            elapsed=sample['elapsed_seconds']-previous[0]
            if elapsed>0:
                delta=sum(max(0,row.get('cpu_seconds',0)-previous[1][key].get('cpu_seconds',0))
                    for key,row in processes.items() if key in previous[1])
                owned_cpu_peak=max(owned_cpu_peak,100*delta/elapsed)
        previous=sample['elapsed_seconds'],processes
    by_role={}
    for entries in cpu_by_identity.values():
        role=entries[-1][0]
        delta=max(v for _,v in entries)-min(v for _,v in entries)
        by_role[role]=by_role.get(role,0)+delta
    host_cpu=[sample['host_cpu_percent'] for sample in samples]
    minimum=min(sample['available_memory_bytes'] for sample in samples)
    return {'arm':index,'role':kind,'samples':len(samples),'minimum_available_bytes':minimum,
        'minimum_available_GiB':minimum/GIB,'all_owned_synchronous_rss_peak_bytes':owned_peak,
        'all_owned_synchronous_rss_peak_MiB':owned_peak/MIB,'gateway_rss_peak_bytes':gateway_peak,
        'gateway_rss_peak_MiB':gateway_peak/MIB,'host_cpu_peak_pct':max(host_cpu),
        'host_cpu_mean_pct':statistics.mean(host_cpu),'sampled_owned_cpu_peak_pct':owned_cpu_peak,
        'sampled_cpu_seconds_by_role':by_role,'evidence_peak_bytes':max(s['evidence_bytes'] for s in samples),
        'evidence_peak_MiB':max(s['evidence_bytes'] for s in samples)/MIB,
        'minimum_free_disk_bytes':min(s['volume_free_bytes'] for s in samples),
        'inventory_errors':inventory_errors,
        'rss_note':'Unique PID/create_time per synchronous sample; distinct processes can still share physical pages.',
        'cpu_note':'Role CPU sums max-minus-min sampled process CPU; startup before first and final tail after last sample are excluded.'},identities


def drain_receipt(path):
    value=read(path)
    require(value.get('passed') is True and value.get('before_stop') is True,'Drain not passed before stop: '+str(path))
    require(value.get('before_Mock_stop') is True and value.get('forced_or_stop_to_reduce_work') is False,
        'Drain does not prove real live-node completion: '+str(path))
    require(value.get('poll_count',0)>0 and len(value.get('polls',[]))>0,'Drain has no real polls: '+str(path))
    states=value.get('last_observed_status',{})
    require(set(states)=={'mock','mock-slow'},'Drain node population mismatch: '+str(path))
    require(all(all(type(node.get(k)) is int and node[k]==0 for k in ('inflight','waiting','decoding_tokens'))
        for node in states.values()),'Drain final occupancy is not exact zero: '+str(path))
    return {'path':str(path),'sha256':sha(artifact(path)),'passed':True,'poll_count':value['poll_count'],
        'before_stop':True,'nodes':states}


def old_and_budget(plan):
    before=read(SUITE/'old-evidence-before.json')
    ledger=BASE/'load-ledger.jsonl'
    ledger_before=next(row for row in before['files'] if Path(row['path']).resolve()==ledger.resolve())
    with ledger.open('rb') as stream:
        prefix=stream.read(ledger_before['bytes'])
    prefix_sha=hashlib.sha256(prefix).hexdigest()
    require(prefix_sha==ledger_before['sha256'],'Original ledger prefix was modified')
    untouched=[]
    for row in before['files']:
        path=Path(row['path'])
        if path.resolve()==ledger.resolve():
            continue
        actual=describe(path,'preserved_old_evidence')
        require(actual['bytes']==row['bytes'] and actual['sha256']==row['sha256'],'Old evidence changed: '+str(path))
        untouched.append(actual)
    records=list(lines(ledger))
    prior=[json.loads(line) for line in prefix.decode('utf-8-sig').splitlines() if line.strip()]
    previous=[row['charged_total_seconds'] for row in prior if 'charged_total_seconds' in row][-1]
    charges=[row for row in records[len(prior):] if row.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION']
    expected_paths=[str(CAMPAIGN/f'a{i:02d}') for i in (1,2)]
    require(len(charges)==2 and [row['path'] for row in charges]==expected_paths,'Expected only new D/G charges')
    require([row.get('arm') for row in charges]==['D','G'],'Charge arm order differs from D/G')
    require(all(row.get('phase')==plan['scope'] and row['charged_seconds']==plan['arm_charge_seconds'] for row in charges),
        'Charge identity or per-arm accounting mismatch')
    after=[row['charged_total_seconds'] for row in records if 'charged_total_seconds' in row][-1]
    require(previous==58962 and after==61562 and after-previous==2600,'Unexpected current ledger charge total')
    require([row['charged_total_seconds'] for row in charges]==[previous+1300,previous+2600],'Charge cumulative sequence mismatch')
    protected=plan['protected_seconds'];c64=plan['C64_separately_pending_seconds'];limit=86400
    unreserved=limit-after-protected-c64
    budget={'schema':'C32_fixed_pair_budget_receipt_v1','passed':True,'at_utc':now(),
        'charged_before':previous,'charged_after':after,'new_charge':after-previous,'limit_seconds':limit,
        'arm_charge_seconds':1300,'native_issue_seconds_per_arm':600,'arm_lifecycle_seconds':1290,
        'cleanup_reserve_seconds_per_arm':330,'protected_seconds':protected,'c64_reserved_seconds':c64,
        'unreserved_seconds':unreserved,'charges':charges,'ledger':describe(ledger,'append_only_shared_ledger'),
        'old_ledger_prefix_bytes':len(prefix),'old_ledger_prefix_sha256':prefix_sha,'old_ledger_prefix_unchanged':True,
        'failed_activations_would_remain_charged':True}
    require(unreserved==9198,'Unexpected unreserved balance')
    preserved={'schema':'C32_old_evidence_preservation_after_v1','passed':True,'at_utc':now(),
        'old_failure_states_unchanged':True,'untouched_files':untouched,'ledger_original_prefix_unchanged':True,
        'ledger_append_charge_delta':2600,'before_receipt_sha256':sha(SUITE/'old-evidence-before.json')}
    return preserved,budget


def completed():
    plan=read(SUITE/'runner-src/plan.json')
    require(plan['order']==['D','G'],'Expected one D/G campaign only')
    require({p.name for p in CAMPAIGN.iterdir() if p.is_dir()}=={'a01','a02'},'Unexpected campaign arm directory')
    summary=read(SUITE/'reporting/results/SUMMARY.json')
    arms=summary.get('arms',[])
    require(len(arms)==2 and [(r['arm'],r['role']) for r in arms]==[(1,'D'),(2,'G')],'Summary arm population mismatch')
    require(all(row.get('passed') is True for row in arms),'Full D/G summary integrity is not passed')
    return plan,summary


def receipts():
    plan,summary=completed()
    resources=[];closures=[];all_identities={}
    for index,kind in ((1,'D'),(2,'G')):
        root=CAMPAIGN/f'a{index:02d}'
        result=read(root/'result.json')
        require(result.get('state')=='complete' and result.get('kind')==kind,'Arm not complete: '+kind)
        batch=root/'batches'/('c032-direct' if kind=='D' else 'c032-gateway')
        base=root/'c032'/('native-stack' if kind=='D' else 'nt')
        closed=read(base/'role-closed.json')
        require(closed.get('closed') is True and not closed.get('surviving_owned_pids') and not closed.get('error'),
            'Role closure not passed: '+kind)
        require(all(row.get('stopped') is True for row in closed['processes']),'Service closure incomplete: '+kind)
        expected_roles={'mock','mock-slow'}|({'gateway','embedding','reranker','qdrant'} if kind=='G' else set())
        require({row['name'] for row in closed['processes']}==expected_roles,'Closed service population differs: '+kind)
        for name in ('native-basic-verification.json','observer-layout-verification.json','observer-sidecar-verification.json','closed-archive-receipt.json'):
            require(read(root/name).get('passed') is True,'Incomplete required gate: '+str(root/name))
        sidecars=read(root/'observer-sidecar-verification.json')
        require(sidecars['missing_requests']==0 and sidecars['native_expected_requests']==result['issued'],
            'Whole UUID coverage mismatch: '+kind)
        require(len(sidecars['statuses'])==2 and all(s.get('closed') is True and s.get('accepted') is True and not s.get('errors')
            for s in sidecars['statuses']),'Observers not all closed/accepted: '+kind)
        arm_resources,identities=resource_arm(batch,index,kind)
        require(not arm_resources['inventory_errors'],'Runtime inventory errors: '+kind)
        resources.append(arm_resources)
        for row in closed['processes']:
            identities[identity_key(row)]=row
        for path in (batch/'artifacts/native-service-identity-v1').glob('*.json'):
            row=read(path);identities[identity_key(row)]=row
        native_pid=read(batch/'window.json')['aiperf_pid']
        require(any(pid==native_pid for pid,_ in identities),'Native launcher creation identity missing: '+kind)
        all_identities.update(identities)
        drains=[drain_receipt(batch/name) for name in ('backend-quiescence.json','dual-backend-quiescence.json')]
        closures.append({'arm':index,'kind':kind,'role_closed':True,'owned_service_count':len(closed['processes']),
            'native_and_service_identity_count':len(identities),'drains':drains,'observer_all_closed_accepted':True,
            'whole_UUID_coverage_passed':True,'archive_closed_passed':True})
    survivors=[];checked=[]
    for (pid,created),row in sorted(all_identities.items()):
        alive=False;reused=False
        try:
            process=psutil.Process(pid)
            reused=abs(process.create_time()-created)>=.001
            alive=not reused and process.is_running()
        except psutil.NoSuchProcess:
            pass
        checked.append({'pid':pid,'create_time':created,'same_identity_alive':alive,'PID_reused_by_other_identity':reused})
        if alive:
            survivors.append({'pid':pid,'create_time':created})
    require(not survivors,'Recorded owned processes remain alive: '+json.dumps(survivors))
    preserved,budget=old_and_budget(plan)
    cleanup={'schema':'C32_fixed_pair_cleanup_verification_v1','passed':True,'at_utc':now(),'arms':closures,
        'owned_process_identities_checked':checked,'surviving_owned_processes':survivors,
        'MC_intervention':False,'other_chat_process_intervention':False,
        'scope':'Read-only verification of recorded PID/create_time identities; no stop or process mutation performed.'}
    resource={'schema':'C32_fixed_pair_resource_summary_v1','at_utc':now(),'arms':resources,
        **{k:budget[k] for k in ('charged_before','charged_after','new_charge','protected_seconds','c64_reserved_seconds','unreserved_seconds')},
        'MC_intervention':False,'stock_counting_roots_unchanged':True,'original_failure_evidence_preserved':True}
    save(SUITE/'resource-summary.json',resource)
    save(SUITE/'cleanup-verification.json',cleanup)
    save(SUITE/'budget-receipt.json',budget)
    save(SUITE/'old-evidence-after-verification.json',preserved)
    print(json.dumps({'receipts_passed':True,'requests':sum(row['issued'] for row in summary['arms']),
        'charged_after':budget['charged_after'],'unreserved_seconds':budget['unreserved_seconds'],
        'owned_process_identities_checked':len(checked)}))


def index():
    plan,summary=completed()
    require((SUITE/'RESULT.md').is_file(),'Create final RESULT.md before sealing evidence index')
    for name in ('cleanup-verification.json','budget-receipt.json','old-evidence-after-verification.json'):
        require(read(SUITE/name).get('passed') is True,'Receipt is not passed: '+name)
    own=[]
    target=SUITE/'evidence-index.json'
    for root in (SUITE,CAMPAIGN):
        for path in sorted(root.rglob('*')):
            if (not path.is_file() or path==target or path in PUBLICATION_RECEIPTS
                    or '__pycache__' in path.parts or '.git' in path.parts):
                continue
            require(not path.is_symlink(),'Unexpected linked own evidence: '+str(path))
            own.append(describe(path,'new_suite' if root==SUITE else 'new_campaign'))
    references={Path(path).resolve() for path in plan['files'] if not Path(path).resolve().is_relative_to(SUITE)}
    references.update(Path(row['path']).resolve() for row in plan['runtime'].values())
    references.update((BASE/'load-ledger.jsonl',(BASE/'c32-long-20261106/data-plan/data/requests.jsonl'),
        (BASE/'c32-long-20261106/data-plan/data/labels.jsonl'),Path(sys.executable).resolve()))
    reference_rows=[describe(path,'specific_bound_dependency_or_input_reference') for path in sorted(references)]
    for path,expected in plan['files'].items():
        require(sha(path)==expected,'Bound file changed before final index: '+path)
    for runtime in plan['runtime'].values():
        require(sha(runtime['path'])==runtime['sha256'],'Frozen runtime identity changed')
    value={'schema':'C32_fixed_DG_600s_comprehensive_delivery_v1','at_utc':now(),
        'scope':'One D/G fixed-Mock pair; new closed artifacts and exact dependency/input references only',
        'native_requests':sum(row['issued'] for row in summary['arms']),'full_integrity_passed':True,
        'files':own,'references':reference_rows,'index_self_excluded':True,'pycache_excluded':True,
        'publication_only_receipt_exclusions':[path.relative_to(SUITE).as_posix() for path in PUBLICATION_RECEIPTS],
        'publication_only_receipt_exclusion_reason':'External publication receipts bind this core index SHA after packaging/push; excluding these exact metadata paths avoids a recursive hash cycle. All core code, results, cleanup/budget receipts and closed campaign artifacts remain indexed.',
        'whole_historical_roots_scanned':False,'old_failed_campaign_reclassified':False,
        'cross_round_stability':'unverified','real_model_performance':'unverified'}
    save(target,value)
    print(json.dumps({'index':str(target),'own_files':len(own),'reference_files':len(reference_rows),
        'bytes_hashed':sum(row['bytes'] for row in own+reference_rows),'sha256':sha(target)}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('receipts','index'))
    action=parser.parse_args().action
    receipts() if action=='receipts' else index()
