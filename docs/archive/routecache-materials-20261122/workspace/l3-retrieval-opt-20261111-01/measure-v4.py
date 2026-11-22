"""Frozen fresh evaluation followed by the authorized one-minute AIPerf arms."""
import json
import subprocess
import sys
import time
import harness as h
from final_validate import fingerprint

def invoke(name,command,allowed=(0,)):
    path=h.OUT/(name+'-console.log')
    with path.open('xb') as log:
        start=time.monotonic();result=subprocess.run(command,cwd=h.OUT,stdout=log,stderr=subprocess.STDOUT)
    item=dict(command=command,exit_code=result.returncode,seconds=time.monotonic()-start,console=str(path))
    h.save(h.OUT/(name+'-execution.json'),item)
    if result.returncode not in allowed:raise RuntimeError(f'{name} failed: {item}')
    return item

selection=json.loads((h.OUT/'selected-profile-v4-final.json').read_text(encoding='utf-8'))
collection=selection['collection'];assert collection=='opt_n11000_v4_hnsw32'
prefix='final-v4-exec2'
phases=[]
try:
    phases.append(invoke('fresh-validation-v4-exec2',[sys.executable,'validate_v4.py','--selection','selected-profile-v4-final.json',
        '--gate','CALIBRATION-GATE-V4-FINAL.json','--collection',collection,'--prefix',prefix,
        '--reserve-dir','fresh-v4','--semantic-proof','fresh-v4/semantic-proof.json','--run'],(0,2)))
    validation=json.loads((h.OUT/(prefix+'-summary.json')).read_text(encoding='utf-8'))
    assert validation['safety_qualified'],'do not benchmark settings that failed fresh correctness'
    phases.append(invoke('aiperf-v4-exec2',[sys.executable,'aiperf_compare.py','--selection','selected-profile-v4-final.json',
        '--collection',collection,'--positive-queries',prefix+'-positive-queries.jsonl',
        '--output','aiperf-final-v4-01','--run']))
    before=validation['bank_before'];after=fingerprint(h.scroll(collection))
    h.save(h.OUT/'post-aiperf-v4-bank-fingerprint.json',dict(before=before,after=after,unchanged=before==after))
    assert before==after
    phases.append(invoke('snapshot-v4-exec2',[sys.executable,'archive_bank.py','--selection','selected-profile-v4-final.json','--output','bank-backup-v4']))
    assert not (h.OUT/'FINAL-V4-RESULT.json').exists()
    h.save(h.OUT/'FINAL-V4-RESULT.json',dict(validation_prefix=prefix,phases=phases,
        first_attempt='Schema adapter abort after parameter freeze, zero business requests; retained unchanged.'))
finally:
    h.save(h.OUT/'measurement-v4-exec2-execution.json',dict(phases=phases))
