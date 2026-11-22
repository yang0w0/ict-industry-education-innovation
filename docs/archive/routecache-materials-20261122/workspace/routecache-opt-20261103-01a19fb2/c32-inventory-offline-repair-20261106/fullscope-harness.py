"""One final frozen offline static comparison and bounded lifecycle recollection.

At most two development bundles precede this final acceptance. Preparation
requires the final source freeze after an actually successful development bundle.
This acceptance is single-use; any unexpected failure stops it without retuning.
"""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import argparse,hashlib,importlib,json,os,sys,threading,time,traceback

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;BASE=HERE.parent
OLD=BASE/'c32-observation-contract2-20261106'
AUTH=HERE/'AUTHORIZATION.json';FINAL_FREEZE=HERE/'FINAL-SOURCE-FREEZE.json'
PLAN=HERE/'fullscope-plan.json';READY=HERE/'FULLSCOPE-READINESS.json'
OUT=HERE/'fullscope';FIXTURE=HERE/'fullscope-fixture'
CONTRACT_SHA='9410d8b8e81fc10e1d2faee9521d7516654fd16fa306056b3ecef03c0070e6aa'
ROOTS_RECEIPT=BASE/'c32-inventory-v4-20261106/full-v4-timing-02.json'
DEADLINE_SECONDS=45;FIXTURE_CAP=16*1024**2;FILE_CAP=65536;REPORT_CAP=64*1024**2;PERSIST_RESERVE=8192
PARITY=('logical_bytes','allocated_bytes','gate_bytes','hardlink_alias_count','hardlink_alias_logical_bytes')
ROW_PARITY=('files','logical_path_sum_bytes','allocated_path_sum_bytes','unique_logical_bytes','unique_allocated_bytes')
SLOTS=('static-reference.json','static-v5.json','mixed.json','closed-v5-fullscope.json','independent-v3-fullscope.json','result.json')


class StageFailure(RuntimeError):pass
def require(ok,message):
    if not ok:raise StageFailure(message)
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def identity(path):
    path=Path(path)
    with path.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(path),bytes=path.stat().st_size,sha256=digest)
def save_new(path,value):
    with Path(path).open('x',encoding='utf8') as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
