"""Source-selected exact test identity controls, entirely in memory."""
import re
from prepare import ROOT,read,save,sha
from go_json_gate import evaluate
s=read(ROOT/'TARGET-SELECTION.json');source=ROOT/'source'/s['source_path']
assert sha(source)==s['source_sha256']
text=source.read_text(encoding='utf-8')
assert set(re.findall(r'^func (Test\w+)\(t \*testing\.T\)',text,re.M))==set(s['roots'])
children=re.findall(r'\{"([^"\n]+)", [48], (?:1|12)\}',text)
assert {s['roots'][1]+'/'+n for n in children}=={n for n in s['leaves'] if '/' in n}
p=s['package'];rows=[{'Package':p,'Action':'start'}]
for n in sorted(set(s['roots']+s['leaves'])):rows.extend([{'Package':p,'Test':n,'Action':'run'},{'Package':p,'Test':n,'Action':'pass'}])
rows.append({'Package':p,'Action':'pass'})
assert evaluate(rows,p,s['roots'],s['leaves'])['state']=='PASS'
negative=[]
for label,bad in [('missing child',[r for r in rows if r.get('Test')!=s['leaves'][3]]),('skip child',[dict(r,Action='skip') if r.get('Test')==s['leaves'][3] and r['Action']=='pass' else r for r in rows]),('duplicate pass',rows+[{'Package':p,'Test':s['leaves'][0],'Action':'pass'}]),('missing knee root',[r for r in rows if r.get('Test')!=s['roots'][3]]),('run-only child',rows+[{'Package':p,'Test':s['leaves'][0]+'/unexpected','Action':'run'}]),('wrong package',[dict(r,Package='OTHER') for r in rows])]:
    assert evaluate(bad,p,s['roots'],s['leaves'])['state']=='FAIL',label
    negative.append(label)
save(ROOT/'TARGET-CASE-CONTROLS.json',{'status':'PASS_SOURCE_PINNED_SYNTHETIC_EVENTS','source_sha256':sha(source),'roots':4,'leaves':6,'negative_controls_rejected':negative,'native_execution':'NOT_RUN'})
print('PASS: source4roots/6leaves;6 strict JSON identity controls; native NOT_RUN')
