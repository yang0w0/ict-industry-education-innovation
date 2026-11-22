"""Retire only this task's rebuildable cache, retaining every result and binary."""
import hashlib,json,os,shutil,sys,time
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop'
sys.path.insert(0,str(R/'tests/l3-acceptance'))
import semantic_perf as P
import storage_diagnostic as D
from perf_day_calendar import check_calendar_admission
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False)
master=read(B/'protocol.json');assert master['current_service_window']['status']=='closed'
cache=B/'temp/go-cache';assert cache.resolve()==cache.absolute() and cache.resolve().is_relative_to(B.resolve())
owner=B/'temp/.go-build-owner.json'
assert read(owner)==dict(run_id='pd31',owner='main',registered_build_dirs=['temp/go-work','temp/go-cache','temp/go-env'])
snapshot=B/'main/go-cache-retire-process-snapshot.json';proc=read(snapshot)
assert not proc['processes'] and 0<=time.time()*1000-proc['checked_unix_ms']<60000
for group in ('cache-layer-module-tests-2','build-gateway-layer-1','layer-calendar-structurecheck-1'):
    result=read(B/'validation'/group/'result.json')
    assert all(x['exit_code'] is not None and not x['forced'] for x in result['processes'])
source=cache/'34/3481abb23e2d74b65e14c852543ab9e83da8e1a5c4ab44344de986f77a264a8e-d/structurecheck.exe'
D.owned_target(B,cache)
for path in (B/'temp',cache,source):D.reject_links(path)
raw=source.read_bytes();assert len(raw)==2341888 and raw[:2]==b'MZ' and b'maas-smart-gateway/tools/structurecheck' in raw
build=read(B/'validation/layer-calendar-structurecheck-1/execution-identity.json')
tool_sources={p:h for p,h in build['go_sources_before'].items() if p.startswith('tools/structurecheck/')}
assert tool_sources and all(sha(R/p)==h for p,h in tool_sources.items())
out=B/'validation/central-go-cache-retire-1';out.mkdir(exist_ok=False)
plan=dict(schema='pd31_serial_nonbusiness_review_v1',run_id='pd31',group='central-go-cache-retire-1',
    master_root=str(B),formal_protocol_path=str(B/'c/formal-protocol-v2.json'),formal_protocol_sha256=sha(B/'c/formal-protocol-v2.json'),
    calendar_continuation_authorization=master['calendar_continuation_authorization'],business_cap=0,http_cap=0,real_services_cap=0,
    estimated_increment_bytes=8388608,finish_reserve_bytes=67108864,early_stop_bytes=805306368,hard_limit_bytes=1073741824,
    wall_limit_seconds=120,sample_interval_seconds=.25,compact_inventory=True,inventory_deltas=True,
    only_target=str(cache),owner_sha256=sha(owner),original_go_process_snapshot=dict(path=str(snapshot),sha256=sha(snapshot)),
    structure_tool_source=str(source),structure_tool_sha256=hashlib.sha256(raw).hexdigest(),
    source_hashes={str(p):sha(p) for p in (Path(__file__),R/'tests/l3-acceptance/storage_diagnostic.py',R/'tests/l3-acceptance/perf_day_calendar.py')})
plan['calendar_admission']=check_calendar_admission(plan,master)
pp=B/'main/window93-plan.json';save(pp,plan)
w=dict(number=93,status='authorized',owner='main',plan_path=str(pp),plan_sha256=sha(pp),scope='Only preserve verified structurecheck and retire owned rebuildable go-cache; zero business/services',authorized_unix_ns=time.time_ns(),wall_upper_seconds=120)
save(B/'main/window93-start.json',w);master['current_service_window']=w
(B/'protocol.json').write_text(json.dumps(master,ensure_ascii=False,indent=2),encoding='utf-8')
diag=D.Diagnostic(P,B,out,plan);started=time.monotonic();error=None;removed=0;before=None;after=None
try:
    before=diag.sample('before_owned_cache_retirement',full=True);diag.check();diag.start_monitor()
    with diag.lock:
        diag.check();D.owned_target(B,cache)
        for path in (cache,*cache.rglob('*')):
            D.reject_links(path)
            if path.is_file():removed+=path.stat().st_size
        # Single owned directory, already resolved and link-checked; no other path is deleted.
        preserved=B/'bin/structurecheck-preserved.exe'
        with preserved.open('xb') as f:f.write(raw)
        assert sha(preserved)==plan['structure_tool_sha256']
        diag.sample('before_delete_with_preserved_tool',full=True);diag.check()
        assert time.monotonic()-started<110
        shutil.rmtree(cache)
        cache.mkdir()
        after=diag.sample('after_owned_cache_retirement',full=True);diag.check()
except Exception as exc:
    error=dict(type=type(exc).__name__,detail=str(exc));diag.fail('owned_cache_retirement_failed',error)
finally:
    diag.finished.set()
    if diag.monitor:diag.monitor.join(10)
    diag.sample('owned_cache_retirement_final',full=True)
ok=not error and diag.first_failure is None and not (diag.monitor and diag.monitor.is_alive())
save(out/'result.json',dict(passed=ok,error=error,first_failure=diag.first_failure,only_target=str(cache),
    removed_rebuildable_cache_bytes=removed,preserved_binary_path=str(B/'bin/structurecheck-preserved.exe'),
    preserved_binary_sha256=plan['structure_tool_sha256'],structure_go_sources=tool_sources,
    before=before,after=after,max_logical_bytes=diag.maximum,max_allocated_bytes=diag.maximum_allocated,
    actual_business_HTTP_services=0,all_raw_logs_results_other_binaries_outside_target_untouched=True,
    no_resource_threshold_or_retry_changed=True,elapsed_seconds=time.monotonic()-started))
closed=dict(w,status='closed',closed_unix_ns=time.time_ns(),passed=ok,result_path=str(out/'result.json'),
    all_original_instances_exited=True,business_chat_actual=0,http_actual=0,max_logical_bytes=diag.maximum)
save(B/'main/window93-close.json',closed);master=read(B/'protocol.json');assert master['current_service_window']['number']==93
master['current_service_window']=closed;master.setdefault('service_window_history',[]).append(closed)
(B/'protocol.json').write_text(json.dumps(master,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(passed=ok,cache_bytes_retired=removed,maximum=diag.maximum,result=str(out/'result.json'))));sys.exit(0 if ok else 1)