def slot(name,value):
    from failure_evidence import tree_bytes
    raw=(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf8')
    path=OUT/name
    total=tree_bytes(HERE)
    require(total-path.stat().st_size+len(raw)+PERSIST_RESERVE<=REPORT_CAP,'Frozen whole-suite retained delivery byte cap')
    require(tree_bytes(FIXTURE)<=FIXTURE_CAP,'Frozen synthetic fixture total byte cap')
    with path.open('r+b') as f:f.seek(0);f.write(raw);f.truncate();f.flush();os.fsync(f.fileno())
def compact_write_failure(result,error):
    """Use only the existing delivery reserve, never an off-budget side log."""
    from failure_evidence import tree_bytes
    path=OUT/'result.json'
    value=dict(passed=False,stage=result['stage'],failure=result['failure'],
        fatal_evidence_failure=True,result_write_status='FAILED_STOP',result_write_error=repr(error),
        failure_evidence=result.get('failure_evidence'),failure_evidence_write_failed=result.get('failure_evidence_write_failed'),
        no_missing_snapshot_reconstruction=True,new_charge_seconds=0,new_reserved_seconds=0)
    raw=(json.dumps(value,ensure_ascii=False,separators=(',', ':'),allow_nan=False)+'\n').encode('utf8')
    require(len(raw)<=PERSIST_RESERVE,'Compact persistence-failure receipt exceeds reserve')
    require(tree_bytes(HERE)-path.stat().st_size+len(raw)<=REPORT_CAP,'No in-budget persistence-failure receipt space')
    with path.open('r+b') as f:f.seek(0);f.write(raw);f.truncate();f.flush();os.fsync(f.fileno())
    return value
def check_time(deadline,phase):require(time.monotonic()<deadline,phase+' common45second deadline')
def sources():
    names=('storage_inventory_v3.py','storage_inventory_v4.py','storage_inventory_v5.py',
           'live_inventory_retry_v3.py','live_inventory_retry_v4.py','live_inventory_retry_v5.py',
           'inventory_binding_v4.py','inventory_binding_v5.py','admission.py')
    return [Path(__file__),HERE/'failure_evidence.py',*[BASE/n for n in names],ROOTS_RECEIPT,
            OLD/'CONTRACT-FREEZE.json',OLD/'OFFLINE-PLAN.json',OLD/'failure-stop-audit.json',
            AUTH,FINAL_FREEZE]
def verify_contract():
    require(identity(OLD/'CONTRACT-FREEZE.json')['sha256']==CONTRACT_SHA,'Original contract freeze changed')
    freeze=read(OLD/'CONTRACT-FREEZE.json')
    for row in freeze['artifacts']+freeze['preserved_references']:
        require(identity(row['path'])==row,'Frozen reference changed: '+row['path'])
    require(identity(BASE/'load-ledger.jsonl')==freeze['initial_ledger'],'Ledger differs from initial64662')
    return freeze
def verify_final_freeze():
    verify_contract()
    auth=read(AUTH)
    require(auth.get('schema')=='offline_repair_two_development_rounds_authorization_v1'
            and auth.get('allowed_development_rounds')==2 and auth.get('formal_fullscope_attempts')==1
            and auth.get('formal_failure_stop_no_retry') is True
            and {'archive','Qdrant','gateway','AIPerf','ABBA'}.issubset(set(auth.get('forbidden',[]))),
            'Current offline-only bounded authorization required')
    frozen=read(FINAL_FREEZE)
    require(frozen.get('stage')=='FINAL_SOURCE_FROZEN_AFTER_DEVELOPMENT_PASS'
            and frozen.get('contract_freeze_sha256')==CONTRACT_SHA,'Final post-development source freeze required')
    require(frozen.get('authorization')==identity(AUTH),'Final freeze authorization identity differs')
    result=frozen.get('development_result')
    require(isinstance(result,dict) and identity(result['path'])==result,'Final development result identity differs')
    outcome=read(result['path'])
    require(outcome.get('passed') is True and 1<=outcome.get('development_round',0)<=2,
            'Actual relevant development suite must pass within two rounds')
    rows=frozen.get('artifacts',[])
    require(isinstance(rows,list) and len(rows)>0,'Final source artifact identities required')
    required={p.resolve() for p in sources() if p!=FINAL_FREEZE}
    require(required.issubset({Path(row['path']).resolve() for row in rows}),
            'Final freeze omits acceptance/source/root/authentication dependencies')
    for row in rows:require(identity(row['path'])==row,'Final source freeze changed: '+row['path'])
    return frozen
def prepare():
    verify_final_freeze()
    require(not PLAN.exists() and not OUT.exists() and not FIXTURE.exists(),'Full-scope stage already prepared/consumed')
    roots=read(ROOTS_RECEIPT)['original_roots']
    require(len(roots)==16 and len(set(roots))==14,'Original16rows14unique roots required')
    value=dict(schema='offline_repair_final_one_fullscope_stage_v1',contract_freeze_sha256=CONTRACT_SHA,
        authorization=identity(AUTH),final_source_freeze=identity(FINAL_FREEZE),
        roots=roots,roots_receipt=identity(ROOTS_RECEIPT),dependencies=[identity(p) for p in sources()],
        static_reference='Frozen closed v3 bulk scanner; one original-scope comparison, no writer/service',
        static_comparisons=1,static_single_scan_deadline_seconds=45,mixed_waves=1,
        mixed_operations=['ordinary addition','ordinary deletion','same-name file atomic replacement','peer UUID directory rename to .deleted'],
        writer_attempts_per_operation=1,writer_retry=False,trigger='active UUID after_enumeration with complete captured old records',
        active_scope=dict(collection='contract2full',shard='0'),collector_attempts=3,collector_shared_seconds=45,
        history_cap_bytes=8388608,production_collect_common_deadline_seconds=45,
        independent_validation_single_scan_seconds=45,
        stopped_validation='After live collector history/output persistence stops, one closed v5 full-scope and one v3 full-scope comparison, no writes between the two. This is the fixed verification tail of the one wave, not another wave or retry.',
        accounting='Production collect includes all scan/history/synchronization work within45s. Static, closed independent validation and overall receipt time are separately reported; no cost is subtracted.',
        global_parity_fields=list(PARITY),root_row_parity_fields=list(ROW_PARITY),
        maximum_fixture_bytes=FIXTURE_CAP,maximum_fixture_file_bytes=FILE_CAP,maximum_report_bytes=REPORT_CAP,
        unexpected_failure_stops_entire_chain=True,additional_optimization_or_retry=False,
        development_rounds_do_not_permit_formal_retry=True,
        at_utc=datetime.now(timezone.utc).isoformat(),services_started=0,new_charge_seconds=0)
    save_new(PLAN,value)
    print(json.dumps(dict(prepared=True,plan=identity(PLAN),validation_executed=False)))
def validate_ready(expected_sha):
    require(expected_sha and identity(READY)['sha256']==expected_sha,'Root final readiness identity required')
    ready=read(READY);plan=read(PLAN);frozen=verify_final_freeze()
    require(ready.get('passed') is True and ready.get('stage')=='OFFLINE_UNIT_PASSED','Frozen unit stage must pass first')
    require(ready['contract_freeze_sha256']==CONTRACT_SHA and ready['plan_sha256']==identity(PLAN)['sha256'],'Readiness plan/contract mismatch')
    require(plan.get('schema')=='offline_repair_final_one_fullscope_stage_v1'
            and plan['roots']==read(ROOTS_RECEIPT)['original_roots']
            and len(plan['roots'])==16 and len(set(plan['roots']))==14,
            'Frozen original inventory root population differs')
    require((plan.get('collector_attempts'),plan.get('collector_shared_seconds'),plan.get('history_cap_bytes'))
            ==(3,45,8388608),'Unchanged formal retry/history limits required')
    require(plan['final_source_freeze']==identity(FINAL_FREEZE)
            and ready.get('final_source_freeze')==identity(FINAL_FREEZE),'Readiness final freeze differs')
    require(plan['dependencies']==[identity(p) for p in sources()],'Harness/source dependency drift')
    require(identity(ready['unit_result']['path'])==ready['unit_result'] and read(ready['unit_result']['path']).get('passed') is True,'Actual frozen unit result missing/failed')
    require(ready['unit_result']==frozen['development_result'],'Readiness uses a different development result')
    rows=ready['artifacts'];required={p.resolve() for p in [*sources(),PLAN]}
    require(required.issubset({Path(r['path']).resolve() for r in rows}),'Readiness omits harness/v5/roots source binding')
    for row in rows:require(identity(row['path'])==row,'Readiness artifact changed: '+row['path'])
    require(not OUT.exists() and not FIXTURE.exists() and not (HERE/'FULLSCOPE-STARTED.json').exists(),'Never repeat this full-scope stage')
    return plan
def modules():
    sys.path.insert(0,str(BASE));found=[]
    for name in ('storage_inventory_v3','storage_inventory_v5','live_inventory_retry_v5'):
        module=importlib.import_module(name)
        require(Path(module.__file__).resolve()==BASE/(name+'.py'),'Loaded source origin differs: '+name)
        found.append(module)
    return found
def complete(value,roots=None):
    require(value.get('errors')==[] and value.get('complete') is True and value.get('integrity_passed') is True,'Fresh complete errors=[] inventory required')
    counts=[value.get(k) for k in ('logical_bytes','allocated_bytes')]
    require(all(type(x) is int and x>=0 for x in counts) and value.get('gate_bytes')==max(counts),'Invalid complete physical counts')
    if roots is not None:require([Path(x['root']) for x in value['roots']]==[Path(x) for x in roots],'Full original root population differs')
def compare(reference,current,roots):
    complete(reference,roots);complete(current,roots)
    require(reference['exclusions']==current['exclusions'],'Original exclusions differ')
    require(all(reference[k]==current[k] for k in PARITY),'Global complete physical/deduplication parity failed')
    for index,(left,right) in enumerate(zip(reference['roots'],current['roots']),1):
        require(all(left[k]==right[k] for k in ROW_PARITY),'Root-row physical/deduplication parity failed at row'+str(index))
def no_services():
    import psutil
    names={'qdrant.exe','aiperf.exe','gateway.exe','gateway-p.exe','gateway-online-epochs.exe','mock-backend.exe','go.exe','compile.exe','link.exe'}
    conflicts=[p.info for p in psutil.process_iter(['pid','name','create_time']) if (p.info.get('name') or '').lower() in names]
    require(not conflicts,'Concurrent service/build process: '+repr(conflicts))
def execute(expected_sha):
    plan=validate_ready(expected_sha);no_services();previous,scanner,live=modules()
    roots=[Path(x) for x in plan['roots']];ledger=identity(BASE/'load-ledger.jsonl')
    save_new(HERE/'FULLSCOPE-STARTED.json',dict(attempt=1,plan=identity(PLAN),readiness=identity(READY),ledger_before=ledger,pid=os.getpid(),at_utc=datetime.now(timezone.utc).isoformat()))
    OUT.mkdir();FIXTURE.mkdir();stage='fixture_setup';result=dict(passed=False,stage=stage,real_services='NOT_RUN',new_charge_seconds=0,new_reserved_seconds=0)
    validation_begin=time.monotonic()
    actions=[];writer_errors=[];scans=[];trigger=[];thread=None;wave_started=[];mixed_begin=None;deadline=None;last_inventory=None
    try:
        for name in SLOTS:
            with (OUT/name).open('xb') as f:f.flush();os.fsync(f.fileno())
        storage=FIXTURE/'qdrant-storage';shard=storage/'collections/contract2full/0';segments=shard/'segments'
        active=segments/'00000000-0000-0000-0000-000000000001';rotating=segments/'00000000-0000-0000-0000-000000000002'
        for path in (active,rotating,shard/'wal'):path.mkdir(parents=True)
        for path in (active/'trigger.data',active/'obsolete.data',active/'checkpoint.data',rotating/'data.bin'):
            with path.open('xb') as f:f.write(b'F'*4096);f.flush();os.fsync(f.fileno())
        scope=dict(storage_root=str(storage),collection='contract2full',shard='0')
        def writer():
            wave_started.append(time.monotonic())
            def action(name,operation):
                start=time.monotonic()
                try:operation();actions.append(dict(operation=name,success=True,elapsed_seconds=time.monotonic()-start))
                except BaseException as error:
                    actions.append(dict(operation=name,success=False,error=repr(error),winerror=getattr(error,'winerror',None),errno=getattr(error,'errno',None)));raise
            try:
                def put(path,data):
                    from failure_evidence import tree_bytes
                    require(len(data)<=FILE_CAP,'Fixture file cap')
                    require(Path(path).resolve().is_relative_to(FIXTURE.resolve()),'Synthetic writer path outside fixture')
                    require(tree_bytes(FIXTURE)+len(data)<=FIXTURE_CAP,'Synthetic fixture total cap')
                    with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
                action('addition',lambda:put(active/'added.data',b'A'*8192))
                action('deletion',lambda:(active/'obsolete.data').unlink())
                def replace():
                    staged=active/'replacement.staging';put(staged,b'N'*65536)
                    old=scanner.path_witness(active/'checkpoint.data');os.replace(staged,active/'checkpoint.data');new=scanner.path_witness(active/'checkpoint.data')
                    require(old['identity']!=new['identity'] and old['kind']==new['kind']=='file' and not old['reparse'] and not new['reparse'],'Actual same-name file replacement proof')
                    actions.append(dict(operation='replacement_identity',old=old,new=new))
                action('same_name_replacement',replace)
                action('UUID_deleted_rotation',lambda:rotating.rename(rotating.with_name(rotating.name+'.deleted')))
            except BaseException as error:writer_errors.append(repr(error))
        def hook(event,path,facts):
            nonlocal thread
            if event!='after_enumeration' or Path(path)!=active or trigger:return
            require(facts.get('initial_complete') is True and {'trigger.data','obsolete.data','checkpoint.data'}.issubset(facts.get('entries',{})),'Actual complete old enumeration proof missing')
            trigger.append(dict(path=str(path),facts=facts,at_seconds=time.monotonic()-mixed_begin))
            thread=threading.Thread(target=writer,name='one-frozen-writer-wave',daemon=False);thread.start();thread.join(timeout=min(5,max(0,deadline-time.monotonic())))
            require(not thread.is_alive() and not writer_errors,'Single writer failed; no sharing/permission exemption: '+repr(writer_errors))
        def scan(paths,**kwargs):
            kwargs['deadline']=min(kwargs['deadline'],deadline)
            value=scanner.inventory(paths,directory_hook=hook,**kwargs);scans.append(value);return value
        collector=live.LiveInventory(roots,OUT/'history.jsonl',allowed_retry_roots=[storage],active_scope=scope,scan=scan,max_attempts=3,max_elapsed_seconds=45,max_history_bytes=8388608)
        stage='static';result['stage']=stage;end=time.monotonic()+45;start=time.monotonic()
        last_inventory=None;reference=previous.inventory(roots,deadline=end);last_inventory=reference;reference_wall=time.monotonic()-start;complete(reference,roots);check_time(end,'static')
        start=time.monotonic();end=start+45;last_inventory=None;current=scanner.inventory(roots,deadline=end,witness_roots=[storage]);last_inventory=current;current_wall=time.monotonic()-start;complete(current,roots);check_time(end,'static')
        start=time.monotonic();compare(reference,current,roots);comparison_wall=time.monotonic()-start
        start=time.monotonic();slot('static-reference.json',reference);slot('static-v5.json',current);static_persistence_wall=time.monotonic()-start
        result['static']=dict(passed=True,reference_wall_seconds=reference_wall,v5_wall_seconds=current_wall,comparison_wall_seconds=comparison_wall,persistence_wall_seconds=static_persistence_wall,global_parity_keys=list(PARITY),row_parity_keys=list(ROW_PARITY),root_rows=16,single_scan_deadline_seconds=45)
        stage='mixed';result['stage']=stage;mixed_begin=time.monotonic();deadline=mixed_begin+45
        last_inventory=None;final=collector.collect();last_inventory=final;collect_elapsed=time.monotonic()-mixed_begin;complete(final,roots);check_time(deadline,'mixed collect')
        require(len(trigger)==len(wave_started)==1 and not writer_errors and (thread is None or not thread.is_alive()),'Writer wave missing, repeated or unresolved')
        require(len([a for a in actions if 'success' in a])==4 and all(a.get('success',True) for a in actions),'Any writer operation failure stops the chain')
        require(2<=final['retry_attempts']<=3 and len(scans)==final['retry_attempts'] and scans[0]['errors'],'Managed wave must invalidate original scan and lead to a fresh recollection')
        require(all(scans[0][k] is None for k in ('logical_bytes','allocated_bytes','gate_bytes')),'Invalid first scan must retain null complete fields')
        start=time.monotonic();slot('mixed.json',dict(live_final_inventory=final,scan_history=scans,writer_actions=actions,trigger=trigger));live_persist_wall=time.monotonic()-start
        collect_with_persistence_elapsed=time.monotonic()-mixed_begin;check_time(deadline,'mixed collect and snapshot persistence')
        # Production JSONL retains append semantics. The live snapshot predates
        # its own success log/report growth. Preserve it unchanged; compare two
        # new stopped-observer snapshots instead, with no writes between them.
        stage='stopped_fullscope_validation';result['stage']=stage
        history_at_closed_start=identity(OUT/'history.jsonl');start=time.monotonic();end=start+45
        last_inventory=None;closed=scanner.inventory(roots,deadline=end,witness_roots=[storage]);last_inventory=closed;closed_wall=time.monotonic()-start;complete(closed,roots);check_time(end,'closed v5')
        start=time.monotonic();end=start+45;last_inventory=None;count=previous.inventory(roots,deadline=end);last_inventory=count;independent_wall=time.monotonic()-start;complete(count,roots);check_time(end,'independent v3')
        start=time.monotonic();compare(count,closed,roots);closed_comparison_wall=time.monotonic()-start
        require(identity(OUT/'history.jsonl')==history_at_closed_start,'Collector history changed during stopped full-scope comparison')
        start=time.monotonic();slot('closed-v5-fullscope.json',closed);slot('independent-v3-fullscope.json',count);closed_persistence_wall=time.monotonic()-start
        result.update(passed=True,stage='complete',mixed=dict(retry_attempts=final['retry_attempts'],scan_seconds=[x['scan_seconds'] for x in scans],first_error_causes=dict(Counter(e['cause'] for e in scans[0]['errors'])),fresh_full_complete=True,writer_wave_count=1,writer_retry=False,writer_actions=actions,collect_elapsed_seconds=collect_elapsed,collect_with_snapshot_persistence_elapsed_seconds=collect_with_persistence_elapsed,collect_common_deadline_seconds=45,collector_internal_elapsed_seconds=final['retry_elapsed_seconds'],writer_to_collect_return_seconds=mixed_begin+collect_elapsed-wave_started[0],live_result_persistence_seconds=live_persist_wall),stopped_validation=dict(v5_closed_elapsed_seconds=closed_wall,independent_v3_recount_elapsed_seconds=independent_wall,comparison_elapsed_seconds=closed_comparison_wall,persistence_wall_seconds=closed_persistence_wall,full_original_scope_parity=True,global_parity_keys=list(PARITY),row_parity_keys=list(ROW_PARITY),root_rows=16,history_identity_unchanged=history_at_closed_start,live_and_closed_are_distinct_times=True,no_growth_subtraction=True),ledger_before=ledger,overall_validation_elapsed_seconds=time.monotonic()-validation_begin)
        require(identity(BASE/'load-ledger.jsonl')==ledger,'Ledger changed during uncharged offline stage')
        slot('result.json',result)
        print(json.dumps(dict(passed=True,static=result['static'],mixed=result['mixed'],result=identity(OUT/'result.json'))))
        return 0
    except BaseException as error:
        # Evidence precedes any reason/shape assertion; it shares the current
        # suite's 64MiB delivery budget rather than bypassing the 8MiB history.
        from failure_evidence import capture_failure,EvidencePersistenceError
        try:
            proof=capture_failure(error,OUT/'failed-evidence',budget_root=HERE,
                returned_snapshot=last_inventory,context=dict(stage=stage,scan_history=scans,writer_actions=actions))
            result['failure_evidence']=proof
        except EvidencePersistenceError as persistence_error:
            result['failure_evidence_write_failed']=repr(persistence_error)
            result['fatal_evidence_failure']=True
        result.update(passed=False,stage=stage,failure=repr(error),traceback=traceback.format_exc(),writer_actions=actions,writer_errors=writer_errors,trigger=trigger,scans=scans,ledger_before=ledger,ledger_after=identity(BASE/'load-ledger.jsonl'),chain_stopped_before_archival=True)
        if hasattr(error,'last_snapshot'):result['collector_failure']=dict(reason=error.reason,attempts=error.attempts,high_water=error.high_water,last_snapshot=error.last_snapshot)
        if thread is not None and thread.is_alive():thread.join(timeout=max(0,(deadline or time.monotonic())-time.monotonic()))
        result['writer_still_alive']=bool(thread and thread.is_alive())
        if mixed_begin is not None:result['mixed_total_wall_seconds']=time.monotonic()-mixed_begin
        try:
            slot('result.json',result)
        except BaseException as persistence_error:
            result=compact_write_failure(result,persistence_error)
        print(json.dumps(dict(passed=False,stage=stage,failure=result['failure'],result=identity(OUT/'result.json'))))
        return 2


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('prepare','execute'));parser.add_argument('--readiness-sha256');args=parser.parse_args()
    if args.action=='prepare':prepare()
    else:raise SystemExit(execute(args.readiness_sha256))
