"""Existing actual controller fixture plus all three real data-hash checks."""
from pathlib import Path
import hashlib

_PIN=Path(__file__).resolve().parent.parent/'runner/test-controller.py'
if hashlib.sha256(_PIN.read_bytes()).hexdigest()!='d4c2ce882b78c99063ea550a5c7ca69831beaf5a6d926d8807d1cc154ab2effc':
    raise RuntimeError('Preserved clean controller fixture changed')
_SOURCE=_PIN.read_text('utf-8')
if _SOURCE.count('controller-validation-v3.json')!=2:raise RuntimeError('Controller receipt version anchor drift')
_SOURCE=_SOURCE.replace('controller-validation-v3.json','controller-validation-v5.json')
_COPY="'start-arm-validation.json','test-controller.py')"
if _SOURCE.count(_COPY)!=1:raise RuntimeError('Interim fixture copy anchor drift')
_SOURCE=_SOURCE.replace(_COPY,"'start-arm-validation.json','test-controller.py','test-interim-reserve.py','interim-reserve-validation-v2.json')")
_BEFORE="                assert protocol['candidate']==records[configuration] and protocol['arm_kind']==configuration"
_AFTER=_BEFORE+"\n                assert protocol['data']['files']=={name:r.run.sha(campaign/'data'/name) for name in ('requests.jsonl','labels.jsonl','workload-audit.json')}\n                assert protocol['data']['requests']==6000 and protocol['data']['cohorts']=={'NEW':3000,'REPEAT':3000}\n                assert plan['initial_four_arm_forecast_bytes']==570*1024**2\n                assert plan['active_prediction_bytes']==450*1024**2 and plan['closed_arm_bound_bytes']==24*1024**2 and plan['report_reserve_bytes']==16*1024**2\n                assert plan['interim_report_reserve_bytes']==32*1024**2 and plan['interim_report_stop_bytes']==28*1024**2"
if _SOURCE.count(_BEFORE)!=1:raise RuntimeError('Exact metadata hash fixture anchor drift')
_SOURCE=_SOURCE.replace(_BEFORE,_AFTER)
exec(compile(_SOURCE,str(_PIN)+'::metadata2-actual-plan-protocol-fixture','exec'),globals())
