"""Deterministic control tests; fakes never open a socket or spawn a process."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import contextlib, importlib.util, json, os, socket, sys, threading, time, unittest

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE));sys.path.insert(1,str(BASE/'c32-online-execution-v5-20261106'))
spec=importlib.util.spec_from_file_location('_stop_revision_diagnostic',HERE/'diagnostic.py')
d=importlib.util.module_from_spec(spec);spec.loader.exec_module(d)
from stop_control import StopControl, Cancelled
import stop_control as control_module
from live_inventory_retry_v3 import LiveInventoryFailure

class FakeClock:
    def __init__(self):self.value=0.0;self.lock=threading.Lock()
    def monotonic(self):
        with self.lock:return self.value
    def advance(self,seconds):
        with self.lock:self.value+=seconds
    def sleep(self,seconds):self.advance(seconds);time.sleep(0)

class FakeDeadline:
    def __init__(self,clock,cleanup_seconds=3):
        self.clock=clock;self.end=time.monotonic()+cleanup_seconds;self.work_end=self.end
    def remaining(self,cleanup=False,until=None):
        if cleanup:
            left=self.end-time.monotonic()
            if left<=0:raise TimeoutError('Controlled original cleanup deadline exhausted')
            return left
        return 200-self.clock.monotonic()
    def elapsed(self):return self.clock.monotonic()

class FakeRuntime:
    def __init__(self,root,plan,clock,scenario='success'):
        self.dep=root/'dependencies';self.dep.mkdir();self.deadline=FakeDeadline(clock)
        self.scanner=object();self.capture=SimpleNamespace(count=0,nonhealth=0)
        self.plan=plan;self.scenario=scenario;self.calls=[];self.timeline=[]
        self.close_requested=threading.Event();self.first_scan_entered=threading.Event()
        self.release_scan=threading.Event();self.scan_finished=threading.Event();self.scan_count=0
        self.main_error=RuntimeError('controlled-main-first-error')
        self.scan_error=RuntimeError('controlled-background-first-error')
        self.cleanup_error=RuntimeError('controlled-secondary-close-error')
    def start(self,index):
        if index!=0:raise AssertionError('No restart allowed')
        self.calls.append(('GET','/healthz'));self.capture.count+=1
    def bind_scope(self):pass
    def collector(self,*args,**kwargs):return self
    def collect(self):
        self.scan_count+=1;self.timeline.append('scan_'+str(self.scan_count)+'_entered')
        if self.scan_count==1:self.first_scan_entered.set()
        if self.scenario in ('main_failure','main_failure_close_error'):
            if not self.release_scan.wait(2):raise TimeoutError('Test synchronization release missing')
        if self.scenario=='background_failure':raise self.scan_error
        self.timeline.append('scan_'+str(self.scan_count)+'_returned');self.scan_finished.set()
        return dict(errors=[],complete=True,logical_bytes=1,allocated_bytes=1,gate_bytes=1,retry_attempts=1)
    def monitor(self,*args,**kwargs):
        if self.scenario in ('main_failure','main_failure_close_error'):
            if not self.first_scan_entered.wait(2):raise TimeoutError('First scan never entered')
            raise self.main_error
        if self.scenario=='background_failure':
            if not self.control.stop.wait(2):raise TimeoutError('Expected background failure missing')
            self.control.check('fake-monitor-after-background')
    def close(self):
        self.timeline.append('close_requested');self.close_requested.set()
        if self.scenario=='main_failure_close_error':raise self.cleanup_error
    def logs(self,*args):pass

class FakeWatch:
    def __init__(self,scanner,storage,collection,deadline,output,control=None):
        self.control=control;self.stop=threading.Event();self.errors=[];self.count=0;self.ready=threading.Event()
        outer=self
        class Started(threading.Thread):
            def start(self):
                super().start()
                if not outer.ready.wait(2):raise TimeoutError('Fake watch did not start')
        self.thread=Started(target=self.run,daemon=False)
    def run(self):
        self.ready.set();self.stop.wait(3)
    def close(self):self.stop.set();self.thread.join(1)
    def result(self):
        self.count+=1
        return dict(file_creations=self.count,file_disappearances=self.count,
                    same_path_file_replacements=1,direct_directory_rotations=self.count,errors=self.errors)

class FailedWatch(FakeWatch):
    def run(self):
        error=RuntimeError('controlled-coverage-first-error');self.errors.append(repr(error))
        self.control.fail('coverage',error);self.ready.set();self.stop.wait(3)

class StopControlTests(unittest.TestCase):
    def setUp(self):
        artifact_root=Path(os.environ['STOP_TEST_ARTIFACT_ROOT'])
        self.root=artifact_root/self._testMethodName;self.root.mkdir(parents=True)
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch('subprocess.Popen',side_effect=AssertionError('No process permitted')))
        self.stack.enter_context(patch('socket.socket',side_effect=AssertionError('No network permitted')))
        self.clock=FakeClock();self.events=[];self.rt=None
        self.plan=json.loads((BASE/'c32-online-execution-v5-20261106/qdrant-plan.json').read_text(encoding='utf-8'))
    def tearDown(self):
        if self.rt is not None:
            self.rt.release_scan.set()
            self.events.append(dict(calls=self.rt.calls,scan_count=self.rt.scan_count,timeline=self.rt.timeline,
                                    control=self.rt.control.snapshot() if hasattr(self.rt,'control') else None))
        raw=json.dumps(self.events,ensure_ascii=False,indent=2)+'\n'
        self.assertLessEqual(len(raw.encode('utf-8')),1024**2,'Per-test evidence bound')
        (self.root/'events.json').write_text(raw,encoding='utf-8')
    def configured(self,scenario='success',watch=FakeWatch):
        self.rt=FakeRuntime(self.root,self.plan,self.clock,scenario)
        out=self.root/'output';out.mkdir()
        for n in (1,2):(out/f'full-roots-{n}.json').write_bytes(b'')
        self.stack.enter_context(patch.object(d,'OUT',out))
        self.stack.enter_context(patch.object(d,'REPORT',self.root))
        self.stack.enter_context(patch.object(d,'Watch',watch))
        self.stack.enter_context(patch.object(d,'time',SimpleNamespace(monotonic=self.clock.monotonic,sleep=self.clock.sleep)))
        def fast_wait(control,seconds):
            if scenario=='background_failure':control.stop.wait(2)
            self.clock.advance(seconds);time.sleep(0);return control.stop.is_set()
        self.stack.enter_context(patch.object(StopControl,'wait',fast_wait))
        self.stack.enter_context(patch.object(d,'persist_full_scan_failure',
            side_effect=lambda rt,error,index:dict(actual_error=repr(error),index=index,write_result='FAKE_ONLY')))
        return self.rt
    def checked(self,rt,method,path,body=None,completed=False):
        rt.calls.append((method,path));rt.capture.count+=1;rt.capture.nonhealth+=1
        base='/collections/'+self.plan['collection_name']
        if method=='PUT' and path==base:return True
        if path.endswith('/points/payload?wait=true'):self.payload=body['payload'];return dict(status='completed')
        if path.endswith('/points'):
            if body.get('with_vector'):
                return [dict(id=row['id'],vector=row['vector']) for row in d.points(7,self.plan['required_keyword_indexes'],1025,32)]
            return [dict(id=i,payload=dict(self.payload,diagnostic_synthetic=True)) for i in body['ids']]
        if path.endswith('/points/count'):return dict(count=1024)
        if method=='GET' and path==base:
            return dict(points_count=1024,payload_schema={k:{} for k in self.plan['required_keyword_indexes']},
                        config=dict(params=dict(vectors=self.plan['collection_body']['vectors']),
                                    optimizer_config=self.plan['optimizer_evidence']['config']),
                        optimizer_status='ok',status='green')
        return dict(status='completed')
    def call_procedure(self):return d.procedure(self.rt,SimpleNamespace(checked_rpc=self.checked),self.plan)
    def asynchronous(self):
        errors=[]
        def run():
            try:self.call_procedure()
            except BaseException as exc:errors.append(exc)
        thread=threading.Thread(target=run,daemon=False);thread.start()
        return thread,errors
    def await_event(self,event,message):self.assertTrue(event.wait(2),message)
    def test_main_failure_during_first_scan_cancels_second(self):
        rt=self.configured('main_failure');thread,errors=self.asynchronous()
        try:
            self.await_event(rt.first_scan_entered,'First scan not entered')
            self.await_event(rt.close_requested,'Close not requested while first scan blocked')
            self.assertFalse(rt.scan_finished.is_set());self.assertEqual(rt.scan_count,1)
        finally:rt.release_scan.set();thread.join(2)
        self.assertFalse(thread.is_alive());self.assertTrue(errors);self.assertEqual(rt.scan_count,1)
        self.assertIs(rt.control.first_exception,rt.main_error)
    def test_close_request_precedes_blocked_scan_return_and_join(self):
        rt=self.configured('main_failure');thread,errors=self.asynchronous()
        try:
            self.await_event(rt.close_requested,'Close must start without waiting for first scan')
            self.assertEqual(rt.timeline,['scan_1_entered','close_requested'])
            self.assertTrue(thread.is_alive(),'OS-like scan remains blocked until explicit release')
        finally:rt.release_scan.set();thread.join(2)
        self.assertFalse(thread.is_alive());self.assertEqual(rt.scan_count,1)
    def test_background_failure_prevents_next_HTTP(self):
        rt=self.configured('background_failure')
        with self.assertRaises(BaseException):self.call_procedure()
        self.assertIs(rt.control.first_exception,rt.scan_error)
        self.assertEqual(len(rt.calls),20,'Only health+setup9+epoch0 mutation10 may be sent')
        self.assertEqual(rt.scan_count,1);self.assertTrue(rt.close_requested.is_set())
    def test_coverage_failure_prevents_first_mutation_HTTP(self):
        rt=self.configured(watch=FailedWatch)
        with self.assertRaises(BaseException):self.call_procedure()
        self.assertEqual(len(rt.calls),10);self.assertEqual(rt.scan_count,0)
        self.assertEqual(rt.control.first_error['stage'],'coverage')
    def test_cleanup_exception_preserves_original_main_error(self):
        rt=self.configured('main_failure_close_error');thread,errors=self.asynchronous()
        try:self.await_event(rt.close_requested,'Close worker not started')
        finally:rt.release_scan.set();thread.join(2)
        self.assertFalse(thread.is_alive());self.assertIs(rt.control.first_exception,rt.main_error)
        self.assertTrue(any(x['stage']=='process_close' and 'secondary-close' in x['error']
                            for x in rt.control.snapshot()['secondary_errors']))
    def test_cleanup_timeout_preserves_first_error_and_records_unresponsive_call(self):
        clock=FakeClock();deadline=FakeDeadline(clock,.04);release=threading.Event();entered=threading.Event()
        def close():entered.set();release.wait(2)
        control=StopControl(close,deadline);primary=ValueError('original-primary')
        try:
            control.fail('main',primary);self.await_event(entered,'Close not entered')
            control.finish();snapshot=control.snapshot()
            self.assertIs(control.first_exception,primary);self.assertTrue(snapshot['close_thread_alive'])
            self.assertTrue(any(x['stage']=='process_close_join' for x in snapshot['secondary_errors']))
            self.events.append(snapshot)
        finally:release.set();control.close_thread.join(1)
    def test_first_error_latched_once_and_secondary_failure_retained(self):
        deadline=FakeDeadline(self.clock);closed=threading.Event()
        control=StopControl(closed.set,deadline);first=ValueError('first');second=OSError('second')
        snapshot=dict(errors=[dict(cause='entry_added',path='controlled-active-file')],
                      complete=False,logical_bytes=None,allocated_bytes=None,gate_bytes=None)
        original_value=json.loads(json.dumps(snapshot));first.reason='live_inventory_attempt_budget'
        first.attempts=3;first.last_snapshot=snapshot
        control.fail('inventory',first);control.fail('coverage',second);control.finish()
        self.assertIs(control.first_exception,first)
        self.assertIs(control.first_exception.last_snapshot,snapshot);self.assertEqual(snapshot,original_value)
        self.assertEqual(control.first_error['reason'],'live_inventory_attempt_budget')
        self.assertEqual(control.first_error['attempts'],3);self.assertTrue(control.first_error['last_snapshot_present'])
        self.assertEqual(control.first_error['stage'],'inventory')
        self.assertTrue(any(row['stage']=='coverage' for row in control.snapshot()['secondary_errors']))
        with self.assertRaises(Cancelled):control.check('next-http')
        self.assertIn('next-http',control.snapshot()['cancelled_operations'])
        try:
            try:raise Cancelled('controlled cancellation context')
            except Cancelled:raise PermissionError('genuine failure evidence write denied')
        except PermissionError as permission:
            self.assertFalse(control.is_cancellation(permission))
            control.fail('failure_evidence_permission',permission)
        cancelled=Cancelled('controlled direct cancellation cause')
        try:
            raise LiveInventoryFailure('live_inventory_history_byte_budget',2,
                                       dict(logical_bytes=0,allocated_bytes=0),snapshot) from cancelled
        except LiveInventoryFailure as history_failure:
            self.assertFalse(control.is_cancellation(history_failure))
            control.fail('failure_evidence_history_budget',history_failure)
        stages=[row['stage'] for row in control.snapshot()['secondary_errors']]
        self.assertIn('failure_evidence_permission',stages);self.assertIn('failure_evidence_history_budget',stages)
        self.assertIs(control.first_exception,first);self.assertEqual(snapshot,original_value)
        self.events.append(dict(control=control.snapshot(),raw_snapshot=snapshot))
    def test_success_preserves_original_101_HTTP_count_and_order(self):
        rt=self.configured();self.call_procedure()
        base='/collections/'+self.plan['collection_name']
        expected=[('GET','/healthz'),('PUT',base)]+[('PUT',base+'/index?wait=true')]*8
        for epoch in range(8):
            expected += [('PUT',base+'/points?wait=true')]*8
            expected += [('POST',base+'/points/payload?wait=true'),('POST',base+'/points/delete?wait=true')]
        expected += [('POST',base+'/points')]*9+[('POST',base+'/points/count'),('GET',base)]
        self.assertEqual(rt.calls,expected);self.assertEqual(rt.capture.count,101)
        self.assertEqual(rt.capture.nonhealth,100);self.assertEqual(rt.scan_count,2)
        self.assertIsNone(rt.control.first_error)
    def test_consumed_live_entry_point_is_disabled(self):
        with self.assertRaisesRegex(RuntimeError,'OFFLINE_CONTROL_REVISION_ONLY'):d.execute(None,None)
    def test_runtime_RPC_rechecks_cancellation_after_blocked_monitor_before_send(self):
        monitor_entered=threading.Event();release_monitor=threading.Event();sent=[];errors=[]
        deadline=FakeDeadline(self.clock)
        class BaseRuntime:
            def __init__(self,*args):self.deadline=deadline
            def rpc(self,*args,**kwargs):
                self.monitor();self.owned_listeners();sent.append(args);return 200,{}
            def owned_listeners(self):return {12345}
            def close(self):pass
        rt=d.make_runtime(SimpleNamespace(Capture=type('Capture',(),{}),Runtime=BaseRuntime),{},deadline,None,None)
        rt.control=StopControl(rt.close,deadline)
        def monitor(*args,**kwargs):
            monitor_entered.set()
            if not release_monitor.wait(2):raise TimeoutError('Test monitor release missing')
        rt.monitor=monitor
        def run():
            try:rt.rpc('POST','/would-have-been-next-request')
            except BaseException as exc:errors.append(exc)
        thread=threading.Thread(target=run,daemon=False);thread.start()
        try:
            self.await_event(monitor_entered,'Monitor never entered')
            original=RuntimeError('background failed during synchronous monitor')
            rt.control.fail('coverage',original)
        finally:release_monitor.set();thread.join(2);rt.control.finish()
        self.assertFalse(thread.is_alive());self.assertEqual(sent,[])
        self.assertTrue(errors and isinstance(errors[0],Cancelled))
        self.assertIs(rt.control.first_exception,original);self.events.append(rt.control.snapshot())
    def test_collector_internal_retry_cancels_before_second_underlying_scan(self):
        entered=threading.Event();release=threading.Event();scans=[];saved={};errors=[]
        deadline=FakeDeadline(self.clock)
        class BaseRuntime:
            def __init__(self,*args):self.deadline=deadline;self.dep=self_root/'dependencies'
            def close(self):pass
        self_root=self.root
        def inventory(*args,**kwargs):
            scans.append(dict(args=repr(args),kwargs=repr(kwargs)));entered.set()
            if not release.wait(2):raise TimeoutError('Controlled in-flight scan not released')
            return dict(errors=[dict(cause='controlled-managed-change')],complete=False,
                        logical_bytes=None,allocated_bytes=None,gate_bytes=None)
        def factory(roots,history,**kwargs):
            saved.update(kwargs)
            def collect():
                try:
                    for attempt in range(2):saved['scan'](roots,deadline=12345)
                except Cancelled as cancellation:
                    wrapped=LiveInventoryFailure('live_inventory_scan_exception',2,
                                                dict(logical_bytes=0,allocated_bytes=0))
                    raise wrapped from cancellation
            return SimpleNamespace(collect=collect)
        rt=d.make_runtime(SimpleNamespace(Capture=type('Capture',(),{}),Runtime=BaseRuntime),
                          {},deadline,factory,SimpleNamespace(inventory=inventory))
        rt.control=StopControl(rt.close,deadline)
        collector=rt.collector([self.root],self.root/'unused-history.jsonl')
        self.assertTrue(callable(saved.get('scan')),'Factory must receive supported per-attempt scan callback')
        def run():
            try:collector.collect()
            except BaseException as exc:errors.append(exc)
        thread=threading.Thread(target=run,daemon=False);thread.start()
        try:
            self.await_event(entered,'First underlying scan did not start')
            primary=RuntimeError('main failed while underlying attempt1 blocked')
            rt.control.fail('main',primary)
        finally:release.set();thread.join(2);rt.control.finish()
        self.assertFalse(thread.is_alive());self.assertEqual(len(scans),1)
        self.assertTrue(errors and rt.control.is_cancellation(errors[0]))
        self.assertIs(rt.control.first_exception,primary)
        before=len(rt.control.secondary_errors);rt.control.fail('full_inventory',errors[0])
        self.assertEqual(len(rt.control.secondary_errors),before)
        self.events.append(dict(scans=scans,control=rt.control.snapshot()))
    def test_real_coverage_worker_propagates_snapshot_failure_to_shared_latch(self):
        deadline=FakeDeadline(self.clock);closed=threading.Event()
        control=StopControl(closed.set,deadline)
        watch=d.Watch(object(),self.root/'fake-storage','fake-collection',deadline,
                      self.root/'coverage.jsonl',control=control)
        primary=PermissionError('controlled-coverage-snapshot-denied')
        def denied_snapshot():raise primary
        watch.snapshot=denied_snapshot;watch.thread.start();watch.thread.join(1)
        try:
            self.assertFalse(watch.thread.is_alive());self.await_event(closed,'Coverage failure did not request close')
            self.assertIs(control.first_exception,primary);self.assertEqual(control.first_error['stage'],'coverage')
            self.assertEqual(len(watch.errors),1)
            with self.assertRaises(Cancelled):control.check('next-http')
        finally:watch.stop.set();control.finish((('coverage_join',watch.thread),))
        self.events.append(control.snapshot())
    def test_shared_cleanup_40_seconds_never_resets_and_original_earlier_end_wins(self):
        clock=FakeClock()
        class Deadline:
            def __init__(self,end):self.end=end
            def remaining(self,cleanup=False):
                left=self.end-clock.monotonic()
                if left<=0:raise TimeoutError('Original mock outer deadline exhausted')
                return left
        self.stack.enter_context(patch.object(control_module,'time',SimpleNamespace(monotonic=clock.monotonic)))
        closed=threading.Event();control=StopControl(closed.set,Deadline(240))
        control.request_close();self.await_event(closed,'Close worker did not enter')
        control.close_thread.join(1)
        self.assertEqual(control.cleanup_remaining(),40)
        clock.advance(35);self.assertEqual(control.cleanup_remaining(),5)
        control.secondary('cleanup-secondary',RuntimeError('later cleanup failure'))
        control.request_close();self.assertEqual(control.cleanup_remaining(),5)
        clock.advance(5)
        with self.assertRaises(TimeoutError):control.cleanup_remaining()
        self.events.append(control.snapshot())
        clock.value=0;earlier_closed=threading.Event()
        earlier=StopControl(earlier_closed.set,Deadline(12));earlier.request_close()
        self.await_event(earlier_closed,'Earlier-end close worker did not enter');earlier.close_thread.join(1)
        self.assertEqual(earlier.cleanup_remaining(),12)
        clock.advance(11);self.assertEqual(earlier.cleanup_remaining(),1)
        clock.advance(1)
        with self.assertRaises(TimeoutError):earlier.cleanup_remaining()
        self.events.append(earlier.snapshot())

if __name__=='__main__':unittest.main(verbosity=2)
