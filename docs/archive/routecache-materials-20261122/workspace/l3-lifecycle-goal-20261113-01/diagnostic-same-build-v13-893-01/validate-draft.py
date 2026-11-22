"""Record new Python/native-path fault contracts only, with no actual native work."""
from pathlib import Path
import ast,hashlib,json,os,re,subprocess,sys,time

ROOT=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    out=ROOT/'validation';out.mkdir(exist_ok=True)
    for name,cwd,modules,expected in [('NATIVE-CONTRACTS',ROOT,['test_performance_offline'],20),
        ('REGISTRATION-REBOUND',ROOT/'controller-kernel',['test_registration_offline'],11)]:
        argv=[sys.executable,'-B','-m','unittest','-v',*modules];began=time.monotonic()
        result=subprocess.run(argv,cwd=cwd,capture_output=True,text=True,encoding='utf-8',timeout=30,
            env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',PYTHON_COLORS='0'))
        (out/(name+'.stdout.log')).write_text(result.stdout,encoding='utf-8')
        (out/(name+'.stderr.log')).write_text(result.stderr,encoding='utf-8')
        count=re.search(r'Ran (\d+) tests?',result.stderr)
        passed=result.returncode==0 and count and int(count[1])==expected and result.stderr.rstrip().endswith('OK')
        inputs={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(ROOT.glob('*.py'))+sorted((ROOT/'controller-kernel').rglob('*.py'))}
        save(out/(name+'.json'),{'status':'PASS' if passed else 'FAIL','argv':argv,'cwd':str(cwd),
            'exit_code':result.returncode,'tests':int(count[1]) if count else None,'elapsed_seconds':time.monotonic()-began,
            'actual_passed_tests':re.findall(r'(?m)^(test_\w+ \([^\n]+\)) \.\.\. ok\s*$',result.stderr),
            'inputs':inputs,'stdout_sha256':sha(out/(name+'.stdout.log')),'stderr_sha256':sha(out/(name+'.stderr.log')),
            'scope':'Fake files/processes/mocked API only; actual native bank, M11 handler, Job, network, services, Go and new ticket consumption NOT_RUN'})
        if not passed:raise ValueError(name+' failed; evidence retained')
    parsed=[]
    for p in sorted(ROOT.glob('*.py'))+sorted((ROOT/'controller-kernel').rglob('*.py')):
        ast.parse(p.read_text(encoding='utf-8-sig'),filename=str(p));parsed.append(p.relative_to(ROOT).as_posix())
    save(out/'PYTHON-SYNTAX.json',{'status':'PASS','files':parsed,'new_native_execution':'NOT_RUN'})
    print(json.dumps({'new_native_contracts':20,'registration_rebound':11,'Python_AST':'PASS','Go_services_native':'NOT_RUN'}))

if __name__=='__main__':main()
