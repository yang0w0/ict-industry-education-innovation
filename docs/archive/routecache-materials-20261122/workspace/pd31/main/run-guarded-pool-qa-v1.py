"""Serialized observer unit fixtures and required static checks, no real services."""
import hashlib,json,os,subprocess,sys,unittest
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop';T=R/'tests/l3-acceptance'
sys.path.insert(0,str(T))
suite=unittest.defaultTestLoader.loadTestsFromNames(['test_perf_day_sources','test_perf_day_upstream_phases','test_perf_day_native','test_perf_day_guarded_pool'])
fixtures=B/'temp/go-env/guarded-pool-qa-1';fixtures.mkdir()
class FixtureResult(unittest.TextTestResult):
 def startTest(self,test):
  if test.id().endswith(('test_three_request_gzip_keepalive_capture_and_exit','test_fresh_and_default_keepalive_four_requests')):
   folder=fixtures/test._testMethodName;folder.mkdir()
   os.environ.update(PERF_DAY_BUDGET_ROOT=str(B),PERF_DAY_TEST_ROOT=str(folder),PERF_DAY_CAPTURE_ARTIFACT_DIR=str(folder/'capture'))
  super().startTest(test)
r=unittest.TextTestRunner(verbosity=2,resultclass=FixtureResult).run(suite)
rows=[]
if r.wasSuccessful():
 for cmd in ([str(B/'bin/structurecheck-preserved.exe'),'-root',str(R)],['git','diff','--check']):
  rc=subprocess.run(cmd,cwd=R).returncode;rows.append(dict(command=cmd,exit_code=rc))
  if rc:break
if r.wasSuccessful() and len(rows)==2 and all(x['exit_code']==0 for x in rows):
 before_master=hashlib.sha256((B/'protocol.json').read_bytes()).hexdigest()
 cli=[sys.executable,'-X','utf8','-B',str(B/'main/register-native-batch.py')]
 for label,args,expected in [('help',['--help'],0),('mutual-exclusion',['--name','pdu15','--arm','O','--formal-count','4800','--window','185','--base-port','48600','--fresh-native-upstream','--guarded-native-upstream'],2)]:
  result=subprocess.run(cli+args,cwd=R,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=20)
  with (fixtures/(label+'.log')).open('xb') as output:output.write(result.stdout)
  observed=result.returncode==expected and (label!='mutual-exclusion' or b'not allowed with argument' in result.stdout)
  rows.append(dict(command=cli+args,exit_code=result.returncode,expected_exit_code=expected,matched_expected=observed))
 assert before_master==hashlib.sha256((B/'protocol.json').read_bytes()).hexdigest()
 assert not (B.parent/'pdu15').exists() and not (B/'main/pdu15-plan.json').exists()
passed=r.wasSuccessful() and len(rows)==4 and all(x.get('matched_expected',x['exit_code']==0) for x in rows)
paths=[T/x for x in ('perf_day_sources.py','test_perf_day_upstream_phases.py','perf_day_native.py','test_perf_day_native.py','test_perf_day_sources.py','test_perf_day_guarded_pool.py')]+[R/'docs/interfaces/tests.md',B/'main/register-native-batch.py']
receipt=dict(passed=passed,tests_run=r.testsRun,failures=len(r.failures),errors=len(r.errors),skipped=len(r.skipped),commands=rows,source_hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},synthetic_backend_requests_expected=11,synthetic_request_success_assertions_passed=r.wasSuccessful(),business_chat_actual=0,real_native_actual=0,github_CI='not_run',no_transport_root_cause_fix_claim=True)
with (B/'main/guarded-pool-qa-v1.json').open('x',encoding='utf8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2)
print(json.dumps(receipt));sys.exit(0 if passed else 1)
