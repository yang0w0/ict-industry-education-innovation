"""Actual arm-four clock evidence and resolution-derived boundary mutations."""
import datetime as dt
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent;BASE=HERE.parent
ENV=HERE/'clock-environment-v3.json'
if not ENV.exists():
    evidence={'schema':'same_controller_venv_clock_environment_v3','recorded_after_run':True,
        'executable':sys.executable,'executable_sha256':hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest(),
        'python_version':sys.version,'datetime_resolution_seconds':dt.datetime.resolution.total_seconds(),
        'clock_info':{name:vars(time.get_clock_info(name)) for name in ('monotonic','time','perf_counter')},
        'same_venv_used_for_original_controller':True,'not_a_historical_timestamp_measurement':True}
    ENV.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
spec=importlib.util.spec_from_file_location('_clock_fixture_v3',HERE/'quiescence-validator-v3.py')
gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
batch=BASE/'sc64i2/a04/batches/c064-gateway'
out=HERE/'clock-fixtures-v3'/str(time.time_ns());out.mkdir(parents=True)
value=gate.validate_evidence(batch,lambda p:p);assert value['passed']
timing=value['time_crosscheck'];bound=timing['clock_uncertainty_ns_each_side'];cases=[]


def mutate(name,path,fn,accepted):
    obj=json.loads(path.read_text('utf-8'));fn(obj)
    target=out/(name+'.json');target.write_text(json.dumps(obj),encoding='utf-8')
    try:
        gate.validate_evidence(batch,lambda p:target if p==path else p)
        passed=True;reason=None
    except ValueError as error:passed=False;reason=str(error)
    assert passed==accepted,(name,passed,reason)
    cases.append({'case':name,'accepted':passed,'reason':reason})


qpath=batch/'dual-backend-quiescence.json'
original=json.loads(qpath.read_text('utf-8'))['polls'][0]['arm_elapsed_seconds']
# Use multiples of the derived resolution bound, never a fitted millisecond cap.
mutate('within-derived-bound',qpath,lambda x:x['polls'][0].update(arm_elapsed_seconds=original+bound/4e9),True)
mutate('beyond-late-derived-bound',qpath,lambda x:x['polls'][0].update(arm_elapsed_seconds=original+2*bound/1e9),False)
mutate('far-before-after-bound',qpath,lambda x:x['polls'][0].update(arm_elapsed_seconds=1.0),False)
mutate('after-at-stop',batch/'native-snapshots/after/snapshot.json',lambda x:x.update(unix_ns=timing['earliest_process_stop_unix_ns']),False)
mutate('missing-node',qpath,lambda x:x['polls'][0]['nodes'].pop('mock-slow'),False)
mutate('wrong-node',qpath,lambda x:x['polls'][0]['nodes']['mock-slow'].update(node_id='mock-a'),False)
mutate('not-drained',qpath,lambda x:x['polls'][0]['nodes']['mock'].update(inflight=1),False)
receipt={'passed':True,'real_a04_passed_with_resolution_bound':True,'clock_environment_sha256':hashlib.sha256(ENV.read_bytes()).hexdigest(),
    'timing':timing,'cases':cases,'native_sources_modified':False,'new_requests':0,'exact_quiescence_unix_ns':None,
    'cause':'v2 treated quantized GetTickCount64 duration as an exact wall-clock duration; observed 3.420899ms contradiction is below independently reported resolution.'}
(HERE/'quiescence-clock-fixtures-v3.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'passed':True,'uncertainty_ns':bound,'raw_lower_minus_first_stop_ns':timing['unexpanded_cross_clock_interval_ns'][0]-timing['earliest_process_stop_unix_ns'],'cases':len(cases)}))
