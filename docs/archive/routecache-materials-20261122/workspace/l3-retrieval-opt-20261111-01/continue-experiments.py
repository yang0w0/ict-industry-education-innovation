"""Sequential remaining experiments; fail closed before independent acceptance."""
import json
import subprocess
import sys
import time
import traceback
import harness as h

steps=[
    ('paired-stage1',['paired_stage1.py']),
    ('latency',['calibrate.py','--stage','latency','--collection','opt_n10000_v3','--prefix','calibration-final',
        '--quality-selection','calibration-v4-extended-quality-selection.json']),
    ('select',['choose_profile.py']),
    ('independent',['final_validate.py','--selection','selected-profile.json','--collection','opt_n10000_v3','--prefix','final-v1']),
    ('aiperf',['aiperf_compare.py','--selection','selected-profile.json','--collection','opt_n10000_v3',
        '--positive-queries','final-v1-positive-queries.jsonl','--output','aiperf-final-01','--run']),
]
receipt=[]
try:
    for label,args in steps:
        h.save(h.OUT/'remaining-progress.json',dict(stage=label,state='RUNNING',completed=receipt,unix=time.time()))
        print('starting '+label,flush=True);began=time.time()
        with (h.OUT/(label+'-final-console.log')).open('x',encoding='utf-8') as log:
            child=subprocess.run([sys.executable,*args],cwd=h.OUT,stdout=log,stderr=subprocess.STDOUT)
        receipt.append(dict(stage=label,exit_code=child.returncode,seconds=time.time()-began))
        if child.returncode:raise RuntimeError('experiment failed: '+label)
    h.save(h.OUT/'remaining-progress.json',dict(state='PASS',completed=receipt,unix=time.time()))
except BaseException as error:
    h.save(h.OUT/'remaining-progress.json',dict(state='FAIL',completed=receipt,error=str(error),traceback=traceback.format_exc(),unix=time.time()))
    raise
