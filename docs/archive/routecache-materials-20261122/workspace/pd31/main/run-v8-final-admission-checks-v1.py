import json,subprocess,sys,hashlib
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop'
cmds=[[sys.executable,'-X','utf8','-B',str(B/'c/verify-upstream-phase-metadata-v1.py'),'--out',str(B/'c/pdu13-upstream-phase-metadata-attempt-1.json')],[str(B/'bin/structurecheck-preserved.exe'),'-root',str(R)],['git','diff','--check']]
rows=[]
for cmd in cmds:
 rc=subprocess.run(cmd,cwd=R).returncode;rows.append(dict(command=cmd,exit_code=rc))
 if rc:break
passed=len(rows)==3 and all(x['exit_code']==0 for x in rows)
with (B/'main/v8-final-admission-checks-v1.json').open('x',encoding='utf8') as f:json.dump(dict(passed=passed,commands=rows,no_business_HTTP_services=True,github_CI='not_run'),f,indent=2)
sys.exit(0 if passed else 1)
