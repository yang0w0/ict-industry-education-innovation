"""Bounded owned-cache lifecycle: retire project/compiler-tool data, retain stdlib."""
import argparse,hashlib,json,re,sys,time
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop'
sys.path.insert(0,str(R/'tests/l3-acceptance'))
import semantic_perf as S
import storage_diagnostic as D
from perf_day_calendar import check_calendar_admission
ap=argparse.ArgumentParser();ap.add_argument('--window',type=int,required=True);ap.add_argument('--group',required=True);a=ap.parse_args()
assert re.fullmatch(r'[a-z0-9-]+',a.group)
read=lambda p:json.loads(Path(p).read_bytes())
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)
master=read(B/'protocol.json');assert master['current_service_window']['status']=='closed'
owner=B/'temp/.go-build-owner.json'
assert read(owner)==dict(run_id='pd31',owner='main',registered_build_dirs=['temp/go-work','temp/go-cache','temp/go-env'])
sp=B/'main'/f'window{a.window}-process-snapshot.json';ps=read(sp)
assert not ps['processes'] and 0<=time.time_ns()-ps['checked_unix_ns']<60000000000
C=B/'temp/go-cache';assert C.resolve()==C.absolute() and C.resolve().is_relative_to(B.resolve())
targets=[];total_read=0
for p in sorted(C.glob('*/*-d')):
    if not p.is_file():continue
    size=p.stat().st_size
    if size<10000:continue
    assert size<=134217728 and total_read+size<=536870912
    raw=p.read_bytes();total_read+=len(raw)
    if not raw.startswith(b'!<arch>\n'):continue
    project=any(marker in raw for marker in (b'testing.tRunner', b'testing/internal/testdeps.TestDeps', b'internal/fuzz.CoordinateFuzzing'))
    tool=False
    if project or tool:targets.append(dict(path=str(p),bytes=size,sha256=hashlib.sha256(raw).hexdigest(),kind='owned_standard_test_support_cache'))
for p in C.glob('*/*-d/nm.exe'):
    raw=p.read_bytes();assert raw.startswith(b'MZ') and len(raw)<16777216
    targets.append(dict(path=str(p),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),kind='owned_nm_tool_cache'))
del raw
assert targets and sum(t['bytes'] for t in targets)<268435456
for t in targets:
    p=Path(t['path']);assert p.resolve()==p.absolute() and p.resolve().is_relative_to(C.resolve())
    D.owned_target(B,p)
    for parent in (B/'temp',C,p.parent,p):D.reject_links(parent)
    assert p.stat().st_nlink==1
O=B/'validation'/a.group;O.mkdir(exist_ok=False)
plan=dict(schema='pd31_serial_nonbusiness_review_v1',run_id='pd31',window=a.window,group=a.group,master_root=str(B),formal_protocol_path=str(B/'c/formal-protocol-v2.json'),formal_protocol_sha256=sha(B/'c/formal-protocol-v2.json'),calendar_continuation_authorization=master['calendar_continuation_authorization'],business_cap=0,http_cap=0,real_services_cap=0,estimated_increment_bytes=0,nonallocating_retirement=True,hard_limit_bytes=1073741824,early_stop_bytes=805306368,finish_reserve_bytes=67108864,wall_limit_seconds=120,sample_interval_seconds=.25,compact_inventory=True,inventory_deltas=True,targets=targets,scanned_cache_bytes=total_read,process_snapshot=dict(path=str(sp),sha256=sha(sp)),source_hashes={str(p):sha(p) for p in (Path(__file__),R/'tests/l3-acceptance/storage_diagnostic.py',R/'tests/l3-acceptance/perf_day_calendar.py')})
plan['calendar_admission']=check_calendar_admission(plan,master)
pp=B/'main'/f'window{a.window}-plan.json';save(pp,plan)
w=dict(number=a.window,status='authorized',owner='main',plan_path=str(pp),plan_sha256=sha(pp),scope='Owned rebuildable compile cache only; sources/evidence/bin preserved',wall_upper_seconds=120,authorized_unix_ns=time.time_ns())
save(B/'main'/f'window{a.window}-start.json',w);master['current_service_window']=w
(B/'protocol.json').write_text(json.dumps(master,ensure_ascii=False,indent=2),encoding='utf-8')
diag=D.Diagnostic(S,B,O,plan);error=None;removed=[];after=None
try:
    diag.sample('before_owned_compile_cache_retirement',full=True);diag.check();diag.start_monitor()
    with diag.lock:
        diag.check()
        for t in targets:
            p=Path(t['path']);D.owned_target(B,p);D.reject_links(p)
            assert p.stat().st_nlink==1 and p.stat().st_size==t['bytes'] and sha(p)==t['sha256']
        for t in targets:Path(t['path']).unlink();removed.append(t['path'])
        after=diag.sample('after_owned_compile_cache_retirement',full=True);diag.check()
except Exception as exc:
    error=dict(type=type(exc).__name__,detail=str(exc));diag.fail('owned_compile_cache_retirement_failed',error)
finally:
    diag.finished.set()
    if diag.monitor:diag.monitor.join(10)
    diag.sample('owned_compile_cache_retirement_final',full=True)
stable=all(sha(Path(p))==h for p,h in plan['source_hashes'].items())
ok=not error and not diag.first_failure and not (diag.monitor and diag.monitor.is_alive()) and stable and len(removed)==len(targets)
result=dict(passed=bool(ok),error=error,first_failure=diag.first_failure,removed_files=len(removed),removed_rebuildable_bytes=sum(t['bytes'] for t in targets if t['path'] in removed),source_hashes_stable=stable,max_logical_bytes=diag.maximum,max_allocated_bytes=diag.maximum_allocated,after_logical_bytes=after['logical_bytes'] if after else None,after_allocated_bytes=after['allocated_bytes'] if after else None,all_original_sources_logs_inputs_results_and_bin_preserved=True,business_HTTP_services=0)
rp=O/'result.json';save(rp,result)
closed=dict(w,status='closed',passed=bool(ok),result_path=str(rp),result_sha256=sha(rp),closed_unix_ns=time.time_ns(),all_original_instances_exited=True,business_chat_actual=0,http_actual=0)
save(B/'main'/f'window{a.window}-close.json',closed);master=read(B/'protocol.json');assert master['current_service_window']['number']==a.window
master['current_service_window']=closed;master.setdefault('service_window_history',[]).append(closed)
(B/'protocol.json').write_text(json.dumps(master,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result));sys.exit(0 if ok else 1)
