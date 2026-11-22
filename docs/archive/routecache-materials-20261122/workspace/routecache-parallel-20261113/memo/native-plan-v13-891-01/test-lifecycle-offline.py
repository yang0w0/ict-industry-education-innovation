"""Fault injection with fake native HANDLEs/APIs only; no Windows Job/process/probe."""
import copy,importlib.util,pathlib,sys,tempfile,time,types,unittest
from unittest.mock import patch
import controller as c
from support.budget891 import Budget
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent/'support'))
import owned_job as owned

class DualClock(unittest.TestCase):
    def test_wall_rollback_cannot_extend_monotonic_budget(self):
        b=Budget(10,100,0,0)
        with patch('time.time',return_value=-100),patch('time.monotonic',return_value=11),self.assertRaises(TimeoutError):b.check()
    def test_wall_expiry_alone_fails(self):
        b=Budget(100,10,0,0)
        with patch('time.time',return_value=11),patch('time.monotonic',return_value=1),self.assertRaises(TimeoutError):b.check()
    def test_wait_cap_is_nonnegative_and_cannot_exceed_current_dual_remainder(self):
        b=Budget(10,100,0,0)
        with patch('time.time',return_value=1),patch('time.monotonic',return_value=9.999):self.assertLessEqual(b.wait_seconds(3),.001001)
        with patch('time.time',return_value=1),patch('time.monotonic',return_value=11):self.assertEqual(b.wait_seconds(3),0)
    def test_overrun_after_cleanup_cannot_pass(self):
        self.assertEqual(c.terminal_verdict(True,0,True,False,0,'PASS',within_budget=False),('RELEASED','FAIL'))
    def test_unknown_metadata_or_unassigned_root_blocks_release(self):
        self.assertEqual(c.terminal_verdict(True,0,True,False,0,'PASS',metadata_valid=False),('BLOCKED_CLEANUP','FAIL'))
        self.assertFalse(c.root_exit_proof({'native_roots_attempted':True},[{'identity':{'pid':7,'creation_filetime_100ns':10},'assigned_to_owned_job':False,'terminal':False}],0))

class Handle:
    def __init__(self,name,events,fail=None):self.name=name;self.events=events;self.fail=fail;self.closed=False;self.dead=False;self.assigned=False
    def Close(self):
        self.events.append(('close',self.name))
        if self.fail==self.name:self.fail=None;raise OSError('injected Close '+self.name)
        self.closed=True

class NoThread:
    def __init__(self,*a,**k):pass
    def start(self):pass
    def join(self,*a):pass
    def cancel(self):pass
    def is_alive(self):return False

