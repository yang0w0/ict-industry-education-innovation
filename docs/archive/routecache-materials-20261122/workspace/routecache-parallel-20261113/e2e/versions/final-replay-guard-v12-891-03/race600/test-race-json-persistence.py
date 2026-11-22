"""Real race-controller persistence entries; all native/authority/exit checks simulated."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import contextlib,io,json,sys,threading,time
BASE=Path(__file__).resolve().parents[1];sys.path.insert(0,str(BASE))
import psutil
import owned_job as job
import race_controller as race
from prepare import save,read,sha
from test_json_persistence import TIMES,timestamp,Handle

ROOT=Path(__file__).resolve().parent;ENGINE=job.Engine
OUT=ROOT/'audits/json-chain-02'


def chain(name,unsupported=False):
    case=OUT/name;base=case/'base';root=case/'race';line=case/'LINE'
    for p in [base/'source',root/'runs',line/'grants']:p.mkdir(parents=True,exist_ok=True)
    save(case/'SIMULATION.json',{'simulation_only':True,'Job':'NOT_CREATED','Go_GCC_HTTP':'NOT_RUN',
         'authority_process_exit_ports':'MOCKED','actual_Win32':'GetProcessTimes current process read-only'})
    (base/'source/fixture').write_text('SYNTHETIC',encoding='utf-8');save(base/'FILES-SHA256.json',race.inventory(base/'source'))
    continuation=case/'SIMULATED-CONTINUATION.json';save(continuation,{'source_thread_id':race.COORD,'input':'SYNTHETIC_NOT_AUTHORIZATION'})
    grant=case/'SIMULATED-GRANT.json';save(grant,{'state':'SYNTHETIC_NOT_AUTHORIZATION','continuation_path':str(continuation),
        'continuation_sha256':sha(continuation),'expires_unix':time.time()+600})
    args=SimpleNamespace(grant=grant,grant_sha256=sha(grant))
    original=read(BASE/'intake/REQUEST-RACE-01.json');created=[];published=[]

    class FakeEngine:
        def __init__(self,*argv):
            created.append(self);self.out=argv[1];self.steps=[];self.begin=1;self.lock=threading.RLock();self.instances=[];self.failure=None
            self.handles=[{'hp':Handle()}];self.job=Handle();self.port=Handle()
        def progress(self):ENGINE.progress(self)
        def run(self,name,argv,cwd):
            assert argv==[original['commands'][0][0],*race.DISCOVERY_ARGS] and name=='module-discovery'
            row={'simulation_only':True,'argv':argv,'kernel_times_before_resume':dict(TIMES),'kernel_times_after_exit':dict(TIMES)}
            if unsupported:row['unsupported']=object()
            self.steps.append(row);self.progress()
            raise RuntimeError('SYNTHETIC_RACE_STOP_AFTER_REAL_PROGRESS_SAVE')
        def _close(self):
            self.close_result={'simulation_only':True,'steps':self.steps,'all_job_processes_terminal':True,'job_forced_at_any_time':False}
            return self.close_result
        close=ENGINE.close

    def publish(value):published.append(value);save(case/'SIMULATED-LEASE.json',{**value,'simulation_only':True})
    with patch.object(race,'ROOT',root),patch.object(race,'BASE',base),patch.object(race,'LINE',line),\
         patch.object(race,'verify',return_value=({'simulation_only':True},original)),patch.object(race,'validate',return_value=True),\
         patch.object(race,'lease_paths',return_value=[]),patch.object(race,'check_leases',return_value={}),\
         patch.object(race,'heavy_snapshot',return_value=[]),patch.object(race,'free_ports',return_value=None),\
         patch.object(race,'publish',side_effect=publish),patch.object(job,'Engine',side_effect=FakeEngine):
        assert race.run(args)==1
        path=root/'runs/targeted-race-01/RESULT.json';result=read(path);first=read(path.parent/'FIRST-CONTROLLER-ERROR.json')
        assert not result['qualified'] and first['first_error']==result['first_error']
        assert len(result['runtime']['steps'])==1 and not result['summaries'],'discovery failure must prevent both race tests'
        timestamp(result['runtime']['steps'][0]['kernel_times_before_resume']['CreationTime'],TIMES['CreationTime'])
        timestamp(result['runtime']['steps'][0]['kernel_times_after_exit']['ExitTime'],TIMES['ExitTime'])
        assert published[-1]['state']=='HELD_FOR_RUNNER_EXIT'
        engine=created[0];assert all(h.closed for h in [engine.handles[0]['hp'],engine.job,engine.port])
        if unsupported:
            assert result['status']=='FAIL_METADATA' and result['runtime']['steps'][0]['unsupported']['value']=='UNKNOWN_UNENCODABLE'
            assert first['status']=='FAIL_METADATA' and 'unsupported JSON value type' in result['first_error']
            assert not (path.parent/'COMMAND-PROGRESS.json').exists()
        else:
            assert result['status']=='FAIL' and 'SYNTHETIC_RACE_STOP' in result['first_error']
            timestamp(read(path.parent/'COMMAND-PROGRESS.json')['steps'][0]['kernel_times_after_exit']['ExitTime'],TIMES['ExitTime'])
        fake_psutil=SimpleNamespace(NoSuchProcess=psutil.NoSuchProcess,Process=lambda pid:(_ for _ in ()).throw(psutil.NoSuchProcess(pid)))
        def marked_save(path,value):save(path,{**value,'simulation_only':True})
        with patch.dict('sys.modules',{'psutil':fake_psutil}),patch.object(race,'save',side_effect=marked_save),contextlib.redirect_stdout(io.StringIO()):
            assert race.finalize(args)==0
        receipt=read(path.parent/'WINDOW-RETURN.json')
        assert receipt['simulation_only'] and receipt['result_sha256']==sha(path) and receipt['functional_result']==result['status']
        assert published[-1]['state']=='RELEASED'
    return {'name':name,'entry_chain':'race.run -> real Engine.progress/save -> first-error -> RESULT -> finalize/window receipt',
            'timestamps':'real pywintypes.datetime retained','first_error_preserved':True,'gate_failed':True,
            'retained_fake_handles_closed':True,'simulation_only':True,'native':'NOT_RUN'}


def main():
    cases=[chain('SYNTHETIC-RACE-ORDINARY-FAILURE'),chain('SYNTHETIC-RACE-UNKNOWN-TYPE',True)]
    report={'status':'PASS_OFFLINE_RACE_JSON_ENTRY_CHAIN_CONTROLS','cases':cases,'case_count':len(cases),
            'shared_strict_codec_sha256':sha(BASE/'json_persistence.py'),'base_controls_sha256':sha(BASE/'JSON-PERSISTENCE-CONTROLS.json'),
            'real_grant_consumed':False,'Job_created':False,'Go_GCC_HTTP':'NOT_RUN','process_exit_and_return':'SYNTHETIC_MOCKED_NOT_NATIVE_EVIDENCE'}
    save(ROOT/'JSON-PERSISTENCE-CONTROLS.json',report);print(json.dumps(report))


if __name__=='__main__':main()
