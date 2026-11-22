"""Short synchronized callback-boundary controls; no native Job/Go/service."""
import copy,json,threading
from prepare import ROOT,save
import phase_budget as pb
checks=[];saved=[]
original_save=pb.save;pb.save=lambda *args:saved.append(copy.deepcopy(args[1]))
class Clock:
    now=100
    def __call__(self):return self.now
class Engine:
    deadline=1000
    def __init__(self):self.failure=None;self.finished=threading.Event();self.calls=[]
    def fail(self,reason):
        self.calls.append((reason,threading.current_thread().name))
        if self.failure is None:self.failure={'reason':reason}
class ManualTimer:
    latest=None
    def __init__(self,delay,callback):self.delay=delay;self.callback=callback;self.cancelled=False;self.joined=None;ManualTimer.latest=self
    def start(self):pass
    def cancel(self):self.cancelled=True
    def join(self,timeout):self.joined=timeout
    def is_alive(self):return False
class BegunTimer(ManualTimer):
    def __init__(self,delay,callback):
        super().__init__(delay,callback);self.entered=threading.Event();self.release=threading.Event()
        def run():self.entered.set();self.release.wait(1);callback()
        self.thread=threading.Thread(target=run,daemon=True)
    def start(self):self.thread.start()
    def cancel(self):super().cancel();self.release.set()
    def join(self,timeout):self.joined=timeout;self.thread.join(timeout)
    def is_alive(self):return self.thread.is_alive()
class UnjoinedTimer(ManualTimer):
    def is_alive(self):return True
try:
    clock=Clock();engine=Engine()
    with pb.phase(engine,ROOT,'amplification-target',clock,ManualTimer):pass
    timer=ManualTimer.latest;before=copy.deepcopy(engine.phase_clock)
    assert timer.joined==2 and timer.cancelled
    clock.now=999;timer.callback()
    assert engine.failure is None and engine.phase_clock==before
    checks.append('closed late callback cannot affect next phase or mutate settled evidence')
    clock=Clock();engine=Engine()
    try:
        with pb.phase(engine,ROOT,'amplification-target',clock,ManualTimer):
            clock.now=340;ManualTimer.latest.callback()
            assert engine.failure is None,'timer must never mutate engine'
            try:pb.check_active_phase(engine,clock)
            except TimeoutError:pass
            else:raise AssertionError('owned monitor missed timeout flag')
    except RuntimeError:pass
    else:raise AssertionError('callback expiration became PASS')
    assert engine.failure and all(thread=='MainThread' for _,thread in engine.calls)
    checks.append('callback flags actual phase; monitor sees it; joined exit fails before later dispatch')
    clock=Clock();engine=Engine()
    try:
        with pb.phase(engine,ROOT,'amplification-target',clock,BegunTimer):
            assert ManualTimer.latest.entered.wait(1)
            clock.now=340
    except RuntimeError:pass
    else:raise AssertionError('started callback/cancel boundary swallowed deadline')
    assert engine.phase_clock[-1]['callback_joined'] and not ManualTimer.latest.is_alive()
    assert engine.failure and all(thread=='MainThread' for _,thread in engine.calls)
    checks.append('callback already started before cancel actually joins; real elapsed deadline still fails')
    clock=Clock();engine=Engine()
    try:
        with pb.phase(engine,ROOT,'amplification-target',clock,ManualTimer):clock.now=341
    except RuntimeError:pass
    else:raise AssertionError('cancelled/not-fired timer hid elapsed deadline')
    checks.append('elapsed deadline fails even when callback never fired')
    clock=Clock();engine=Engine()
    try:
        with pb.phase(engine,ROOT,'amplification-target',clock,UnjoinedTimer):pass
    except RuntimeError:pass
    else:raise AssertionError('unjoined callback permitted later phase')
    assert ManualTimer.latest.joined==2 and not engine.phase_clock[-1]['callback_joined']
    before=copy.deepcopy(engine.failure);clock.now=999;ManualTimer.latest.callback();assert engine.failure==before
    checks.append('bounded join failure stops dispatch; late callback has no engine side effects')
    clock=Clock();engine=Engine();engine.deadline=95;engine.finished.set();engine.failure={'reason':'FIRST_NATIVE_FAILURE'}
    with pb.phase(engine,ROOT,'cleanup',clock,ManualTimer):pass
    assert not engine.calls and engine.failure['reason']=='FIRST_NATIVE_FAILURE'
    checks.append('cleanup with finished engine and exhausted budget retains first failure and can persist receipt')
    clock=Clock();engine=Engine();engine.deadline=95;engine.finished.set()
    with pb.phase(engine,ROOT,'cleanup',clock,ManualTimer):pass
    assert engine.failure and not engine.calls and engine.phase_clock[-1]['state']=='FAILED'
    checks.append('cleanup post-close timeout marks FAIL without calling closed Job')
finally:pb.save=original_save
save(ROOT/'PHASE-RACE-CONTROLS.json',{'status':'PASS_SYNCHRONIZED_OFFLINE_CONTROLS','checks':checks,'checks_count':len(checks),'callback_native_or_engine_operations':0,'join_bound_seconds':2,'actual_Go_Job_HTTP':'NOT_RUN'})
print(json.dumps({'status':'PASS','race_controls':len(checks),'Go_Job_HTTP':'NOT_RUN'}))
