"""Register, execute and close one bounded non-business review command."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

BASE=Path(__file__).resolve().parents[1]
REPO=BASE.parent/'ict-industry-education-innovation-develop'
def read(p): return json.loads(Path(p).read_bytes())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    with Path(p).open('x',encoding='utf-8') as f: json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False)
ap=argparse.ArgumentParser()
ap.add_argument('--number',type=int,required=True)
ap.add_argument('--group',required=True)
ap.add_argument('--estimate-mib',type=int,required=True)
ap.add_argument('--wall-seconds',type=int,required=True)
ap.add_argument('command',nargs=argparse.REMAINDER)
a=ap.parse_args()
cmd=a.command[1:] if a.command[:1]==['--'] else a.command
assert cmd and 0<a.estimate_mib<=512 and 30<=a.wall_seconds<=600
master=read(BASE/'protocol.json')
assert master['current_service_window']['status']=='closed'
paths=[Path(__file__),BASE/'main/go_window.py']
paths.append(REPO/'tests/l3-acceptance/perf_day_calendar.py')
paths += [Path(p) for p in cmd if p.endswith('.py') and Path(p).is_file()]
plan=dict(schema='pd31_serial_synthetic_observer_test_v1',window=a.number,group=a.group,command=cmd,
    source_hashes={str(p):sha(p) for p in paths},business_cap=0,http_cap=11,real_services_cap=0,synthetic_backend_http_cap=11,synthetic_server_instances_cap=8,
    estimated_increment_bytes=a.estimate_mib*1048576,finish_reserve_bytes=67108864,
    early_stop_bytes=805306368,hard_limit_bytes=1073741824,wall_limit_seconds=a.wall_seconds)
sys.path.insert(0,str(REPO/'tests/l3-acceptance'))
from perf_day_calendar import check_calendar_admission
plan['master_root']=str(BASE)
plan['formal_protocol_path']=str(BASE/'c/formal-protocol-v2.json')
plan['formal_protocol_sha256']=sha(BASE/'c/formal-protocol-v2.json')
if master.get('calendar_continuation_authorization'):
    plan['calendar_continuation_authorization']=master['calendar_continuation_authorization']
assert plan.get('calendar_continuation_authorization') == master['calendar_continuation_authorization']
ref=master['calendar_continuation_authorization'];assert sha(ref['path'])==ref['sha256']=='b05d8bd021cb23f688db210c2c3be72acf5095feca50b362c4cb1109a43269bd'
plan['calendar_scope']='Explicit necessary local synthetic observer unit fixtures under continuing user authorization; no formal admission or ordinary entry; not mislabeled zero HTTP audit'
plan['source_hashes'][ref['path']]=ref['sha256']
for name in ('perf_day_sources.py','test_perf_day_sources.py','test_perf_day_upstream_phases.py','perf_day_native.py','test_perf_day_native.py','test_perf_day_guarded_pool.py'):
 p=REPO/'tests/l3-acceptance'/name;plan['source_hashes'][str(p)]=sha(p)
pp=BASE/'main'/f'window{a.number}-plan.json';save(pp,plan)
window=dict(number=a.number,status='authorized',owner='main',plan_path=str(pp),plan_sha256=sha(pp),
    scope='serialized observer QA: at most11 synthetic backend HTTP requests,8 synthetic server instances; zero business/model/Qdrant services',wall_upper_seconds=a.wall_seconds,
    authorized_unix_ns=time.time_ns())
save(BASE/'main'/f'window{a.number}-start.json',window)
master['current_service_window']=window
(BASE/'protocol.json').write_text(json.dumps(master,ensure_ascii=False,indent=2),encoding='utf-8')
env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1'
argv=[sys.executable,'-X','utf8','-B',str(BASE/'main/go_window.py'),'--repo',str(REPO),
      '--group',a.group,'--estimate-mib',str(a.estimate_mib),'--wall-seconds',str(a.wall_seconds),'--',*cmd]
with (BASE/'main'/f'{a.group}-launch.log').open('x',encoding='utf-8') as log:
    rc=subprocess.run(argv,cwd=REPO,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
rp=BASE/'validation'/a.group/'result.json';r=read(rp)
assert all(p['exit_code'] is not None and not p['forced'] for p in r['processes'])
closed=dict(window,status='closed',closed_unix_ns=time.time_ns(),result_path=str(rp),result_sha256=sha(rp),
    passed=bool(rc==0 and r['passed'] and all(sha(p)==s for p,s in plan['source_hashes'].items())),
    source_hashes_stable=all(sha(p)==s for p,s in plan['source_hashes'].items()),
    all_original_instances_exited=True,business_chat_actual=0,real_service_http_actual=0,synthetic_backend_http_cap=11,synthetic_assertions_receipt=str(BASE/'main/guarded-pool-qa-v1.json'),
    first_failure=r['first_failure'],max_logical_bytes=r['max_observed_logical_bytes'],
    max_allocated_bytes=r['max_observed_allocated_bytes'])
save(BASE/'main'/f'window{a.number}-close.json',closed)
master=read(BASE/'protocol.json');assert master['current_service_window']['number']==a.number
master['current_service_window']=closed;master.setdefault('service_window_history',[]).append(closed)
(BASE/'protocol.json').write_text(json.dumps(master,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(window=a.number,group=a.group,passed=closed['passed'],result=str(rp))))
sys.exit(0 if closed['passed'] else 1)
