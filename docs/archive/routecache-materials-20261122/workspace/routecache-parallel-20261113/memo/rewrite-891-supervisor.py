"""Offline replacement of the891 total-window supervisor and actor budget hooks."""
import ast,pathlib
P=pathlib.Path(__file__).resolve().parent/'native-plan-v13-891-01'
p=P/'controller.py';s=p.read_text(encoding='utf-8')
s=s.replace('import argparse,hashlib,json,math,os,pathlib,shutil,socket,subprocess,sys,time,traceback','import argparse,hashlib,json,math,os,pathlib,shutil,socket,subprocess,sys,time,traceback,threading\nfrom support.budget891 import Budget')
s=s.replace('def verify(full=True):','def verify(full=True,budget=None,reserve=0):')
s=s.replace("    for name,want in manifest.items():require(sha(ROOT/name)==want,'package drift '+name)","    for name,want in manifest.items():\n        if budget:budget.check(reserve)\n        require(sha(ROOT/name)==want,'package drift '+name)\n        if budget:budget.check(reserve)")
s=s.replace("        for name,record in read(ROOT/'EXTERNAL-FILES.json').items():require(sha(name)==record['sha256'],'external drift '+name)","        for name,record in read(ROOT/'EXTERNAL-FILES.json').items():\n            if budget:budget.check(reserve)\n            require(sha(name)==record['sha256'],'external drift '+name)\n            if budget:budget.check(reserve)")
s=s.replace('def terminal_verdict(actor_exited,job_active,ports_free,forced,exit_code,actor_status):\n    clean=actor_exited and job_active==0 and ports_free','def terminal_verdict(actor_exited,job_active,ports_free,forced,exit_code,actor_status,roots_terminal=True,handles_closed=True,metadata_valid=True,within_budget=True):\n    clean=actor_exited is True and job_active==0 and ports_free is True and roots_terminal is True and handles_closed is True and metadata_valid is True')
s=s.replace("clean and not forced and exit_code==0 and actor_status=='PASS'","clean and not forced and exit_code==0 and actor_status=='PASS' and within_budget")
s=s.replace("    deadline=float(os.environ['MEMO891_ACTOR_DEADLINE'])","    deadline=float(os.environ['MEMO891_ACTOR_DEADLINE'])\n    budget=Budget(1,deadline);budget.wall_end=deadline;budget.mono_end=float(os.environ['MEMO891_INNER_MONO_DEADLINE'])")
s=s.replace('    def check():\n        registry(g);disk_check(plan)','    def check():\n        budget.check();registry(g);disk_check(plan)')
s=s.replace("if marker.get('active'):require(time.time()<marker['deadline_unix'],'per-arm total budget exceeded')","if marker.get('active'):require(time.time()<marker['deadline_unix'] and time.monotonic()<marker['deadline_mono'],'per-arm dual total budget exceeded')")
s=s.replace("MEMO_CPU_PROFILE='0',MEMO891_RUN_ROOT", "GOMAXPROCS='4',MEMO_CPU_PROFILE='0',MEMO891_RUN_ROOT")
s=s.replace("'peak_tree_rss_mib':plan['limits']['peak_tree_rss_mib']","'job_private_commit_mib':plan['limits']['job_private_commit_mib'],'sampled_rss_threshold_mib':plan['limits']['sampled_actor_plus_identified_job_rss_threshold_mib']")
s=s.replace("engine=None;result={'status':'FAIL','native':'STARTED','error':None}","engine=None;result={'status':'FAIL','native':'STARTED','error':None,'native_roots_attempted':False}")
s=s.replace("        engine.run('memo-driver'","        budget.check(60);result['native_roots_attempted']=True\n        engine.run('memo-driver'")
s=s.replace('        verify(full=True)\n        result[\'status\']=\'PASS\'','        verify(full=True,budget=budget)\n        budget.check();result[\'status\']=\'PASS\'')
s=s.replace("        persist_result(a.out/'ACTOR-RESULT.json',result)","        result['budget_after_cleanup']=budget.snapshot()\n        if budget.remaining()<=0:result['status']='FAIL_TOTAL_BUDGET'\n        persist_result(a.out/'ACTOR-RESULT.json',result)\n        if budget.remaining()<=0:\n            result.update(status='FAIL_TOTAL_BUDGET',budget_after_result_write=budget.snapshot());persist_result(a.out/'ACTOR-RESULT.json',result)")
start=s.index('def execute(a):');end=s.index('def main():',start)
body='''def root_exit_proof(actor_result,journal,job_active):
    if actor_result.get('native_roots_attempted') is False:return True
    if not isinstance(journal,list):return False
    if not journal:return False # attempted native entry without created-root evidence
    for row in journal:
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
        job_name='Local\\\\RouteCacheMemo891-'+g['nonce'];job=win32job.CreateJobObject(None,job_name)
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
                budget.check(15);require(not expired.is_set(),'independent budget deadline');registry(g);disk_check(plan);time.sleep(.25)
            proc.wait();budget.check()
    except BaseException as e:error('execute',e)
    finally:
        # No metadata read/write/query exception may bypass these cleanup paths.
        try:
            if proc is not None and attempt('actor poll',proc.poll) is None:
                forced=True
                if job is not None:attempt('terminate owned Job',lambda:win32job.TerminateJobObject(job,125))
                attempt('terminate retained actor HANDLE',proc.kill)
                attempt('wait retained actor HANDLE',lambda:proc.wait(timeout=max(.1,min(5,max(0,budget.remaining())))))
            if job is not None:
                accounting=attempt('initial Job accounting',lambda:win32job.QueryInformationJobObject(job,win32job.JobObjectBasicAccountingInformation))
                if accounting is None or accounting.get('ActiveProcesses')!=0:
                    forced=True;attempt('cleanup Job termination',lambda:win32job.TerminateJobObject(job,125))
                    end=time.monotonic()+max(.1,min(5,max(0,budget.remaining())))
                    while time.monotonic()<end:
                        accounting=attempt('terminal Job accounting',lambda:win32job.QueryInformationJobObject(job,win32job.JobObjectBasicAccountingInformation))
                        if accounting is not None and accounting.get('ActiveProcesses')==0:break
                        time.sleep(.05)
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
                journal=attempt('read all post-Create roots',lambda:read(out/'POST-CREATE-ROOTS.json'))
            try:free_ports(plan['runtime_ports']);ports=True
            except BaseException as e:ports=False;error('terminal ports',e)
        except BaseException as e:error('unexpected cleanup branch',e);terminal=False
        finally:
            if watchdog is not None:
                attempt('watchdog cancel',watchdog.cancel);attempt('watchdog join',lambda:watchdog.join(2))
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
    state,status=terminal_verdict(terminal,active,ports,forced,rc,actor_result.get('status'),roots_ok,handles_closed,True,within and not errors)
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

'''
s=s[:start]+body+s[end:];ast.parse(s);p.write_text(s,encoding='utf-8')
p=P/'support/guard891.py';s=p.read_text(encoding='utf-8');s=s.replace("now=time.time();deadline=now+plan['limits']['per_arm_seconds']","now=time.time();deadline=now+plan['limits']['per_arm_seconds'];mono_deadline=time.monotonic()+plan['limits']['per_arm_seconds']")
s=s.replace("if deadline>float(os.environ['MEMO891_INNER_DEADLINE'])", "if deadline>float(os.environ['MEMO891_INNER_DEADLINE']) or mono_deadline>float(os.environ['MEMO891_INNER_MONO_DEADLINE'])")
s=s.replace("'deadline_unix':deadline}","'deadline_unix':deadline,'deadline_mono':mono_deadline}");ast.parse(s);p.write_text(s,encoding='utf-8')
print('Dual-clock total, unconditional independent HANDLE cleanup, unknown/blocking return prepared.')
