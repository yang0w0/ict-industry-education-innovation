import ast,copy,hashlib,importlib.util,json,subprocess,sys,time
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop';sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest();read=lambda p:json.loads(Path(p).read_bytes())
files=('guarded-face-contract-v1.py','review-guarded-face-v1.py','adjudicate-formal-series-v5.py','run-frozen-series-v2.py','freeze-final-series-v5.py')
for name in files:ast.parse((B/'main'/name).read_bytes())
ss='81a45b77ecf7e725e61dd6d0f3e061b305a0a7ee39e2adddd4dd8da77b4706cc';ps='0190997704d553c9e78809c5f7b72725e8c3c4f621bfa11c0ac223a002713f8f';gp=B/'c/pdu15-guarded-pool-metadata-attempt-1.json';qp=B/'b/pdu15-gateway-queue-attempt-2.json';guard=B/'c/verify-guarded-pool-metadata-v1.py';queue=B/'b/analyze-gateway-queue-evidence-v2.py'
assert sha(guard)=='d2e0f05c20f2f5b08966c1455aa0143dce051ab6f7154fc014614b8fd2f86142' and sha(queue)=='3e1f6ca2a0977f19fabd6de9245d8d9719669a4f5f29045eb107a2af5aaf2d0e'
cmd=[sys.executable,'-X','utf8','-B',str(queue),'--run-root',str(B.parent/'pdu15'),'--formal-count','4800','--summary-sha256',ss,'--plan-sha256',ps,'--out',str(qp)]
rc=subprocess.run(cmd,cwd=R).returncode;assert rc==0
spec=importlib.util.spec_from_file_location('policy_contract',B/'main/guarded-face-contract-v1.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
series={'guarded_policy_entry':{'path':str(guard),'sha256':sha(guard)},'queue_policy_entry':{'path':str(queue),'sha256':sha(queue)}}
face={'plan_path':str(B/'main/pdu15-plan.json'),'plan_sha256':ps}
runtime={'plan_sha256':ps,'summary_path':str(B.parent/'pdu15/run/summary.json'),'summary_sha256':ss,'runtime_valid':True,'planned':4868,'actual_business_requests':4868}
positive=m.verify(series,face,runtime,gp,qp,require_formal=False);assert positive['passed']
cases=[]
def rejected(label,operation):
 try:operation()
 except (AssertionError,FileNotFoundError,KeyError) as exc:cases.append(dict(case=label,rejected=True,error_type=type(exc).__name__));return
 raise AssertionError('negative contract accepted: '+label)
rejected('short_4868_cannot_count_as_formal14468',lambda:m.verify(series,face,runtime,gp,qp))
rejected('missing_guard_receipt',lambda:m.verify(series,face,runtime,B/'c/does-not-exist-guarded-test.json',qp,False))
rejected('wrong_summary_SHA',lambda:m.verify(series,face,{**runtime,'summary_sha256':'0'*64},gp,qp,False))
rejected('wrong_plan_SHA',lambda:m.verify(series,{**face,'plan_sha256':'0'*64},runtime,gp,qp,False))
wrong=copy.deepcopy(series);wrong['queue_policy_entry']['sha256']='0'*64
rejected('wrong_helper_revision',lambda:m.verify(wrong,face,runtime,gp,qp,False))
rows=[]
for cmd in ([str(B/'bin/structurecheck-preserved.exe'),'-root',str(R)],['git','diff','--check']):
 rc=subprocess.run(cmd,cwd=R).returncode;rows.append(dict(command=cmd,exit_code=rc));assert rc==0
with (B/'main/guarded-formal-contract-qa-v1.json').open('x',encoding='utf8') as f:json.dump(dict(passed=True,positive='Actual pdu15 short receipts, explicitly require_formal=False; no relabel/reconstruction',positive_binding=positive,negative_cases=cases,commands=rows,source_hashes={str(B/'main'/n):sha(B/'main'/n) for n in files},queue_v2_sha256=sha(queue),HTTP_business_services=0,formal_admission=False,created_unix_ns=time.time_ns()),f,ensure_ascii=False,indent=2)
print('five negative policy bindings rejected;actual short receipt binding passed;not formal')
