"""Final serial-quality, four-Mock calibration, holdout, benchmark and preservation."""
import subprocess
import sys
import time
import traceback
import harness as h

steps=[
    ('calibration-v3',['final_calibration.py']),
    ('independent-v3',['final_validate.py','--selection','selected-profile-v3.json','--collection','opt_n10000_v3','--prefix','final-v3']),
    ('aiperf-v3',['aiperf_compare.py','--selection','selected-profile-v3.json','--collection','opt_n10000_v3',
        '--positive-queries','final-v3-positive-queries.jsonl','--output','aiperf-final-v3-01','--run']),
    ('postcheck-v3',['postcheck_bank.py']),
    ('backup-v3',['archive_bank.py']),
]
receipt=[]
try:
    for label,args in steps:
        h.save(h.OUT/'final-progress.json',dict(stage=label,state='RUNNING',completed=receipt,unix=time.time()))
        print('starting '+label,flush=True);began=time.time()
        with (h.OUT/(label+'-console.log')).open('x',encoding='utf-8') as log:
            child=subprocess.run([sys.executable,*args],cwd=h.OUT,stdout=log,stderr=subprocess.STDOUT)
        receipt.append(dict(stage=label,exit_code=child.returncode,seconds=time.time()-began))
        if child.returncode:raise RuntimeError('experiment failed: '+label)
    h.save(h.OUT/'final-progress.json',dict(state='PASS',completed=receipt,unix=time.time()))
except BaseException as error:
    h.save(h.OUT/'final-progress.json',dict(state='FAIL',completed=receipt,error=str(error),traceback=traceback.format_exc(),unix=time.time()))
    raise
