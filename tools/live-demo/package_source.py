"""Build a portable source bundle, excluding runtime outputs and native weights."""
import io
import json
from pathlib import Path
import subprocess
import zipfile
import yaml

ROOT_FILES={'go.mod','go.sum','README.md','.gitignore','.dockerignore','.editorconfig','.gitattributes','.env.example','.source-files.json','.clinerules','.windsurfrules','CLAUDE.md','AGENTS.md','LICENSE','CHANGELOG.md','CONTRIBUTING.md','SECURITY.md','CODE_OF_CONDUCT.md','CODEOWNERS','requirements.txt'}
ROOTS={'cmd','internal','services','tools','tests','deploy','data','docs','assets','.github','.cursor'}
SUFFIXES={'.go','.py','.ps1','.cmd','.sh','.html','.css','.js','.yaml','.yml','.md','.mdc','.json','.jsonl','.toml','.txt','.mod','.sum','.csv','.svg','.png','.jpg','.pdf','.docx'}
EXCLUDED_PARTS={'__pycache__','node_modules','bin','artifacts','tmp','.venv','models'}


def allowed(path):
    p=Path(path)
    if any(part in EXCLUDED_PARTS for part in p.parts):return False
    if p.name in ROOT_FILES and len(p.parts)==1:return True
    if len(p.parts)==2 and p.parts[0]=='config':
        return p.suffix in {'.yaml','.yml'} and p.name.startswith(('config.','final.')) and '.local.' not in p.name
    if len(p.parts)>=2 and p.parts[:2]==('docs','interfaces'):return p.suffix=='.md'
    return bool(p.parts and p.parts[0] in ROOTS and (p.suffix in SUFFIXES or p.name=='Dockerfile'))


def sanitize(value):
    if isinstance(value,dict):
        return {k: (['${ROUTECACHE_ADMIN_API_KEY}' if k=='admin_api_keys' else '${ROUTECACHE_API_KEY}'] if k in ['api_keys','admin_api_keys'] else '${ROUTECACHE_API_KEY}' if k=='api_key' else sanitize(v)) for k,v in value.items()}
    if isinstance(value,list):return [sanitize(v) for v in value]
    return value


def build_package(repo):
    repo=Path(repo).resolve()
    # Git inventory includes the current untracked source, without traversing
    # ignored builds, models, historical evidence or unrelated sibling folders.
    inventory=repo/'.source-files.json'
    if inventory.is_file():
        names=json.loads(inventory.read_text(encoding='utf-8'))
    else:
        names=subprocess.check_output(['git','-C',str(repo),'ls-files','--cached','--others','--exclude-standard','-z']).decode('utf-8').split('\0')
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w',zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(set(names)):
            if not name or not allowed(name):continue
            path=(repo/name).resolve()
            if not path.is_relative_to(repo) or not path.is_file():continue
            content=path.read_bytes()
            # Workflow YAML uses YAML 1.2 event keys such as "on"; only runtime
            # configuration/deployment YAML needs credential substitution.
            if path.suffix in ['.yaml','.yml'] and Path(name).parts[0] in {'config','deploy'}:
                content=yaml.safe_dump(sanitize(yaml.safe_load(content.decode('utf-8-sig'))),allow_unicode=True,sort_keys=False).encode('utf-8')
            archive.writestr('routecache/'+name,content)
        provenance='routecache/docs/operations/source-snapshot-provenance-20261028.md'
        if provenance not in archive.namelist():
            archive.writestr(provenance,'源码来自当前工作区，包含未提交修改。\n\n运行 tools/live-demo/Start-Demo.cmd；详情见 tools/live-demo/README.md。\n\n需要 Python 3.10+、Go（版本见 go.mod）、真实本地 Qdrant、llama.cpp CPU 服务及 BGE 权重。原生依赖与权重不在源码 ZIP 内；用 -L3Tools 指定安装目录。运行日志、历史测试、密钥和编译二进制均不打包。\n')
    return data.getvalue()
