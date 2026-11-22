"""Freeze existing four-arm inputs and small configuration/closure anchors only.

No inventory walk, services, RPC, Go, native load or historical modification.
"""
from pathlib import Path
import csv
import gzip
import hashlib
import json
import sys
import psutil

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
OLD=BASE/'dg22-parser-pair-20261105'
CAMPAIGN=BASE/'dp30v3'
PLAN=OLD/'runner-v3/plan.json'
EXPECTED_PLAN='bf36bf84eaea3dee5320dc1263a5ec8ccee3e67c44ee527cec1e078cb9cf3072'


def read(path):return json.loads(Path(path).read_text('utf-8'))
def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def save(name,value):
    with (HERE/name).open('x',encoding='utf-8') as stream:
        stream.write(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def actual(path):
    path=Path(path)
    if path.exists():return path
    zipped=Path(str(path)+'.gz')
    if zipped.exists():return zipped
    raise FileNotFoundError(path)
def json_file(path):
    path=actual(path)
    if path.suffix=='.gz':
        with gzip.open(path,'rt',encoding='utf-8') as stream:return json.load(stream)
    return read(path)
def json_rows(path,mixed=False):
    path=actual(path)
    opener=gzip.open if path.suffix=='.gz' else open
    with opener(path,'rt',encoding='utf-8') as stream:
        for number,line in enumerate(stream,1):
            if line.strip():
                try:value=json.loads(line)
                except json.JSONDecodeError:
                    if mixed:continue  # Plain startup lines; this call samples anchors, not the population.
                    raise
                yield number,value
def csv_rows(path):
    path=Path(path);opener=gzip.open if path.suffix=='.gz' else open
    with opener(path,'rt',encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))


