"""Resume only the interrupted verification and remaining owned operations."""
import subprocess
import sys
import time
import traceback
import harness as h
steps=[
    ('repeat-c1',['repeat_independent_c1.py']),
    ('aiperf-final',['aiperf_compare.py','--selection','selected-profile-v3.json','--collection','opt_n10000_v3',
        '--positive-queries','final-v3-positive-queries.jsonl','--output','aiperf-final-v3-01','--run']),
    ('postcheck-final',['postcheck_bank.py']),
    ('backup-final',['archive_bank.py']),
]
receipt=[]
try:
    for name,command in steps:
        h.save(h.OUT/'resume-progress.json',dict(state='RUNNING',stage=name,completed=receipt,unix=time.time()))
        began=time.time()
        with (h.OUT/(name+'-console.log')).open('x',encoding='utf-8') as log:
            child=subprocess.run([sys.executable,*command],cwd=h.OUT,stdout=log,stderr=subprocess.STDOUT)
        receipt.append(dict(stage=name,exit_code=child.returncode,seconds=time.time()-began))
        if child.returncode:raise RuntimeError('remaining phase failed: '+name)
    h.save(h.OUT/'resume-progress.json',dict(state='PASS',completed=receipt,unix=time.time()))
except BaseException as error:
    h.save(h.OUT/'resume-progress.json',dict(state='FAIL',completed=receipt,error=str(error),traceback=traceback.format_exc(),unix=time.time()));raise
