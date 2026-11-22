"""Read existing A1 evidence and recheck only its recorded PID/create_time."""
from pathlib import Path
from datetime import datetime,timezone
import gzip,hashlib,json,sys
import psutil

sys.dont_write_bytecode=True
OUT=Path(__file__).resolve().parent
SUITE=OUT.parent
BASE=SUITE.parent
ARM=SUITE/'campaign/a01'
BATCH=ARM/'batches/c032-gateway'
STACK=ARM/'c032/nt'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')

window=read(BATCH/'window.json');closed=read(STACK/'role-closed.json');dispatch=read(ARM/'dispatch.json');reservation=read(SUITE/'group-reservation.json')
http=read(STACK/'aux-http-errors/000005.json');body=(STACK/'aux-http-errors/000005.body').read_bytes()
assert sha(STACK/'aux-http-errors/000005.body')==http['body_sha256']
assert http['http_status']==500 and http['request']['method']=='PUT' and '/collections/' in http['request']['url']
lifecycle=[json.loads(line) for line in (STACK/'lifecycle.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
drain=read(BATCH/'dual-backend-quiescence.json')
identities={}
def identity(pid,creation,role,source):
    if type(pid) is int and pid>0 and isinstance(creation,(int,float)):
        key=(pid,creation)
        item=identities.setdefault(key,{'pid':pid,'create_time':creation,'roles':[],'sources':[]})
        if role not in item['roles']:item['roles'].append(role)
        item['sources'].append(str(source))
for r in closed['processes']:identity(r['pid'],r['create_time'],'service:'+r['name'],STACK/'role-closed.json')
identity(dispatch['pid'],dispatch['create_time'],'actual:A1-controller',ARM/'dispatch.json')
identity(reservation['pid'],reservation['create_time'],'actual:reservation-controller',SUITE/'group-reservation.json')
controller_inputs=[]
for p in sorted((SUITE/'controller-processes').glob('*.json')):
    j=read(p);controller_inputs.append(p)
    identity(j.get('pid'),j.get('create_time'),'Popen:'+j.get('action','unknown'),p)
    identity(j.get('wrapper_pid'),j.get('wrapper_create_time'),'wrapper:'+j.get('action','unknown'),p)
for r in lifecycle:
    if 'pid' in r and 'create_time' in r:identity(r['pid'],r['create_time'],'lifecycle:'+str(r.get('name',r.get('event'))),STACK/'lifecycle.jsonl')
checks=[]
for (pid,creation),item in sorted(identities.items()):
    try:
        process=psutil.Process(pid);actual=process.create_time()
        if abs(actual-creation)>.001:item.update(state='PID_REUSED_ORIGINAL_EXITED',observed_current_create_time=actual,original_alive=False)
        else:item.update(state='ORIGINAL_STILL_ALIVE' if process.is_running() else 'ORIGINAL_EXITED',original_alive=process.is_running())
    except psutil.NoSuchProcess:item.update(state='EXITED_NO_SUCH_PID',original_alive=False)
    except psutil.AccessDenied:item.update(state='UNKNOWN_ACCESS_DENIED',original_alive=None)
    checks.append(item)
process_states=[r for r in lifecycle if r.get('event')=='PROCESS_STOPPED']
cleanup={'schema':'A1_startup_failure_owned_cleanup_v1','checked_at_utc':datetime.now(timezone.utc).isoformat(),
    'actual_service_roles':[r['name'] for r in closed['processes']],'actual_service_count':len(closed['processes']),
    'gateway_not_started':'gateway' not in {r['name'] for r in closed['processes']},'gateway_pid':'NOT_CREATED',
    'pid_creation_checks':checks,'recorded_identity_count':len(checks),'original_alive_count':sum(r['original_alive'] is True for r in checks),
    'unknown_identity_count':sum(r['original_alive'] is None for r in checks),'service_stop_records':process_states,
    'direct_backend_quiescence':{'passed':drain['passed'],'before_stop':drain['before_stop'],'before_Mock_stop':drain['before_Mock_stop'],
        'poll_count':drain['poll_count'],'statuses':drain['last_observed_status'],'native_begin_monotonic':drain['lifecycle']['native_begin_monotonic']},
    'generic_role_closed':{'closed':closed['closed'],'surviving_owned_pids':closed['surviving_owned_pids'],'semantic_drained':closed['semantic_drained']},
    'separate_window_limitations':{k:window.get(k) for k in ['snapshot_failure','cost_incomplete','forced_or_unverified_terminal_cost','owned_children_still_alive']},
    'processes_terminated_by_this_diagnosis':0,'scope':'exact recorded owned PIDs only; no process control, no HTTP, no retry'}
save(OUT/'startup-cleanup-receipt.json',cleanup)

storage=STACK/'dependencies/qdrant-storage'
existing=[{'relative':str(p.relative_to(storage)),'absolute':str(p),'path_characters':len(str(p)),'is_directory':p.is_dir()} for p in storage.rglob('*')]
payloads=[p for p in storage.rglob('payload_storage') if p.is_dir()]
payload=payloads[0] if len(payloads)==1 else None
old_root=BASE/'l32fx/a02/c032/nt/dependencies/qdrant-storage'
oldmap_path=BASE/'l32fx/a02/restore-map.json'
old_paths=[e['source'] for e in read(oldmap_path)['entries'] if e['source'].startswith(str(old_root))]
comparison=sorted([{'old_path':p,'old_length':len(p),'equivalent_new_length':len(str(storage))+len(p)-len(str(old_root))} for p in old_paths],key=lambda r:r['equivalent_new_length'],reverse=True)
absence={name:not (BATCH/name).exists() for name in ['launch.json','resolved-config-audit.json','artifacts','native/ready.json','native/prime','native/gateway.stdout.log','native/gateway.stdout.log.gz']}
sources={
    'windows_long_paths':'https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation',
    'qdrant_gridstore':'https://raw.githubusercontent.com/qdrant/qdrant/v1.15.1/lib/gridstore/src/gridstore.rs',
    'qdrant_atomic_save':'https://raw.githubusercontent.com/qdrant/qdrant/v1.15.1/lib/common/io/src/file_operations.rs',
    'qdrant_dependency_versions':'https://raw.githubusercontent.com/qdrant/qdrant/v1.15.1/Cargo.lock',
    'atomicwrites_0_4_4':'https://raw.githubusercontent.com/untitaker/rust-atomicwrites/0.4.4/src/lib.rs',
    'tempfile_3_20_0':'https://raw.githubusercontent.com/Stebalien/tempfile/v3.20.0/src/lib.rs'}
path_inference={'classification':'SOURCE_SUPPORTED_INFERENCE_NOT_DIRECT_FAILING_PATH_TRACE','old_storage_root_characters':len(str(old_root)),
    'new_storage_root_characters':len(str(storage)),'added_root_characters':len(str(storage))-len(str(old_root)),
    'actual_payload_storage_path':str(payload) if payload else None,'actual_payload_storage_characters':len(str(payload)) if payload else None,
    'actual_config_json_exists':(payload/'config.json').exists() if payload else None,
    'source_expected_atomic_temporary_basename':'.atomicwrite'+'<6 random chars>'+'\\tmpfile.tmp',
    'derived_temp_directory_characters':len(str(payload))+1+len('.atomicwrite')+6 if payload else None,
    'derived_temp_file_characters_excluding_NUL':len(str(payload))+1+len('.atomicwrite')+6+1+len('tmpfile.tmp') if payload else None,
    'legacy_equivalent_longest_paths':comparison[:6],
    'limitations':['HTTP500 body and Qdrant log do not identify the failing OS call or full temporary path.',
        'Official v1.15.1 source/lock matches logged version but complete binary-to-source build provenance is not independently reconstructed.',
        'No filesystem boundary mutation, Qdrant recreation or service RPC was performed; exact random temporary name and application longPathAware behavior remain UNKNOWN.'],
    'primary_sources':sources}
result={'schema':'A1_setup_HTTP500_finite_diagnosis_v1','at_utc':datetime.now(timezone.utc).isoformat(),
    'direct_cause':{'evidence_level':'DIRECT_OBSERVATION','service':'Qdrant','operation':'create collection before gateway spawn',
        'method':http['request']['method'],'url':http['request']['url'],'status':500,'original_response_utf8':body.decode('utf-8'),
        'body_sha256':http['body_sha256'],'original_response_retained_bytes':http['retained_bytes'],'OS_error':3},
    'path_inference':path_inference,'existing_qdrant_tree':existing,
    'execution_boundary':{'native_AIPerf':'NOT_STARTED_SOURCE_DERIVED','gateway':'NOT_STARTED_SOURCE_DERIVED',
        'initialization_requests':{'value':0,'level':'SOURCE_DERIVED_NOT_RUN','independent_counter':'NOT_CREATED'},
        'native_issued_requests':{'value':0,'level':'SOURCE_DERIVED_NOT_RUN','native_counter':'NOT_CREATED'},
        'absent_artifacts':absence,'native_begin_monotonic':drain['lifecycle']['native_begin_monotonic'],
        'proof':'run_arm failed at first stack.start_arm; stack.prime, snapshot before, command launch and AIPerf Popen occur strictly after it.'},
    'fixture_gap':{'evidence_level':'SOURCE_OBSERVATION','what':'offline fixture mocked _json create-collection success and network/processes; no real Qdrant nested filesystem or atomic-write path validation',
        'consequence':'offline assembly PASS does not prove a real dependency collection can be created at the new longer root'},
    'group_stop':{'status':reservation['status'],'charged_seconds':reservation['charged_seconds_from_this_group'],
        'unspent_reserved_seconds_released':reservation['unspent_reservation_released_seconds'],'remaining_reserved_seconds':reservation['remaining_reserved_seconds'],
        'further_arms_started':any((SUITE/f'campaign/a{i:02d}/dispatch.json').exists() for i in (2,3,4))},
    'cleanup_receipt':str(OUT/'startup-cleanup-receipt.json'),'inputs':[]}
inputs=[BATCH/'window.json',ARM/'result.json',STACK/'role-closed.json',STACK/'lifecycle.jsonl',BATCH/'dual-backend-quiescence.json',ARM/'dispatch.json',
    SUITE/'group-reservation.json',STACK/'aux-http-errors/000005.json',STACK/'aux-http-errors/000005.body',STACK/'dependencies/qdrant.yaml',
    STACK/'dependencies/qdrant.stdout.log.gz',STACK/'dependencies/qdrant.stderr.log.gz',BATCH/'native/closed.json',SUITE/'runner/run.py',
    SUITE/'runner/test_offline.py',BASE/'c32-toolchain-fixed-20261106/runner-src/reference-parent-supervisor.txt',oldmap_path,*controller_inputs]
for p in inputs:result['inputs'].append({'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)})
save(OUT/'startup-failure-evidence.json',result)
print(json.dumps({'direct_cause':'Qdrant create collection HTTP500 OSerror3','actual_services':len(closed['processes']),
    'recorded_process_identities_checked':len(checks),'original_alive':cleanup['original_alive_count'],'unknown':cleanup['unknown_identity_count'],
    'derived_atomic_tmp_path_characters':path_inference['derived_temp_file_characters_excluding_NUL'],
    'native':'NOT_STARTED_SOURCE_DERIVED','retry':False}))
