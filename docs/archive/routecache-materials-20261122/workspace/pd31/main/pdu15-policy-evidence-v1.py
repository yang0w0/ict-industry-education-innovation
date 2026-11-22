import hashlib,json,subprocess,sys
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop'
summary=B.parent/'pdu15/run/summary.json';plan=B/'main/pdu15-plan.json';ss='81a45b77ecf7e725e61dd6d0f3e061b305a0a7ee39e2adddd4dd8da77b4706cc';ps='0190997704d553c9e78809c5f7b72725e8c3c4f621bfa11c0ac223a002713f8f';sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest();assert sha(summary)==ss and sha(plan)==ps
helpers={B/'c/verify-guarded-pool-metadata-v1.py':'d2e0f05c20f2f5b08966c1455aa0143dce051ab6f7154fc014614b8fd2f86142',B/'b/analyze-gateway-queue-evidence-v1.py':'3e2e17e7b81898bbedbcbc960d350058f83e0dad8f8bf117310423c18ea14518'};assert all(sha(p)==s for p,s in helpers.items())
py=[sys.executable,'-X','utf8','-B'];cmds=[py+[str(B/'c/verify-guarded-pool-metadata-v1.py'),'--summary',str(summary),'--summary-sha256',ss,'--plan',str(plan),'--plan-sha256',ps,'--out',str(B/'c/pdu15-guarded-pool-metadata-attempt-1.json')],py+[str(B/'b/analyze-gateway-queue-evidence-v1.py'),'--run-root',str(B.parent/'pdu15'),'--summary-sha256',ss,'--plan-sha256',ps,'--out',str(B/'b/pdu15-gateway-queue-attempt-1.json')],[str(B/'bin/structurecheck-preserved.exe'),'-root',str(R)],['git','diff','--check']]
rows=[]
for cmd in cmds:
 rc=subprocess.run(cmd,cwd=R).returncode;rows.append(dict(command=cmd,exit_code=rc))
 if rc:break
passed=len(rows)==4 and all(x['exit_code']==0 for x in rows) and all(sha(p)==s for p,s in helpers.items())
with (B/'main/pdu15-policy-evidence-receipt-v1.json').open('x',encoding='utf8') as f:json.dump(dict(passed=passed,commands=rows,helper_sources_stable=True,summary_sha256=ss,plan_sha256=ps,HTTP_business_services=0,CI='not_run'),f,ensure_ascii=False,indent=2)
sys.exit(0 if passed else 1)
