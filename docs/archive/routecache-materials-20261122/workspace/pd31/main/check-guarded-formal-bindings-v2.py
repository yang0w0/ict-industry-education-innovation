import ast,copy,hashlib,importlib.util,json,subprocess,sys,time
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop';sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest();read=lambda p:json.loads(Path(p).read_bytes())
files=('guarded-face-contract-v2.py','review-guarded-face-v2.py','adjudicate-formal-series-v6.py','run-frozen-series-v3.py','freeze-final-series-v6.py')
for name in files:ast.parse((B/'main'/name).read_bytes())
path=B/'main/guarded-face-contract-v2.py';sp=importlib.util.spec_from_file_location('contract',path);m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
policy=B/'c/series-guarded-pool-supplement-v12.json';guard=B/'c/verify-guarded-pool-metadata-v1.py';queue=B/'b/analyze-gateway-queue-evidence-v2.py';gp=B/'c/pdu15-guarded-pool-metadata-attempt-1.json';qp=B/'b/pdu15-gateway-queue-attempt-2.json';cp=read(B/'c/pdu15-independent-v1-summary.json')
series={'guarded_policy_entry':{'path':str(guard),'sha256':sha(guard)},'queue_policy_entry':{'path':str(queue),'sha256':sha(queue)},'observer_policy_entry':{'path':str(policy),'sha256':sha(policy)},'independent_judges':read(policy)['frozen_judges']}
face={'name':'O-short-fixture','run_id':'pdu15','plan_path':str(B/'main/pdu15-plan.json'),'plan_sha256':sha(B/'main/pdu15-plan.json')};rt={'plan_sha256':face['plan_sha256'],'summary_path':str(B.parent/'pdu15/run/summary.json'),'summary_sha256':sha(B.parent/'pdu15/run/summary.json'),'runtime_valid':True,'planned':4868,'actual_business_requests':4868}
positive=m.verify(series,face,rt,gp,qp,False);binding=m.verify_independent(series,face,rt,cp);cases=[]
def reject(label,op):
 try:op()
 except (AssertionError,FileNotFoundError,KeyError) as exc:cases.append({'case':label,'rejected':True,'exception':type(exc).__name__});return
 raise AssertionError('negative accepted: '+label)
reject('short_cannot_be_formal',lambda:m.verify(series,face,rt,gp,qp))
reject('missing_guard',lambda:m.verify(series,face,rt,B/'c/missing-test-only.json',qp,False))
reject('wrong_plan',lambda:m.verify(series,{**face,'plan_sha256':'0'*64},rt,gp,qp,False))
reject('wrong_summary',lambda:m.verify(series,face,{**rt,'summary_sha256':'0'*64},gp,qp,False))
x=copy.deepcopy(series);x['queue_policy_entry']['sha256']='0'*64
reject('wrong_extra_helper',lambda:m.verify(x,face,rt,gp,qp,False))
reject('actual_old_v8_O2_C_summary',lambda:m.verify_independent(series,face,rt,read(B/'c/v8-O2-independent-v1-summary.json')))
x=copy.deepcopy(cp);x['run_id']='old-run';reject('wrong_independent_run_id',lambda:m.verify_independent(series,face,rt,x))
x=copy.deepcopy(cp);x['arm']='D';reject('wrong_independent_arm',lambda:m.verify_independent(series,face,rt,x))
x=copy.deepcopy(cp);x['source_after'][0]['sha256']='0'*64;reject('independent_sources_changed',lambda:m.verify_independent(series,face,rt,x))
for label,suffix in [('wrong_independent_plan','frozen-plan.json'),('wrong_independent_summary','summary.json'),('wrong_original_judge','audit_formal_raw.py')]:
 x=copy.deepcopy(cp)
 for rows in (x['source_before'],x['source_after']):
  row=next(v for v in rows if v['path'].endswith(suffix));row['sha256']='0'*64
 reject(label,lambda x=x:m.verify_independent(series,face,rt,x))
rows=[]
for cmd in ([str(B/'bin/structurecheck-preserved.exe'),'-root',str(R)],['git','diff','--check']):
 rc=subprocess.run(cmd,cwd=R).returncode;rows.append({'command':cmd,'exit_code':rc});assert rc==0
with (B/'main/guarded-formal-bindings-qa-v2.json').open('x',encoding='utf8') as f:json.dump(dict(passed=True,scope='Small actual pdu15 receipts only; no formal relabel or workload',positive_extra_policy=positive,positive_independent_binding=binding,negative_cases=cases,commands=rows,source_hashes={str(B/'main'/n):sha(B/'main'/n) for n in files},HTTP_business_services=0,formal_admission=False,created_unix_ns=time.time_ns()),f,ensure_ascii=False,indent=2)
print('actual short identity binding passed;12 negative contracts rejected;formal admission false')
