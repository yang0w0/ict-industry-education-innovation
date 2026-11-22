"""Retire two verified obsolete project cache archives; retain all evidence/binaries."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
B=Path(__file__).resolve().parents[1]
R=B.parent/'ict-industry-education-innovation-develop'
sys.path.insert(0,str(R/'tests/l3-acceptance'))
import semantic_perf as S
import storage_diagnostic as D
from perf_day_calendar import check_calendar_admission
read=lambda p:json.loads(Path(p).read_bytes())
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2)
master=read(B/'protocol.json')
assert master['current_service_window']['status']=='closed'
owner=B/'temp/.go-build-owner.json'
assert read(owner)==dict(run_id='pd31',owner='main',registered_build_dirs=['temp/go-work','temp/go-cache','temp/go-env'])
snapshot=read(B/'main/cache-retirement-process-snapshot-v2.json')
assert not snapshot['processes'] and 0<=time.time_ns()-snapshot['checked_unix_ns']<60000000000
cache=B/'temp/go-cache'
assert cache.resolve().is_relative_to(B.resolve()) and cache.resolve()==cache.absolute()
targets=[(cache/'10/10b1d86dfa8543ae90402e9ba51ec8cce359c599887b489cdf5cb7696dd28aa0-d',10787760),
         (cache/'c9/c90e22ff8d3a5c5885bd86f18215860a4f285c1bf675abbded44c031eecd64a1-d',10760476)]
identities=[]
for p,size in targets:
    D.owned_target(B,p)
    for parent in (B/'temp',cache,p.parent,p):D.reject_links(parent)
    st=p.stat();assert p.is_file() and st.st_nlink==1 and st.st_size==size
    raw=p.read_bytes()
    assert raw.startswith(b'!<arch>\n') and b'maas-smart-gateway/internal/cache' in raw
    assert b'SuppressAmbiguousWriteback' not in raw and b'ambiguous_writeback_suppressed' not in raw
    identities.append(dict(path=str(p),bytes=size,sha256=hashlib.sha256(raw).hexdigest(),inode=st.st_ino,device=st.st_dev,nlink=st.st_nlink))
del raw
O=B/'validation/obsolete-cache-package-retirement-1';O.mkdir(exist_ok=False)
plan=dict(schema='pd31_serial_nonbusiness_review_v1',run_id='pd31',window=123,group=O.name,master_root=str(B),
    formal_protocol_path=str(B/'c/formal-protocol-v2.json'),formal_protocol_sha256=sha(B/'c/formal-protocol-v2.json'),
    calendar_continuation_authorization=master['calendar_continuation_authorization'],business_cap=0,http_cap=0,real_services_cap=0,
    estimated_increment_bytes=0,nonallocating_retirement=True,retired_cache_bytes=sum(x['bytes'] for x in identities),
    hard_limit_bytes=1073741824,early_stop_bytes=805306368,finish_reserve_bytes=67108864,wall_limit_seconds=120,
    sample_interval_seconds=.25,compact_inventory=True,inventory_deltas=True,targets=identities,
    no_result_original_binary_or_input_targeted=True,owner_sha256=sha(owner),
    source_hashes={str(p):sha(p) for p in (Path(__file__),R/'tests/l3-acceptance/storage_diagnostic.py',R/'tests/l3-acceptance/perf_day_calendar.py')})
plan['calendar_admission']=check_calendar_admission(plan,master)
pp=B/'main/window123-plan.json';save(pp,plan)
w=dict(number=123,status='authorized',owner='main',plan_path=str(pp),plan_sha256=sha(pp),scope='Only two obsolete owned Go cache archives, no evidence/binary cleanup; zero business/services',wall_upper_seconds=120,authorized_unix_ns=time.time_ns())
save(B/'main/window123-start.json',w);master['current_service_window']=w
(B/'protocol.json').write_text(json.dumps(master,ensure_ascii=False,indent=2),encoding='utf-8')
diag=D.Diagnostic(S,B,O,plan);error=None;removed=[]
try:
    before=diag.sample('before_nonallocating_retirement',full=True);diag.check();diag.start_monitor()
    with diag.lock:
        diag.check()
        for (p,_),identity in zip(targets,identities):
            D.owned_target(B,p);D.reject_links(p)
            st=p.stat()
            assert (st.st_ino,st.st_dev,st.st_nlink,st.st_size)==(identity['inode'],identity['device'],1,identity['bytes'])
            assert sha(p)==identity['sha256']
        for p,_ in targets:
            p.unlink();removed.append(str(p))
        after=diag.sample('after_nonallocating_retirement',full=True);diag.check()
except BaseException as exc:
    error=repr(exc)
finally:
    diag.stop_monitor()
stable=all(sha(p)==h for p,h in plan['source_hashes'].items())
result=dict(passed=error is None and len(removed)==2 and stable,first_failure=error,retired=identities,removed=removed,
    original_evidence_inputs_and_bin_preserved=True,source_hashes_stable=stable,processes=[],
    max_logical_bytes=diag.maximum,max_allocated_bytes=diag.maximum_allocated,
    final_logical_bytes=after['logical_bytes'] if error is None else None,final_allocated_bytes=after['allocated_bytes'] if error is None else None)
rp=O/'result.json';save(rp,result)
closed=dict(w,status='closed',closed_unix_ns=time.time_ns(),result_path=str(rp),result_sha256=sha(rp),passed=result['passed'],all_original_instances_exited=True,business_chat_actual=0,http_actual=0)
save(B/'main/window123-close.json',closed)
master=read(B/'protocol.json');assert master['current_service_window']['number']==123
master['current_service_window']=closed;master.setdefault('service_window_history',[]).append(closed)
(B/'protocol.json').write_text(json.dumps(master,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result))
sys.exit(0 if result['passed'] else 1)
