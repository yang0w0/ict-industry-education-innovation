"""Retain rejected request bytes and create a fresh review revision offline."""
from pathlib import Path
import json,shutil
BASE=Path(__file__).resolve().parent.parent
OLD=BASE/'joint-public-w1r2-20261114-01';ROOT=BASE/'joint-public-w1r2-20261114-02'
assert not ROOT.exists()
assert not any((OLD/'runs').iterdir()) and not any((OLD/'bin').iterdir())
shutil.copytree(OLD,ROOT)
for name in ['MACHINE-REQUEST-W1R2.json','GRANT.template.json','SUPPORT-SHA256.json']:
    (ROOT/name).rename(ROOT/(name+'.REJECTED-REVIEW-01.reference'))
for p in ROOT.glob('*.py'):
    text=p.read_text(encoding='utf-8')
    text=text.replace('joint-public-w1r2-20261114-01-run-01','joint-public-w1r2-20261114-02-run-01')
    p.write_text(text,encoding='utf-8',newline='\n')
for name in ['REQUEST-PLAN-UNBOUND.json','intake/W1R2-RUNTIME-PLAN.json','RUNTIME-STAGING-RECEIPT.json','BUDGET-CONTRACT.json']:
    p=ROOT/name
    text=p.read_text(encoding='utf-8').replace(str(OLD).replace('\\','\\\\'),str(ROOT).replace('\\','\\\\')).replace('joint-public-w1r2-20261114-01-run-01','joint-public-w1r2-20261114-02-run-01')
    p.write_text(text,encoding='utf-8',newline='\n')
with (ROOT/'TIMER-REVIEW-REJECTION-01.json').open('x',encoding='utf-8') as f:
    json.dump({'state':'PREVIOUS_LOCAL_REQUEST_REJECTED_BEFORE_DELIVERY_OR_TICKET','previous_root':str(OLD),'reason':'Timer.cancel without callback join/closed-state barrier permits old callback to affect later phase or post-result state','correction':'Fresh review revision; callback has no native/engine mutation; synchronized close+boundedjoin and monitor/main-owned failure application','native_execution':'NOT_RUN','old_root_written':False},f,indent=2)
print(ROOT)
