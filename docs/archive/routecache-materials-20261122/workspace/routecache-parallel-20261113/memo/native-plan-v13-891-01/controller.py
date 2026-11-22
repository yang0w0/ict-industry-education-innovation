"""Exact891 offline validator and signed, one-use Windows Job supervisor.

Default action has no imports of the service harness, process starts or probes.
"""
import argparse,hashlib,json,math,os,pathlib,shutil,socket,subprocess,sys,time,traceback,threading
from support.budget891 import Budget

ROOT=pathlib.Path(__file__).resolve().parent
LINE=ROOT.parent
OWNER='01a1d356-96c4-7391-b186-323efaafefe2'
COORD='01a1d26f-bfb4-7330-a17d-5cbcddcda329'
def read(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
    with pathlib.Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,v):
    p=pathlib.Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8');os.replace(tmp,p)
def require(ok,msg):
    if not ok:raise ValueError(msg)

def gate_check(b):
    receipts={}
    for key in ('public_result','public_return','race_result','race_return'):
        ref=b[key];require(sha(ref['path'])==ref['sha256'],key+' SHA changed');receipts[key]=read(ref['path'])
    p,r=receipts['public_result'],receipts['race_result']
    require(p.get('status')=='PASS' and p.get('functional_gate_passed') is True and p.get('original_run_all_invocations')==1,'public gate incomplete')
    require(p.get('source_unchanged') is True and p.get('suites',{}).get('passed') is True and len(p['suites'].get('rows',[]))==10,'public source/suites')
    require(p.get('SDK',{}).get('pass')==13 and p['SDK'].get('fail')==0,'SDK gate')
    require(p.get('binaries')=={'gateway.exe':b['binary_sha256'],'mock-backend.exe':b['mock_binary_sha256']},'top-level actual binary mismatch')
    require(p.get('source',{}).get('source_zip_sha256')==b['source_zip_sha256'],'public source891 identity')
    require(r.get('status')=='PASS' and r.get('qualified') is True and r.get('source_unchanged') is True and r.get('environment',{}).get('CGO_ENABLED')=='1','actual CGO1 race gate')
    summaries=r.get('summaries',[])
    require(sum(x.get('pass',0) for x in summaries)==112 and all(x.get('fail')==x.get('skip')==0 and x.get('leaf')==x.get('pass') for x in summaries),'directed race112 leaves')
    for key,result_key,exit_key in [('public_return','public_result','original_actor_exited'),('race_return','race_result','original_controller_exited')]:
        ret=receipts[key]
        require(ret.get('state')=='RELEASED' and ret.get(exit_key) is True and ret.get('job_active_processes')==0,'actual return missing '+key)
        require(ret.get('result_sha256')==b[result_key]['sha256'],'return/result chain mismatch')
    return receipts

def verify(full=True,budget=None,reserve=0):
    manifest=read(ROOT/'FILES-SHA256.json')
    for name,want in manifest.items():
        if budget:budget.check(reserve)
        require(sha(ROOT/name)==want,'package drift '+name)
        if budget:budget.check(reserve)
    b=read(ROOT/'BINDINGS.json');plan=read(ROOT/'PLAN.json');gate_check(b)
    if full:
        for name,record in read(ROOT/'EXTERNAL-FILES.json').items():
            if budget:budget.check(reserve)
            require(sha(name)==record['sha256'],'external drift '+name)
            if budget:budget.check(reserve)
    return b,plan

