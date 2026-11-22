"""New joint draft boundary checks only; ancestor20/11 and89318/63 are references."""
from pathlib import Path
import ast,hashlib,json,os,re,subprocess,sys
ROOT=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    out=ROOT/'validation';out.mkdir(exist_ok=True)
    argv=[sys.executable,'-B','-m','unittest','-v','test_joint_offline']
    p=subprocess.run(argv,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=30,
        env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',PYTHON_COLORS='0'))
    (out/'JOINT-DRAFT.stderr.log').write_text(p.stderr,encoding='utf-8')
    (out/'JOINT-DRAFT.stdout.log').write_text(p.stdout,encoding='utf-8')
    assert p.returncode==0 and 'Ran 7 tests' in p.stderr and p.stderr.rstrip().endswith('OK')
    files=list(ROOT.glob('*.py'))+list((ROOT/'controller-kernel').rglob('*.py'))
    for path in files:ast.parse(path.read_text(encoding='utf-8-sig'))
    report={'status':'PASS','argv':argv,'cwd':str(ROOT),'exit_code':p.returncode,'tests':7,
        'passed_tests':re.findall(r'(?m)^(test_\w+ \([^\n]+\)) \.\.\. ok\s*$',p.stderr),
        'input_files':{x.relative_to(ROOT).as_posix():sha(x) for x in sorted(files)},
        'metadata_inputs':{x.relative_to(ROOT).as_posix():sha(x) for x in
            [ROOT/'PLAN.json',ROOT/'BINDINGS.json',*sorted((ROOT/'configs').glob('*.json'))]},
        'stderr_sha256':sha(out/'JOINT-DRAFT.stderr.log'),'stdout_sha256':sha(out/'JOINT-DRAFT.stdout.log'),
        'scope':'Fake metadata/files only; joint actual build/handler/Job/native/Go NOT_RUN',
        'ancestor20_11_and89318_63':'Referenced exact evidence, not rerun or transferred as joint qualification'}
    (out/'JOINT-DRAFT.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'joint_draft_contracts':7,'Python_AST':'PASS','joint_dynamic':'NOT_RUN'}))
if __name__=='__main__':main()
