"""Replay real03 PID sequence using simulated handles; read current FILETIME only.

No Job/process/service/Go is created. Native timing reads are current-process
GetProcessId/GetProcessTimes only; historical synthetic tokens are NOT real03 ticks.
"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import copy,ctypes as C,importlib.util,json,os,threading
import owned_job as new
from prepare import ROOT,read,save,sha
from process_instances import configure_kernel,kernel_identity,require_owned_root,observe,terminal_event,settle_accounting

OUT=ROOT/'audits/lifecycle-offline-01';OUT.mkdir(parents=True,exist_ok=True)
OLD=ROOT.with_name('final-replay-guard-v12-891-03');positive=[];negative=[]
historical=read(OLD/'runs/public-run-all-01/RESULT.json')
gateway=next(x for x in historical['runtime']['steps'] if x['name']=='gateway')
old_instances=[x for x in read(OLD/'runs/public-run-all-01/PROCESS-IDENTITIES.json') if x['pid']==gateway['pid']]
compiler=next(x for x in old_instances if x['exe'].lower().endswith('compile.exe'))
actual_gateway=next(x for x in old_instances if x['exe'].lower().endswith('gateway.exe'))
spec=importlib.util.spec_from_file_location('preserved03_owned_job',OLD/'owned_job.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
state={'time':compiler['create_time'],'exe':compiler['exe']}
class Process:
    def __init__(self,pid):self.pid=pid
    def create_time(self):return state['time']
    def exe(self):return state['exe']
    def ppid(self):return 0
    def cmdline(self):return ['SYNTHETIC_HISTORICAL_REPLAY']
prior=old.Engine.__new__(old.Engine);prior.lock=threading.RLock();prior.current={};prior.instances=[]
prior.psutil=SimpleNamespace(Process=Process,NoSuchProcess=RuntimeError,AccessDenied=PermissionError)
pid=gateway['pid'];prior.identify(pid,'new_process');prior.identify(pid,'exit')
state.update(time=actual_gateway['create_time'],exe=actual_gateway['exe']);prior.identify(pid,'root_suspended_before_resume')
assert prior.current[pid]['create_time']==compiler['create_time']!=actual_gateway['create_time']
save(OUT/'OLD-ROOT-BINDING-FAILURE.json',{'simulation_only':True,'actual03_root_record':gateway,'actual03_instances':old_instances,
    'old_identify_replay_stale_row':prior.current[pid],'historic_native_raw_FILETIME':'NOT_PERSISTED_UNKNOWN',
    'precision':'pywintypes historical display is millisecond-granular; psutil separate float. No sub-ms equality inferred.'})
positive.append('actual old Engine.identify reproduces stale compiler binding on exact historical PID/create-time sequence')

def snapshot(ticks,psutil_time,exe):
    return {'pid':pid,'creation_filetime_100ns':ticks,'member_of_job':True,'create_time':psutil_time,'psutil_create_time':psutil_time,
            'exe':exe,'source':'SYNTHETIC_HANDLE_SNAPSHOT','units':'synthetic unit-test tokens, not historical FILETIME'}
before=snapshot(111,compiler['create_time'],compiler['exe']);after=snapshot(222,actual_gateway['create_time'],actual_gateway['exe'])
engine=new.Engine.__new__(new.Engine);engine.lock=threading.RLock();engine.current={};engine.instances=[];engine.unattributed_events=[];engine.handles=[]
engine.member_snapshot=lambda p:copy.deepcopy(state['snapshot']);engine.handle_snapshot=lambda handle,p:copy.deepcopy(state['snapshot'])
state['snapshot']=before;engine.identify(pid,'new_process');engine.identify(pid,'exit')
state['snapshot']=after;fresh=engine.identify(pid,'root_suspended_before_resume',object());engine.identify(pid,'new_process')
assert fresh['create_time']==actual_gateway['create_time'] and fresh['exe']==actual_gateway['exe'] and len(engine.instances)==2
assert fresh['creation_filetime_100ns']==222 and engine.instances[0]['creation_filetime_100ns']==111
positive.append('actual new Engine.identify binds fresh retained root instance; subsequent Job NEW merges exact token, preserves old instance')
record={'pid':pid,'root_handle_identity':{'pid':pid,'creation_filetime_100ns':222},'instance':fresh,'hp':object(),'row':{}}
assert require_owned_root(record,after)
float_wrong=copy.deepcopy(after);float_wrong['create_time']=compiler['create_time'];assert require_owned_root(record,float_wrong)
positive.append('guard depends on exact native HANDLE token/membership, never display/psutil time tolerance')
engine.k=None;engine.jobs=SimpleNamespace(IsProcessInJob=lambda hp,job:True);engine.job=object()
with patch.object(new,'kernel_identity',return_value=copy.deepcopy(after)):
    assert engine.require_root_identity(record) and record['row']['last_identity_check']['observed']['creation_filetime_100ns']==222
positive.append('actual Engine.require_root_identity records native expected/observed check; root lifecycle signal guard entry exercised')
for label,change in [('foreign PID',{'pid':pid+1}),('reused PID token',{'creation_filetime_100ns':333}),
                     ('outside owned Job',{'member_of_job':False}),('bool token',{'creation_filetime_100ns':True})]:
    observed={**after,**change}
    try:require_owned_root(record,observed)
    except AssertionError:negative.append(label+' refused')
    else:raise AssertionError(label+' admitted')
bad=copy.deepcopy(record);bad['instance']['creation_filetime_100ns']=111
try:require_owned_root(bad,after)
except AssertionError:negative.append('stale instance record refused even with same PID')
else:raise AssertionError('stale instance admitted')
state['snapshot']={**after,'member_of_job':False}
try:engine.identify(pid,'root_suspended_before_resume',object())
except AssertionError:negative.append('root cannot bind/resume with foreign membership')
else:raise AssertionError('foreign root bound')
state['snapshot']=after
# An unmatched late EXIT cannot mark a newer root terminal or alter its identity.
fresh['new_event_received']=False;engine.identify(pid,'exit')
assert not fresh.get('terminal_event') and engine.unattributed_events
positive.append('late PID-only EXIT retained as unattributed; fresh root identity not overwritten')
engine.identify(pid,'new_process');engine.identify(pid,'new_process')
assert len(engine.instances)==2 and fresh['duplicate_or_delayed_new_event']
positive.append('duplicate/delayed NEW remains raw evidence without inventing another exact-token root')
engine.handles=[record];engine.poll=lambda entry:None
with patch.object(new,'kernel_identity',return_value=copy.deepcopy(after)):
    engine.identify(pid,'exit')
assert fresh['new_event_received'] and fresh['last_retained_handle_state']['state']=='LIVE' and not fresh.get('terminal_event') and not fresh.get('retained_handle_terminal')
positive.append('fresh already NEW + late/duplicate PID EXIT cannot terminate live retained root; actual Engine entry records LIVE and unattributed event')
engine.poll=lambda entry:0
with patch.object(new,'kernel_identity',return_value=copy.deepcopy(after)):
    engine.identify(pid,'exit')
assert fresh['retained_handle_terminal']['exit_code']==0 and fresh['last_retained_handle_state']['state']=='TERMINAL' and not fresh.get('terminal_event')
positive.append('actual retained-handle terminal observation establishes root exit; PID-only message still does not create root terminal claim')

class Clock:
    def __init__(self):self.value=0
    def now(self):return self.value
    def wait(self,seconds):self.value+=seconds
for label,converges,allowed,deadline in [('natural-lag',True,True,20),('persistent-member',False,True,20),
                                          ('live-root',False,False,20),('budget-exhausted',False,True,2)]:
    clock=Clock()
    answer=settle_accounting(lambda:{'ActiveProcesses':0 if converges and clock.value>=.08 else 1},clock.now,clock.wait,deadline,allowed)
    if converges:assert not answer['termination_required'] and answer['initial']['ActiveProcesses']==1 and answer['final']['ActiveProcesses']==0
    else:assert answer['termination_required']
    if not allowed or deadline<=3:assert answer['waited_seconds']==0
    assert answer['waited_seconds']<=2.000001
    save(OUT/(label+'.json'),{'simulation_only':True,**answer})
positive.append('natural lag converges before force; persistent/live-root/no-budget cases still require termination within original budget')

class Handle:
    def __init__(self):self.closed=False
    def Close(self):self.closed=True
def close_chain(label,converges,live_root=False):
    clock=Clock();calls=[];out=OUT/label;out.mkdir(exist_ok=True)
    class Jobs:
        JobObjectBasicAccountingInformation=1;JobObjectExtendedLimitInformation=9
        forced=False
        def QueryInformationJobObject(self,job,kind):
            if kind==9:return {'PeakJobMemoryUsed':123}
            return {'ActiveProcesses':0 if self.forced or(converges and clock.value>=.08) else 1}
        def TerminateJobObject(self,job,code):calls.append(code);self.forced=True
    value=new.Engine.__new__(new.Engine);value.k=None;value.jobs=Jobs();value.job=Handle();value.port=Handle();value.out=out
    value.handles=[{'hp':Handle(),'pid':pid}];value.poll=lambda record:None if live_root else 0;value.remaining_members=lambda:{'simulation_only':True,'members':[],'identity':'UNKNOWN_SIMULATED'}
    value.finished=SimpleNamespace(wait=clock.wait,set=lambda:None);value.watchdog=SimpleNamespace(cancel=lambda:None)
    value.monitor=SimpleNamespace(join=lambda seconds:None,is_alive=lambda:False);value.drain_events=lambda:None
    value.actor={'simulation_only':True};value.steps=[];value.instances=[];value.events=[];value.sockets=[];value.unattributed_events=[]
    value.failure=None;value.job_forced=False;value.deadline=20;value.peak={};value.limits_readback={'simulation_only':True}
    with patch.object(new.time,'time',side_effect=clock.now),patch.object(new,'kernel_identity',return_value={'pid':pid,'creation_filetime_100ns':222,'simulation_only':True}):
        result=value.close()
    assert result['job_forced_at_any_time']==(not converges) and result['cleanup_job_termination_required']==(not converges)
    assert calls==([] if converges else [125]) and result['all_job_processes_terminal']
    if live_root:assert result['natural_job_settlement']['waited_seconds']==0
    assert all(x.closed for x in [value.job,value.port,value.handles[0]['hp']])
    return {'simulation_only':True,'case':label,'termination_calls':calls,'result':result}
chains=[close_chain('ACTUAL-CLOSE-NATURAL-LAG',True),close_chain('ACTUAL-CLOSE-PERSISTENT-MEMBER',False),close_chain('ACTUAL-CLOSE-LIVE-ROOT-HARD-STOP',False,True)]
save(OUT/'ACTUAL-CLOSE-ENTRY-CHAINS.json',chains)
positive.append('actual Engine.close entry waits before force; transient lag zero Terminate calls, persistent member one real-code termination dispatch (OS mocked)')

kernel=C.WinDLL('kernel32',use_last_error=True);configure_kernel(kernel)
own=kernel_identity(kernel,-1);assert own['pid']==os.getpid() and type(own['creation_filetime_100ns']) is int and own['creation_filetime_100ns']>0
save(OUT/'CURRENT-PROCESS-RAW-FILETIME.json',own)
positive.append('real current-process GetProcessTimes returns raw FILETIME ticks; no new process or Job')
report={'status':'PASS_OFFLINE_LIFECYCLE_CONTROLS','positive':positive,'negative':negative,'positive_count':len(positive),'negative_count':len(negative),
    'historical03_evidence':'raw PID/compiler/gateway sequence reused; historic FILETIME tokens UNKNOWN, synthetic111/222 only in unit replay',
    'native_API_read':'own-process GetProcessId/GetProcessTimes only','new_Go_service_Job_process_created':False,
    'native_cleanup_or_race_acceptance':'NOT_RUN','raw_FILETIME_units':'100ns units, actual clock resolution UNKNOWN',
    'pywintypes_precision':'historical GetProcessTimes display millisecond-granular despite ISO microsecond formatting; not raw FILETIME',
    'psutil_precision':'independent floating seconds, UNKNOWN actual precision; no tolerance used for ownership'}
save(ROOT/'LIFECYCLE-OFFLINE-CONTROLS.json',report);print(json.dumps(report))