class PostCreate(unittest.TestCase):
    def run_fault(self,fail,unknown=False,after_create=None,drop_on_join=False,entry_cleanup=False,initial_remaining=1000):
        events=[];hp=Handle('hp',events);ht=Handle('ht',events,fail);readers=[];writers=[]
        remaining=[float(initial_remaining)]
        e=owned.Engine.__new__(owned.Engine);e.remaining=lambda:remaining[0];e.failure=None;e.job_forced=False;e.created_roots=[];e.handles=[];e.steps=[];e.job='OWNED';e.k=object();e.env={};e.out=pathlib.Path('OFFLINE-VIRTUAL')
        def pipe(*a):
            i=len(writers);rd=Handle('rd'+str(i),events);wr=Handle('wr'+str(i),events,fail);readers.append(rd);writers.append(wr);return rd,wr
        stdin=Handle('stdin',events,fail)
        def terminate(hp,code):events.append(('terminate',hp.name));hp.dead=True
        def wait(hp,ms):
            events.append(('wait',hp.name,ms));self.assertLessEqual(ms,max(0,remaining[0])*1000)
            if ms>0 and drop_on_join:remaining[0]=max(0,remaining[0]-ms/1000)
            return 258 if unknown or not hp.dead else 0
        def create(*a):
            if after_create is not None:remaining[0]=after_create
            return hp,ht,77,78
        e.con=types.SimpleNamespace(STARTF_USESHOWWINDOW=1,HANDLE_FLAG_INHERIT=1,GENERIC_READ=1,FILE_SHARE_READ=1,FILE_SHARE_WRITE=2,OPEN_EXISTING=1,WAIT_OBJECT_0=0)
        e.api=types.SimpleNamespace(SetHandleInformation=lambda *a:None)
        e.security=types.SimpleNamespace(SECURITY_ATTRIBUTES=lambda:types.SimpleNamespace())
        e.pipe=types.SimpleNamespace(CreatePipe=pipe)
        e.file=types.SimpleNamespace(CreateFile=lambda *a:stdin)
        def assign(job,hp):hp.assigned=True;events.append(('assign',hp.name))
        e.jobs=types.SimpleNamespace(AssignProcessToJobObject=assign,IsProcessInJob=lambda hp,j:hp.assigned,TerminateJobObject=lambda *a:events.append(('terminate_job',)))
        e.event=types.SimpleNamespace(WaitForSingleObject=wait)
        e.process=types.SimpleNamespace(STARTUPINFO=lambda:types.SimpleNamespace(),STARTF_USESTDHANDLES=1,CREATE_SUSPENDED=1,CREATE_NEW_CONSOLE=2,CREATE_UNICODE_ENVIRONMENT=4,CreateProcess=create,TerminateProcess=terminate,GetExitCodeProcess=lambda h:125,GetProcessTimes=lambda h:{},ResumeThread=lambda h:events.append(('resume',)))
        e.identify=lambda *a:{'pid':77,'creation_filetime_100ns':100,'source':'fake actual HANDLE','units':'ticks','instance_id':1,'create_time':1}
        e._pump=lambda *a:None;e.progress=lambda:None
        def identity(k,h):return {'pid':77,'creation_filetime_100ns':100,'exit_filetime_100ns':200 if h.dead else 0}
        test=self
        class Pump(NoThread):
            def join(self,timeout):
                test.assertLessEqual(timeout,max(0,remaining[0]));events.append(('pump_join',timeout))
                if drop_on_join:remaining[0]=0
            def is_alive(self):return drop_on_join
        with patch.object(owned,'kernel_identity',identity),patch.object(owned,'save',lambda *a:None),patch.object(owned.threading,'Thread',Pump),self.assertRaises(OSError if fail=='ht' else RuntimeError):e.spawn('fault',['fake.exe'],pathlib.Path('.'),cleanup=entry_cleanup)
        self.assertTrue(hp.closed);self.assertTrue(ht.closed);self.assertTrue(stdin.closed);self.assertTrue(all(h.closed for h in readers+writers))
        expected=3000 if after_create is None else int(1000*min(3,max(0,after_create)))
        self.assertIn(('terminate','hp'),events);self.assertIn(('wait','hp',expected),events)
        self.assertLess(events.index(('wait','hp',expected)),events.index(('close','hp')))
        self.assertEqual(e.handles,[])
        return e,events
    def test_writer_close_failure_waits_unassigned_actual_root_before_close(self):
        e,events=self.run_fault('wr0')
        self.assertFalse(e.created_roots[0]['assigned_to_owned_job']);self.assertTrue(e.created_roots[0]['terminal'])
        self.assertFalse(any(x[0]=='assign' for x in events))
    def test_post_resume_thread_handle_close_failure_terminates_assigned_job_and_root(self):
        e,events=self.run_fault('ht');self.assertIn(('terminate_job',),events);self.assertTrue(e.created_roots[0]['terminal'])
    def test_unknown_unassigned_wait_cannot_be_replaced_by_empty_job(self):
        e,events=self.run_fault('wr0',True)
        self.assertFalse(c.root_exit_proof({'native_roots_attempted':True},e.created_roots,0))
    def test_budget_exhausted_after_create_only_polls_unassigned_root_and_keeps_unknown(self):
        e,events=self.run_fault('wr0',True,after_create=0)
        self.assertEqual(e.created_roots[0]['actual_handle_wait_timeout_ms'],0)
        self.assertFalse(c.root_exit_proof({'native_roots_attempted':True},e.created_roots,0))
    def test_remainder_drop_between_cleanup_joins_cannot_reuse_old_timeout(self):
        e,events=self.run_fault('ht',True,after_create=4,drop_on_join=True)
        self.assertEqual([x[1] for x in events if x[0]=='pump_join'],[1,0])
        self.assertFalse(e.created_roots[0]['post_create_pumps_terminal'])
        self.assertFalse(c.root_exit_proof({'native_roots_attempted':True},e.created_roots,0))
    def test_cleanup_entry_with_only_four_seconds_does_not_reserve_three_second_wait_after_drop(self):
        e,events=self.run_fault('wr0',True,after_create=.0005,entry_cleanup=True,initial_remaining=4)
        self.assertEqual(e.created_roots[0]['actual_handle_wait_timeout_ms'],0)
        self.assertFalse(c.root_exit_proof({'native_roots_attempted':True},e.created_roots,0))