def validate_ticket(g,b,plan,phase,package_sha,now):
    req=read(ROOT/'NATIVE-TICKET-REQUEST.json');spec=req['phases'][phase]
    require(g.get('state')=='GRANTED' and g.get('single_use') is True,'not a granted one-use ticket')
    require(g.get('granted_by_thread')==COORD and g.get('owner_thread')==OWNER,'wrong authority/owner')
    require(g.get('scope')==spec['scope'] and g.get('run_id')==spec['run_id'] and g.get('phase')==phase,'wrong phase/run')
    require(type(g.get('nonce')) is str and len(g['nonce'])>=16 and all(c in '0123456789abcdef-' for c in g['nonce']),'signed nonce required')
    require(pathlib.Path(g.get('root','')).resolve()==ROOT,'wrong root')
    require(g.get('controller_sha256')==sha(ROOT/'controller.py') and g.get('request_sha256')==sha(ROOT/'NATIVE-TICKET-REQUEST.json'),'controller/request binding')
    require(g.get('package_manifest_sha256')==package_sha==sha(ROOT/'FILES-SHA256.json'),'package binding')
    require(g.get('external_manifest_sha256')==sha(ROOT/'EXTERNAL-FILES.json') and g.get('plan_sha256')==sha(ROOT/'PLAN.json'),'tool/input/plan binding')
    for key in ('source_zip_sha256','binary_sha256','mock_binary_sha256'):require(g.get(key)==b[key],'ticket '+key)
    require(g.get('full_cfg_sha256')=={k:v['sha256'] for k,v in plan['effective_configs'].items()},'full CFG binding')
    require(g.get('limits')==plan['limits'] and g.get('order')==plan['phases'][phase]['order'],'limits/order mismatch')
    require(g.get('no_concurrent_heavy_jobs') is True,'exclusive clearance required')
    start,end=g.get('not_before_unix'),g.get('expires_unix')
    require(type(start) in (int,float) and type(end) in (int,float) and math.isfinite(start) and math.isfinite(end),'finite validity required')
    require(start<=now<end and end-now>=plan['limits']['total_seconds'],'ticket lacks complete total/cleanup budget')

def registry(g):
    p=pathlib.Path(g['peer_registry_path']);require(p.is_absolute() and sha(p)==g['peer_registry_sha256'],'peer registry SHA')
    d=read(p);require(d.get('owner_thread')==COORD and d.get('complete_live_registry') is True,'coordinator complete peer registry required')
    paths=[pathlib.Path(x) for x in d.get('peer_windows',[])];require(bool(paths),'empty registry')
    for p in paths:
        require(p.is_absolute() and p.is_file() and p.resolve()!=(LINE/'performance-window.json').resolve(),'peer path invalid')
        row=read(p);require(row.get('state') in ('RELEASED','IDLE','REQUESTED','NOT_RUN','READY','WAITING_FOR_GRANTED_HANDOFF') and not (row.get('state')=='WAITING_FOR_GRANTED_HANDOFF' and row.get('pid')),'peer not returned '+str(p))

def free_ports(ports):
    for port in ports:
        with socket.socket() as s:s.bind(('127.0.0.1',port))

def disk_check(plan,initial=False):
    budget=read(ROOT/'DISK-BUDGET.json');free=shutil.disk_usage(ROOT).free
    need=budget['minimum_free_before_start_bytes'] if initial else budget['continuous_free_floor_bytes']
    require(free>=need,'disk reserve insufficient: free='+str(free)+' need='+str(need))
    return {'free_bytes':free,'required_bytes':need}

def heavy_check():
    import psutil
    names={'go.exe','compile.exe','link.exe','asm.exe','cgo.exe','gcc.exe','gateway.exe','mock-backend.exe','qdrant.exe','llama-server.exe','aiperf.exe'}
    live=[p.info for p in psutil.process_iter(['pid','name','create_time']) if (p.info['name'] or '').lower() in names or (p.info['name'] or '').endswith('.test.exe')]
    require(not live,'heavy process live '+str(live))

def publish(v):save(LINE/'performance-window.json',v)

def terminal_verdict(actor_exited,job_active,ports_free,forced,exit_code,actor_status,roots_terminal=True,handles_closed=True,metadata_valid=True,within_budget=True):
    clean=actor_exited is True and job_active==0 and ports_free is True and roots_terminal is True and handles_closed is True and metadata_valid is True
    return ('RELEASED' if clean else 'BLOCKED_CLEANUP','PASS' if clean and not forced and exit_code==0 and actor_status=='PASS' and within_budget else 'FAIL')

