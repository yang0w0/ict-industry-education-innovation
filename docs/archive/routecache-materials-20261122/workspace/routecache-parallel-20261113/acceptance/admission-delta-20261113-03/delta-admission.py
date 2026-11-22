"""Incremental binding/receipt preparation using existing audit and native entry code.

No controller activation, financial writes, services, probes or new evaluator.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parent
ACCEPTANCE=ROOT.parent
PROJECT=ROOT.parents[2]
sys.path.insert(0,str(ACCEPTANCE))
import independent_metrics as metrics
import prepare_acceptance as existing

ROUTE=PROJECT/'routecache-origin-routing-goal-20261113-01'
CACHE=PROJECT/'l3-lifecycle-goal-20261113-01'
OWNER=PROJECT/'routecache-opt-20261103-01a19fb2'
R13=OWNER/'c32-final-restart-seal-r13'
SOURCE_SHA='603362b119fc5b620e40009c4c5f5d0f35242573eafa22fe6107e82a6f0b66e4'
BINARY_SHA='909d475b76a16017fd8ac45b65b715c80f8d78bb05a721f6c307bcd93fd2f3d0'
REQUEST_SHA='51ad3cbd43a694b5a9b3590d947a1e174a6b50d371d4ef8dd915a71eadbff4ef'
LABEL_SHA='f2354797140e0338c021773a0aaaf5d51d86ee1332caa0da32a24f0e7bce876d'


def dump(path,value):
    with path.open('x',encoding='utf8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def ref(path):
    return existing.ref(path)


def run_dry(argv,out,name,env):
    metrics.require('--execute' not in argv,'No live profile option permitted in this preparation')
    process=subprocess.run(argv,env=env,capture_output=True,text=True,encoding='utf8',timeout=30)
    (out/(name+'.stdout.txt')).write_text(process.stdout,encoding='utf8')
    (out/(name+'.stderr.txt')).write_text(process.stderr,encoding='utf8')
    dump(out/(name+'-invocation.json'),dict(command=argv,exit_code=process.returncode,execute=False))
    metrics.require(process.returncode==0,'Existing native preparation failed: '+name)


def freeze_native(out):
    sealroot=ROUTE/'handoff/sealed-answer-combination-01'
    archive=sealroot/'source.zip'
    seal=metrics.read(sealroot/'SEALED.json')
    filemap=metrics.read(sealroot/'FILES-SHA256.json')
    binary=Path(seal['gateway_path'])
    metrics.require(metrics.sha(archive)==SOURCE_SHA==seal['source_zip_sha256'],'881 frozen source mismatch')
    metrics.require(metrics.sha(binary)==BINARY_SHA==seal['gateway_sha256'],'909d binary mismatch')
    metrics.require(metrics.sha(sealroot/'FILES-SHA256.json')==seal['source_map_sha256'],'881 source map mismatch')
    native=out/'frozen-native'
    member='tools/final_acceptance/native_reproduce.py'
    destination=native/member
    destination.parent.mkdir(parents=True)
    with zipfile.ZipFile(archive) as source:
        names=[x.filename for x in source.infolist() if not x.is_dir()]
        metrics.require(set(names)==set(filemap) and len(names)==881,'881 archive member identity mismatch')
        raw=source.read(member)
        metrics.require(hashlib.sha256(raw).hexdigest()==filemap[member],'native entry member mismatch')
        destination.write_bytes(raw)
        archived_inputs=any(x.startswith('data/final-c32/') for x in names)
    assets=PROJECT/'routecache-final-engineering-20261106/data/final-c32'
    target=native/'data/final-c32'
    target.mkdir(parents=True)
    for name in ['requests.jsonl.gz','labels.jsonl.gz']:
        shutil.copyfile(assets/name,target/name)
    binding=metrics.read(R13/'runs/bindings/c32-p1-g.json')['native']
    python=Path(binding['python'])
    metrics.require(metrics.sha(python)==binding['python_sha256'],'owning pinned Python identity drift')
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8',PYTHONUTF8='1',
             HF_HUB_OFFLINE='1',TOKENIZERS_PARALLELISM='false',NO_PROXY='127.0.0.1,localhost',no_proxy='127.0.0.1,localhost')
    for key,sub in [('TEMP','temp'),('TMP','temp'),('APPDATA','appdata'),('LOCALAPPDATA','localappdata')]:
        p=out/'process-env'/sub;p.mkdir(parents=True,exist_ok=True);env[key]=str(p)
    inputs=out/'formal-48k-inputs'
    run_dry([str(python),'-B',str(destination),'unpack',str(inputs)],out,'unpack-48k',env)
    counts={}
    for name,wanted in [('requests',REQUEST_SHA),('labels',LABEL_SHA)]:
        p=inputs/(name+'.jsonl')
        metrics.require(metrics.sha(p)==wanted,'formal frozen input identity mismatch: '+name)
        with p.open('rb') as stream:counts[name]=sum(1 for _ in stream)
        metrics.require(counts[name]==48000,'formal workload is not 48000 rows')
    commands=[]
    for role,urls in [('D',['http://127.0.0.1:19001','http://127.0.0.1:19002']),('G',['http://127.0.0.1:18090'])]:
        command=[str(python),'-B',str(destination),'profile','--role',role]
        for url in urls:command+=['--url',url]
        command+=['--input',str(inputs/'requests.jsonl'),'--out',str(out/('dry-'+role))]
        run_dry(command,out,'profile-dry-'+role,env)
        profile=metrics.read(out/('dry-'+role)/'native-command.json')
        metrics.require(profile['execute'] is False and profile['resolved']['issue_seconds']==600 and
                        profile['resolved']['concurrency']==32,'native resolved formal shape drift')
        commands.append(command)
    result=dict(status='FROZEN_881_NATIVE_PREPARATION_EXECUTED_NO_LOAD',source_zip=ref(archive),
        source_files=881,gateway_binary=ref(binary),native_entry=ref(destination),
        native_entry_is_exact_archived_member=True,workload_present_in_881_archive=archived_inputs,
        workload_restored_from_existing_owner_assets=True,requests=ref(inputs/'requests.jsonl'),
        labels=ref(inputs/'labels.jsonl'),rows=counts,pinned_python=ref(python),commands=commands,
        compressed_assets={name:dict(origin=ref(assets/name),private_copy=ref(target/name))
                           for name in ['requests.jsonl.gz','labels.jsonl.gz']},
        order=['D','G','G','D','D','G'],concurrency=32,dispatch_seconds_per_arm=600,
        formal_execution='NOT_RUN',admitted_live_controller=None,
        role_urls='Only original protocol local placeholders resolved offline; no endpoint contacted or topology admitted',
        complete_formal_config='NOT_YET_QUALIFIED; local four-Mock configs are reference bindings only')
    dump(out/'FROZEN-NATIVE-BINDING.json',result)
    return result


def version_delta(out):
    original=ROUTE/'handoff/sealed-answer-combination-01/FILES-SHA256.json'
    e2e=PROJECT/'routecache-parallel-20261113/e2e/versions/combined-answer-01'
    a,b=metrics.read(original),metrics.read(e2e/'FILES-SHA256.json')
    changes=[dict(path=k,before=a.get(k),after=b.get(k)) for k in sorted(set(a)|set(b)) if a.get(k)!=b.get(k)]
    go_changes=[x for x in changes if x['path'].endswith('.go') or x['path'] in ['go.mod','go.sum']]
    e2e_binary=ref(e2e/'bin/gateway.exe')
    metrics.require(e2e_binary['sha256']==BINARY_SHA,'E2E binary differs from881 Go build')
    result=dict(original_source_zip_sha256=SOURCE_SHA,e2e_binding=ref(e2e/'BINDING.json'),
        e2e_stage=metrics.read(e2e/'TASK-STATE.json'),e2e_source_frozen=metrics.read(e2e/'SOURCE-FROZEN.json'),
        original_source_map=ref(original),e2e_source_map=ref(e2e/'FILES-SHA256.json'),
        changed_files=changes,changed_go_or_module_files=go_changes,
        e2e_binary=e2e_binary,
        distinction='881 source ZIP6033 and subsequent E2E ZIP912c are different source versions even with identical 909d Go binary; no E2E pass inherited')
    metrics.require(not go_changes and len(changes)==2,'Unexpected E2E lineage change: review before binding')
    dump(out/'E2E-VERSION-DELTA.json',result)


def local_delta(out):
    old=metrics.read(ACCEPTANCE/'prepare-20261113-133023-0178/LOCAL-LOAD-RECONCILIATION.json')
    old_paths={x['path'] for x in old['route_arms']+old['cache_arms']}
    rows=existing.local_arms(ROUTE,'runs')+existing.local_arms(CACHE,'service')
    delta=[]
    for row in rows:
        if row['path'] in old_paths:continue
        raw=metrics.read(row['path'])
        row.update(native_profile_started=raw.get('aiperf_pid') is not None,
                   observed_arm_wall_seconds=(row['finished_unix']-row['started_unix'])
                   if row['finished_unix'] is not None and row['started_unix'] is not None else None,
                   global_settlement='NOT_RECORDED_IN_OWNING_LEDGER',exact_global_charge_seconds='UNKNOWN')
        delta.append(row)
    result=dict(prior=ref(ACCEPTANCE/'prepare-20261113-133023-0178/LOCAL-LOAD-RECONCILIATION.json'),
        known_receipts_total=len(rows),delta_receipts=delta,
        prior_completed_dispatch_seconds=old['completed_route_dispatch_seconds']+old['completed_cache_dispatch_seconds'],
        completed_new_dispatch_seconds=sum(x['dispatch_seconds'] or 0 for x in delta if x['state']=='finished'),
        failed_before_profile=[x['path'] for x in delta if not x['native_profile_started']],
        all_known_completed_dispatch_seconds=sum(x['dispatch_seconds'] or 0 for x in rows if x['state']=='finished'),
        scope='Documented route/cache receipt layout only; not exhaustive seven-line global accounting',
        charge_rule='No implied refund/zero charge for warm failures; arm wall times exclude shared setup/cleanup and are not the posted finite fee',
        exact_global_budget_shortfall_seconds='UNKNOWN; prior8540 unreserved is not current available admission budget')
    dump(out/'LOCAL-LOAD-DELTA.json',result)
    return result


def wc08(out):
    batch=ROUTE/'runs/routing-wc08-screen-02'
    own,arrays,configs={},{},{}
    for name in ['01-G-R0','02-G-WC08','03-G-WC08','04-G-R0']:
        face=batch/name/'gateway';p=face/'aiperf'
        data,ttft,tpot=metrics.audit_native(p/'profile_export.jsonl',p/'profile_export_aiperf.json',p/'profile_export_raw.jsonl')
        receipt=metrics.read(face/'receipt.json');manifest=metrics.read(batch/name/'manifest.json')
        metrics.require(receipt['gateway_sha256']==BINARY_SHA and receipt['dispatch_seconds']==60,'WC08 version/shape mismatch')
        data.update(receipt=ref(face/'receipt.json'),manifest=ref(batch/name/'manifest.json'),
                    input_sha256=manifest['inputs_sha256'],labels_sha256=manifest['labels_sha256'],
                    workload_records=manifest['workload_records'],
                    pending_semantic_tasks=metrics.read(batch/name/'semantic-shutdown-ack.json')['pending_semantic_tasks'])
        own[name]=data;arrays[name]=(ttft,tpot)
        configs[name]=ref(face/'instance/config.json')
    def compare(c,g):
        return dict(control_P99_ms=c['ttft_ms']['p99'],candidate_P99_ms=g['ttft_ms']['p99'],
            TTFT_P99_reduction_pct=100*(1-g['ttft_ms']['p99']/c['ttft_ms']['p99']),
            control_mean_TPOT=c['all_request_mean_tpot_ms_per_output_unit']['mean'],
            candidate_mean_TPOT=g['all_request_mean_tpot_ms_per_output_unit']['mean'],
            TPOT_mean_reduction_pct=100*(1-g['all_request_mean_tpot_ms_per_output_unit']['mean']/c['all_request_mean_tpot_ms_per_output_unit']['mean']))
    pairs=[dict(control=c,candidate=g,**compare(own[c],own[g])) for c,g in
           [('01-G-R0','02-G-WC08'),('04-G-R0','03-G-WC08')]]
    pooled={}
    for role,names in [('R0',['01-G-R0','04-G-R0']),('WC08',['02-G-WC08','03-G-WC08'])]:
        pooled[role]=dict(ttft_ms=metrics.stats([x for n in names for x in arrays[n][0]]),
            all_request_mean_tpot_ms_per_output_unit=metrics.stats([x for n in names for x in arrays[n][1]]))
    reported=metrics.read(batch/'DECISION-METRICS.json')
    for actual,expected in zip(pairs,reported['pairs']):
        metrics.require(metrics.close(actual['TTFT_P99_reduction_pct'],expected['reduction_pct']) and
                        metrics.close(actual['TPOT_mean_reduction_pct'],expected['mean_tpot_reduction_pct']),'WC08 original report mismatch')
    dump(out/'WC08-ENGINEERING-RECOMPUTE.json',dict(status='PASS_INDEPENDENT_ARITHMETIC_ONLY',arms=own,pairs=pairs,
        pooled=pooled,pooled_comparison=compare(pooled['R0'],pooled['WC08']),full_config_bindings=configs,
        baseline_kind='same full gateway guard-only R0, not B and not formal direct D',
        formal_48000_input_sha256=REQUEST_SHA,local_input_is_formal_input=False,
        local_workload_records=65536,formal_dispatch_seconds=600,actual_dispatch_seconds=60,
        native_same_build_confirmed=True,formal_acceptance='NOT_EVALUATED',real_PPU_Qwen='NOT_RUN'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=ROOT/('delta-'+str(time.time_ns())))
    args=parser.parse_args();out=args.out.resolve()
    metrics.require(out.is_relative_to(ROOT),'Output must stay in this incremental directory')
    out.mkdir(exist_ok=False)
    protected=[OWNER/'load-ledger.jsonl',R13/'runs/invocation-b7e4c0a95d31f2687ac40e1b93d5f726.json',
               R13/'runs/actual-user-decision-record.json',R13/'runs/PLAN.json',R13/'runs/entry-index.json']
    before={str(p):ref(p) for p in protected}
    ledger=existing.ledger_audit()
    freeze_native(out);version_delta(out);local=local_delta(out);wc08(out)
    windows={name:dict(file=ref(root/'performance-window.json'),state=metrics.read(root/'performance-window.json').get('state'))
             for name,root in [('route',ROUTE),('cache',CACHE)]}
    owner=dict(entry=ref(R13/'executor/restart_entry.py'),index=ref(R13/'runs/entry-index.json'),
        one_shot_marker=ref(protected[1]),old_nonce_consumed=True,
        source_binding_still_old=metrics.read(R13/'INPUT-IDENTITY.json'),
        live_formal_command=None,
        reason='The only reviewed owning controller binds consumed R13, old source/config, old fixed roots and ledger; it cannot admit881 via an argument change')
    free=shutil.disk_usage(PROJECT).free
    legacy_preflight=R13/'runs/live-b7e4c0a95d31f2687ac40e1b93d5f726/provision/fresh-preflight.json'
    free_min=metrics.read(legacy_preflight)['disk_free_min_bytes']
    after={str(p):ref(p) for p in protected}
    metrics.require(before==after,'Owning inputs changed concurrently; snapshot must not be treated as admitted')
    dump(out/'ADMISSION-DELTA.json',dict(status='NO_GO_FOR_FORMAL_EXECUTION',at_utc=datetime.now(timezone.utc).isoformat(),
        ledger=ledger,owner_controller=owner,windows=windows,memory_point=existing.memory_point(),
        disk_free_bytes=free,full_inventory='NOT_RUN',continuous_bounds='UNKNOWN',
        legacy_free_disk_gate=dict(source=ref(legacy_preflight),minimum_bytes=free_min,
            current_free_bytes=free,passes=free>=free_min,
            shortfall_bytes_at_same_guard=max(0,free_min-free),
            new_group_guard='UNKNOWN until actual frozen growth/layout; R13 threshold is reference only'),
        exact_new_budget_deficit='UNKNOWN',known_new_completed_dispatch_seconds=local['completed_new_dispatch_seconds'],
        engineering_fixed=['881 ZIP/map/binary identity pinned','native entry extracted byte-identically from881',
            'missing formal48k request/label assets restored with exact hashes and row counts',
            'existing AIPerf0.13 dry D/G entry actually resolved C32/600/120 withoutexecute',
            'E2E later M16 source distinguished by two-file delta and unchanged Go/module map',
            'new local receipt delta and closed WC08 arithmetic recorded'],
        engineering_remaining=['Select and qualify a complete final two-upstream G config and same upstream D topology; do not adopt failingWC08',
            'Own controller owner must build/seal new nonce/roots/source/config/workload/controller binding using new finite plan',
            'Reconcile all seven-line startup/prime/failure/cleanup charges and exact global budget without refund/reset',
            'New full resource-root inventory with frozen growth; include all mainlines/parallel artifacts and retained backings'],
        real_window_or_external_remaining=['Exclusive handover for fresh stock+30s stableRAM in one60s deadline, supported continuous bounds and volume/token/stop/business proof',
            'Whether more RAM/disk/quota is needed is UNKNOWN until real resource gate; no new purchase/quotachange inferred',
            'Real PPU/Qwen remains excluded/unmeasured with no authorized backend; no scope expansion'],
        explicit_user_authorization_remaining=['New once-only actual grant for a new fully reviewed group; consumedR13 and seven-line messaging permit are not execution approval',
            'Any transfer or capacity change requires exact new amount after accounting/inventory; current amountUNKNOWN, not automatically230'],
        formal_entry=str(ROOT/'FORMAL-ENTRY.ps1'),formal_entry_scope='Executable preparation/dry resolution only; no admitted live command exists yet',
        read_only_proof=dict(before=before,after=after,unchanged=True,formal_load_started=0,services_started=0,ledger_writes=0,marker_writes=0)))
    print(json.dumps(dict(status='NO_GO_FOR_FORMAL_EXECUTION',out=str(out),new_completed_dispatch_seconds=local['completed_new_dispatch_seconds'],
                         frozen_native_preparation='PASS_NO_EXECUTE',live_formal_entry='NOT_ADMITTED'),ensure_ascii=False))


if __name__=='__main__':main()
