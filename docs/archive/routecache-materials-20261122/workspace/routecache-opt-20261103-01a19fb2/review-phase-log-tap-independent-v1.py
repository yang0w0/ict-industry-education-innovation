"""Independent offline phase-tap/gate interoperability; never runs native profile/HTTP."""
from pathlib import Path
import hashlib,importlib.util,json,logging,os,shutil,subprocess,sys,tempfile
from unittest.mock import patch
import psutil
import native_phase_log_gate_v1 as gate
from archive_replace import original_process_state,reject_reparse

BASE=Path(__file__).resolve().parent
PACKAGE=BASE/'phase-log-tap-v1'
SHIM=PACKAGE/'io_shim_v2'
PLAN_SHA='1d5fed5164f3d5526403b3e858960ef072811be0d012d803415ecfaac6f05ad4'
GATE_SHA='7c9d064071d5852b5342a6931f066dce6066616d4991e8187254ed075934f416'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def load_tap():
    spec=importlib.util.spec_from_file_location('_independent_phase_tap',SHIM/'native_phase_log_tap.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

CHILD=r"""
from pathlib import Path
import json,logging,os,sys,time
from types import SimpleNamespace
print('_INTEROP_REAL_PID:'+str(os.getpid()),flush=True)
sys.stdin.readline()
from aiperf.common.logging import setup_child_process_logging
from aiperf.common.aiperf_logger import AIPerfLogger
from aiperf.plugin.enums import UIType
from test_native_phase_log_gate_v1 import messages
root=Path(sys.argv[1]);mode=sys.argv[2]
before=logging.getLogRecordFactory()
run=SimpleNamespace(cfg=SimpleNamespace(logging=SimpleNamespace(level='NOTICE'),runtime=SimpleNamespace(ui=UIType.SIMPLE),artifacts=SimpleNamespace(dir=root)))
setup_child_process_logging(service_id='timing_manager_independent_fixture',run=run)
assert logging.getLogRecordFactory() is before
raw=b'{"synthetic_native_record":true,"output_units":8}\n'
metric=b'{"synthetic_metric":1.25,"scope":"offline_fixture"}\n'
(root/'raw-sentinel.bin').write_bytes(raw);(root/'metric-sentinel.bin').write_bytes(metric)
oldtime=time.time;time.time=lambda:1793800000.0
try:
    logger=AIPerfLogger('PhaseRunner')
    native=messages(cap=8,issued=8,duration=None) if mode=='fixed' else messages(cap=4,issued=3,duration=60)
    for msg in native:logger.notice(msg)
    AIPerfLogger('unrelated').notice('SHOULD_NOT_BE_CAPTURED prompt/Auth synthetic sentinel')
finally:time.time=oldtime
assert (root/'raw-sentinel.bin').read_bytes()==raw
assert (root/'metric-sentinel.bin').read_bytes()==metric
for handler in logging.root.handlers:handler.flush()
"""

def main():
    assert sha(PACKAGE/'plan.json')==PLAN_SHA and sha(BASE/'native_phase_log_gate_v1.py')==GATE_SHA
    plan=read(PACKAGE/'plan.json')
    for field in ('source_sha256','original_shim_source_sha256','native_and_stdlib_source_sha256'):
        for name,h in plan[field].items():
            path=Path(name) if Path(name).is_absolute() else BASE/name
            assert sha(path)==h
    assert (SHIM/'sitecustomize.py').read_bytes().startswith((BASE/'io_shim/sitecustomize.py').read_bytes())
    assert (SHIM/'artifact_gzip_io.py').read_bytes()==(BASE/'io_shim/artifact_gzip_io.py').read_bytes()
    parent=PACKAGE/'independent-fixtures';parent.mkdir(exist_ok=True);reject_reparse(parent)
    root=Path(tempfile.mkdtemp(prefix='phase-tap-',dir=parent)).resolve()
    all_closed=[];case_results=[];tap=None;old_factory=logging.getLogRecordFactory();completed=False
    ledger=(BASE/'load-ledger.jsonl').read_bytes()
    def child(label,enabled,mode='timed',shared=None):
        artifacts=shared if shared is not None else root/label/'artifacts'
        artifacts.mkdir(parents=True,exist_ok=True)
        env=os.environ.copy();env.update(PYTHONPATH=str(SHIM)+os.pathsep+str(BASE),PYTHONUTF8='1',
            PYTHONDONTWRITEBYTECODE='1',AIPERF_ARTIFACT_GZIP_ROOT=str(artifacts),
            ROUTECACHE_NATIVE_PHASE_LOG_V1='1' if enabled else '0')
        proc=subprocess.Popen([sys.executable,'-B','-c',CHILD,str(artifacts),mode],env=env,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
        launcher=psutil.Process(proc.pid);launcher_created=launcher.create_time()
        first=proc.stdout.readline()
        assert first.startswith(b'_INTEROP_REAL_PID:'),first
        actual_pid=int(first.split(b':',1)[1])
        descendants={p.pid for p in launcher.children(recursive=True)}
        assert actual_pid==proc.pid or actual_pid in descendants
        created=psutil.Process(actual_pid).create_time()
        stdout,stderr=proc.communicate(input=b'go\n',timeout=45)
        assert proc.returncode==0,(proc.returncode,stderr.decode('utf-8',errors='replace'))
        closed=original_process_state(actual_pid,created)
        assert closed['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited')
        launcher_closed=original_process_state(proc.pid,launcher_created)
        assert launcher_closed['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited')
        all_closed.append({'pid':actual_pid,'create_time':created,'state':closed['state'],
            'launcher_pid':proc.pid,'launcher_create_time':launcher_created,
            'launcher_state':launcher_closed['state'],'was_observed_launcher_or_descendant':True})
        return artifacts,(actual_pid,created),stdout
    try:
        off,_,stdout_off=child('off',False)
        assert not (off/'native-phase-log-v1').exists()
        on,identity,stdout_on=child('on',True)
        assert stdout_on==stdout_off
        assert (on/'logs/aiperf.log').read_bytes()==(off/'logs/aiperf.log').read_bytes()
        assert (on/'raw-sentinel.bin').read_bytes()==(off/'raw-sentinel.bin').read_bytes()
        assert (on/'metric-sentinel.bin').read_bytes()==(off/'metric-sentinel.bin').read_bytes()
        timed=gate.parse_capture(on/'native-phase-log-v1',[identity],cap=4,duration=60)
        print(json.dumps({'timed_gate_debug':timed,'allowed_identity':identity}),flush=True)
        assert timed['passed'] and timed['native_counters']['issued']==3 and timed['native_counters']['cancelled']==0
        assert b'SHOULD_NOT_BE_CAPTURED' not in b''.join(p.read_bytes() for p in (on/'native-phase-log-v1').iterdir())
        case_results.append('real_native_logging_setup_survives_and_timed_factory_gate_interop')
        case_results.append('defaultoff_original_stdio_file_raw_metric_sentinels_equal')
        fixed,fixed_identity,_=child('fixed',True,'fixed')
        counted=gate.parse_capture(fixed/'native-phase-log-v1',[fixed_identity],cap=8,duration=None)
        assert counted['passed'] and counted['native_counters']['issued']==8
        assert not gate.parse_capture(fixed/'native-phase-log-v1',[fixed_identity],cap=8,duration=60)['passed']
        case_results.append('fixed_count_functional_gate_separate_from_timed_rule')
        shared=root/'multi'/'artifacts'
        _,one,_=child('multi-one',True,shared=shared)
        first={p.name:sha(p) for p in (shared/'native-phase-log-v1').iterdir()}
        _,two,_=child('multi-two',True,shared=shared)
        assert one[0]!=two[0]
        assert all(sha(shared/'native-phase-log-v1'/name)==h for name,h in first.items())
        assert len(list((shared/'native-phase-log-v1').glob('*.jsonl')))==2
        assert not gate.parse_capture(shared/'native-phase-log-v1',[one,two],cap=4,duration=60)['passed']
        case_results.append('PID_FILETIME_isolation_and_multi_emitter_failclosed')
        # An unrelated prior factory's exception is never swallowed or replaced.
        m=load_tap();saved=logging.getLogRecordFactory()
        class PreviousFailure(Exception):pass
        def prior(*args,**kwargs):
            raise PreviousFailure('original factory exception')
        logging.setLogRecordFactory(prior)
        with patch.dict(os.environ,{m.ENV:'1'}):tap=m.install(root/'factory'/'artifacts')
        try:
            logging.getLogRecordFactory()('PhaseRunner',25,__file__,1,'Phase profiling (profiling) started |',(),None)
        except PreviousFailure:pass
        else:raise AssertionError('Prior factory exception was swallowed')
        logging.setLogRecordFactory(saved);tap=None
        case_results.append('prior_factory_exception_identity_preserved')
        # Even an event after ready plus status failure cannot retain a usable old ready state.
        m=load_tap();art=root/'late-io'/'artifacts';art.mkdir(parents=True)
        with patch.dict(os.environ,{m.ENV:'1'}):tap=m.install(art)
        from test_native_phase_log_gate_v1 import messages
        native=messages()
        records=[]
        for msg in native:
            record=logging.getLogRecordFactory()('PhaseRunner',25,__file__,1,msg,(),None);records.append(record)
        assert read(tap.status_path)['ready_for_parent_closed_gate']
        tap.status_stream.close()
        record=logging.getLogRecordFactory()('PhaseRunner',25,__file__,1,native[-1],(),None)
        assert record.msg==native[-1]
        assert not gate.parse_capture(art/'native-phase-log-v1',[(tap.pid,tap.create_time)],cap=4,duration=60)['passed']
        case_results.append('ready_then_duplicate_with_status_IO_failure_failsclosed')
        for stream in (tap.stream,tap.status_stream):
            if stream is not None and not stream.closed:stream.close()
        tap=None;logging.setLogRecordFactory(old_factory)
        assert sha(PACKAGE/'plan.json')==PLAN_SHA and sha(BASE/'native_phase_log_gate_v1.py')==GATE_SHA
        assert (BASE/'load-ledger.jsonl').read_bytes()==ledger
        output={'schema':'passive_phase_log_tap_independent_review_v1','accepted':True,'scope':'Offline current-source stdlib hook and native formatter/logging interoperability; not native profile/HTTP qualification',
            'plan_sha256':PLAN_SHA,'source_sha256':plan['source_sha256'],'native_stdlib_source_bindings':plan['native_and_stdlib_source_sha256'],
            'independent_review_script_sha256':sha(__file__),'parent_gate_sha256':GATE_SHA,'passed_independent_cases':case_results,
            'real_fixture_children_closed':all_closed,'timed_component_native_counters':timed['native_counters'],
            'fixed_functional_component_native_counters':counted['native_counters'],
            'native_original_output_bytes_unchanged':True,'raw_metric_sentinel_bytes_unchanged':True,
            'same_original_record_dict_and_FileId_validation':'Owner eight actual Windows cases source-bound and inspected; independent prior exception/positive interoperability/lateIO boundaries supplement them.',
            'owner_overhead_all_trials_ns':plan['overhead']['three_event_full_call_increment_ns_all_trials'],
            'overhead_limitations':plan['overhead']['scope']+'; module import/native-loaded timing effects unmeasured; no zero-overhead claim.',
            'no_atexit_assumption':True,'no_native_profile_HTTP_pressure_preflight_or_charge':True,
            'ledger_sha256_unchanged':hashlib.sha256(ledger).hexdigest(),
            'limitations':['Native realcount8 functional qualification must follow separate source/resource admission; not certified here.',
                           'All durable media being unwritable cannot be absolutely persisted; ordinary closed-status/fsync/dup/cap paths fail via empty/invalid/extra evidence.',
                           'Only source-bound current native logging setup is proven not to reset the factory; unknown future replacement is not guaranteed.']}
        target=PACKAGE/'independent-review.json'
        with target.open('x',encoding='utf-8') as f:json.dump(output,f,ensure_ascii=False,indent=2)
        gate_review={'schema':'native_phase_log_parent_gate_independent_review_v1','accepted':True,'source_sha256':GATE_SHA,
            'test_source_sha256':sha(BASE/'test_native_phase_log_gate_v1.py'),
            'independent_test_sha256':sha(BASE/'test_native_phase_log_gate_independent_v1.py'),
            'component_interop_package_plan_sha256':PLAN_SHA,'package_review_sha256':sha(target),
            'independent_boundary_tests':6,'joint_cases':case_results,'actual_count8_native_profile_run':False,
            'public_parent_first_requirement':'Public verify calls original native PIDctime closure before reading phase sidecars; component tests only use declared closed synthetic emitter identities.',
            'scope':'Exactly one producer/two bounded stable files/three intact native messages, type/order/identity/caps/IO/extra/zero credit errors/cancels; no reconstructed NOTICE.'}
        with (BASE/'native-phase-log-gate-independent-review-v1.json').open('x',encoding='utf-8') as f:json.dump(gate_review,f,ensure_ascii=False,indent=2)
        print(json.dumps({'tap_accepted':True,'tap_review_sha256':sha(target),
            'gate_review_sha256':sha(BASE/'native-phase-log-gate-independent-review-v1.json'),'joint_cases':len(case_results),'fixture_children':len(all_closed)}))
        completed=True
    finally:
        logging.setLogRecordFactory(old_factory)
        if tap is not None:
            for stream in (tap.stream,tap.status_stream):
                if stream is not None:
                    try:stream.close()
                    except Exception:pass
        absolute=root.resolve();parent_real=parent.resolve()
        if absolute.parent!=parent_real or not parent_real.is_relative_to(BASE):raise RuntimeError('Unsafe independent cleanup')
        reject_reparse(absolute)
        if completed:shutil.rmtree(absolute)
        else:print(json.dumps({'failed_fixture_retained':str(absolute)}),flush=True)

if __name__=='__main__':main()
