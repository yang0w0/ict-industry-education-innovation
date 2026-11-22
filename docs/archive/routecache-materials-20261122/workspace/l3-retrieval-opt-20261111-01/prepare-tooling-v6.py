"""Prepare separate V6 tools without changing any sealed V5 input."""
from pathlib import Path
import json

root=Path(__file__).resolve().parent
def copy(source,target,edits):
    text=(root/source).read_text(encoding='utf-8')
    for old,new in edits:
        assert old in text,(source,old);text=text.replace(old,new)
    path=root/target
    if path.exists():assert path.read_text(encoding='utf-8')==text,(target,'partial preparation changed')
    else:
        with path.open('x',encoding='utf-8') as output:output.write(text)

copy('harness_v5.py','harness_v6.py', [('V5-only','V6-only'),('candidate-v5-gateway.exe','candidate-v6-gateway.exe')])
copy('dependencies_v5.py','dependencies_v6.py',[('epoch-v5','epoch-v6')])
copy('stop_dependencies_v5.py','stop_dependencies_v6.py',[('epoch-v5','epoch-v6')])
copy('aiperf_v5.py','aiperf_v6.py', [('V5 binary','V6 binary'),('import harness_v5 as v5','import harness_v6 as v6'),
    ('v5.install','v6.install'),('v5.BINARY','v6.BINARY'),('v5.h.','v6.h.'),
    ("experiment_epoch='v5'","experiment_epoch='v6'"),("'aiperf_v5.py'","'aiperf_v6.py'"),("'harness_v5.py'","'harness_v6.py'")])
copy('validate_v5_exec2.py','validate_v6.py',[('epoch-v5/PROTOCOL.json','epoch-v6/PROTOCOL.json'),
    ("default='harness_v5.py'","default='harness_v6.py'"),("default='final-v5'","default='final-v6'")])
copy('measure_final_v5_exec2.py','measure_final_v6.py',[
    ('aiperf-final-v5-exec2-01','aiperf-final-v6-01'),('final-v5-exec2','final-v6'),('epoch-v5','epoch-v6'),
    ('selected-profile-operating.json','selected-profile.json'),('CALIBRATION-GATE-OPERATING.json','CALIBRATION-GATE.json'),
    ('FINAL-RESULT-EXEC2.json','FINAL-RESULT.json'),('post-aiperf-bank-fingerprint-exec2.json','post-aiperf-bank-fingerprint.json'),
    ('final-measurement-phases-exec2.json','final-measurement-phases.json'),('EVALUATION-INPUT-LOCK-EXEC2.json','EVALUATION-INPUT-LOCK.json'),
    ('final-preflight-exec2','final-preflight'),('final-validation-exec2','final-validation'),('final-aiperf-exec2','final-aiperf'),
    ('validate_v5_exec2.py','validate_v6.py'),('candidate-v5-gateway.exe','candidate-v6-gateway.exe'),
    ('harness_v5.py','harness_v6.py'),('fresh-v5','fresh-v6'),('aiperf_v5.py','aiperf_v6.py')])
with (root/'epoch-v6/source-before.json').open('xb') as output:output.write((root/'epoch-v5/source-after.json').read_bytes())
print(json.dumps(dict(prepared=True,production_source_changes=False,future_data_read=False)))
