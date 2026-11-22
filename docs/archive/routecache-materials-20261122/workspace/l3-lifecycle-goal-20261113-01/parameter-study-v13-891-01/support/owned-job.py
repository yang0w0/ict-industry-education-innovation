"""Owned Windows Job launcher, adapted from the preserved passed02 executor.

No operating-system work occurs on import; Engine is constructed only after
explicit grant verification. Existing psutil/pywin32 dependencies are frozen.
"""
from pathlib import Path
import ctypes as C
from ctypes import wintypes as W
import json,os,subprocess,sys,threading,time
from json_persistence import save
from process_instances import configure_kernel,kernel_identity,require_owned_root,observe,terminal_event,job_member_pids,settle_accounting
from runtime_safety import Budget,cleanup_created_root,exhaust_cleanup
def directory_bytes(root):
    total=0
    for p in root.rglob('*'):
        try:
            if p.is_file():total+=p.stat().st_size
        except FileNotFoundError:pass # normal transient Go temp/cache rename
    return total

class Engine:
    def __init__(self,root,out,env,expires,limits,lease_check,budget=None):
        import psutil,win32api,win32con,win32event,win32file,win32job,win32pipe,win32process,win32security
        self.psutil=psutil;self.api=win32api;self.con=win32con;self.event=win32event;self.file=win32file;self.jobs=win32job;self.pipe=win32pipe;self.process=win32process;self.security=win32security
        self.root,self.out,self.env,self.limits,self.lease_check=root,out,env,limits,lease_check
        self.parent=psutil.Process();self.begin=self.parent.create_time()
        self.budget=budget or Budget(time.time(),time.monotonic(),limits['wall_seconds'],expires)
        self.deadline=self.budget.wall_deadline
        self.dispatch_deadline=self.deadline-60
        assert self.budget.remaining()>60,'no room for real start/cleanup'
        self.actor={'pid':os.getpid(),'create_time':self.begin,'exe':sys.executable,'cmdline':self.parent.cmdline()}
        self.allowed=self.parent.cpu_affinity()[:limits['cores']];assert len(self.allowed)==limits['cores']
        self.parent.cpu_affinity(self.allowed)
        self.job=win32job.CreateJobObject(None,'');self.port=win32file.CreateIoCompletionPort(-1,None,0,1)
        info=win32job.QueryInformationJobObject(self.job,win32job.JobObjectExtendedLimitInformation)
        info['BasicLimitInformation']['LimitFlags']=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE|win32job.JOB_OBJECT_LIMIT_AFFINITY|win32job.JOB_OBJECT_LIMIT_JOB_MEMORY
        info['BasicLimitInformation']['Affinity']=sum(1<<n for n in self.allowed)
        info['JobMemoryLimit']=limits['job_private_commit_mib']*1024*1024
        win32job.SetInformationJobObject(self.job,win32job.JobObjectExtendedLimitInformation,info)
        self.k=C.WinDLL('kernel32',use_last_error=True)
        configure_kernel(self.k)
        class Association(C.Structure):_fields_=[('key',C.c_size_t),('port',W.HANDLE)]
        self.k.SetInformationJobObject.argtypes=[W.HANDLE,C.c_int,C.c_void_p,W.DWORD];self.k.SetInformationJobObject.restype=W.BOOL
        association=Association(1,int(self.port));assert self.k.SetInformationJobObject(int(self.job),7,C.byref(association),C.sizeof(association)),C.get_last_error()
        self.k.GetQueuedCompletionStatus.argtypes=[W.HANDLE,C.POINTER(W.DWORD),C.POINTER(C.c_size_t),C.POINTER(C.c_void_p),W.DWORD];self.k.GetQueuedCompletionStatus.restype=W.BOOL
        self.limits_readback=win32job.QueryInformationJobObject(self.job,win32job.JobObjectExtendedLimitInformation)
        assert self.limits_readback['JobMemoryLimit']==limits['job_private_commit_mib']*1024*1024
        assert self.limits_readback['BasicLimitInformation']['Affinity']==sum(1<<n for n in self.allowed)
        self.lock=threading.RLock();self.failure=None;self.job_forced=False;self.finished=threading.Event();self.events=[];self.instances=[];self.current={};self.steps=[];self.sockets=[];self.handles=[];self.created_roots=[];self.unattributed_events=[]
        self.peak={'observed_tree_rss':0,'actor_rss':0,'disk_increment':0,'raw_log_bytes':0,'job_private_peak':0};self.initial_disk=directory_bytes(root)
        self.monitor=threading.Thread(target=self._monitor,daemon=True);self.monitor.start()
        self.watchdog=threading.Timer(max(self.budget.remaining()-3,0),lambda:self.fail('independent monotonic/wall deadline',True));self.watchdog.daemon=True;self.watchdog.start()

    def fail(self,reason,kill=True):
        with self.lock:
            if self.failure is None:self.failure={'reason':reason,'observed_unix':time.time()}
        if kill:self.job_forced=True;self.jobs.TerminateJobObject(self.job,125)

    def terminate_owned_job(self):
        self.job_forced=True
        self.jobs.TerminateJobObject(self.job,125)

    def handle_snapshot(self,handle,pid):
        snapshot=kernel_identity(self.k,handle)
        snapshot['member_of_job']=bool(self.jobs.IsProcessInJob(handle,self.job))
        assert snapshot['pid']==pid and snapshot['member_of_job'],'foreign PID/handle refused'
        snapshot['psutil_create_time']=None;snapshot['psutil_source']='fresh psutil.Process(pid); floating seconds, actual precision UNKNOWN; never identity authority'
        try:
            process=self.psutil.Process(pid)
            snapshot.update(psutil_create_time=process.create_time(),ppid=process.ppid(),exe=process.exe(),cmdline=process.cmdline())
        except(self.psutil.NoSuchProcess,self.psutil.AccessDenied) as error:snapshot['psutil_error']=type(error).__name__
        snapshot['create_time']=snapshot['psutil_create_time']
        return snapshot

    def member_snapshot(self,pid):
        handle=self.api.OpenProcess(0x100400,False,pid) # SYNCHRONIZE + QUERY_INFORMATION
        try:return self.handle_snapshot(handle,pid)
        finally:handle.Close()

    def identify(self,pid,kind,handle=None):
        snapshot=None;error=None
        if kind not in ['exit','abnormal_exit']:
            try:snapshot=self.handle_snapshot(handle,pid) if handle is not None else self.member_snapshot(pid)
            except Exception as failure:
                if handle is not None:raise # a root cannot be resumed without its exact owned handle identity
                error=type(failure).__name__+': '+str(failure)
        with self.lock:
            if kind in ['exit','abnormal_exit']:
                for record in self.handles:
                    if record['pid']!=pid:continue
                    native=kernel_identity(self.k,record['hp']);expected=record['root_handle_identity']
                    assert native['pid']==expected['pid'] and native['creation_filetime_100ns']==expected['creation_filetime_100ns'],'retained root handle identity changed'
                    code=self.poll(record);state={'state':'LIVE' if code is None else 'TERMINAL','exit_code':code,'identity':native,'observed_unix':time.time()}
                    record['instance']['last_retained_handle_state']=state
                    if code is not None:record['instance']['retained_handle_terminal']=state
                terminal_event(self.instances,pid,kind,time.time(),self.unattributed_events);return None
            row=observe(self.instances,self.current,pid,kind,snapshot,time.time())
            if error:row['identity_error']=error
            return row

    def require_root_identity(self,record):
        observed=kernel_identity(self.k,record['hp']);observed['member_of_job']=bool(self.jobs.IsProcessInJob(record['hp'],self.job))
        record['row']['last_identity_check']={'expected':record['root_handle_identity'],'observed':observed,'checked_unix':time.time()}
        return require_owned_root(record,observed)

    def remaining_members(self):
        result={'observed_unix':time.time(),'members':[],'errors':[]}
        try:pids=job_member_pids(self.k,self.job)
        except Exception as error:result.update(pid_inventory='UNKNOWN',inventory_error=type(error).__name__+': '+str(error));return result
        for pid in pids:
            try:result['members'].append(self.member_snapshot(pid))
            except Exception as error:result['errors'].append({'pid':pid,'identity':'UNKNOWN','error':type(error).__name__+': '+str(error)})
        return result

    def drain_events(self):
        while True:
            msg=W.DWORD();key=C.c_size_t();pid=C.c_void_p()
            ok=self.k.GetQueuedCompletionStatus(int(self.port),C.byref(msg),C.byref(key),C.byref(pid),0)
            if not ok:break
            self.events.append({'message':msg.value,'pid':pid.value or 0,'observed_unix':time.time()})
            if msg.value==6:self.identify(pid.value,'new_process')
            elif msg.value in [7,8]:self.identify(pid.value,'exit' if msg.value==7 else 'abnormal_exit')
            elif msg.value in [9,10]:self.fail('kernel job memory limit notification')

    def _monitor(self):
        last=0
        try:
            while not self.finished.wait(.02):
                self.drain_events();rss=self.parent.memory_info().rss;self.peak['actor_rss']=max(self.peak['actor_rss'],rss);live=set()
                with self.lock:rows=list(self.current.values())
                for row in rows:
                    try:
                        p=self.psutil.Process(row['pid'])
                        if p.create_time()==row.get('create_time') and p.is_running():rss+=p.memory_info().rss;live.add(p.pid)
                    except(self.psutil.NoSuchProcess,self.psutil.AccessDenied):pass
                self.peak['observed_tree_rss']=max(self.peak['observed_tree_rss'],rss)
                if rss>self.limits['sampled_tree_rss_threshold_mib']*1024*1024:self.fail('observed sampled RSS threshold')
                if self.budget.remaining()<=3:self.fail('monotonic/wall deadline')
                if time.monotonic()-last>=.5:
                    growth=max(directory_bytes(self.root)-self.initial_disk,0);self.peak['disk_increment']=max(self.peak['disk_increment'],growth)
                    if growth>self.limits['disk_increment_mib']*1024*1024:self.fail('disk increment threshold')
                    self.lease_check()
                    for connection in self.psutil.net_connections(kind='inet'):
                        if connection.pid in live:
                            self.sockets.append({'pid':connection.pid,'status':connection.status,'local':list(connection.laddr),'remote':list(connection.raddr),'observed_unix':time.time()})
                            for address in [connection.laddr,connection.raddr]:
                                if address and address.ip not in ['127.0.0.1','::1']:self.fail('non-loopback owned socket')
                    last=time.monotonic()
            self.drain_events()
        except BaseException as e:self.fail('monitor failure: '+repr(e))

    def _pump(self,handle,path):
        try:
            with path.open('xb') as stream:
                while True:
                    try:_,data=self.file.ReadFile(handle,65536)
                    except BaseException as e:
                        if getattr(e,'winerror',getattr(e,'args',[0])[0]) not in [109,232]:self.fail('log pipe read failure: '+repr(e))
                        break
                    if not data:break
                    with self.lock:
                        if self.peak['raw_log_bytes']+len(data)>self.limits['log_mib']*1024*1024:self.fail('raw log hard cap');break
                        self.peak['raw_log_bytes']+=len(data);stream.write(data);stream.flush()
        except BaseException as e:self.fail('raw log writer failure: '+repr(e))
        finally:handle.Close()

    def spawn(self,name,argv,cwd,service=False,env=None,cleanup=False):
        assert self.failure is None and self.budget.remaining()>(3 if cleanup else 60),'dispatch stopped/deadline reserve'
        readers=[];writers=[];si=self.process.STARTUPINFO();si.dwFlags=self.process.STARTF_USESTDHANDLES|self.con.STARTF_USESHOWWINDOW;si.wShowWindow=0
        sa=self.security.SECURITY_ATTRIBUTES();sa.bInheritHandle=True
        for suffix in ['stdout','stderr']:
            rd,wr=self.pipe.CreatePipe(sa,0);self.api.SetHandleInformation(rd,self.con.HANDLE_FLAG_INHERIT,0);readers.append((rd,self.out/'logs'/f'{name}.{suffix}.log'));writers.append(wr)
        si.hStdOutput,si.hStdError=writers
        si.hStdInput=self.file.CreateFile('NUL',self.con.GENERIC_READ,self.con.FILE_SHARE_READ|self.con.FILE_SHARE_WRITE,sa,self.con.OPEN_EXISTING,0,None)
        flags=self.process.CREATE_SUSPENDED|self.process.CREATE_NEW_CONSOLE|self.process.CREATE_UNICODE_ENVIRONMENT
        record=None
        try:
            hp,ht,pid,tid=self.process.CreateProcess(None,subprocess.list2cmdline(argv),None,None,True,flags,env or self.env,str(cwd),si)
            record={'hp':hp,'ht':ht,'pid':pid,'assigned':False,'ht_closed':False,'name':name}
            self.created_roots.append(record) # before ANY post-Create close/query/assignment
            close_errors=exhaust_cleanup([('writer/stdin',h.Close) for h in writers+[si.hStdInput]])
            if close_errors:raise RuntimeError('post-Create pipe close failed: '+repr(close_errors))
            self.jobs.AssignProcessToJobObject(self.job,hp);record['assigned']=True
            instance=self.identify(pid,'root_suspended_before_resume',hp)
            pumps=[threading.Thread(target=self._pump,args=pair,daemon=True) for pair in readers]
            for pump in pumps:pump.start()
            identity={key:instance[key] for key in ['pid','creation_filetime_100ns','source','units']}
            row={'name':name,'argv':argv,'cwd':str(cwd),'pid':pid,'create_time':instance.get('create_time'),'root_handle_identity':identity,'instance_id':instance['instance_id'],
                 'dispatch_started_unix':time.time(),'kernel_times_before_resume':self.process.GetProcessTimes(hp),'service':service,'forced':False}
            record.update(pumps=pumps,row=row,instance=instance,root_handle_identity=identity)
            self.handles.append(record);self.steps.append(row)
            self.process.ResumeThread(ht);ht.Close();record['ht_closed']=True;row['resumed_unix']=time.time()
            self.progress();return record
        except BaseException:
            if record is not None:
                cleanup_created_root(record,lambda hp:self.process.TerminateProcess(hp,125),
                    self.terminate_owned_job,
                    lambda hp,seconds:self.event.WaitForSingleObject(hp,int(seconds*1000)),self.poll,self.budget.remaining)
            exhaust_cleanup([('pipe',h.Close) for h in writers+[si.hStdInput]+[h for h,_ in readers]])
            raise

    def progress(self):save(self.out/'COMMAND-PROGRESS.json',{'steps':self.steps,'first_failure':self.failure})
    def poll(self,record):
        return None if self.event.WaitForSingleObject(record['hp'],0)==self.con.WAIT_TIMEOUT else self.process.GetExitCodeProcess(record['hp'])
    def wait(self,record,allowed=(0,),first_failure_path=None):
        while self.poll(record) is None:
            if first_failure_path and first_failure_path.is_file():
                self.fail('original command reported unexpected native failure',False);self.process.TerminateProcess(record['hp'],125);record['row']['forced']=True
            if self.failure:self.job_forced=True;self.jobs.TerminateJobObject(self.job,125)
            if self.budget.remaining()<=0:raise TimeoutError('root exit unobserved at total deadline; keep lease held')
            self.event.WaitForSingleObject(record['hp'],max(0,min(50,int(self.budget.remaining()*1000))))
        row=record['row'];row.update(exit_code=self.poll(record),ended_unix=time.time(),kernel_times_after_exit=self.process.GetProcessTimes(record['hp']))
        record['instance']['retained_handle_terminal']={'exit_code':row['exit_code'],'identity':kernel_identity(self.k,record['hp']),'observed_unix':row['ended_unix']}
        for pump in record['pumps']:pump.join(max(0,min(3,self.budget.remaining())))
        if any(p.is_alive() for p in record['pumps']):self.fail('log pump did not finish')
        self.progress()
        if row['exit_code'] not in allowed:self.fail(f"{row['name']} unexpected exit {row['exit_code']}",False)
        if self.failure:raise RuntimeError(self.failure['reason'])
        return row
    def run(self,name,argv,cwd,allowed=(0,),env=None,cleanup=False):return self.wait(self.spawn(name,argv,cwd,env=env,cleanup=cleanup),allowed)

    def close(self):
        result=None;close_error=None
        try:
            result=self._close()
        except BaseException as e:
            close_error=repr(e)
        finally:
            # Query/persistence failures cannot bypass any retained root or Job cleanup.
            terminal=[]
            def roots():
                for record in self.created_roots:
                    terminal.append(cleanup_created_root(record,lambda hp:self.process.TerminateProcess(hp,125),
                        self.terminate_owned_job,
                        lambda hp,seconds:self.event.WaitForSingleObject(hp,int(seconds*1000)),self.poll,self.budget.remaining))
            def job_cleanup():
                if self.jobs.QueryInformationJobObject(self.job,self.jobs.JobObjectBasicAccountingInformation)['ActiveProcesses']:
                    self.job_forced=True;self.jobs.TerminateJobObject(self.job,125)
            errors=exhaust_cleanup([('watchdog cancel',self.watchdog.cancel),('stop monitor',self.finished.set),
                ('retained roots',roots),('job query/terminate',job_cleanup)])
            if any(e['action']=='job query/terminate' for e in errors):
                self.job_forced=True
                errors+=exhaust_cleanup([('job terminate after query failure',lambda:self.jobs.TerminateJobObject(self.job,125))])
            errors+=exhaust_cleanup([('monitor join',lambda:self.monitor.join(max(0,min(1,self.budget.remaining()))))])
            result=result or {'actor':self.actor,'all_job_processes_terminal':None,'steps':self.steps}
            result.update(all_started_roots_terminal=all(x['terminal'] for x in terminal),
                all_started_root_cleanup=terminal,close_error=close_error,unconditional_cleanup_errors=errors,
                all_started_root_cleanup_history=[r.get('cleanup_attempts',[]) for r in self.created_roots],
                job_forced_at_any_time=self.job_forced,budget=self.budget.snapshot())
            if close_error or errors:result['first_failure']=result.get('first_failure') or {'reason':'cleanup diagnostic/query/close failure'}
            handles=[r['hp'] for r in self.created_roots]+[r['ht'] for r in self.created_roots if not r.get('ht_closed')]+[self.job,self.port]
            errors+=exhaust_cleanup([('retained handle close',h.Close) for h in handles])
            if errors:result['all_job_processes_terminal']=None
            self.close_result=result
        return result

    def _close(self):
        root_terminals=[{'pid':record['pid'],'identity':kernel_identity(self.k,record['hp']),'exit_code':self.poll(record),'assigned':record.get('assigned')} for record in self.created_roots]
        all_expected_roots_terminal=all(row['exit_code']==0 for row in root_terminals)
        before_members=self.remaining_members()
        settlement=settle_accounting(lambda:self.jobs.QueryInformationJobObject(self.job,self.jobs.JobObjectBasicAccountingInformation),
            time.monotonic,self.finished.wait,time.monotonic()+max(0,self.budget.remaining()),all_expected_roots_terminal and self.failure is None,lambda:self.failure is not None or self.budget.remaining()<=0)
        after_members=self.remaining_members()
        forced=settlement['termination_required']
        if forced:self.job_forced=True;self.jobs.TerminateJobObject(self.job,125)
        until=time.monotonic()+max(0,min(10,self.budget.remaining()))
        while time.monotonic()<until and self.jobs.QueryInformationJobObject(self.job,self.jobs.JobObjectBasicAccountingInformation)['ActiveProcesses']:
            self.finished.wait(.02)
        self.watchdog.cancel();self.finished.set();self.monitor.join(max(0,min(3,self.budget.remaining())))
        if self.monitor.is_alive():self.fail('monitor did not join')
        else:self.drain_events()
        accounting=self.jobs.QueryInformationJobObject(self.job,self.jobs.JobObjectBasicAccountingInformation)
        info=self.jobs.QueryInformationJobObject(self.job,self.jobs.JobObjectExtendedLimitInformation)
        self.peak['job_private_peak']=info['PeakJobMemoryUsed']
        actor_cpu=self.parent.cpu_times()
        result={'actor':self.actor,'first_failure':self.failure,'steps':self.steps,'job_accounting':accounting,'job_limits':self.limits_readback,
                'natural_job_settlement':settlement,'root_handle_terminal_snapshots':root_terminals,'members_before_settlement':before_members,'members_after_settlement_before_force':after_members,
                'limits_after':info,'peak':self.peak,'cleanup_job_termination_required':forced,'job_forced_at_any_time':self.job_forced,
                'all_job_processes_terminal':accounting['ActiveProcesses']==0,
                'unknown_creation_identities':sum(r['creation_identity']=='UNKNOWN' for r in self.instances),
                'RSS_bound':'sampled RSS, not strict full-tree peak; kernel job memory/affinity/membership and ActiveProcesses0 separately recorded',
                'resource_semantics':{'kernel_job_limit':'aggregate private commit, not RSS',
                    'job_private_commit_limit_mib':self.limits['job_private_commit_mib'],
                    'sampled_tree_rss_threshold_mib':self.limits['sampled_tree_rss_threshold_mib'],
                    'controller_actor_outside_job':True,'controller_actor_cpu_seconds_to_close':actor_cpu.user+actor_cpu.system,
                    'controller_actor_rss_peak_is_sampled':True},
                'controller_process_exit':'PENDING_EXTERNAL_FINALIZE'}
        self.close_result=result
        save(self.out/'PROCESS-EVENTS.json',self.events);save(self.out/'PROCESS-IDENTITIES.json',self.instances);save(self.out/'UNATTRIBUTED-JOB-EVENTS.json',self.unattributed_events);save(self.out/'SOCKET-OBSERVATIONS.json',self.sockets)
        return result
