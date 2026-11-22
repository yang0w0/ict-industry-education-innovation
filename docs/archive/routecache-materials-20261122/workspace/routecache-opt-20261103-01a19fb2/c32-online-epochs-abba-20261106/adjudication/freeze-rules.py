"""Run synthetic boundaries, then seal v2 once before new performance data."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,io,json,time,unittest

HERE=Path(__file__).resolve().parent
def identity(path):
 with path.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
 return {'name':path.name,'bytes':path.stat().st_size,'sha256':sha}

def main():
 dest=HERE/'freeze-v2.json'
 if dest.exists():raise SystemExit('v2 already frozen; refusing overwrite')
 output=io.StringIO();start=time.perf_counter()
 suite=unittest.defaultTestLoader.discover(str(HERE),pattern='test_adjudication.py')
 result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
 (HERE/'synthetic-tests.log').write_text(output.getvalue(),encoding='utf8')
 receipt={'schema':'ABBA_adjudication_synthetic_tests_v2','synthetic_only':True,'passed':result.wasSuccessful(),'test_methods':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'elapsed_seconds':time.perf_counter()-start,'new_performance_data_read':False,'services_started':0,'new_load_seconds':0,'new_budget_charge':0}
 (HERE/'synthetic-test-receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 if not result.wasSuccessful():raise SystemExit(output.getvalue())
 names=['rules-v2.json','RULES-v2.md','adjudicate.py','test_adjudication.py','freeze_rules.py','synthetic-test-receipt.json','synthetic-tests.log']
 prior=HERE.parent.parent/'c32-online-epochs-candidate-20261106/replay/PERFORMANCE-PREREGISTRATION.md'
 frozen={'schema':'ABBA_adjudication_freeze_v2','frozen_at_beijing':datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='microseconds'),'before_any_new_performance_data':True,'artifacts':[identity(HERE/n) for n in names],'prior_preregistration_unchanged_identity':{'path':str(prior),**identity(prior)},'performance_execution_status':'NOT_RUN','new_load_seconds':0,'new_budget_charge':0}
 dest.write_text(json.dumps(frozen,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({'passed':True,'test_methods':result.testsRun,'freeze_sha256':identity(dest)['sha256'],'frozen_at_beijing':frozen['frozen_at_beijing']},ensure_ascii=False))

if __name__=='__main__':main()
