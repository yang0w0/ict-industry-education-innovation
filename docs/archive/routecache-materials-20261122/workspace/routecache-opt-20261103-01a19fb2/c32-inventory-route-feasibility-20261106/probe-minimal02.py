"""One preregistered Windows handle/rename matrix; no production implementation."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,ctypes,hashlib,json,os,sys,threading,time

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;BASE=HERE.parent
sys.path.insert(0,str(BASE))
import storage_inventory_v4 as api

PLAN=HERE/'PREREGISTRATION02.json';RESULT=HERE/'probe-result02.json'
CAP=1024**2;FILE_CAP=4096
CASES=(('01-nohandle','none'),('02-target-self-enum','target_directory_enum'),
       ('03-parent-root-enum','parent_directory_enum'),('04-child-file','child_file'),
       ('05-child-directory-enum','child_directory_enum'))
DEPENDENCIES=(BASE/'storage_inventory_v4.py',BASE/'storage_inventory_v3.py',
 BASE/'c32-inventory-v4-20261106/BINDING-USAGE.md',
 BASE/'c32-inventory-v4-20261106/probe_share7_parent_rename.py',
 BASE/'c32-inventory-v4-20261106/share7-parent-rename-original.json')


def identity(path):
    path=Path(path)
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return dict(path=str(path),bytes=path.stat().st_size,sha256=digest)
def save(path,value):
    with Path(path).open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.write('\n');stream.flush();os.fsync(stream.fileno())
def bounded_bytes():
    total=0
    for folder,dirs,files in os.walk(HERE,followlinks=False):
        if any(os.path.isjunction(Path(folder)/n) or os.path.islink(Path(folder)/n) for n in dirs):
            raise RuntimeError('Unexpected reparse in private experiment')
        for name in files:total+=(Path(folder)/name).stat().st_size
    if total>CAP:raise RuntimeError('Pre-registered1MiB total evidence/fixture cap exceeded')
    return total


def prepare():
    if PLAN.exists() or RESULT.exists() or (HERE/'RUN-STARTED02.json').exists():raise FileExistsError('Preparation already consumed')
    plan=dict(schema='minimal_necessary_enumeration_route_prereg_v1',case_sequence=[dict(case_id=n,mode=m,
        folder=str(HERE/'fixtures02'/n),writer_target='segments/01234567-89ab-cdef-0123-456789abcdef',
        writer_destination='segments/01234567-89ab-cdef-0123-456789abcdef.deleted') for n,m in CASES],
        total_suite_and_fixture_cap_bytes=CAP,each_fixture_file_cap_bytes=FILE_CAP,
        fixture_files_per_case=2,fixture_file_bytes=128,case_count=5,
        writer_attempts_per_case=1,automatic_writer_retry=False,writer_wait_bound_seconds=2,
        ordinary_file_handles_in_decisive_case=0,held_observer_handles_in_enum_cases=1,
        observer_share_flags=7,enum_API='GetFileInformationByHandleEx FileIdExtdDirectoryRestartInfo20 then FileIdExtdDirectoryInfo19',
        coherent_record_fields=['FileID128','EndOfFile','AllocationSize'],
        volume_witness_before_hold=True,all_pre_witness_handles_closed_before_writer=True,
        ordering='held -> writer_start -> attempt_done -> close -> closed; no delayed retry',
        decisive_case_last=True,decisive_failure_rule='If actual child-directory enumeration handle blocks legal ancestorUUID rename, CONTRACT_CONFLICT/BLOCKED; stop this route. No v5, full-root/performance scan or service.',
        controls_do_not_override_decisive_failure=True,additional_case_search_or_privileged_workaround=False,
        sources=[identity(Path(__file__)),*[identity(p) for p in DEPENDENCIES]],
        preparation_utc=datetime.now(timezone.utc).isoformat(),no_services=True,no_ledger_writes=True)
    bounded_bytes();save(PLAN,plan)
    print(json.dumps(dict(prepared=True,preregistration=identity(PLAN),no_case_executed=True)))


def run_case(case_id,mode):
    root=HERE/'fixtures02'/case_id;root.mkdir(parents=True,exist_ok=False)
    parent=root/'segments';target=parent/'01234567-89ab-cdef-0123-456789abcdef'
    child=target/'payload_index';child.mkdir(parents=True)
    for path in (child/'000001.sst',target/'segment.json'):
        data=b'bounded route feasibility fixture\n'.ljust(128,b'.')
        if len(data)>FILE_CAP:raise RuntimeError('Fixture file cap')
        with path.open('xb') as stream:stream.write(data)
    destination=target.with_name(target.name+'.deleted')
    bounded_bytes()
    volume=api.path_witness(root);target_before=api.path_witness(target)
    # Both helpers return only after closing their metadata handles.
    events=[];lock=threading.Lock();handle=None;opened=None;held_kind=None
    def event(event_name,**data):
        with lock:
            row=dict(sequence=len(events)+1,event=event_name,monotonic_ns=time.perf_counter_ns(),
                utc=datetime.now(timezone.utc).isoformat(),pid=os.getpid(),tid=threading.get_native_id(),**data)
            events.append(row);return row
    event('pre_witnesses_closed',managed_observer_handles=0,volume_witness=volume,target_witness=target_before)
    kernel=api._kernel();enum_records={};enum_calls=[]
    if mode=='child_file':opened=child/'000001.sst';held_kind='ordinary_file_metadata'
    elif mode=='child_directory_enum':opened=child;held_kind='necessary_child_directory_enumeration'
    elif mode=='target_directory_enum':opened=target;held_kind='target_directory_enumeration_control'
    elif mode=='parent_directory_enum':opened=parent;held_kind='parent_directory_enumeration_control'
    initial_metadata=None
    if opened is not None:
        handle=api._open(kernel,opened,enumerate_directory=mode!='child_file')
        initial_metadata=api._metadata(kernel,handle,opened)
        event('handle_open',path=str(opened),handle_value=int(handle),share_flags=7,managed_observer_handles=1,
            desired_access=0x80|(0 if mode=='child_file' else 1),kind=held_kind)
        if mode!='child_file':
            class Trace:
                def GetFileInformationByHandleEx(self,h,kind,buffer,size):
                    ok=kernel.GetFileInformationByHandleEx(h,kind,buffer,size)
                    enum_calls.append(dict(info_class=kind,success=bool(ok),winerror=0 if ok else ctypes.get_last_error()))
                    return ok
            enum_records=api.layout._enumerate(Trace(),handle,volume['identity'][0],lambda:None)
            if not enum_records:raise RuntimeError('Real directory enumeration did not return fixture entries')
            event('actual_bulk_enumeration_complete',records=enum_records,API_calls=enum_calls)
    held=event('held',mode=mode,kind=held_kind,managed_observer_handles=0 if handle is None else 1,
        held_path=str(opened) if opened else None,ordinary_file_handles=1 if mode=='child_file' else 0,
        no_dynamic_ordinary_file_handles=mode!='child_file',share_flags=7 if handle is not None else None)
    go=threading.Event();done=threading.Event();outcome={}
    def writer():
        if not go.wait(2):outcome.update(harness_error='writer_start_barrier_timeout');done.set();return
        event('writer_start',attempt=1,source=str(target),destination=str(destination),automatic_retry=False)
        start=time.perf_counter_ns()
        try:
            os.rename(target,destination)
            outcome.update(completed=True,winerror=None,errno=None,error_repr=None)
        except OSError as error:
            outcome.update(completed=False,winerror=getattr(error,'winerror',None),errno=error.errno,
                error_repr=repr(error),error_str=str(error))
        finally:
            outcome['attempt_duration_ns']=time.perf_counter_ns()-start
            event('attempt_done',attempt=1,**outcome);done.set()
    thread=threading.Thread(target=writer,name=case_id+'-one-attempt');thread.start();go.set()
    completed_while_held=done.wait(2)
    if not completed_while_held:event('attempt_timeout',bound_seconds=2,automatic_retry=False)
    event('close',managed_observer_handles=0 if handle is None else 1,handle_value=int(handle) if handle is not None else None)
    if handle is not None:kernel.CloseHandle(handle)
    closed=event('closed',managed_observer_handles=0)
    thread.join(timeout=2)
    if thread.is_alive():raise RuntimeError('Original one-attempt writer has not exited')
    target_after=api.path_witness(destination if outcome.get('completed') else target)
    order={kind:next((r['sequence'] for r in events if r['event']==kind),None)
           for kind in ('held','writer_start','attempt_done','close','closed')}
    ordered=all(value is not None for value in order.values()) and list(order.values())==sorted(order.values())
    return dict(case_id=case_id,mode=mode,writer_attempts=1,automatic_writer_retry=False,
        outcome=outcome,attempt_completed_while_held=completed_while_held,required_event_order_passed=ordered,
        held_duration_ns=closed['monotonic_ns']-held['monotonic_ns'],observer_share_flags=7,
        held_observer_handles=0 if opened is None else 1,held_kind=held_kind,
        ordinary_file_handles_during_writer=1 if mode=='child_file' else 0,
        no_dynamic_ordinary_file_handles=mode!='child_file',
        actual_bulk_enum_API_calls=enum_calls,actual_bulk_enum_records=enum_records,
        original_same_handle_metadata=initial_metadata,events=events,
        target_identity_preserved=target_after['identity']==target_before['identity'],
        post_attempt_target=target_after,private_fixture_retained=str(root))


def execute():
    plan=read_plan()
    if RESULT.exists():raise FileExistsError('Result already exists; never rerun cases')
    ledger_before=identity(BASE/'load-ledger.jsonl')
    save(HERE/'RUN-STARTED02.json',dict(pid=os.getpid(),tid=threading.get_native_id(),preregistration=identity(PLAN),
        ledger_before=ledger_before,attempt=1,no_services=True,no_new_budget=True))
    results=[];failure=None
    try:
        for case_id,mode in CASES:results.append(run_case(case_id,mode))
    except BaseException as error:failure=repr(error)
    ledger_after=identity(BASE/'load-ledger.jsonl')
    decisive=next((r for r in results if r['mode']=='child_directory_enum'),None)
    controls=[r for r in results if r['mode'] in ('none','target_directory_enum','parent_directory_enum')]
    integrity=(not failure and len(results)==5 and all(r['required_event_order_passed'] and r['attempt_completed_while_held']
        and r['target_identity_preserved'] for r in results) and ledger_before==ledger_after)
    control_pass=len(controls)==3 and all(r['outcome'].get('completed') for r in controls)
    blocked=bool(decisive and not decisive['outcome'].get('completed'))
    accepted=bool(integrity and control_pass and decisive and decisive['outcome'].get('completed'))
    final=dict(schema='minimal_necessary_enumeration_route_result_v1',experiment_completed=integrity,
        acceptance_passed=accepted,decision='CONTRACT_CONFLICT' if blocked else 'MINIMAL_ROUTE_FEASIBLE' if accepted else 'HARNESS_OR_CONTROL_FAILURE',
        status='BLOCKED' if not accepted else 'MINIMAL_EVIDENCE_ONLY',route_continuation_allowed=accepted,
        decisive_case=decisive['case_id'] if decisive else None,necessary_child_enum_still_blocks_ancestor_rotation=blocked,
        nohandle_and_directory_controls_passed=control_pass,cases=results,harness_failure=failure,
        preregistration=identity(PLAN),dependencies=[identity(p) for p in DEPENDENCIES],
        ledger_before=ledger_before,ledger_after=ledger_after,whole_ledger_unchanged=ledger_before==ledger_after,
        no_production_source_written=True,v5_created=False,all_fixtures_retained=True,
        services=dict(Qdrant='NOT_RUN',GW='NOT_RUN',AIPerf='NOT_RUN',ABBA='NOT_RUN'),
        full_root_inventory_runs=0,performance_optimizations=0,archive_actions=0,
        new_charge_seconds=0,new_reserved_seconds=0,
        required_decision_points=['Mechanism or writer contract must be explicitly reconsidered if necessary enumeration still blocks UUID rename.',
            'No weaker identity/reparse contract, privileged volume mechanism, environment change or real-service activation is inferred.'])
    save(RESULT,final);size=bounded_bytes()
    print(json.dumps(dict(experiment_completed=integrity,acceptance_passed=accepted,decision=final['decision'],
        case_outcomes=[dict(case=r['case_id'],completed=r['outcome'].get('completed'),winerror=r['outcome'].get('winerror')) for r in results],
        total_private_bytes=size,result=identity(RESULT))))
    return 0 if accepted else 2


def read_plan():
    plan=json.loads(PLAN.read_text(encoding='utf-8'))
    if [(r['case_id'],r['mode']) for r in plan['case_sequence']]!=list(CASES):raise RuntimeError('Frozen cases differ')
    for row in plan['sources']:
        if identity(row['path'])!=row:raise RuntimeError('Preregistered source changed: '+row['path'])
    return plan


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('prepare','execute'));args=parser.parse_args()
    if args.action=='prepare':prepare()
    else:raise SystemExit(execute())
