"""Retire only symbol-verified compiled project tests under the owned Go cache."""
import hashlib,json,time,sys
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop'
sys.path.insert(0,str(R/'tests/l3-acceptance'))
import semantic_perf as S
import storage_diagnostic as D
from perf_day_calendar import check_calendar_admission
read=lambda p:json.loads(Path(p).read_bytes())
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)
master=read(B/'protocol.json');assert master['current_service_window']['status']=='closed'
owner=B/'temp/.go-build-owner.json'
assert read(owner)==dict(run_id='pd31',owner='main',registered_build_dirs=['temp/go-work','temp/go-cache','temp/go-env'])
snapshot=B/'main/window125-process-snapshot.json';ps=read(snapshot)
assert not ps['processes'] and 0<=time.time_ns()-ps['checked_unix_ns']<60000000000
ip=B/'main/project-test-cache-inventory-v1.json';inventory=read(ip)
targets=inventory['selected'];assert len(targets)==13 and sum(t['bytes'] for t in targets)==46685032
cache=B/'temp/go-cache';assert cache.resolve()==cache.absolute() and cache.resolve().is_relative_to(B.resolve())
for t in targets:
    p=Path(t['path']);assert p.resolve().is_relative_to(cache.resolve()) and p.resolve()==p.absolute()
    D.owned_target(B,p)
    for parent in (B/'temp',cache,p.parent,p):D.reject_links(parent)
    st=p.stat();assert st.st_nlink==1 and st.st_size==t['bytes']
    raw=p.read_bytes();assert raw.startswith(b'!<arch>\n') and b'maas-smart-gateway/' in raw and hashlib.sha256(raw).hexdigest()==t['sha256']
    assert t['test_symbols']>0 and all('.Test' in s for s in t['examples'])
del raw
O=B/'validation/project-test-cache-retirement-2';O.mkdir(exist_ok=False)
plan=dict(schema='pd31_serial_nonbusiness_review_v1',run_id='pd31',window=125,group=O.name,master_root=str(B),
    formal_protocol_path=str(B/'c/formal-protocol-v2.json'),formal_protocol_sha256=sha(B/'c/formal-protocol-v2.json'),
    calendar_continuation_authorization=master['calendar_continuation_authorization'],business_cap=0,http_cap=0,real_services_cap=0,
    estimated_increment_bytes=0,nonallocating_retirement=True,hard_limit_bytes=1073741824,early_stop_bytes=805306368,
    finish_reserve_bytes=67108864,wall_limit_seconds=120,sample_interval_seconds=.25,compact_inventory=True,inventory_deltas=True,
    targets=targets,process_snapshot=dict(path=str(snapshot),sha256=sha(snapshot)),only_rebuildable_compiled_test_cache=True,
    source_hashes={str(p):sha(p) for p in (Path(__file__),ip,R/'tests/l3-acceptance/storage_diagnostic.py',R/'tests/l3-acceptance/perf_day_calendar.py')})
plan['calendar_admission']=check_calendar_admission(plan,master)
pp=B/'main/window125-plan.json';save(pp,plan)
w=dict(number=125,status='authorized',owner='main',plan_path=str(pp),plan_sha256=sha(pp),scope='Owned rebuildable test archives only; evidence, source, production binaries unchanged',wall_upper_seconds=120,authorized_unix_ns=time.time_ns())
save(B/'main/window125-start.json',w);master['current_service_window']=w
(B/'protocol.json').write_text(json.dumps(master,ensure_ascii=False,indent=2),encoding='utf-8')
diag=D.Diagnostic(S,B,O,plan);error=None;removed=[];before=None;after=None
try:
    before=diag.sample('before_test_cache_retirement',full=True);diag.check();diag.start_monitor()
    with diag.lock:
        diag.check()
        for t in targets:
            p=Path(t['path']);D.owned_target(B,p);D.reject_links(p)
            st=p.stat();assert st.st_nlink==1 and st.st_size==t['bytes'] and sha(p)==t['sha256']
        for t in targets:
            p=Path(t['path']);p.unlink();removed.append(str(p))
        after=diag.sample('after_test_cache_retirement',full=True);diag.check()
except Exception as exc:
    error=dict(type=type(exc).__name__,detail=str(exc));diag.fail('owned_test_cache_retirement_failed',error)
finally:
    diag.finished.set()
    if diag.monitor:diag.monitor.join(10)
    diag.sample('test_cache_retirement_final',full=True)
stable=all(sha(Path(p))==h for p,h in plan['source_hashes'].items())
ok=not error and not diag.first_failure and not (diag.monitor and diag.monitor.is_alive()) and stable and len(removed)==13
result=dict(passed=bool(ok),error=error,first_failure=diag.first_failure,removed=removed,removed_rebuildable_bytes=sum(t['bytes'] for t in targets if t['path'] in removed),source_hashes_stable=stable,monitor_joined=not(diag.monitor and diag.monitor.is_alive()),max_logical_bytes=diag.maximum,max_allocated_bytes=diag.maximum_allocated,after_logical_bytes=after['logical_bytes'] if after else None,after_allocated_bytes=after['allocated_bytes'] if after else None,all_original_logs_inputs_results_source_and_bin_preserved=True,business_HTTP_services=0)
rp=O/'result.json';save(rp,result)
closed=dict(w,status='closed',passed=bool(ok),result_path=str(rp),result_sha256=sha(rp),closed_unix_ns=time.time_ns(),all_original_instances_exited=True,business_chat_actual=0,http_actual=0)
save(B/'main/window125-close.json',closed)
master=read(B/'protocol.json');assert master['current_service_window']['number']==125
master['current_service_window']=closed;master.setdefault('service_window_history',[]).append(closed)
(B/'protocol.json').write_text(json.dumps(master,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result));sys.exit(0 if ok else 1)
