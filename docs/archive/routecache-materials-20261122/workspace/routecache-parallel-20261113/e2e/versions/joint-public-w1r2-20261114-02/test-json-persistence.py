"""Real Win32 field types at real save/run/finalize entries, with NO native dispatch.

All controller orchestration below is explicitly simulated in audit-only roots;
grant checks, Job operations, process-exit checks and ports are mocked there.
Only GetProcessTimes(GetCurrentProcess()) is an actual read-only Win32 call.
"""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import importlib.util,json,threading,time,traceback
import psutil,win32api,win32process
import controller as c
import owned_job as job
from prepare import ROOT,save,read,sha,persist_result
from json_persistence import encode_datetime

OUT=ROOT/'audits/json-chain-01'
TIMES=win32process.GetProcessTimes(win32api.GetCurrentProcess())
ENGINE=job.Engine
CHECKS=[]


def checked(name):CHECKS.append(name)


def timestamp(row,original):
    assert row==encode_datetime(original)
    assert row['$type']=='datetime' and row['python_type']=='pywintypes.datetime'
    assert row['utc_iso'].endswith('Z') and row['source_iso'].endswith('+00:00')
    assert datetime.fromisoformat(row['utc_iso']).timestamp()==original.timestamp()


class Handle:
    def __init__(self):self.closed=False
    def Close(self):self.closed=True


