#!/usr/bin/env python3
"""Fetch immutable CPU assets and produce a verified offline payload on isolated hosts."""
import sys
sys.dont_write_bytecode=True
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import shutil
import struct
import subprocess
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request

HERE=Path(__file__).resolve().parent
ALLOWED_HOSTS={'github.com','release-assets.githubusercontent.com','objects.githubusercontent.com',
               'huggingface.co','cdn-lfs.huggingface.co','cdn-lfs-us-1.huggingface.co',
               'cas-bridge.xethub.hf.co','us.aws.cdn.hf.co','eu.aws.cdn.hf.co'}


def digest(path):
    with path.open('rb') as source:return hashlib.file_digest(source,'sha256').hexdigest()


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


class AssetRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,request,fp,code,message,headers,url):
        target=urllib.parse.urlparse(url)
        if target.scheme!='https' or target.hostname not in ALLOWED_HOSTS:raise ValueError('Asset redirect outside HTTPS publisher/CDN allowlist')
        redirected=super().redirect_request(request,fp,code,message,headers,url)
        redirected.remove_header('Authorization')
        return redirected


def download(asset,target):
    if target.exists():
        if digest(target)!=asset['sha256']:raise ValueError('Existing asset hash mismatch: '+asset['id'])
        return
    partial=target.with_name(target.name+'.partial')
    opener=urllib.request.build_opener(AssetRedirect())
    try:
        with opener.open(urllib.request.Request(asset['url'],headers={'User-Agent':'RouteCache-Immutable-Assets/0.2.0'}),timeout=90) as response,partial.open('xb') as output:
            count=0; hasher=hashlib.sha256()
            while chunk:=response.read(1024*1024):
                count+=len(chunk)
                if count>asset['maximum_bytes']:raise ValueError('Asset exceeds locked byte bound: '+asset['id'])
                hasher.update(chunk);output.write(chunk)
        if hasher.hexdigest()!=asset['sha256'] or ('bytes' in asset and count!=asset['bytes']):raise ValueError('Downloaded asset identity mismatch: '+asset['id'])
        partial.replace(target)
    finally:
        if partial.exists():partial.unlink()


def safe_unpack(archive,output):
    """The checked native archives contain only regular files/directories/relative symlinks."""
    output.mkdir()
    with tarfile.open(archive,'r:gz') as source:
        members=source.getmembers()
        if len(members)>2000 or sum(max(0,m.size) for m in members)>512*1024*1024:raise ValueError('Native archive exceeds bound')
        for member in members:
            name=PurePosixPath(member.name)
            if name.is_absolute() or '..' in name.parts or '\\' in member.name:raise ValueError('Unsafe native archive path')
            target=output.joinpath(*name.parts)
            if not target.resolve().is_relative_to(output.resolve()):raise ValueError('Native archive escaped output')
            if member.isdir():target.mkdir(parents=True,exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True,exist_ok=True)
                with source.extractfile(member) as src,target.open('xb') as dst:shutil.copyfileobj(src,dst,1024*1024)
                target.chmod(member.mode & 0o755)
            elif member.issym():
                link=PurePosixPath(member.linkname)
                if link.is_absolute() or not (target.parent/member.linkname).resolve().is_relative_to(output.resolve()):raise ValueError('Unsafe native archive symlink')
                target.parent.mkdir(parents=True,exist_ok=True);target.symlink_to(member.linkname)
            else:raise ValueError('Unsupported native archive member')


def add_native(archive,payload,kind,scratch):
    expanded=scratch/kind;safe_unpack(archive,expanded)
    basename='llama-server' if kind=='llama_archive' else 'qdrant'
    matches=[p for p in expanded.rglob(basename) if p.is_file()]
    if len(matches)!=1:raise ValueError('Native entrypoint identity is ambiguous: '+basename)
    entry=matches[0];destination=payload/'native'/('llamacpp' if kind=='llama_archive' else 'qdrant')
    destination.mkdir(parents=True)
    if kind=='llama_archive':
        # Keep the server and shared libraries only. Never pull a GPU runtime.
        for item in entry.parent.iterdir():
            if item.name==basename or '.so' in item.name:
                shutil.copy2(item,destination/item.name,follow_symlinks=True)
    else:shutil.copy2(entry,destination/basename)
    (destination/basename).chmod(0o755)


