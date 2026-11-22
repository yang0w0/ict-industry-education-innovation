"""Negative target/authorization/phase controls, synthetic only, no Engine."""
import ast,copy,json,tempfile
from pathlib import Path
import controller as c
import phase_budget as pb
from go_json_gate import evaluate
from prepare import ROOT,read,save
for p in ROOT.glob('*.py'):ast.parse(p.read_text(encoding='utf-8-sig'),str(p))
try:c.verify_inputs()
except AssertionError as e:assert 'UNBOUND' in str(e)
else:raise AssertionError('UNBOUND source admitted')
s=read(ROOT/'TARGET-SELECTION.json');p=s['package']
rows=[{'Package':p,'Action':'start'}]
names=sorted(set(s['roots']+s['leaves']))
for n in names:rows.extend([{'Package':p,'Test':n,'Action':'run'},{'Package':p,'Test':n,'Action':'pass'}])
rows.append({'Package':p,'Action':'pass'})
assert evaluate(rows,p,s['roots'],s['leaves'])['state']=='PASS'
neg=[]
for label,bad in [
 ('missing child',[r for r in rows if r.get('Test')!=s['leaves'][3]]),
 ('skipped child',[dict(r,Action='skip') if r.get('Test')==s['leaves'][3] and r['Action']=='pass' else r for r in rows]),
 ('duplicate pass',rows+[{'Package':p,'Test':s['leaves'][0],'Action':'pass'}]),
 ('missing knee root',[r for r in rows if r.get('Test')!=s['roots'][3]]),
 ('unpassed child branch',rows+[{'Package':p,'Test':s['leaves'][0]+'/unexpected','Action':'run'}]),
 ('wrong package',[dict(r,Package='other') for r in rows]),
]:
    assert evaluate(bad,p,s['roots'],s['leaves'])['state']=='FAIL',label;neg.append(label)
class Engine:
    deadline=1000
    def __init__(self,failure=None):self.failure=failure;self.fail_calls=[]
    def fail(self,reason):
        self.fail_calls.append(reason)
        if self.failure is None:self.failure={'reason':reason}
class Timer:
    created=[]
    def __init__(self,delay,callback):self.delay=delay;self.callback=callback;self.cancelled=False;self.created.append(self)
    def start(self):pass
    def cancel(self):self.cancelled=True
original_save=pb.save;pb.save=lambda *args:None
try:
    e=Engine()
    with pb.phase(e,ROOT,'amplification-target',clock=lambda:100,timer_factory=Timer):pass
    assert Timer.created[-1].delay==240 and Timer.created[-1].cancelled
    e=Engine();e.deadline=150
    with pb.phase(e,ROOT,'amplification-target',clock=lambda:100,timer_factory=Timer):pass
    assert Timer.created[-1].delay==47
    e=Engine()
    try:
        with pb.phase(e,ROOT,'amplification-target',clock=lambda:100,timer_factory=Timer):Timer.created[-1].callback()
    except AssertionError:neg.append('phase watchdog stops later dispatch')
    else:raise AssertionError('deadline failure accepted')
    e=Engine({'reason':'FIRST_NATIVE_FAILURE'})
    with pb.phase(e,ROOT,'cleanup',clock=lambda:100,timer_factory=Timer):pass
    assert e.failure['reason']=='FIRST_NATIVE_FAILURE' and not e.fail_calls
    neg.append('cleanup retains first failure and permits result persistence')
finally:pb.save=original_save
budget=read(ROOT/'BUDGET-CONTRACT.json')
assert sum(budget['per_phase_max_seconds'].values())+budget['admission_metadata_cutoff_seconds']+budget['bookkeeping_headroom_seconds']==1800
save(ROOT/'OFFLINE-SCAFFOLD-CONTROLS.json',{'state':'PASS_SYNTHETIC_ONLY','positive_controls':5,'negative_controls_rejected':neg,'Engine_constructed':False,'Go_HTTP_Job':'NOT_RUN'})
print('PASS: UNBOUND refusal; exact4root6leaf positive;8 negative target/watchdog/cleanup controls; native NOT_RUN')
