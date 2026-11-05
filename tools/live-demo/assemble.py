"""Assemble a complete offline Windows demonstration in a new output directory."""
import argparse
import hashlib
import io
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path
from package_source import build_package, sanitize
import yaml


def redact_evidence(value):
    if isinstance(value,dict):
        return {k:('<redacted>' if k.lower() in {'key','api_key','api_keys','admin_api_keys','authorization','business','admin'} else redact_evidence(v)) for k,v in value.items()}
    if isinstance(value,list):
        result=[];hide_next=False
        for item in value:
            result.append('<redacted>' if hide_next else redact_evidence(item))
            hide_next=isinstance(item,str) and item in ['-key','--key','-admin-key','--api-key']
        return result
    return value


def evidence_json(file):
    text=file.read_text(encoding='utf-8-sig')
    try:return json.dumps(redact_evidence(json.loads(text)),ensure_ascii=False,indent=2).encode('utf-8')
    except json.JSONDecodeError:
        # Older captures sometimes contain text/log records despite a JSON name.
        text=re.sub(r'(?i)("(?:api_key|api_keys|admin_api_keys|authorization|business|admin|key)"\s*:\s*)("(?:\\.|[^"\\])*"|\[[^\]]*\])',r'\1"<redacted>"',text)
        text=re.sub(r'(?i)(--?key\s+)[^\s"\']+',r'\1<redacted>',text)
        text=re.sub(r'\bsk-(?:demo|admin|l3-biz|l3-admin)-[A-Za-z0-9_-]+','<redacted>',text)
        return text.encode('utf-8')


def copy_file(source,target):
    target.parent.mkdir(parents=True,exist_ok=True)
    if source.suffix.lower() in ['.yaml','.yml']:
        target.write_text(yaml.safe_dump(sanitize(yaml.safe_load(source.read_text(encoding='utf-8-sig'))),allow_unicode=True,sort_keys=False),encoding='utf-8')
    else:shutil.copy2(source,target)