def files_manifest(payload):
    return [{'path':p.relative_to(payload).as_posix(),'bytes':p.stat().st_size,'sha256':digest(p)} for p in sorted(payload.rglob('*')) if p.is_file() and p.name!='RESOURCE-MANIFEST.json']


def gguf_architecture(path):
    # All supported models carry general.architecture near the beginning. This
    # bounded metadata reader never loads tensor data or interprets model code.
    with path.open('rb') as source:
        def read(size):
            if size<0 or source.tell()+size>4*1024*1024:raise ValueError('GGUF metadata bound exceeded')
            data=source.read(size)
            if len(data)!=size:raise ValueError('Truncated GGUF metadata')
            return data
        def string():
            length=struct.unpack('<Q',read(8))[0]
            return read(length).decode('utf-8')
        def skip(kind,count=1):
            sizes={0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}
            if kind in sizes:read(sizes[kind]*count)
            elif kind==8:
                for _ in range(count):string()
            elif kind==9:
                for _ in range(count):
                    inner=struct.unpack('<I',read(4))[0];number=struct.unpack('<Q',read(8))[0]
                    if inner==9:raise ValueError('Nested GGUF metadata arrays unsupported')
                    skip(inner,number)
            else:raise ValueError('Unknown GGUF metadata type')
        if read(4)!=b'GGUF' or struct.unpack('<I',read(4))[0] not in (2,3):raise ValueError('Unsupported GGUF model version')
        read(8);count=struct.unpack('<Q',read(8))[0]
        if count>10000:raise ValueError('GGUF metadata count exceeds bound')
        for _ in range(count):
            key=string();kind=struct.unpack('<I',read(4))[0]
            if key=='general.architecture':
                if kind!=8:raise ValueError('GGUF architecture must be a string')
                return string()
            skip(kind)
    raise ValueError('GGUF architecture was not provided')


