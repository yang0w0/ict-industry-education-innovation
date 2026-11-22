"""Serialized observer unit fixtures and required static checks, no real services."""
import hashlib,json,subprocess,sys,unittest
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop';T=R/'tests/l3-acceptance'
sys.path.insert(0,str(T))
suite=unittest.defaultTestLoader.loadTestsFromNames(['test_perf_day_sources','test_perf_day_upstream_phases','test_perf_day_native'])
r=unittest.TextTestRunner(verbosity=2).run(suite)
rows=[]
if r.wasSuccessful():
 for cmd in ([str(B/'bin/structurecheck-preserved.exe'),'-root',str(R)],['git','diff','--check']):
  rc=subprocess.run(cmd,cwd=R).returncode;rows.append(dict(command=cmd,exit_code=rc))
  if rc:break
passed=r.wasSuccessful() and len(rows)==2 and all(x['exit_code']==0 for x in rows)
paths=[T/x for x in ('perf_day_sources.py','test_perf_day_upstream_phases.py','perf_day_native.py','test_perf_day_native.py','test_perf_day_sources.py')]+[R/'docs/interfaces/tests.md',B/'main/register-native-batch.py']
receipt=dict(passed=passed,tests_run=r.testsRun,failures=len(r.failures),errors=len(r.errors),skipped=len(r.skipped),commands=rows,source_hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},synthetic_backend_requests_expected=5,synthetic_request_success_assertions_passed=r.wasSuccessful(),business_chat_actual=0,real_native_actual=0,github_CI='not_run',no_transport_root_cause_fix_claim=True)
with (B/'main/upstream-phase-qa-v1.json').open('x',encoding='utf8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2)
print(json.dumps(receipt));sys.exit(0 if passed else 1)
