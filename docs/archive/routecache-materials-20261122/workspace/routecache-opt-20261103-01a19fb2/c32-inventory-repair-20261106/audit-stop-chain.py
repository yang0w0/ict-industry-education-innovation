"""Read-only failed-window audit; writes only a new audit receipt."""
from pathlib import Path
from datetime import datetime, timezone
import ast, hashlib, importlib.util, json, os, psutil

BASE=Path(__file__).resolve().parent.parent
HERE=Path(__file__).resolve().parent
OLD=BASE/'c32-online-epochs-memory-resume-20261106'
ARM=BASE/'ep32/a01'
WINDOW=ARM/'batches/c032-gateway'
NATIVE=ARM/'c032/nt'
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def identity(p):
    p=Path(p)
    with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=h)
def code(path,names):
    p=BASE/path;source=p.read_text(encoding='utf-8');tree=ast.parse(source)
    symbols=[dict(name=n.name,line=n.lineno,source_sha256=hashlib.sha256(ast.get_source_segment(source,n).encode()).hexdigest()) for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]
    return dict(file=identity(p),symbols=symbols)
def main():
    source_files=[('c32-online-epochs-memory-resume-20261106/control.py',{'frozen_runner','main'}),('c32-online-epochs-shortpath-20261106/runner/run.py',{'run','arm_admission','close_group','verify'}),('c32-toolchain-fixed-20261106/runner-src/run.py',{'retained','local_runner','collectors'}),('dg22-parser-pair-20261105/runner-v3/run.py',{'priority_local_runner','complete_inventory_roots'}),('matrix_timed_controller_v4.py',{'local_runner','runner_source'}),('acquire_timeout_diagnostic_runner_v4.py',{'collect_live_resources','live_collectors'}),('dg22-parser-pair-20261105/prepare/priority-inventory.py',{'bind_live_inventory','make_inventory','_source'}),('live_inventory_retry_v2.py',{'LiveInventory','collect','_retryable','_witnesses'}),('storage_inventory.py',{'inventory','allocated_file_bytes'}),('c32-toolchain-fixed-20261106/runner-src/lifecycle.py',{'quiescence','finish'}),('admission.py',{'check'})]
    sources=[code(p,names) for p,names in source_files]
    p=BASE/'dg22-parser-pair-20261105/prepare/priority-inventory.py';spec=importlib.util.spec_from_file_location('_audit_priority_source_only',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    priority=m.source_binding()
    window=read(WINDOW/'window.json');failure=read(WINDOW/'live-inventory-failure.json');audit=read(OLD/'audit-failed-A1.json');reservation=read(OLD/'group-reservation.json')
    assert window['state']=='failed' and failure['attempts']==1 and len(failure['last_snapshot']['errors'])==35
    assert audit['records']['performance_metrics_not_calculated'] and len(audit['records']['stream_integrity_errors'])==3
    status=[read(p) for p in (WINDOW/'artifacts/native-record-end-v1').glob('*.status.json')]
    assert len(status)==2 and all(not x['closed'] and not x['accepted'] for x in status)
    role=read(NATIVE/'role-closed.json');assert role['closed'] and not role['surviving_owned_pids'] and len(role['processes'])==6
    lifecycle=[json.loads(x) for x in (NATIVE/'lifecycle.jsonl').read_text().splitlines() if x.strip()]
    exits=[x for x in lifecycle if x.get('event')=='PROCESS_STOPPED']
    assert len(exits)==6 and all(not x['forced'] and not x['surviving_owned_pids'] and not x['unknown_owned_pids'] for x in exits)
    quiescence=[]
    for name in ('backend-quiescence.json','dual-backend-quiescence.json'):
        j=read(WINDOW/name);assert j['passed'] and j['before_Mock_stop'] and all(v['inflight']==v['waiting']==0 for v in j['last_observed_status'].values())
        quiescence.append(dict(file=identity(WINDOW/name),passed=True,nodes={k:{f:v[f] for f in ('inflight','waiting','completed','failed','rejected')} for k,v in j['last_observed_status'].items()}))
    pids=[]
    for row in audit['cleanup']['processes']:
        alive=False;current=None
        try:
            process=psutil.Process(row['pid']);current=process.create_time();alive=process.is_running() and abs(current-row['create_time'])<.001
        except psutil.NoSuchProcess:pass
        assert not alive;pids.append(dict(pid=row['pid'],create_time=row['create_time'],original_alive=False,current_create_time=current))
    ledger=[json.loads(x) for x in (BASE/'load-ledger.jsonl').read_text().splitlines() if x.strip()]
    charged=sum(x.get('inherited_charged_seconds',0)+x.get('charged_seconds',0) for x in ledger)
    assert charged==64412 and reservation['charged_seconds_from_this_group']==1300 and reservation['remaining_reserved_seconds']==0 and reservation['unspent_reservation_released_seconds']==3900
    roots=read(BASE/'c32-online-epochs-shortpath-20261106/runner/plan.json')['roots'];assert len(roots)==len(set(roots))==14
    out=dict(passed=True,at_utc=datetime.now(timezone.utc).isoformat(),action='Read-only source/old stop-chain audit and diagnostic design; no service/load/reservation/charge/full inventory/raw repair.',old_evidence=[identity(OLD/p) for p in ('RESULT.md','partial-A1-analysis.json','partial-analysis-provenance.json','audit-failed-A1.json')])
    out['old_failure']=dict(window=identity(WINDOW/'window.json'),terminal_inventory=identity(WINDOW/'live-inventory-failure.json'),effective_supervisor=identity(ARM/'effective-supervisor.json'),error_count=35,complete_inventory_bytes_unknown=True,partial_not_completed_to_600_seconds=True)
    out['stopping']=dict(native_window_state=window['state'],owned_children_still_alive=window['owned_children_still_alive'],role_close=identity(NATIVE/'role-closed.json'),role_semantic_drained=role['semantic_drained'],six_lifecycle_stops=[{k:x[k] for k in ('name','pid','create_time','forced','exit_code','ctrl_break_helper_exit','semantic_drained')} for x in exits],dual_mock_quiescence=quiescence,export_stream_integrity_failures=audit['records']['stream_integrity_errors'],observer_finalization=[{k:j[k] for k in ('pid','create_time','closed','accepted','records_seen','records_written')} for j in status],exact_pids_rechecked=pids,exact_pids_rechecked_count=len(pids))
    out['budget']=dict(ledger=identity(BASE/'load-ledger.jsonl'),charged_seconds=64412,old_failed_A1_charge_preserved_seconds=1300,old_group_released_unspent_seconds=3900,current_group_remaining_seconds=0,no_refund=True,protected_seconds=14640,C64_reserved_seconds=1000,unreserved_seconds=6348,proposed_diagnostic_reservation_seconds=250,proposed_diagnostic_charge_seconds=250,charged_if_diagnostic_activated=64662,unreserved_after_diagnostic=6098,formal_group_reservation_seconds=5200,formal_full_charge_total_if_later_activated=69862,unreserved_after_diagnostic_and_full_formal_charge=898)
    out['original_call_chain']=sources;out['original_priority_binding']=priority
    out['root_inventory']=dict(original_frozen_unique_roots=roots,unique_root_count=14,raw_previous_inventory_rows=16,zero_unique_alias_rows=2,exclusions=['venv','tiktoken-cache','uv-cache'],physical_file_id_dedupe=True,measure='max(logical_bytes,allocated_bytes)',errors_are_not_complete=True,new_diagnostic_owner_under_original_counted_root=str(BASE/'ir32/d01'),root_expansion_required=False)
    out['original_gates']=dict(aggregate_early_bytes=24*1024**3,aggregate_hard_bytes=32*1024**3,arm_early_bytes=768*1024**2,arm_hard_bytes=1024**3,host_memory_floor_bytes=7*1024**3,next_action_memory_reserve_bytes=512*1024**2,prestart_memory_floor_bytes=8*1024**3,stable_memory_required_bytes=int(13.5*1024**3),stable_memory_seconds=30,native_start_memory_required_bytes=12*1024**3,disk_floor_bytes=32*1024**3,formal_four_arm_forecast_bytes=2924431086,formal_active_bounds_bytes=[602694885,734273849,734273849,602694885],formal_report_budget_bytes=192*1024**2,formal_group_seconds=5200)
    out['unproven_cause']='Files vanished between enumeration and stat. Active compaction/rotation is inference only; no OS deletion trace establishes the exact actor.'
    with (HERE/'audit-stop-chain.json').open('x',encoding='utf-8') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
    print(json.dumps(dict(passed=True,sources=len(sources),exact_pids=len(pids),priority=priority,ledger=out['budget']['ledger'])))
if __name__=='__main__':main()