def actor(a):
    # Supervisor already claimed the signed nonce and retained our native HANDLE.
    claim=read(a.out/'CLAIM.json');g=read(a.ticket)
    require(claim['nonce']==g['nonce']==os.environ.get('MEMO891_ACTOR_NONCE'),'actor not launched by claiming supervisor')
    b,plan=verify(full=False);validate_ticket(g,b,plan,a.phase,a.package_sha256,claim['validation_unix'])
    sys.path.insert(0,str(ROOT/'support'))
    from owned_job import Engine
    from json_persistence import persist_result
    deadline=float(os.environ['MEMO891_ACTOR_DEADLINE'])
    budget=Budget(1,deadline);budget.wall_end=deadline;budget.mono_end=float(os.environ['MEMO891_INNER_MONO_DEADLINE'])
    def check():
        budget.check();registry(g);disk_check(plan)
        lease=read(LINE/'performance-window.json');require(lease.get('run_id')==g['run_id'] and lease.get('state')=='ACTIVE','own lease replaced')
        state=a.out/'ARM-STATE.json'
        if state.exists():
            marker=read(state)
            if marker.get('active'):require(time.time()<marker['deadline_unix'] and time.monotonic()<marker['deadline_mono'],'per-arm dual total budget exceeded')
        logs=sum(p.stat().st_size for p in a.out.rglob('*.log') if p.is_file())
        require(logs<=plan['limits']['raw_logs_mib']*1024**2,'raw log budget exceeded')
    env=dict(os.environ,MEMO_CHECK_RECEIPT=str(ROOT/'BINDINGS.json'),MEMO_GATEWAY=b['gateway'],MEMO_MOCK=b['mock'],MEMO_PLAN_FILE=str(ROOT/'PLAN.json'),MEMO_PHASE=a.phase,MEMO_NATIVE_TICKET=str(a.ticket),GOMAXPROCS='4',MEMO_CPU_PROFILE='0',MEMO891_RUN_ROOT=str(a.out),MEMO891_INNER_DEADLINE=str(deadline),PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
    limits={'cores':plan['limits']['cores'],'job_private_commit_mib':plan['limits']['job_private_commit_mib'],'sampled_rss_threshold_mib':plan['limits']['sampled_actor_plus_identified_job_rss_threshold_mib'],'wall_seconds_including_build_start_all_suites_signals_cleanup':plan['limits']['total_seconds'],'disk_increment_mib':read(ROOT/'DISK-BUDGET.json')['max_output_increment_mib'],'log_mib':plan['limits']['raw_logs_mib']}
    engine=None;result={'status':'FAIL','native':'STARTED','error':None,'native_roots_attempted':False}
    try:
        (a.out/'logs').mkdir()
        engine=Engine(a.out,a.out,env,deadline,limits,check)
        budget.check(60);result['native_roots_attempted']=True
        engine.run('memo-driver',[sys.executable,'-B',str(ROOT/'support/driver.py'),g['run_id'],'--partition','full','--policies',','.join(plan['phases'][a.phase]['order'])],ROOT)
        require(read(a.out/'native/COMPLETE.json').get('all_checks_pass') is True,'driver incomplete')
        verify(full=True,budget=budget)
        budget.check();result['status']='PASS'
    except BaseException as e:result.update(error=repr(e),traceback=traceback.format_exc())
    finally:
        if engine is not None:
            try:result['runtime']=engine.close()
            except BaseException as e:result.update(status='FAIL',cleanup_error=repr(e),runtime=getattr(engine,'close_result',{}))
        rt=result.get('runtime',{})
        if not (rt.get('all_job_processes_terminal') and not rt.get('job_forced_at_any_time') and not rt.get('first_failure')):result['status']='FAIL'
        result['budget_after_cleanup']=budget.snapshot()
        if budget.remaining()<=0:result['status']='FAIL_TOTAL_BUDGET'
        persist_result(a.out/'ACTOR-RESULT.json',result)
        if budget.remaining()<=0:
            result.update(status='FAIL_TOTAL_BUDGET',budget_after_result_write=budget.snapshot());persist_result(a.out/'ACTOR-RESULT.json',result)
    return 0 if result['status']=='PASS' else 1

def root_exit_proof(actor_result,journal,job_active):
    if actor_result.get('native_roots_attempted') is False:return True
    if not isinstance(journal,list):return False
    if not journal:return False # attempted native entry without created-root evidence
    for row in journal:
        identity=row.get('identity')
        if not isinstance(identity,dict) or not identity.get('pid') or not identity.get('creation_filetime_100ns'):return False
        if row.get('post_create_pumps_terminal') is False:return False
        if row.get('assigned_to_owned_job') is True and job_active==0:continue
        if not (row.get('terminal') is True and row.get('actual_handle_wait_result')==0 and row.get('terminal_identity')):return False
    return True

def execute(a):
    # Capture both clocks at entry; all validation, hashing and return I/O count.
    entry_wall=time.time();entry_mono=time.monotonic()
    require(a.ticket is not None and a.ticket_sha256 and a.package_sha256,'exact signed ticket and hashes required')
    require(sha(a.ticket)==a.ticket_sha256,'ticket SHA mismatch')
    b=read(ROOT/'BINDINGS.json');plan=read(ROOT/'PLAN.json');g=read(a.ticket)
    validate_ticket(g,b,plan,a.phase,a.package_sha256,entry_wall)
    budget=Budget(plan['limits']['total_seconds'],g['expires_unix'],entry_wall,entry_mono)
    registry(g);heavy_check();free_ports(plan['runtime_ports']);disk=disk_check(plan,True);budget.check(120)
    former=read(LINE/'performance-window.json');require(former.get('state') in ('RELEASED','IDLE','NOT_RUN','REQUESTED'),'own window not returned')
    out=ROOT/'runs'/g['run_id'];out.mkdir(parents=True,exist_ok=False)
    (ROOT/'CONSUMED').mkdir(exist_ok=True)
    with (ROOT/'CONSUMED'/g['nonce']).open('x',encoding='utf-8') as f:json.dump({'ticket_sha256':a.ticket_sha256,'run_id':g['run_id']},f)
    save(out/'CLAIM.json',{'nonce':g['nonce'],'ticket_sha256':a.ticket_sha256,'validation_unix':entry_wall,'disk':disk,'owner':OWNER,'budget':budget.snapshot()})
    job=None;proc=None;identity=None;watchdog=None;k=None;win32job=None
    errors=[];forced=False;accounting=None;actor_result={};journal=None;terminal=False;ports=None;handles_closed=True;metadata_valid=True
    expired=threading.Event()
    def error(label,e):errors.append({'stage':label,'error':repr(e)})
    def attempt(label,fn,default=None):
        try:return fn()
        except BaseException as e:error(label,e);return default
    def expire():
        expired.set()
        if job is not None:attempt('independent dual-budget Job termination',lambda:win32job.TerminateJobObject(job,125))
    window={'state':'ACTIVE','owner_thread':OWNER,'run_id':g['run_id'],'pid':os.getpid(),'ticket_sha256':a.ticket_sha256,'root':str(out),'wall_deadline_unix':budget.wall_end,'mono_deadline':budget.mono_end}
    try:
        publish(window)
        watchdog=threading.Timer(max(0,budget.remaining()-15),expire);watchdog.daemon=True;watchdog.start()
        verify(full=True,budget=budget,reserve=120);budget.check(120)
        import win32job,ctypes
        sys.path.insert(0,str(ROOT/'support'))
        from process_instances import configure_kernel,kernel_identity
        k=ctypes.WinDLL('kernel32',use_last_error=True);configure_kernel(k)
        job_name='Local\\RouteCacheMemo891-'+g['nonce'];job=win32job.CreateJobObject(None,job_name)
        require(win32job.QueryInformationJobObject(job,win32job.JobObjectBasicAccountingInformation)['ActiveProcesses']==0,'new named Job is not empty')
        info=win32job.QueryInformationJobObject(job,win32job.JobObjectExtendedLimitInformation);info['BasicLimitInformation']['LimitFlags']|=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;win32job.SetInformationJobObject(job,win32job.JobObjectExtendedLimitInformation,info)
        command=[sys.executable,'-B',str(ROOT/'controller.py'),'--actor','--ticket',str(a.ticket),'--ticket-sha256',a.ticket_sha256,'--package-sha256',a.package_sha256,'--phase',a.phase,'--out',str(out)]
        reserve=plan['limits']['return_reserve_seconds']
        env=dict(os.environ,MEMO891_JOB_NAME=job_name,MEMO891_ACTOR_NONCE=g['nonce'],MEMO891_ACTOR_DEADLINE=str(budget.wall_end-reserve),MEMO891_INNER_MONO_DEADLINE=str(budget.mono_end-reserve),PYTHONDONTWRITEBYTECODE='1')
        budget.check(reserve)
        with (out/'supervisor.log').open('xb') as log:
            proc=subprocess.Popen(command,cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
            identity=kernel_identity(k,proc._handle);save(out/'ACTOR-STARTED.json',{'identity':identity,'command':command,'actor_is_in_owned_job':bool(win32job.IsProcessInJob(proc._handle,job))})
            while proc.poll() is None:
                budget.check(15);require(not expired.is_set(),'independent budget deadline');registry(g);disk_check(plan);time.sleep(budget.wait_seconds(.25,15))
            proc.wait();budget.check()
    except BaseException as e:error('execute',e)
    finally:
        # No metadata read/write/query exception may bypass these cleanup paths.
        try:
            if proc is not None and attempt('actor poll',proc.poll) is None:
                forced=True
                if job is not None:attempt('terminate owned Job',lambda:win32job.TerminateJobObject(job,125))
                attempt('terminate retained actor HANDLE',proc.kill)
                attempt('wait retained actor HANDLE',lambda:proc.wait(timeout=budget.wait_seconds(5)))
            if job is not None:
                accounting=attempt('initial Job accounting',lambda:win32job.QueryInformationJobObject(job,win32job.JobObjectBasicAccountingInformation))
                if accounting is None or accounting.get('ActiveProcesses')!=0:
                    forced=True;attempt('cleanup Job termination',lambda:win32job.TerminateJobObject(job,125))
                    end=time.monotonic()+budget.wait_seconds(5)
                    while time.monotonic()<end and budget.remaining()>0:
                        accounting=attempt('terminal Job accounting',lambda:win32job.QueryInformationJobObject(job,win32job.JobObjectBasicAccountingInformation))
                        if accounting is not None and accounting.get('ActiveProcesses')==0:break
                        time.sleep(min(budget.wait_seconds(.05),max(0,end-time.monotonic())))
            else:accounting={'ActiveProcesses':0,'basis':'No owned Job or native actor was created'}
            if proc is None:
                terminal=True;actor_result={'status':'NOT_STARTED','native_roots_attempted':False}
            else:
                try:
                    terminal=proc.poll() is not None
                    final=kernel_identity(k,proc._handle)
                    require(identity is not None and (identity['pid'],identity['creation_filetime_100ns'])==(final['pid'],final['creation_filetime_100ns']),'retained actor identity UNKNOWN')
                    require(final['exit_filetime_100ns']>0 and terminal,'retained actor not terminal')
                except BaseException as e:terminal=False;error('actor actual HANDLE terminal proof',e)
                actor_result=attempt('read actor result',lambda:read(out/'ACTOR-RESULT.json'),{})
                if not isinstance(actor_result,dict):metadata_valid=False;error('actor result type',ValueError('UNKNOWN malformed actor JSON'));actor_result={}
                journal=attempt('read all post-Create roots',lambda:read(out/'POST-CREATE-ROOTS.json'))
                if type(actor_result.get('native_roots_attempted')) is not bool:metadata_valid=False
                if actor_result.get('native_roots_attempted') is True and not isinstance(journal,list):metadata_valid=False
            try:free_ports(plan['runtime_ports']);ports=True
            except BaseException as e:ports=False;error('terminal ports',e)
        except BaseException as e:error('unexpected cleanup branch',e);terminal=False
        finally:
            if watchdog is not None:
                attempt('watchdog cancel',watchdog.cancel);attempt('watchdog join',lambda:watchdog.join(budget.wait_seconds(2)))
                if watchdog.is_alive():handles_closed=False;errors.append({'stage':'watchdog','error':'UNKNOWN thread not joined'})
            # Each Close is independent of every query, parser and file write.
            if proc is not None:
                try:proc._handle.Close()
                except BaseException as e:handles_closed=False;error('actor HANDLE close',e)
            if job is not None:
                try:job.Close()
                except BaseException as e:handles_closed=False;error('Job HANDLE close',e)
    active=accounting.get('ActiveProcesses') if isinstance(accounting,dict) else None
    roots_ok=root_exit_proof(actor_result,journal,active)
    within=budget.remaining()>0 and not expired.is_set()
    rc=proc.returncode if proc is not None else None
    state,status=terminal_verdict(terminal,active,ports,forced,rc,actor_result.get('status'),roots_ok,handles_closed,metadata_valid,within and not errors)
    result={'status':status,'errors':errors,'forced_cleanup':forced,'actor_exited':terminal,'actor_exit_code':rc,'actor_identity':identity,'job_accounting':accounting if accounting is not None else 'UNKNOWN','all_post_create_roots_proved_terminal':roots_ok,'supervisor_retained_handles_closed':handles_closed,'ports_free':ports,'budget_after_all_cleanup':budget.snapshot(),'ticket_sha256':a.ticket_sha256,'package_manifest_sha256':a.package_sha256,'scope':'Owned Job aggregate descendant private commit hard limit; actor outside Job but sampled with identified Job RSS; supervisor outside Job and RSS sample; five retrieval-role CPU excludes supervisor/actor/client/Mock. No instantaneous whole-tree RSS peak claim.'}
    ret={'state':state,'owner_thread':OWNER,'run_id':g['run_id'],'functional_result':status,'actor_exited':terminal,'job_active_processes':active if active is not None else 'UNKNOWN','post_create_roots_terminal':roots_ok,'ports_free':ports,'forced_cleanup':forced,'ticket_sha256':a.ticket_sha256,'result':str(out/'RESULT.json')}
    try:
        save(out/'RESULT.json',result)
        if budget.remaining()<=0:
            result.update(status='FAIL_TOTAL_BUDGET',budget_after_result_write=budget.snapshot());save(out/'RESULT.json',result);ret['functional_result']='FAIL_TOTAL_BUDGET'
        ret['result_sha256']=sha(out/'RESULT.json')
        if budget.remaining()<=0:ret['functional_result']='FAIL_TOTAL_BUDGET'
        ret['budget_before_return_write']=budget.snapshot();save(out/'WINDOW-RETURN.json',ret);publish(ret)
        # Includes final hash, RESULT, WINDOW-RETURN and global publish latency.
        save(out/'RETURN-BUDGET-CHECK.json',budget.snapshot())
        if budget.remaining()<=0:
            result.update(status='FAIL_TOTAL_BUDGET',budget_after_return_and_publish=budget.snapshot());save(out/'RESULT.json',result)
            ret.update(functional_result='FAIL_TOTAL_BUDGET',result_sha256=sha(out/'RESULT.json'),budget_after_return_and_publish=budget.snapshot())
            save(out/'WINDOW-RETURN.json',ret);publish(ret)
        status=ret['functional_result']
    except BaseException as e:
        # A malformed/missing result or failed publication is never a release.
        error('metadata/return persistence UNKNOWN',e);status='FAIL_METADATA';ret.update(state='BLOCKED_CLEANUP',functional_result=status,metadata='UNKNOWN',errors=errors)
        attempt('write UNKNOWN return',lambda:save(out/'WINDOW-RETURN.json',ret));attempt('publish UNKNOWN lease',lambda:publish(ret))
    return 0 if status=='PASS' else 1

def main():
    p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--actor',action='store_true',help=argparse.SUPPRESS);p.add_argument('--ticket',type=pathlib.Path);p.add_argument('--ticket-sha256');p.add_argument('--package-sha256');p.add_argument('--phase',choices=['pilot2','gref2'],default='pilot2');p.add_argument('--out',type=pathlib.Path);a=p.parse_args()
    if a.actor:return actor(a)
    if not a.execute:
        b,plan=verify();print(json.dumps({'state':'BOUND_NOT_RUN','source_files':891,'phase':a.phase,'order':plan['phases'][a.phase]['order'],'gates':'ACTUAL_PUBLIC_AND_CGO1_RACE_RETURN_PASS','disk':disk_check(plan,True)}));return 0
    return execute(a)

if __name__=='__main__':raise SystemExit(main())
