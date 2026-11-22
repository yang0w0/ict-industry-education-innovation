"""Repair a missing audit input reference without changing or rerunning data."""
import json,shutil,sys
from pathlib import Path
R=Path(__file__).resolve().parent;TEAM=R.parent/'routecache-supervisor-20261114-01';sys.path.insert(0,str(R/'harness'))
import base as c
import audit as a
import capacity
c.AS=TEAM/'member-validation/attempt-02';a.T=R/'runs'
p=R/'result.json';result=json.loads(p.read_text('utf-8-sig'))
assert result['status']=='FAILED_RETAINED' and result['all_ports_free']
assert "FileNotFoundError" in result['error'] and "B.json" in result['error']
assert [z['name'] for z in result['arms']]==['D0','D1']
shutil.copy2(p,R/'result-original-audit-input-failure.json')
executed=(R/'run_diagnosis.py').read_text('utf-8').replace(" shutil.copy2(H/'B.json',RUNS/'B.json')\n",'',1)
(R/'run_diagnosis.executed.py').write_text(executed,encoding='utf-8')
shutil.copy2(R/'harness/B.json',R/'runs/B.json')
assert c.read(R/'runs/B.json')==c.read(R/'runs/G1/G/G0.json')
inputs=[json.loads(z) for z in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()]
labels=[json.loads(z) for z in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()]
audited=a.arm('G1',inputs,labels);cap=capacity.analyze(R/'runs/G1/G')
assert cap['client_peak_inflight']==256 and cap['backend_status_errors']==0
result['arms'].append(dict(name='G1',summary=audited,capacity=cap,sim_binary=str(R/'bin/shared-gpu-trace.exe'),sim_binary_sha256=c.sha(R/'bin/shared-gpu-trace.exe'),trace=True))
result.update(status='PASS_C256_TIMING_DIAGNOSIS_RAW_COMPLETE',audit_input_repair=dict(original_failure='result-original-audit-input-failure.json',copied='unchanged frozen B.json into expected runs/B.json',native_reruns=0,original_error=result.pop('error')))
p.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('PASS: G1 original raw/GT/drain/closure audited; no native rerun')
