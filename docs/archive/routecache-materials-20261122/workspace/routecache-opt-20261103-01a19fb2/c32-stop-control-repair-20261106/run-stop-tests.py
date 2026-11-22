"""One bounded, offline-only targeted run; unique receipts preserve every failure."""
from pathlib import Path
import argparse, contextlib, hashlib, importlib, io, json, os, sys, time, unittest

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True

def ident(path):
    path=Path(path)
    return dict(path=str(path),bytes=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())

class Recorded(unittest.TextTestResult):
    def startTest(self,test):
        self.started=time.perf_counter();super().startTest(test)
    def record(self,test,status,detail=None):
        self.rows.append(dict(test=test.id(),status=status,
                             seconds=time.perf_counter()-self.started,detail=detail))
    def addSuccess(self,test):super().addSuccess(test);self.record(test,'PASS')
    def addFailure(self,test,error):
        super().addFailure(test,error);self.record(test,'FAIL',self._exc_info_to_string(error,test))
    def addError(self,test,error):
        super().addError(test,error);self.record(test,'ERROR',self._exc_info_to_string(error,test))
    def addSkip(self,test,reason):super().addSkip(test,reason);self.record(test,'NOT_RUN',reason)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',required=True);args=ap.parse_args()
    out=Path(args.out).resolve();out.relative_to(HERE)
    if out.exists():raise RuntimeError('Refuse to overwrite an earlier test run')
    out.mkdir(parents=True);os.environ['STOP_TEST_ARTIFACT_ROOT']=str(out/'fixtures')
    source_names=('diagnostic.py','coverage_watch.py','stop_control.py','test_stop_control.py','run_stop_tests.py')
    sources=[ident(HERE/name) for name in source_names]
    sys.path.insert(0,str(HERE));module=importlib.import_module('test_stop_control')
    suite=unittest.defaultTestLoader.loadTestsFromModule(module);planned=suite.countTestCases()
    stream=io.StringIO();runner=unittest.TextTestRunner(stream=stream,verbosity=2,resultclass=Recorded)
    Recorded.rows=[];started=time.perf_counter();result=runner.run(suite)
    after=[ident(HERE/name) for name in source_names]
    log=stream.getvalue();(out/'unittest.txt').write_text(log,encoding='utf-8')
    payload=dict(schema='stop_control_targeted_offline_result_v1',
        scope='FAKE_RUNTIME_FAKE_COLLECTOR_CONTROL_LOGIC_ONLY',
        planned=planned,executed=result.testsRun,passed=sum(x['status']=='PASS' for x in result.rows),
        failed=sum(x['status'] in ('FAIL','ERROR') for x in result.rows),
        not_run=planned-result.testsRun+sum(x['status']=='NOT_RUN' for x in result.rows),
        successful=result.wasSuccessful() and sources==after,
        wall_seconds=time.perf_counter()-started,sources=sources,sources_unchanged=sources==after,
        cases=result.rows,services_started=0,HTTP_network_calls=0,new_charge_seconds=0)
    with (out/'result.json').open('x',encoding='utf-8') as f:
        json.dump(payload,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
    print(json.dumps({k:v for k,v in payload.items() if k not in ('sources','cases')},ensure_ascii=False))
    return 0 if payload['successful'] else 1

if __name__=='__main__':raise SystemExit(main())