def main():
    if (HERE/'input-manifest.json').exists():raise FileExistsError('Preserve this diagnostic freeze')
    if sha(PLAN)!=EXPECTED_PLAN:raise RuntimeError('Actual native plan differs from bf36 freeze')
    plan=read(PLAN);final=read(OLD/'final-verification.json');retained=read(OLD/'retained-baseline.json')
    if plan['order']!=['O','P','P','O'] or final['native_requests']!=8738:raise RuntimeError('Wrong four-arm corpus')
    files={}
    def bind(path,role,expected=None):
        path=actual(path);value=sha(path)
        if expected is not None and value!=expected:raise RuntimeError('Existing evidence SHA drift: '+str(path))
        files[str(path)]={'bytes':path.stat().st_size,'sha256':value,'role':role,'verification':'rehashed_existing_bytes'}
    for name in ('RESULT.md','final-verification.json','final-evidence-index.json','retained-baseline.json',
                 'runner-v3/plan.json','runner-v3/preregistration.json','runner-v3/runtime-identity.json',
                 'interim/after-arm-04/SUMMARY.json','interim/after-arm-04/verdict.json','interim/after-arm-04/evidence-index.json',
                 'audit/native-final-review-01/summary.json'):
        bind(OLD/name,'prior_valid_four_arm_reference')
    for path,row in retained['files'].items():bind(path,'retained_318_C1_baseline_no_native_denominator',row['sha256'])
    identity=read(OLD/'runner-v3/runtime-identity.json')
    for variant,row in identity['parser_gateway_binaries'].items():bind(row['path'],'production_gateway_'+variant,row['sha256'])
    for arm in read(OLD/'interim/after-arm-04/evidence-index.json'):
        if arm['status']!='CLOSED':raise RuntimeError('Prior arm not closed')
        for row in arm['files']:bind(row['path'],'native_arm_'+str(arm['arm']),row['sha256'])
    source=Path(read(OLD/'prepare/build-inputs-v2.json')['source']['source_root'])
    for name in ('internal/routing/decode_guard.go','internal/routing/scheduler.go','internal/api/decode_guard.go','internal/api/server.go'):
        bind(source/name,'frozen_readable_implementation_anchor')
    arms=[];configurations=[];owned={};common=[]
    expected_requests=[2102,2377,2222,2037]
    expected_hits=[514,828,672,488]
    for index,variant in enumerate(plan['order'],1):
        root=CAMPAIGN/f'a{index:02d}';batch=root/'batches/c030-gateway';role=root/'c030/nt/role-closed.json'
        result=read(root/'result.json');closed=read(role);quality=read(root/'post-arm-correctness-verification.json')
        if result['state']!='complete' or not closed['closed'] or closed.get('surviving_owned_pids') or closed.get('error') or quality.get('passed') is not True:
            raise RuntimeError('Actual closed/quality receipt failed: '+str(index))
        table=csv_rows(OLD/f'interim/after-arm-04/arm-{index:02d}/requests-with-native-and-proof.csv')
        hit=sum(row['cache_status']=='HIT' for row in table);do=sum(int(row['actual_Do_calls']) for row in table)
        if len(table)!=expected_requests[index-1] or hit!=expected_hits[index-1] or len({row['response_request_id'] for row in table})!=len(table):
            raise RuntimeError('Actual native row denominator mismatch')
        if any(row['status']!='200' for row in table):raise RuntimeError('Frozen full population has non-success rows; preserve and inspect')
        for path in (root/'protocol.json',root/'result.json',role,root/'post-arm-correctness-verification.json',
                     batch/'configuration-verification.json',batch/'native/closed.json',root/'c030/nt/lifecycle.jsonl',
                     root/'c030/nt/asset-verification.json',batch/'resources.jsonl',batch/'native/prime/strict-initialization.json'):
            bind(path,'actual_arm_configuration_and_closure')
        for name in ('mock.stdout.log.gz','mock-slow.stdout.log.gz'):
            bind(batch/'native'/name,'existing_raw_backend_diagnostic')
        for p in closed['processes']:owned[p['pid'],p['create_time']]={'arm':index,'role':p['name']}
        for _,sample in json_rows(batch/'resources.jsonl'):
            for p in sample.get('processes',[]):
                if p.get('role')!='controller_capture':owned[p['pid'],p['create_time']]={'arm':index,'role':p.get('role','UNKNOWN')}
        verification=read(batch/'configuration-verification.json');config=verification['normalized_config']
        if verification['normalized_sha256']!='a89bdf950543b85c0f7e954acda2fbf4dbabe0506b3c94acbbbc28381becd92a':
            raise RuntimeError('Actual full-cache DG22 normalized config changed')
        nodes=[]
        lifecycle=list(json_rows(root/'c030/nt/lifecycle.jsonl'))
        for name,statusfile in (('mock','mock-status.txt'),('mock-slow','mock-slow-status.txt')):
            prepared=[(line,row) for line,row in lifecycle if row.get('event')=='PROCESS_PREPARED' and row.get('name')==name]
            if len(prepared)!=1:raise RuntimeError('Unique actual node argv required')
            line,row=prepared[0];status=batch/'native-snapshots/before'/statusfile
            bind(status,'actual_owned_node_before_status')
            nodes.append({'role':name,'lifecycle':str(root/'c030/nt/lifecycle.jsonl'),'prepared_line':line,
                          'argv':row['argv'],'observed_before_status':read(status)})
        sample=None
        for line,row in json_rows(batch/'native/gateway.stdout.log.gz',mixed=True):
            decision=row.get('decode_guard_decision')
            if isinstance(decision,dict) and decision.get('warmup') is False:
                sample={'path':str(batch/'native/gateway.stdout.log.gz'),'decoded_line':line,
                  'request_id':row.get('request_id'),'native_guard_sample_only_not_an_exhaustive_phase_summary':True,
                  'AnchorAt':decision.get('AnchorAt'),'SelectedAt':decision.get('SelectedAt'),
                  'SnapshotStartedAt':decision.get('SnapshotStartedAt'),'SnapshotCompletedAt':decision.get('SnapshotCompletedAt'),
                  'reported_phase':decision.get('phase'),'route_strategy':row.get('route_strategy'),
                  'literal_route_policy':row.get('route_policy','UNKNOWN_NOT_EXPOSED'),
                  'selection_strategy_values':sorted({c.get('selection_strategy','UNKNOWN') for e in row.get('route_decision_evidence',[]) for c in e.get('candidate_scores',[])})}
                break
        configurations.append({'arm':index,'configuration':variant,'normalized_sha256':verification['normalized_sha256'],
            'configuration_receipt':str(batch/'configuration-verification.json'),'cache':config['cache'],'routing':config['routing'],
            'nodes':nodes,'first_logged_nonwarmup_anchor_example':sample})
        arms.append({'arm':index,'configuration':variant,'native_rows':len(table),'correct_HIT_rows':hit,
                     'MISS_rows':len(table)-hit,'native_Do_calls':do,'result':str(root/'result.json'),
                     'quality_receipt':str(root/'post-arm-correctness-verification.json')})
    for pair,denominator in ((1,2102),(2,2037)):
        prefix=OLD/'audit/native-final-review-01'
        path=prefix/f'pair-{pair}-common-issued.csv.gz';table=csv_rows(path)
        if len(table)!=denominator:raise RuntimeError('Actual common-issued denominator changed')
        common.append({'pair':pair,'rows':len(table),'path':str(path),'join_fields':list(table[0])})
        for name in (f'pair-{pair}-common-issued.csv.gz',f'pair-{pair}-unmatched-issued.csv.gz'):
            bind(prefix/name,'paired_input_identity_diagnostic_not_full_window_denominator')
    closures=[]
    for (pid,creation),where in sorted(owned.items()):
        try:
            process=psutil.Process(pid);now=process.create_time()
            state='PID_reused_original_exited' if abs(now-creation)>=.001 else 'ORIGINAL_ALIVE'
        except psutil.NoSuchProcess:state='PID_absent_original_exited'
        except psutil.Error as error:state='UNKNOWN:'+repr(error)
        closures.append(dict(where,pid=pid,create_time=creation,state=state))
    if any(row['state'] not in ('PID_reused_original_exited','PID_absent_original_exited') for row in closures):
        raise RuntimeError('Current owned service/client closure uncertain')
    for row in read(OLD/'final-evidence-index.json')['files']:
        if row['path'] in files and files[row['path']]['sha256']!=row['sha256']:
            raise RuntimeError('Selected final-index source changed: '+row['path'])
    ledger=BASE/'load-ledger.jsonl';ledger_bytes=ledger.read_bytes()
    events=[json.loads(line) for line in ledger_bytes.decode('utf-8').splitlines() if line.strip()]
    charged=22402+sum(row['charged_seconds'] for row in events if row.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION')
    if charged!=57262:raise RuntimeError('Latest ledger differs; report the change')
    with (HERE/'load-ledger.snapshot.jsonl').open('xb') as stream:stream.write(ledger_bytes)
    bind(ledger,'offline_zero_charge_invariance_baseline')
    bind(BASE/'dispatch-owner.json','read_only_observed_global_owner')
    owner=read(BASE/'dispatch-owner.json')
    if owner.get('state')!='closed':raise RuntimeError('Global owned dispatch is active; no concurrent assumption')
    bind(HERE/'freeze-evidence.py','offline_diagnostic_freeze_implementation')
    bind(HERE/'DIAGNOSTIC-PROTOCOL.md','offline_diagnostic_protocol_draft')
    baseline={'schema':'DG22_parser_offline_evidence_baseline_v1','native_plan_sha256':EXPECTED_PLAN,
      'native_full_population':8738,'arms':arms,'common_issued_diagnostic_only':common,
      'current_native_correct_HIT':2502,'current_native_MISS_Do':6236,'prime_requests_separate':16,
      'retained_C1':{'correct_recoveries':318,'opportunities':544,'unique_recovered_IDs':169,'unique_opportunity_IDs':297},
      'parser_gateway_binaries':identity['parser_gateway_binaries'],'all_tracked_owned_services_and_clients_closed_now':True,
      'current_closure_PID_creation_checks':closures,
      'latest_ledger':{'path':str(ledger),'sha256':hashlib.sha256(ledger_bytes).hexdigest(),'charged_seconds':charged,
          'protected_seconds':14640,'C64_pending_seconds':1000,'unreserved_seconds':86400-charged-14640-1000},
      'host_observation_only':{'available_memory_bytes':psutil.virtual_memory().available,'E_free_disk_bytes':psutil.disk_usage(BASE.anchor).free,
          'full_inventory_scanned':False,'new_load_resource_admission':False},
      'dispatch_owner_observed':owner,
      'explicitly_excluded':{'prior_D4_remaining_27':True,'prior_D5_remaining_46':True,'failed_dp30v2_O1':True,
          'unactivated_dp30v1':True,'controlled_C1_not_native_denominator':True},
      'new_RPCS_Go_services_load_or_ledger_writes':0,'new_parser_changes':0,'performance_attribution_performed':False}
    save('baseline.json',baseline)
    save('configuration-anchors.json',{'schema':'current_native_configuration_and_source_anchors_v1','arms':configurations,
        'source_root':str(source),'notes':['literal route_policy absent is UNKNOWN; preserve raw route_strategy and candidate selection_strategy separately',
        'decode_guard_observation_submitted is not proof that ObserveDecodeGuard accepted a sample',
        'four real initialization origins per arm are separate from the8738 native population']})
    save('input-manifest.json',{'schema':'DG22_parser_offline_readonly_inputs_v1','files':files,
        'only_new_evidence_outputs_written':True,'models_not_rehashed':True,'inventory_not_scanned':True})
    print(json.dumps({'frozen_inputs':len(files),'native_population':8738,'common_issued':[2102,2037],
       'current_closed_PID_creation_checks':len(closures),'charged_seconds':charged,'new_load':0,'output':str(HERE)}))


if __name__=='__main__':main()