def chain(name,unsupported=False,close_failure=False,discovery_failure=False):
    root=OUT/name;line=root/'LINE';root.mkdir(parents=True,exist_ok=True);line.mkdir(exist_ok=True)
    save(root/'SIMULATION.json',{'simulation_only':True,'grant_validation':'MOCKED','Job':'NOT_CREATED',
         'native_dispatch':'NOT_RUN','process_exit_and_ports':'MOCKED','Win32_timestamp_source':'read-only GetCurrentProcess/GetProcessTimes'})
    for directory in ['source','runtime/sdk','bin','runs','LINE/grants']:(root/directory).mkdir(parents=True,exist_ok=True)
    (root/'source/fixture').write_text('SYNTHETIC',encoding='utf-8');(root/'runtime/sdk/fixture').write_text('SYNTHETIC',encoding='utf-8')
    (root/'CONFIG-PREPARED.json').write_bytes((ROOT/'CONFIG-PREPARED.json').read_bytes())
    selection=read(ROOT/'TARGET-SELECTION.json')
    selected=root/'source'/selection['source_path'];selected.parent.mkdir(parents=True,exist_ok=True);selected.write_bytes((ROOT/'source'/selection['source_path']).read_bytes())
    save(root/'TARGET-SELECTION.json',selection)
    save(root/'FILES-SHA256.json',c.inventory(root/'source'));save(root/'SDK-FILES-SHA256.json',c.inventory(root/'runtime/sdk'))
    continuation=root/'SIMULATED-CONTINUATION.json';save(continuation,{'source_thread_id':c.COORD,'input':'SYNTHETIC_NOT_AUTHORIZATION'})
    grant=root/'SIMULATED-GRANT.json';save(grant,{'state':'SYNTHETIC_NOT_AUTHORIZATION','continuation_path':str(continuation),
         'continuation_sha256':sha(continuation),'expires_unix':time.time()+900})
    args=SimpleNamespace(grant=grant,grant_sha256=sha(grant))
    original=read(ROOT/'intake/W1R2-RUNTIME-PLAN.json')
    created=[];published=[]

    class FakeEngine:
        def __init__(self,*unused):
            created.append(self);self.steps=[];self.actor={'pid':99999999,'create_time':1,'simulation_only':True}
            self.begin=1;self.limits_readback={'simulation_only':True};self.failure=None
            self.deadline=time.time()+1800;self.finished=threading.Event()
            self.handles=[{'hp':Handle()}];self.job=Handle();self.port=Handle()
        def fail(self,reason,kill=True):
            if self.failure is None:self.failure={'reason':reason,'simulation_only':True}
        def run(self,command_name,argv,cwd,**unused):
            if command_name=='sdk-ABI-origins':raise RuntimeError('SYNTHETIC_STOP_AFTER_BUILD')
            self.steps.append({'name':command_name,'argv':argv,'simulation_only':True,'exit_code':0,
                               'kernel_times_before_resume':dict(TIMES),'kernel_times_after_exit':dict(TIMES)})
            ENGINE.progress(self)
            if discovery_failure and command_name=='module-discovery':raise RuntimeError('SYNTHETIC_MODULE_DISCOVERY_FAILED')
            if command_name=='amplification-target':
                events=[{'Package':selection['package'],'Action':'start'}]
                for n in sorted(set(selection['roots']+selection['leaves'])):
                    events.extend([{'Package':selection['package'],'Test':n,'Action':'run'},{'Package':selection['package'],'Test':n,'Action':'pass'}])
                events.append({'Package':selection['package'],'Action':'pass'})
                (self.out/'logs/amplification-target.stdout.log').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in events),encoding='utf-8')
            if command_name in ['build-gateway','build-mock']:
                filename='gateway.exe' if command_name=='build-gateway' else 'mock-backend.exe'
                (root/'bin'/filename).write_bytes(b'MZ_SYNTHETIC_NONEXECUTABLE_TEST_FIXTURE')
            if unsupported and command_name=='buildinfo-mock-backend.exe':self.steps[-1]['unsupported']=object()
        def _close(self):
            self.finished.set()
            self.close_result={'actor':self.actor,'steps':self.steps,'simulation_only':True,
                'all_job_processes_terminal':True,'job_forced_at_any_time':False,'job_accounting':{'ActiveProcesses':0,'simulation_only':True}}
            if close_failure:job.save(self.out/'SIMULATED-CLOSE-FAILURE.json',{'unsupported':object()})
            return self.close_result
        close=ENGINE.close
        def progress(self):ENGINE.progress(self)

    def make_engine(*argv):
        engine=FakeEngine(*argv);engine.out=argv[1];return engine
    def publish(value):
        published.append(value);save(root/'SIMULATED-LEASE.json',{**value,'simulation_only':True})
    patches=[patch.object(c,'ROOT',root),patch.object(c,'LINE',line),
             patch.object(c,'verify_inputs',return_value=({'simulation_only':True,'config_sha256':sha(root/'CONFIG-PREPARED.json')},original)),
             patch.object(c,'validate_grant',return_value=True),patch.object(c,'lease_paths',return_value=[]),
             patch.object(c,'check_leases',return_value={}),patch.object(c,'heavy_snapshot',return_value=[]),
             patch.object(c,'free_ports',return_value=None),patch.object(c,'publish',side_effect=publish),
             patch.object(job,'Engine',side_effect=make_engine)]
    with patches[0],patches[1],patches[2],patches[3],patches[4],patches[5],patches[6],patches[7],patches[8],patches[9]:
        exit_code=c.run(args)
        result_path=root/'runs/public-run-all-01/RESULT.json';result=read(result_path)
        assert exit_code==1 and result['functional_gate_passed'] is False
        assert published[-1]['state']=='HELD_FOR_RUNNER_EXIT'
        engine=created[0];assert all(h.closed for h in [engine.handles[0]['hp'],engine.job,engine.port])
        first=read(result_path.parent/'FIRST-CONTROLLER-ERROR.json')
        assert first['first_error']==result['first_error']
        timestamp(result['runtime']['steps'][0]['kernel_times_before_resume']['CreationTime'],TIMES['CreationTime'])
        if discovery_failure:
            assert len(engine.steps)==1 and engine.steps[0]['name']=='module-discovery'
            assert not list((root/'bin').iterdir()) and not (result_path.parent/'BUILD.json').exists()
            assert 'SYNTHETIC_MODULE_DISCOVERY_FAILED' in result['first_error']
            assert result['original_run_all_invocations']==0 and result['closures']==[]
        elif unsupported:
            assert result['status']=='FAIL_METADATA' and result['metadata_encoding']=='FAILED_DIAGNOSTIC_ONLY'
            leaf=result['runtime']['steps'][-1]['unsupported'];assert leaf['$type']=='unsupported' and leaf['path'].endswith('.unsupported')
            assert first['status']=='FAIL_METADATA' and 'unsupported JSON value type' in result['first_error']
        else:
            timestamp(read(result_path.parent/'BUILD.json')['commands'][0]['kernel_times_before_resume']['CreationTime'],TIMES['CreationTime'])
            assert 'SYNTHETIC_STOP_AFTER_BUILD' in result['first_error']
        if close_failure:assert 'unsupported JSON value type' in result['cleanup_error']
        timestamp(read(result_path.parent/'COMMAND-PROGRESS.json')['steps'][0]['kernel_times_after_exit']['ExitTime'],TIMES['ExitTime'])
        # Exercise the actual finalize/persist/lease chain on this simulated
        # receipt. Process absence is mocked; this is NOT a real window return.
        fake_psutil=SimpleNamespace(NoSuchProcess=psutil.NoSuchProcess,Process=lambda pid:(_ for _ in ()).throw(psutil.NoSuchProcess(pid)))
        def marked_save(path,value):save(path,{**value,'simulation_only':True})
        with patch.dict('sys.modules',{'psutil':fake_psutil}),patch.object(c,'save',side_effect=marked_save):
            assert c.finalize(args)==0
        receipt=read(result_path.parent/'WINDOW-RETURN.json');assert receipt['simulation_only'] and receipt['functional_result']==result['status']
        assert receipt['result_sha256']==sha(result_path) and published[-1]['state']=='RELEASED'
    checked(name+' actual run/BUILD/progress/first-error/RESULT/finalize entries (orchestration simulated)')


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    assert type(TIMES['CreationTime']).__module__=='pywintypes' and TIMES['CreationTime'].utcoffset() is not None
    nested={'simulation_only':True,'runtime':{'steps':[{'kernel_times_before_resume':TIMES,'kernel_times_after_exit':TIMES}]}}
    spec=importlib.util.spec_from_file_location('preserved_prepare01',ROOT.with_name('final-replay-guard-v12-891-01')/'prepare.py')
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    try:old.save(OUT/'OLD-SAVE-MUST-REJECT.json',nested)
    except TypeError as error:save(OUT/'OLD-FAILURE-REPRODUCED.json',{'exception_type':type(error).__name__,'message':str(error),'old_files_written':False})
    else:raise AssertionError('old fault not reproduced')
    checked('old prepare.save reproduces real pywintypes.datetime TypeError in audit-only path')
    for label,entry in [('prepare',save),('owned_job',job.save)]:
        path=OUT/(label+'-NESTED.json');entry(path,nested)
        timestamp(read(path)['runtime']['steps'][0]['kernel_times_before_resume']['CreationTime'],TIMES['CreationTime'])
        timestamp(read(path)['runtime']['steps'][0]['kernel_times_after_exit']['ExitTime'],TIMES['ExitTime'])
        checked(label+' actual save retains nested Win32 CreationTime/ExitTime and numeric kernel/user time')
    nonutc=datetime(2026,11,13,12,34,56,123456,tzinfo=timezone(timedelta(hours=8)))
    encoded=encode_datetime(nonutc);assert encoded['utc_iso']=='2026-11-13T04:34:56.123456Z' and encoded['source_iso'].endswith('+08:00')
    checked('explicit UTC conversion retains microseconds and original offset')
    stable=OUT/'ATOMIC.json';save(stable,{'prior_evidence':True});before=stable.read_bytes()
    for label,value in [('unknown object',object()),('bytes',b'unknown'),('naive datetime',datetime(2026,11,13)),('nonfinite float',float('nan'))]:
        try:save(stable,{'runtime':{'value':value}})
        except (TypeError,ValueError):assert stable.read_bytes()==before
        else:raise AssertionError(label+' silently accepted')
        checked(label+' rejected without truncating prior evidence')
    fallback=persist_result(OUT/'FALLBACK.json',{'status':'PASS','functional_gate_passed':True,'qualified':True,'first_error':'ORIGINAL_FIRST_ERROR',
        **nested,'unknown':object(),'naive':datetime(2026,11,13)})
    assert fallback['status']=='FAIL_METADATA' and not fallback['qualified'] and not fallback['functional_gate_passed']
    assert fallback['first_error']=='ORIGINAL_FIRST_ERROR' and fallback['unknown']['value']=='UNKNOWN_UNENCODABLE' and fallback['naive']['timezone']=='UNKNOWN'
    timestamp(fallback['runtime']['steps'][0]['kernel_times_before_resume']['CreationTime'],TIMES['CreationTime'])
    checked('failed RESULT diagnostic retains first error/all field paths, rejects PASS, preserves valid real timestamps')
    chain('SYNTHETIC-ORDINARY-FAILURE')
    chain('SYNTHETIC-UNSUPPORTED-BUILD-AND-RESULT',unsupported=True)
    chain('SYNTHETIC-CLOSE-PERSISTENCE-FAILURE',close_failure=True)
    chain('SYNTHETIC-DISCOVERY-FAILS-BEFORE-ANY-BUILD-OR-SERVICE',discovery_failure=True)
    report={'status':'PASS_OFFLINE_JSON_ENTRY_CHAIN_CONTROLS','checks':CHECKS,'check_count':len(CHECKS),
            'actual_timestamp_types':{k:type(v).__module__+'.'+type(v).__qualname__ for k,v in TIMES.items()},
            'native_Go_GCC_HTTP_services':'NOT_RUN','Job_created':False,'real_grant_issued_or_consumed':False,
            'actual_Win32':'read-only own-process GetProcessTimes only','run_finalize_orchestration':'SYNTHETIC_MOCKED_NOT_NATIVE_EVIDENCE'}
    save(ROOT/'JSON-PERSISTENCE-CONTROLS.json',report);print(json.dumps(report))


if __name__=='__main__':main()
