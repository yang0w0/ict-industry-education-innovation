"""Read-only audit of the exact Git publication payload and normalized evidence."""
import argparse,hashlib,json,os,re,subprocess
from pathlib import Path
from html.parser import HTMLParser
HERE=Path(__file__).resolve().parent
DOC=Path('docs/experiments/current-results-20261116')

def read(p):return json.loads(p.read_text('utf-8-sig'))
def names(repo,*args):return subprocess.run(['git',*args],cwd=repo,text=True,capture_output=True,encoding='utf-8',check=True).stdout.splitlines()
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('repo');ap.add_argument('label');a=ap.parse_args();repo=Path(a.repo).resolve()
    tracked=set(names(repo,'ls-files'));changed=set(names(repo,'diff','--name-only'));untracked=set(names(repo,'ls-files','--others','--exclude-standard'));payload=sorted(changed|untracked)
    index=read(repo/DOC/'evidence-index.json');identity=read(repo/DOC/'source-identity.json');problems=[]
    for row in index['records']:
        if digest(repo/row['published_path'])!=row['published_sha256']:problems.append(('evidence_sha256',row['published_path']))
    for name,expected in identity['source_files'].items():
        actual=hashlib.sha256((repo/name).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
        if actual!=expected:problems.append(('source_identity',name))
    all_paths=tracked|untracked
    all_dirs=set()
    for name in all_paths:
        all_dirs.update(p.as_posix() for p in Path(name).parents)
    links=0
    for name in payload:
        path=repo/name
        if not path.is_file():continue
        if path.stat().st_size>=2*1024*1024:problems.append(('oversized_payload',name))
        text=path.read_text('utf-8-sig',errors='strict')
        for number,line in enumerate(text.splitlines(),1):
            if re.search(r'(?<![\w])[A-Za-z]:[\\/]',line):problems.append(('absolute_host_path',name,number))
            if re.search(r'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,}|sk-(?:proj-)?[A-Za-z0-9_-]{24,})',line):problems.append(('credential_shape',name,number))
            if name.endswith('.py.txt') and re.search(r'^\s*(?:KEY|API_KEY|ADMIN_KEY|AUTH_KEY)\s*=\s*[\"\']',line) and '${' not in line:problems.append(('literal_key',name,number))
        if name.startswith(DOC.as_posix()) and path.suffix in ('.md','.html'):
            if path.suffix=='.md':
                text=re.sub(r'```.*?```','',text,flags=re.S);targets=re.findall(r'\]\(([^\n)]+)\)',text)
            else:targets=re.findall(r'href="([^"]+)"',text)
            for target in targets:
                if re.match(r'^(https?://|mailto:|#)',target):continue
                target=target.strip('<>').split('#',1)[0]
                if not target:continue
                relative=os.path.normpath(str(Path(name).parent/target)).replace('\\','/')
                links+=1
                if relative not in all_paths and relative not in all_dirs:problems.append(('missing_or_case_mismatched_link',name,target,relative))
    report=dict(schema='publication-payload-audit-v1',status='PASS' if not problems else 'FAIL',repo_label=a.label,payload_files=len(payload),payload_bytes=sum((repo/p).stat().st_size for p in payload if (repo/p).is_file()),sealed_source_files=len(identity['source_files']),normalized_evidence_files=len(index['records']),local_links_checked=links,problems=problems)
    (HERE/f'audit-{a.label}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({**report,'problems':problems[:10],'problem_count':len(problems)},ensure_ascii=False));raise SystemExit(0 if not problems else 1)

if __name__=='__main__':main()