def evidence(source,target):
    # Preserve test documents and raw measurements, excluding stale executables,
    # process credentials/configs and private service logs.
    extensions={'.md','.csv','.json','.jsonl','.svg','.png','.jpg','.pdf','.docx','.txt'}
    target.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(target/'raw-evidence.zip','w',zipfile.ZIP_DEFLATED,compresslevel=5) as raw:
        for file in source.rglob('*'):
            if not file.is_file() or file.suffix.lower() not in extensions:continue
            if file.name in ['owned-processes.json'] or file.name.endswith('-config.json'):continue
            if 'qdrant-storage' in file.parts or 'qdrant-snapshots' in file.parts:continue
            relative=file.relative_to(source);output=target/relative
            readable=file.suffix.lower() in {'.md','.pdf','.docx','.svg','.png','.jpg'} or len(relative.parts)==1
            content=None
            if file.suffix.lower()=='.json':
                content=evidence_json(file)
            if readable:
                output.parent.mkdir(parents=True,exist_ok=True)
                if content is not None:output.write_bytes(content)
                else:copy_file(file,output)
            elif content is not None:raw.writestr(str(relative).replace('\\','/'),content)
            else:raw.write(file,str(relative).replace('\\','/'))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--destination',type=Path,required=True)
    p.add_argument('--binaries',type=Path,required=True)
    p.add_argument('--native',type=Path,required=True)
    p.add_argument('--history',type=Path)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--preliminary-run',type=Path,action='append',default=[])
    p.add_argument('--no-zip',action='store_true')
    p.add_argument('--resume',action='store_true',help='Repair this tool\'s partially assembled delivery')
    a=p.parse_args();root=a.destination.resolve()
    if root.exists() and a.resume:
        if not all((root/path).is_file() for path in ['routecache/.source-files.json','Start-Demo.cmd','runtime/python/python.exe']):raise RuntimeError('not a recognized partial delivery')
    else:root.mkdir(parents=True,exist_ok=False)
    repo=Path(__file__).resolve().parents[2]
    with zipfile.ZipFile(io.BytesIO(build_package(repo))) as archive:
        for item in archive.infolist():
            target=(root/item.filename).resolve()
            if not target.is_relative_to(root):raise RuntimeError('invalid archive path')
            target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(archive.read(item))
    source=root/'routecache'
    (source/'.source-files.json').write_text(json.dumps([str(f.relative_to(source)).replace('\\','/') for f in source.rglob('*') if f.is_file()]),encoding='utf-8')
    for name in ['gateway.exe','mock.exe','loadgen.exe']:copy_file(a.binaries/name,root/'runtime/bin'/name)
    for section in ['qdrant','llamacpp','models']:
        for file in (a.native/section).iterdir():
            if file.is_file() and (file.suffix.lower() in ['.dll','.gguf'] or file.name in ['qdrant.exe','llama-server.exe'] or file.name.startswith('LICENSE')):
                copy_file(file,root/'tools/l3'/section/file.name)
    python=Path(sys.base_prefix);runtime=root/'runtime/python';runtime.mkdir(parents=True,exist_ok=True)
    for name in ['python.exe','python3.dll','python314.dll','vcruntime140.dll','vcruntime140_1.dll','LICENSE.txt']:
        copy_file(python/name,runtime/name)
    for section in ['qdrant','llamacpp']:
        for name in ['vcruntime140.dll','vcruntime140_1.dll']:copy_file(python/name,root/'tools/l3'/section/name)
    with zipfile.ZipFile(runtime/'python314.zip','w',zipfile.ZIP_DEFLATED) as archive:
        for file in (python/'Lib').rglob('*.py'):
            relative=file.relative_to(python/'Lib')
            if set(relative.parts)&{'site-packages','test','tests','__pycache__','tkinter','turtledemo','idlelib','ensurepip'}:continue
            archive.write(file,str(relative).replace('\\','/'))
    for file in (python/'DLLs').iterdir():
        if file.suffix.lower() in ['.dll','.pyd'] and not file.stem.endswith('_d') and file.name!='_tkinter.pyd':copy_file(file,runtime/file.name)
    for file in Path(yaml.__file__).parent.rglob('*.py'):copy_file(file,runtime/'Lib/site-packages/yaml'/file.relative_to(Path(yaml.__file__).parent))
    (runtime/'python314._pth').write_text('python314.zip\n.\nLib/site-packages\n../../routecache/tools/live-demo\nimport site\n',encoding='ascii')
    selected=json.loads((a.run/'selected.json').read_text())
    profile=source/'tools/live-demo/tuning-profile.json'
    profile.write_text(json.dumps(selected.get('by_rps',{}),indent=2),encoding='utf-8')
    inventory=json.loads((source/'.source-files.json').read_text())
    inventory.append('tools/live-demo/tuning-profile.json')
    (source/'.source-files.json').write_text(json.dumps(inventory),encoding='utf-8')
    launcher='@echo off\r\ncall "%~dp0routecache\\tools\\live-demo\\Start-Demo.cmd" -TuningProfile "%~dp0routecache\\tools\\live-demo\\tuning-profile.json" -ModelThreads '+str(selected['threads'])+' -L3Concurrency '+str(selected['concurrency'])+' -QueryBudgetMs '+str(selected['budget'])+' %*\r\n'
    (root/'Start-Demo.cmd').write_bytes(launcher.encode('ascii'))
    (root/'README.md').write_text('双击 Start-Demo.cmd 启动实时演示。请先完整解压，保留目录结构。\n\n默认200 RPS，依次展示50%精确重复和50%语义改写；面板支持1000 RPS。三个对照组都发送真实HTTP请求；L3使用CPU BGE与Qdrant。TTFT为首正文，TPOT仅统计同批新请求的Mock工作单位，结果不能当作真实大模型token性能。\n\n已含Python/PyYAML、预编译网关/后端/压测器、原生L3程序和权重，无需联网安装。routecache目录为源码；修改后重新编译runtime/bin程序。关闭页面不会停止服务，请点“结束演示”或在启动窗口按Ctrl+C。\n\nvalidation/REPORT.md是本次调参及验证结果；history/保留以往测试文档和原始数据；SHA256SUMS.json可核对文件完整性。运行临时文件写入routecache/tmp/live-demo，未包含历史运行密钥。\n',encoding='utf-8')
    evidence(a.run,root/'validation')
    for preliminary in a.preliminary_run:evidence(preliminary,root/'diagnosis-before-admission'/preliminary.name)
    if a.history:evidence(a.history,root/'history')
    hashes={str(f.relative_to(root)).replace('\\','/'):hashlib.sha256(f.read_bytes()).hexdigest() for f in root.rglob('*') if f.is_file()}
    (root/'SHA256SUMS.json').write_text(json.dumps(hashes,indent=2),encoding='utf-8')
    print('FOLDER '+str(root),flush=True)
    if not a.no_zip:
        output=root.with_suffix('.zip')
        with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED,compresslevel=5) as archive:
            for file in root.rglob('*'):
                if file.is_file():archive.write(file,str(file.relative_to(root.parent)).replace('\\','/'))
        with zipfile.ZipFile(output) as archive:
            bad=archive.testzip()
            if bad:raise RuntimeError('corrupt archive: '+bad)
        print('ZIP '+str(output)+' bytes='+str(output.stat().st_size),flush=True)


if __name__=='__main__':main()
