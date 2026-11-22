"""Single-use signed ticket executor. No retries or source repairs."""
from pathlib import Path
import ctypes as C
import argparse
from ctypes import wintypes as W
import hashlib
import json
import os
import re
import runpy
import subprocess
import sys
import threading
import time
import psutil
import win32api
import win32con
import win32event
import win32file
import win32job
import win32pipe
import win32process
import win32security

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--ticket', type=Path, required=True)
parser.add_argument('--ticket-sha256', required=True)
args = parser.parse_args()
TICKET = args.ticket
TICKET_SHA = args.ticket_sha256
OUT = ROOT / "window-01"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p, x): Path(p).write_text(json.dumps(x, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
def disk_bytes(): return sum(p.stat().st_size for p in ROOT.rglob("*") if p.is_file())
def source_map(): return {p.relative_to(ROOT/'source').as_posix():sha(p) for p in (ROOT/'source').rglob('*') if p.is_file()}

assert sha(TICKET) == TICKET_SHA
t = json.loads(TICKET.read_text(encoding="utf-8"))
assert t['state'] == 'GRANTED' and t['recipient'] == '01a1d356-90d7-7372-b6f4-9f0db82ef61d'
assert t['owner_thread'] == t['recipient'] and t['granted_by_thread'] == '01a1d26f-bfb4-7330-a17d-5cbcddcda329'
assert t['run_id'] == 'answer-replay-guard-v12-02' and t['single_use']
assert t['not_before_unix'] <= time.time() < t['expires_unix']
assert str(ROOT) == t['root'] and str(OUT) == t['out'] and str(ROOT/'source') == t['workdir']
for p, expected in [(t['request'],t['request_sha256']), (ROOT/'CANDIDATE-RECEIPT.json',t['candidate_receipt_sha256']),
                    (ROOT/'delivery/source.zip',t['source_zip_sha256']), (ROOT/'delivery/FILES-SHA256.json',t['source_map_sha256']),
                    (ROOT/'delivery/PATCH-MANIFEST.json',t['patch_manifest_sha256'])]:
    assert sha(p) == expected, str(p)
receipt=json.loads((ROOT/'CANDIDATE-RECEIPT.json').read_text(encoding='utf-8'))
assert sha(ROOT/'ticket_preflight.py') == receipt['metadata_sha256']['ticket_preflight.py']
from ticket_preflight import validate_gate
gate_audit = validate_gate(t, ROOT, ROOT.parent.parent)
assert sha(ROOT/'prepare_delivery.py') == receipt['metadata_sha256']['prepare_delivery.py']
before=source_map()
assert before == json.loads((ROOT/'delivery/FILES-SHA256.json').read_text(encoding='utf-8')) and len(before)==891
go=Path(t['commands'][0][0]); fmt=go.with_name('gofmt.exe')
assert sha(go)==t['toolchain_sha256']['go.exe'] and sha(fmt)==t['toolchain_sha256']['gofmt.exe']
assert sha(t['prior_return'])==t['prior_return_sha256']
heavy=[]
for p in psutil.process_iter(['pid','name','create_time']):
    name=(p.info['name'] or '').lower()
    if name in {'go.exe','compile.exe','link.exe','gofmt.exe','gateway.exe','mock-backend.exe'} or name.endswith('.test.exe'): heavy.append(p.info)
assert not heavy,heavy
assert not OUT.exists(), 'single-use output already exists'
initial_disk=disk_bytes()
OUT.mkdir()
for n in ['cache','tmp','logs','preformat']: (OUT/n).mkdir()
for p in (ROOT/'delivery').iterdir():
    if p.is_file(): (OUT/'preformat'/p.name).write_bytes(p.read_bytes())
for n in ['CANDIDATE-RECEIPT.json','STATIC-RESULT.json','HANDOFF-02.md','WINDOW-REQUEST-02.md']:
    (OUT/'preformat'/n).write_bytes((ROOT/n).read_bytes())
(OUT/'GRANTED-TICKET.json').write_bytes(TICKET.read_bytes())
env=dict(os.environ,**t['execution_env'])
env.update(GOCACHE=str(OUT/'cache'),GOTMPDIR=str(OUT/'tmp'),TMP=str(OUT/'tmp'),TEMP=str(OUT/'tmp'),
           PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8',GOTELEMETRY='off')
allowed=psutil.Process().cpu_affinity()[:2]
assert len(allowed)==2
psutil.Process().cpu_affinity(allowed)
job=win32job.CreateJobObject(None,'')
port=win32file.CreateIoCompletionPort(-1,None,0,1)
info=win32job.QueryInformationJobObject(job,win32job.JobObjectExtendedLimitInformation)
info['BasicLimitInformation']['LimitFlags']=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE|win32job.JOB_OBJECT_LIMIT_AFFINITY|win32job.JOB_OBJECT_LIMIT_JOB_MEMORY
info['BasicLimitInformation']['Affinity']=sum(1<<n for n in allowed)
info['JobMemoryLimit']=1280*1024*1024
win32job.SetInformationJobObject(job,win32job.JobObjectExtendedLimitInformation,info)
k=C.WinDLL('kernel32',use_last_error=True)
class Association(C.Structure): _fields_=[('key',C.c_size_t),('port',W.HANDLE)]
k.SetInformationJobObject.argtypes=[W.HANDLE,C.c_int,C.c_void_p,W.DWORD]; k.SetInformationJobObject.restype=W.BOOL
assoc=Association(1,int(port))
assert k.SetInformationJobObject(int(job),7,C.byref(assoc),C.sizeof(assoc)), C.get_last_error()
k.GetQueuedCompletionStatus.argtypes=[W.HANDLE,C.POINTER(W.DWORD),C.POINTER(C.c_size_t),C.POINTER(C.c_void_p),W.DWORD]
k.GetQueuedCompletionStatus.restype=W.BOOL
limits=win32job.QueryInformationJobObject(job,win32job.JobObjectExtendedLimitInformation)
assert limits['JobMemoryLimit']==1280*1024*1024
assert limits['BasicLimitInformation']['Affinity']==sum(1<<n for n in allowed)
begin=time.time(); deadline=min(begin+285,t['expires_unix']-15)
assert deadline-begin>=280
parent=psutil.Process()
actor={'pid':os.getpid(),'create_time':parent.create_time(),'exe':sys.executable,'cmdline':parent.cmdline()}
owned={}; instances=[]; events=[]; sockets=[]; steps=[]; failures=[]; guard_lock=threading.Lock(); identity_lock=threading.Lock(); finished=threading.Event()
peak={'observed_tree_rss':0,'disk_increment':0,'raw_log_bytes':0,'job_private_peak':0,'owned_processes':0}
write(OUT/'PREFLIGHT.json',{'ticket_sha256':TICKET_SHA,'actor':actor,'begin_unix':begin,'deadline_unix':deadline,
 'baseline_disk_bytes':initial_disk,'source_map_verified':891,'affinity':allowed,'job_limits':limits,
 'gate_audit':gate_audit,'heavy_processes':heavy,'env':{n:env[n] for n in list(t['execution_env'])+['GOCACHE','GOTMPDIR','TMP','TEMP','GOTELEMETRY']}})
with (OUT/'CONSUMED.json').open('x',encoding='utf-8') as f: json.dump({'ticket_sha256':TICKET_SHA,'consumed_unix':begin,'actor':actor},f)
ledger={'state':'OWNED','run_id':t['run_id'],'pid':actor['pid'],'create_time':actor['create_time'],'started_unix':begin,'ticket':str(TICKET),'ticket_sha256':TICKET_SHA,'out':str(OUT)}
for p in [ROOT/'performance-window.json',ROOT.parent/'performance-window.json']:write(p,ledger)

def fail(reason):
    with guard_lock:
        if not failures: failures.append({'reason':reason,'unix':time.time()})
    win32job.TerminateJobObject(job,125)

def identify(pid,kind):
    with identity_lock:
        entry=owned.get(pid)
        if entry is None or (kind=='new_process' and entry.get('new_event_received')):
            entry={'pid':pid,'instance_id':len(instances)+1,'job_events':[], 'creation_identity':'UNKNOWN'}
            owned[pid]=entry
            instances.append(entry)
        if kind=='new_process': entry['new_event_received']=True
        if kind in ('exit','abnormal_exit'): entry['terminal_event']=kind
        entry['job_events'].append({'kind':kind,'unix':time.time()})
        if 'create_time' not in entry and kind in ('new_process','root_suspended_before_resume'):
            try:
                p=psutil.Process(pid)
                entry.update(create_time=p.create_time(),ppid=p.ppid(),exe=p.exe(),cmdline=p.cmdline(),creation_identity='OBSERVED')
            except (psutil.NoSuchProcess,psutil.AccessDenied) as e: entry['identity_error']=type(e).__name__

def drain_events():
    while True:
        msg=W.DWORD(); key=C.c_size_t(); pid=C.c_void_p()
        ok=k.GetQueuedCompletionStatus(int(port),C.byref(msg),C.byref(key),C.byref(pid),0)
        if not ok: break
        events.append({'message':msg.value,'pid':pid.value or 0,'unix':time.time()})
        if msg.value in (7,8): identify(pid.value,'exit' if msg.value==7 else 'abnormal_exit')
        elif msg.value==6: identify(pid.value,'new_process')
        elif msg.value in (9,10): fail('job memory limit notification')

def monitor():
    last_audit=0
    try:
        while not finished.is_set():
            drain_events()
            rss=parent.memory_info().rss
            for pid,x in list(owned.items()):
                try:
                    p=psutil.Process(pid)
                    if p.create_time()==x.get('create_time') and p.is_running(): rss+=p.memory_info().rss
                except (psutil.NoSuchProcess,psutil.AccessDenied): pass
            peak['observed_tree_rss']=max(peak['observed_tree_rss'],rss)
            peak['owned_processes']=max(peak['owned_processes'],len(instances))
            if rss>1408*1024*1024: fail('observed tree RSS safety threshold')
            if time.time()>=deadline: fail('hard wall deadline')
            if time.time()-last_audit>.4:
                growth=disk_bytes()-initial_disk
                peak['disk_increment']=max(peak['disk_increment'],growth)
                if growth>1408*1024*1024: fail('disk increment safety threshold')
                for conn in psutil.net_connections(kind='inet'):
                    if conn.pid in owned:
                        row={'pid':conn.pid,'status':conn.status,'local':list(conn.laddr),'remote':list(conn.raddr),'unix':time.time()}
                        sockets.append(row)
                        for addr in [conn.laddr,conn.raddr]:
                            if addr and addr.ip not in ('127.0.0.1','::1'): fail('non-loopback owned socket')
                last_audit=time.time()
            finished.wait(.01)
        drain_events()
    except Exception as e: fail('monitor exception: '+repr(e))

thread=threading.Thread(target=monitor,daemon=True); thread.start()
watchdog=threading.Timer(deadline-time.time(),lambda:fail('independent hard deadline watchdog'))
watchdog.daemon=True;watchdog.start()

def run(name,cmd,cwd):
    assert not failures
    readers=[]; writes=[]; si=win32process.STARTUPINFO(); si.dwFlags=win32process.STARTF_USESTDHANDLES
    sa=win32security.SECURITY_ATTRIBUTES(); sa.bInheritHandle=True
    for suffix in ['stdout','stderr']:
        rd,wr=win32pipe.CreatePipe(sa,0)
        win32api.SetHandleInformation(rd,win32con.HANDLE_FLAG_INHERIT,0)
        readers.append((rd,OUT/'logs'/f'{name}.{suffix}.log'));writes.append(wr)
    si.hStdOutput=writes[0];si.hStdError=writes[1]
    si.hStdInput=win32file.CreateFile('NUL',win32con.GENERIC_READ,win32con.FILE_SHARE_READ|win32con.FILE_SHARE_WRITE,sa,win32con.OPEN_EXISTING,0,None)
    hp,ht,pid,tid=win32process.CreateProcess(None,subprocess.list2cmdline(cmd),None,None,True,
        win32process.CREATE_SUSPENDED|win32process.CREATE_NO_WINDOW|win32process.CREATE_UNICODE_ENVIRONMENT,env,str(cwd),si)
    for h in writes+[si.hStdInput]: h.Close()
    try:
        win32job.AssignProcessToJobObject(job,hp)
        identify(pid,'root_suspended_before_resume')
        record={'name':name,'command':cmd,'pid':pid,'create_time':owned[pid].get('create_time'),'started_unix':time.time()}
        steps.append(record); write(OUT/'PROGRESS.json',{'steps':steps,'failures':failures})
        def pump(rd,path):
            try:
                with path.open('xb') as out:
                    while True:
                        try: _,data=win32file.ReadFile(rd,65536)
                        except Exception: break
                        if not data:break
                        with guard_lock:
                            if peak['raw_log_bytes']+len(data)>12*1024*1024:
                                overflow=True
                            else:
                                overflow=False; peak['raw_log_bytes']+=len(data); out.write(data)
                        if overflow:fail('raw log hard cap');break
            finally:rd.Close()
        pumps=[threading.Thread(target=pump,args=p,daemon=True) for p in readers]
        for x in pumps:x.start()
        win32process.ResumeThread(ht);ht.Close()
        while win32event.WaitForSingleObject(hp,50)==win32con.WAIT_TIMEOUT:
            if failures:win32job.TerminateJobObject(job,125)
        record.update(exit_code=win32process.GetExitCodeProcess(hp),ended_unix=time.time())
        for x in pumps:x.join(3)
        if any(x.is_alive() for x in pumps):fail('log pipe did not terminate')
        if record['exit_code']!=0:fail(name+' exited '+str(record['exit_code']))
        write(OUT/'PROGRESS.json',{'steps':steps,'failures':failures})
        if failures:raise RuntimeError(failures[0]['reason'])
        return record
    except BaseException:
        win32job.TerminateJobObject(job,125)
        raise
    finally:hp.Close()

def tokens(text):
    return re.findall(r'`[^`]*`|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*[\s\S]*?\*/|[^\s]',text)

status='FAILED'; formatting={}; summaries=[]
try:
    originals={n:(ROOT/'source'/n).read_bytes() for n in t['gofmt_relative_files']}
    run('01-gofmt',[str(fmt),'-w',*t['gofmt_relative_files']],ROOT/'source')
    after=source_map()
    assert set(n for n in before if before[n]!=after[n]) <= set(t['gofmt_relative_files'])
    for n,raw in originals.items():
        new=(ROOT/'source'/n).read_bytes()
        assert tokens(raw.decode())==tokens(new.decode()),'non-format change: '+n
        if raw!=new: formatting[n]={'before_sha256':before[n],'after_sha256':after[n]}
    write(OUT/'FORMATTING.json',{'formatting_only':True,'changed':formatting,'before_map':before,'after_map':after})
    run('02-reseal',[sys.executable,'-B',str(ROOT/'prepare_delivery.py')],ROOT)
    write(OUT/'TESTED-FREEZE.json',{'source_map':after,'source_zip_sha256':sha(ROOT/'delivery/source.zip'),
          'source_map_sha256':sha(ROOT/'delivery/FILES-SHA256.json'),'formatting':formatting})
    for i,cmd in enumerate(t['commands'],3):
        run(f'{i:02d}-'+('cache' if i==3 else 'api'),cmd,ROOT/'source')
    assert source_map()==after,'source changed during tests'
    status='PASSED_DIRECTED_ONLY'
except BaseException as e:
    if not failures:fail(repr(e))
finally:
    win32job.TerminateJobObject(job,125)
    for _ in range(100):
        if win32job.QueryInformationJobObject(job,win32job.JobObjectBasicAccountingInformation)['ActiveProcesses']==0:break
        time.sleep(.02)
    watchdog.cancel();finished.set();thread.join(3)
    if not thread.is_alive():drain_events()
    else:fail('monitor did not join; raw event audit incomplete')
    accounting=win32job.QueryInformationJobObject(job,win32job.JobObjectBasicAccountingInformation)
    final_limits=win32job.QueryInformationJobObject(job,win32job.JobObjectExtendedLimitInformation)
    peak['job_private_peak']=final_limits['PeakJobMemoryUsed']
    live=[]
    for pid,x in owned.items():
        try:
            p=psutil.Process(pid)
            if p.create_time()==x.get('create_time') and p.is_running():live.append(pid)
        except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    remaining=[{'pid':c.pid,'status':c.status,'local':list(c.laddr),'remote':list(c.raddr)} for c in psutil.net_connections(kind='inet') if c.pid in owned]
    if accounting['ActiveProcesses'] or live or remaining: status='NEEDS_CLEANUP'
    write(OUT/'PROCESS-EVENTS.json',events);write(OUT/'PROCESS-IDENTITIES.json',instances);write(OUT/'SOCKET-OBSERVATIONS.json',sockets)
    for step in steps:
        if step['name'] not in ('03-cache','04-api'):continue
        rows=[]
        for line in (OUT/'logs'/f"{step['name']}.stdout.log").read_text(encoding='utf-8',errors='replace').splitlines():
            try:rows.append(json.loads(line))
            except ValueError:pass
        terminal=[x for x in rows if x.get('Test') and x.get('Action') in ('pass','fail','skip')]
        names={x['Test'] for x in terminal}
        leaf=[x for x in terminal if not any(n.startswith(x['Test']+'/') for n in names)]
        summaries.append({'step':step['name'],'top_level':sum('/' not in n for n in names),'leaf':len(leaf),
          'pass':sum(x['Action']=='pass' for x in terminal),'fail':sum(x['Action']=='fail' for x in terminal),'skip':sum(x['Action']=='skip' for x in terminal),
          'first_failure':next((x for x in rows if x.get('Action')=='fail'),None)})
    write(OUT/'RUN-RESULT.json',{'status':status,'ticket_sha256':TICKET_SHA,'actor':actor,'begin_unix':begin,'end_unix':time.time(),
      'seconds':time.time()-begin,'failures':failures,'steps':steps,'test_summaries':summaries,'formatting':formatting,'peak':peak,
      'job_accounting':accounting,'remaining_owned_pids':live,'remaining_owned_sockets':remaining,'all_job_processes_terminal':accounting['ActiveProcesses']==0,
      'audit_limits':{'process_record_key':'instance_id plus observed creation time; PID reuse creates a new record',
       'unknown_creation_identities':sum(x['creation_identity']=='UNKNOWN' for x in instances),
       'rss':'Observed samples only; not a strict full-tree peak proof. Job/kernel membership, limits and terminal count are separate.',
       'raw_job_constants':{'new_process':6,'exit_process':7,'abnormal_exit_process':8}},
      'runner_exit_pending':True,'post_artifacts':{p.name:sha(p) for p in (ROOT/'delivery').iterdir() if p.is_file()}})
    ledger.update(state='HELD_FOR_RUNNER_EXIT',phase_ended_unix=time.time(),all_job_processes_terminal=accounting['ActiveProcesses']==0)
    for p in [ROOT/'performance-window.json',ROOT.parent/'performance-window.json']:write(p,ledger)
    job.Close();port.Close()
    print(json.dumps({'status':status,'out':str(OUT),'failures':failures,'test_summaries':summaries,'seconds':time.time()-begin},ensure_ascii=False))
sys.exit(0 if status=='PASSED_DIRECTED_ONLY' else 1)
