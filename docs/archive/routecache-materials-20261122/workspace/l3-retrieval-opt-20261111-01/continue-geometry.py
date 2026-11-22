"""Requalification, realistic tuning, then untouched independent verification."""
import subprocess
import sys
import time
import traceback
import harness as h

steps=[
    ('quality-v2',['requalify_quality.py']),
    ('pool-v2',['realistic_pool.py']),
    ('independent-v2',['final_validate.py','--selection','selected-profile-v2.json','--collection','opt_n10000_v3','--prefix','final-v2']),
    ('aiperf-v2',['aiperf_compare.py','--selection','selected-profile-v2.json','--collection','opt_n10000_v3',
        '--positive-queries','final-v2-positive-queries.jsonl','--output','aiperf-final-v2-01','--run']),
    ('backup-v2',['archive_bank.py']),
]
receipt=[]
try:
    for label,args in steps:
        h.save(h.OUT/'geometry-progress.json',dict(stage=label,state='RUNNING',completed=receipt,unix=time.time()))
        print('starting '+label,flush=True);began=time.time()
        with (h.OUT/(label+'-console.log')).open('x',encoding='utf-8') as log:
            child=subprocess.run([sys.executable,*args],cwd=h.OUT,stdout=log,stderr=subprocess.STDOUT)
        receipt.append(dict(stage=label,exit_code=child.returncode,seconds=time.time()-began))
        if child.returncode:raise RuntimeError('experiment failed: '+label)
    h.save(h.OUT/'geometry-progress.json',dict(state='PASS',completed=receipt,unix=time.time()))
except BaseException as error:
    h.save(h.OUT/'geometry-progress.json',dict(state='FAIL',completed=receipt,error=str(error),traceback=traceback.format_exc(),unix=time.time()))
    raise