class SupervisorFailures(unittest.TestCase):
    def simulate(self,fault):
        events=[];hp=Handle('actor_hp',events);job=Handle('job',events);published=[];saved=[]
        phase={'order':['guard-only','memo-only']};plan={'limits':{'total_seconds':1500,'return_reserve_seconds':120},'runtime_ports':[],'phases':{'pilot2':phase}}
        g={'nonce':'f'*32,'run_id':'offline-fake','expires_unix':time.time()+5000}
        proc=types.SimpleNamespace(_handle=hp,returncode=0,poll=lambda:0,wait=lambda **kw:0,kill=lambda:events.append(('actor_kill',)))
        def query(j,kind):
            if kind==1:
                if fault=='job_query':raise OSError('injected Job query')
                return {'ActiveProcesses':0}
            return {'BasicLimitInformation':{'LimitFlags':0}}
        jobs=types.SimpleNamespace(CreateJobObject=lambda *a:job,QueryInformationJobObject=query,SetInformationJobObject=lambda *a:None,IsProcessInJob=lambda *a:False,TerminateJobObject=lambda *a:events.append(('terminate_job',)),JobObjectBasicAccountingInformation=1,JobObjectExtendedLimitInformation=2,JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE=1)
        roots=[{'identity':{'pid':77,'creation_filetime_100ns':100},'assigned_to_owned_job':True}]
        def read(p):
            n=pathlib.Path(p).name
            if n=='BINDINGS.json':return {}
            if n=='PLAN.json':return plan
            if n=='ticket.json':return g
            if n=='performance-window.json':return {'state':'RELEASED'}
            if n=='ACTOR-RESULT.json':
                if fault=='actor_json':raise ValueError('injected malformed actor JSON')
                return {'status':'PASS','native_roots_attempted':True}
            if n=='POST-CREATE-ROOTS.json':return roots
            raise AssertionError(n)
        def save(p,v):
            if pathlib.Path(p).name=='RESULT.json' and fault=='result_write':raise OSError('injected RESULT persistence')
            saved.append((pathlib.Path(p).name,copy.deepcopy(v)))
            if pathlib.Path(p).name=='RESULT.json' and fault=='late_result':tick[0]+=2000
        def publish(v):
            if v.get('state')=='RELEASED' and fault=='return_publish':raise OSError('injected final publish')
            published.append(copy.deepcopy(v))
            if v.get('state')=='RELEASED' and fault=='late_return':tick[0]+=2000
        fake_instances=types.SimpleNamespace(configure_kernel=lambda *a:None,kernel_identity=lambda *a:{'pid':77,'creation_filetime_100ns':100,'exit_filetime_100ns':200})
        tick=[1000.0]
        def mono():tick[0]+=.1;return tick[0]
        with tempfile.TemporaryDirectory(prefix='memo891-offline-',dir=c.ROOT.parent) as t:
            tmp=pathlib.Path(t).resolve();self.assertTrue(tmp.is_relative_to(c.ROOT.parent.resolve()))
            a=types.SimpleNamespace(ticket=tmp/'ticket.json',ticket_sha256='h',package_sha256='h',phase='pilot2')
            with patch.object(c,'ROOT',tmp),patch.object(c,'LINE',tmp),patch.object(c,'read',read),patch.object(c,'sha',return_value='h'),patch.object(c,'save',save),patch.object(c,'publish',publish),patch.object(c,'validate_ticket'),patch.object(c,'registry'),patch.object(c,'heavy_check'),patch.object(c,'free_ports'),patch.object(c,'disk_check',return_value={}),patch.object(c,'verify'),patch.object(c.subprocess,'Popen',return_value=proc),patch.object(c.threading,'Timer',NoThread),patch.object(c.time,'sleep'),patch.object(c.time,'monotonic',mono),patch.dict(sys.modules,{'win32job':jobs,'process_instances':fake_instances}),patch('ctypes.WinDLL',return_value=object()):
                rc=c.execute(a)
        self.assertTrue(job.closed,'query/parser/IO fault must not bypass Job.Close')
        if fault!='job_query':self.assertTrue(hp.closed,'actor HANDLE must close independently')
        self.assertNotEqual(rc,0)
        self.assertTrue(published)
        if fault.startswith('late_'):
            self.assertEqual(published[-1]['state'],'RELEASED')
            self.assertEqual(published[-1]['functional_result'],'FAIL_TOTAL_BUDGET')
            self.assertTrue(any(name=='RESULT.json' and str(v.get('status')).startswith('FAIL') for name,v in saved))
        else:self.assertEqual(published[-1]['state'],'BLOCKED_CLEANUP')
    def test_query_exception_keeps_unknown_and_still_closes_job(self):self.simulate('job_query')
    def test_actor_json_error_does_not_skip_both_handle_closures(self):self.simulate('actor_json')
    def test_result_write_error_does_not_skip_closures_or_claim_release(self):self.simulate('result_write')
    def test_return_publish_error_falls_back_to_blocked_unknown(self):self.simulate('return_publish')
    def test_slow_result_write_exhausting_monotonic_budget_cannot_pass(self):self.simulate('late_result')
    def test_slow_final_return_publish_cannot_leave_overdue_pass(self):self.simulate('late_return')

if __name__=='__main__':unittest.main()