def build(output,engine_only=False,generation_fixture=False,online_bootstrap=None,bootstrap_anchor=None,asset_cache=None):
    if platform.system()!='Linux' or platform.machine() not in ('x86_64','AMD64'):
        raise ValueError('CPU resources require Linux x64')
    if asset_cache is not None and (not asset_cache.is_absolute() or not asset_cache.is_dir()):
        raise ValueError('Asset cache must be an existing absolute directory')
    if online_bootstrap is not None:
        from install_resources import verify
        verified=verify(online_bootstrap,bootstrap_anchor)
        if online_bootstrap.resolve()!=HERE or generation_fixture:raise ValueError('Online install requires its own verified bootstrap and excludes CI generation fixtures')
        source_head=verified['source_commit'];notices=HERE/'licenses';guard_root=HERE
    else:
        if os.environ.get('ROUTECACHE_ISOLATED_BUILD')!='1':raise ValueError('CPU resource build requires an explicitly isolated build host')
        source_head=subprocess.check_output(['git','-C',str(HERE.parents[2]),'rev-parse','HEAD'],text=True).strip()
        notices=HERE.parents[2]/'tools'/'live-demo'/'licenses';guard_root=HERE.parents[2]
    if not output.is_absolute() or output.exists() or output.is_relative_to(guard_root):raise ValueError('Use a new absolute output directory outside source/bootstrap')
    output.mkdir(parents=True);downloads=output/'downloads';downloads.mkdir();scratch=output/'scratch';scratch.mkdir()
    lock=json.loads((HERE/'resources.lock.json').read_text(encoding='utf-8'))
    name='routecache-'+('cpu-engine' if engine_only else 'l3-resources')+'-0.2.0-linux-x64'
    payload=output/name;payload.mkdir()
    selected=[a for a in lock['assets'] if (a['id']=='llama-cpu' if engine_only else not a.get('optional_ci_only'))]
    receipts=[]
    for asset in selected:
        archive=downloads/asset['id']
        if asset_cache is not None and (asset_cache/asset['id']).is_file():
            cached=asset_cache/asset['id']
            if digest(cached)!=asset['sha256']:raise ValueError('Cached asset hash mismatch: '+asset['id'])
            shutil.copy2(cached,archive)
        download(asset,archive)
        if asset['kind'].endswith('_archive'):add_native(archive,payload,asset['kind'],scratch)
        else:
            target=payload/asset['path'];target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(archive,target)
        receipts.append({key:asset[key] for key in ('id','version','url','sha256','license','source')})
        print(json.dumps({'downloaded_and_hash_verified':asset['id'],'bytes':archive.stat().st_size}),flush=True)
    shutil.copy2(HERE/'resources.lock.json',payload/'resources.lock.json')
    for script in ('l3ctl.py','install_resources.py','build_resources.py','online_install.py','README.md'):
        shutil.copy2(HERE/script,payload/script)
    licenses=payload/'licenses';licenses.mkdir()
    for notice in ('llama-MIT.txt','qdrant-Apache-2.0.txt','bge-MIT.txt'):
        shutil.copy2(notices/notice,licenses/notice)
    shutil.copy2(HERE/'LICENSE-SOURCES.md' if (HERE/'LICENSE-SOURCES.md').exists() else notices/'SOURCES.md',licenses/'SOURCES.md')
    server=payload/'native/llamacpp/llama-server'
    engine={'schema':'routecache_inference_engine_v1','version':'0.2.0','engine':{
        'name':'llama.cpp','version':'b7626','platform':'linux-x64','path':'native/llamacpp/llama-server',
        'sha256':digest(server),'runtime_search_path':'native/llamacpp','formats':['gguf'],
        'purposes':['generation','embedding','reranking'],'cpu_supported':True,'gpu_included':False,
        'archive_sha256':selected[0]['sha256']}}
    if not engine_only:
        engine['models']=[]
        for asset in selected:
            if asset['id'] not in ('embedding','reranker'):continue
            model_path=payload/asset['path'];architecture=gguf_architecture(model_path)
            if architecture!='bert':raise ValueError('Unexpected BGE GGUF architecture: '+architecture)
            engine['models'].append({'path':asset['path'],'sha256':asset['sha256'],
                'purpose':'embedding' if asset['id']=='embedding' else 'rerank','architecture':architecture,'name':asset['base_model']})
    save(payload/'engine-manifest.json',engine)
    manifest={'schema':'routecache_l3_resource_manifest_v1','version':'0.2.0','platform':'linux-x64',
              'source_commit':source_head,'profile':'cpu-engine-only' if engine_only else 'cpu-l3',
              'cpu_only':True,'assets':receipts,'files':files_manifest(payload),'publisher_signature':'not_provided'}
    save(payload/'RESOURCE-MANIFEST.json',manifest)
    bundle=output/(name+'.tar.gz')
    with tarfile.open(bundle,'w:gz') as target:target.add(payload,arcname=name)
    package={'name':bundle.name,'bytes':bundle.stat().st_size,'sha256':digest(bundle),'version':'0.2.0',
             'platform':'linux-x64','source_commit':source_head,'resource_manifest_sha256':digest(payload/'RESOURCE-MANIFEST.json'),
             'status':'candidate-not-runtime-verified','purpose':manifest['profile']}
    save(output/'l3-packages.json',[package]);(output/'l3-SHA256SUMS').write_text(package['sha256']+'  '+bundle.name+'\n',encoding='utf-8')
    if generation_fixture:
        fixture=next(a for a in lock['assets'] if a['id']=='generation-fixture');target=output/'generation-fixture.gguf';download(fixture,target)
        save(output/'generation-fixture.json',{**fixture,'downloaded_path':target.name,'included_in_default_package':False})
    print(json.dumps(package),flush=True)
    return payload,package


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True,type=Path);parser.add_argument('--engine-only',action='store_true');parser.add_argument('--generation-fixture',action='store_true')
    args=parser.parse_args();build(args.output,args.engine_only,args.generation_fixture)
