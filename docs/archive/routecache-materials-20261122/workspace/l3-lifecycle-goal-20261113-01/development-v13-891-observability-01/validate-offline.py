"""Record bounded Python-only checks; no Go/Job/socket/service/dependency discovery."""
import ast,hashlib,json,os,re,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,value):p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    out=ROOT/'validation';out.mkdir(exist_ok=True)
    for name,cwd,modules,count in [
        ('CONTROLLER-CONTRACTS',ROOT/'controller-kernel',['test_offline','test_registration_offline'],27),
        ('EXPORT-REGRESSIONS',ROOT,['test_export_offline'],16)]:
        argv=[sys.executable,'-B','-m','unittest','-v',*modules]
        began=time.monotonic()
        result=subprocess.run(argv,cwd=cwd,capture_output=True,text=True,encoding='utf-8',
            timeout=30,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',PYTHON_COLORS='0'))
        (out/(name+'.stdout.log')).write_text(result.stdout,encoding='utf-8')
        (out/(name+'.stderr.log')).write_text(result.stderr,encoding='utf-8')
        actual=re.search(r'Ran (\d+) tests?',result.stderr)
        passed=result.returncode==0 and actual and int(actual[1])==count and result.stderr.rstrip().endswith('OK')
        inputs={str(p.relative_to(ROOT)):sha(p) for p in sorted(cwd.glob('*.py'))}
        inputs.update({str(p.relative_to(ROOT)):sha(p) for p in sorted((ROOT/'fixtures').rglob('*.json'))})
        if cwd.name=='controller-kernel':inputs.update({str(p.relative_to(ROOT)):sha(p) for p in sorted((cwd/'support').glob('*.py'))})
        save(out/(name+'.json'),{'status':'PASS' if passed else 'FAIL','argv':argv,'cwd':str(cwd),
            'exit_code':result.returncode,'tests_run':int(actual[1]) if actual else None,
            'elapsed_seconds':time.monotonic()-began,'input_sha256':inputs,
            'actual_passed_test_ids':re.findall(r'(?m)^(test_\w+ \([^\n]+\)) \.\.\. ok\s*$',result.stderr),
            'stdout_sha256':sha(out/(name+'.stdout.log')),'stderr_sha256':sha(out/(name+'.stderr.log')),
            'scope':'Python actual code/fake files/mocked API only; Go, native Job, services, sockets, actual ticket, benchmark NOT_RUN'})
        if not passed:raise ValueError(name+' failed; evidence retained')
    from export_trace import convert
    fixture=ROOT/'fixtures/exporter/controls.json'
    rows=[]
    for case in json.loads(fixture.read_text(encoding='utf-8-sig'))['cases']:
        row=convert(case['name'],'f'*64,case['stages'])
        if any(row[k]!=v for k,v in case['expected'].items()):raise ValueError('synthetic export mismatch: '+case['name'])
        rows.append(dict(row,fixture_case=case['name'],fixture_only=True))
    save(out/'SYNTHETIC-EXPORT-ROWS.json',{'scope':'SYNTHETIC_PYTHON_EXPORT_ONLY_NO_GO_M8_OR_HISTORICAL_EXECUTION',
        'fixture_sha256':sha(fixture),'exporter_sha256':sha(ROOT/'export_trace.py'),'cases_pass':len(rows),'rows':rows})
    parsed=[]
    for p in sorted(ROOT.glob('*.py'))+sorted((ROOT/'controller-kernel').rglob('*.py')):
        ast.parse(p.read_text(encoding='utf-8-sig'),filename=str(p));parsed.append(p.relative_to(ROOT).as_posix())
    save(out/'PYTHON-SYNTAX.json',{'status':'PASS','files':parsed,'Go_compile':'NOT_RUN'})
    print(json.dumps({'controller':27,'exporter':16,'synthetic_export_cases':len(rows),'Python_AST':'PASS','Go':'NOT_RUN'}))

if __name__=='__main__':main()
