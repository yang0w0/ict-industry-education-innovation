"""Repair ONLY copied891 runtime; never construct an Engine or launch anything."""
import ast,pathlib
P=pathlib.Path(__file__).resolve().parent/'native-plan-v13-891-01'
p=P/'support/owned_job.py';s=p.read_text(encoding='utf-8')
s=s.replace("self.dispatch_deadline=self.deadline-60","self.mono_deadline=float(os.environ['MEMO891_INNER_MONO_DEADLINE'])\n        self.dispatch_deadline=self.deadline-60")
s=s.replace("assert time.time()<self.dispatch_deadline,'no room for real start/cleanup'","assert self.remaining()>60,'no room for real start/cleanup'")
s=s.replace("limits['peak_tree_rss_mib']","limits['job_private_commit_mib']")
s=s.replace("self.limits['job_private_commit_mib']*1024*1024:self.fail('observed RSS threshold')","self.limits['sampled_rss_threshold_mib']*1024*1024:self.fail('sampled actor plus identified Job RSS threshold')")
s=s.replace("'observed_tree_rss'","'observed_actor_plus_identified_job_rss'")
s=s.replace("self.monitor=threading.Thread(target=self._monitor,daemon=True)","self.created_roots=[];save(self.out/'POST-CREATE-ROOTS.json',self.created_roots)\n        self.monitor=threading.Thread(target=self._monitor,daemon=True)")
s=s.replace("max(self.deadline-time.time()-3,0)","max(self.remaining()-3,0)")
s=s.replace("    def fail(self,reason,kill=True):","    def remaining(self):return min(self.deadline-time.time(),self.mono_deadline-time.monotonic())\n\n    def fail(self,reason,kill=True):")
s=s.replace("if time.time()>=self.deadline-3:self.fail('wall deadline')","if self.remaining()<=3:self.fail('wall expiry or monotonic deadline')")
start=s.index('    def spawn(');end=s.index('    def progress(',start)
spawn='''    def spawn(self,name,argv,cwd,service=False,env=None,cleanup=False):
        assert self.failure is None and self.remaining()>(3 if cleanup else 60),'dispatch stopped/dual deadline reserve'
        readers=[];writers=[];stdin=None;hp=ht=None;record=None;root=None;pumps=[];assigned=False;success=False
        def close_all(handles):
            errors=[]
            for handle in handles:
                if handle is None:continue
                try:handle.Close()
                except BaseException as e:errors.append(repr(e))
            return errors
        try:
            si=self.process.STARTUPINFO();si.dwFlags=self.process.STARTF_USESTDHANDLES|self.con.STARTF_USESHOWWINDOW;si.wShowWindow=0
            sa=self.security.SECURITY_ATTRIBUTES();sa.bInheritHandle=True
            for suffix in ['stdout','stderr']:
                rd,wr=self.pipe.CreatePipe(sa,0);self.api.SetHandleInformation(rd,self.con.HANDLE_FLAG_INHERIT,0)
                readers.append((rd,self.out/'logs'/f'{name}.{suffix}.log'));writers.append(wr)
            si.hStdOutput,si.hStdError=writers
            stdin=self.file.CreateFile('NUL',self.con.GENERIC_READ,self.con.FILE_SHARE_READ|self.con.FILE_SHARE_WRITE,sa,self.con.OPEN_EXISTING,0,None);si.hStdInput=stdin
            flags=self.process.CREATE_SUSPENDED|self.process.CREATE_NEW_CONSOLE|self.process.CREATE_UNICODE_ENVIRONMENT
            hp,ht,pid,tid=self.process.CreateProcess(None,subprocess.list2cmdline(argv),None,None,True,flags,env or self.env,str(cwd),si)
            # Every post-Create operation, including pipe/stdin Close and JSON,
            # is inside this transaction with the actual hp/ht still owned.
            root={'name':name,'pid':pid,'assigned_to_owned_job':False,'terminal':False,'state':'SUSPENDED_POST_CREATE','identity':None}
            self.created_roots.append(root)
            root['identity']=kernel_identity(self.k,hp);save(self.out/'POST-CREATE-ROOTS.json',self.created_roots)
            errors=close_all(writers+[stdin])
            if errors:raise RuntimeError('post-Create writer/stdin close: '+str(errors))
            writers=[];stdin=None
            self.jobs.AssignProcessToJobObject(self.job,hp);assigned=True
            root['assigned_to_owned_job']=bool(self.jobs.IsProcessInJob(hp,self.job))
            assert root['assigned_to_owned_job'],'actual Job assignment not confirmed'
            save(self.out/'POST-CREATE-ROOTS.json',self.created_roots)
            instance=self.identify(pid,'root_suspended_before_resume',hp)
            pumps=[threading.Thread(target=self._pump,args=pair,daemon=True) for pair in readers]
            for pump in pumps:pump.start()
            identity={key:instance[key] for key in ['pid','creation_filetime_100ns','source','units']}
            row={'name':name,'argv':argv,'cwd':str(cwd),'pid':pid,'create_time':instance.get('create_time'),'root_handle_identity':identity,'instance_id':instance['instance_id'],
                 'dispatch_started_unix':time.time(),'kernel_times_before_resume':self.process.GetProcessTimes(hp),'service':service,'forced':False}
            self.steps.append(row)
            record={'hp':hp,'pid':pid,'pumps':pumps,'row':row,'instance':instance,'root_handle_identity':identity,'post_create':root};self.handles.append(record)
            assert self.remaining()>3,'dual deadline before ResumeThread'
            self.process.ResumeThread(ht);row['resumed_unix']=time.time();root['state']='ASSIGNED_RESUMED'
            ht.Close();ht=None;self.progress();save(self.out/'POST-CREATE-ROOTS.json',self.created_roots)
            success=True;return record
        except BaseException:
            if hp is not None:
                failures=[]
                # An unassigned suspended root is outside Job accounting. Its
                # retained HANDLE must be terminated AND waited independently.
                if assigned:
                    try:self.job_forced=True;self.jobs.TerminateJobObject(self.job,125)
                    except BaseException as e:failures.append('Job termination '+repr(e))
                try:
                    if self.event.WaitForSingleObject(hp,0)!=self.con.WAIT_OBJECT_0:self.process.TerminateProcess(hp,125)
                except BaseException as e:failures.append('root termination '+repr(e))
                try:
                    waited=self.event.WaitForSingleObject(hp,3000)
                    terminal=waited==self.con.WAIT_OBJECT_0
                    if root is not None:
                        root.update(terminal=terminal,state='TERMINAL' if terminal else 'UNKNOWN_ROOT_EXIT',actual_handle_wait_result=waited,
                                    exit_code=self.process.GetExitCodeProcess(hp) if terminal else None,terminal_identity=kernel_identity(self.k,hp))
                except BaseException as e:
                    failures.append('retained HANDLE wait/identity '+repr(e))
                    if root is not None:root.update(terminal=False,state='UNKNOWN_ROOT_EXIT')
                if root is not None:
                    root['abort_errors']=failures
                    try:save(self.out/'POST-CREATE-ROOTS.json',self.created_roots)
                    except BaseException as e:self.failure={'reason':'root cleanup journal UNKNOWN '+repr(e),'observed_unix':time.time()}
                if record in self.handles:self.handles.remove(record)
            raise
        finally:
            if not success:
                for pump in pumps:
                    try:pump.join(1)
                    except BaseException:pass
                errors=close_all(writers+[stdin,ht]+([] if pumps else [x[0] for x in readers]))
                errors+=close_all([hp])
                if root is not None:
                    root['post_create_handles_close_errors']=errors
                    try:save(self.out/'POST-CREATE-ROOTS.json',self.created_roots)
                    except BaseException:self.failure={'reason':'post-Create cleanup evidence UNKNOWN','observed_unix':time.time()}

'''
s=s[:start]+spawn+s[end:]
s=s.replace("        while self.poll(record) is None:\n", "        failed_wait_deadline=None\n        while self.poll(record) is None:\n            if self.remaining()<=0:self.fail('dual budget exhausted while waiting')\n            if self.failure:\n                if failed_wait_deadline is None:failed_wait_deadline=time.monotonic()+3\n                if time.monotonic()>=failed_wait_deadline:raise TimeoutError('root terminal wait UNKNOWN after owned termination')\n",1)
s=s.replace("        row=record['row'];row.update(","        record['post_create'].update(terminal=True,state='TERMINAL',actual_handle_wait_result=self.con.WAIT_OBJECT_0,terminal_identity=kernel_identity(self.k,record['hp']))\n        save(self.out/'POST-CREATE-ROOTS.json',self.created_roots)\n        row=record['row'];row.update(",1)
s=s.replace("time.time,self.finished.wait,self.deadline,all_expected_roots_terminal", "time.monotonic,self.finished.wait,time.monotonic()+max(0,self.remaining()),all_expected_roots_terminal")
s=s.replace("until=min(time.time()+10,self.deadline)\n        while time.time()<until", "until=time.monotonic()+max(0,min(10,self.remaining()))\n        while time.monotonic()<until")
s=s.replace("'controller_process_exit':'PENDING_EXTERNAL_FINALIZE'", "'controller_process_exit':'PENDING_EXTERNAL_FINALIZE','post_create_roots':self.created_roots,'dual_budget_remaining_seconds':self.remaining(),'process_scope':'JobMemoryLimit is aggregate descendant private commit hard limit, NOT RSS. Actor outside owned Job; sampled RSS includes actor plus identified Job processes and can miss instantaneous peaks. Supervisor is outside this Job/RSS sample and the five retrieval CPU roles; no whole-tree instantaneous peak claim.'")
s=s.replace("'clock_basis'", "'clock_basis'")
ast.parse(s);p.write_text(s,encoding='utf-8')
print('Copied Engine: dual clocks and transactional post-Create HANDLE termination/wait prepared.')
