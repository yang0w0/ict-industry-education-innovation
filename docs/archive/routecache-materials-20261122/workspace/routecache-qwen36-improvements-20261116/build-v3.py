import difflib,gzip,hashlib,io,json,os,subprocess,sys,tarfile
from pathlib import Path
root=Path(__file__).resolve().parent
repo=Path(sys.argv[1]).resolve()
sha=lambda data:hashlib.sha256(data).hexdigest()
env=os.environ.copy()
env.update(GOOS='linux',GOARCH='amd64',CGO_ENABLED='0',GOWORK='off',GOFLAGS='')
listed=subprocess.check_output(['go','list','-deps','-json','./cmd/gateway'],cwd=repo,env=env,text=True,encoding='utf-8')
decoder=json.JSONDecoder()
paths={'go.mod','go.sum'}
while listed.strip():
    pkg, end=decoder.raw_decode(listed.lstrip())
    listed=listed.lstrip()[end:]
    directory=Path(pkg.get('Dir','/'))
    if not directory.is_relative_to(repo):continue
    for key in ['GoFiles','CgoFiles','CFiles','CXXFiles','MFiles','HFiles','FFiles','SFiles','SwigFiles','SwigCXXFiles','SysoFiles','EmbedFiles']:
        for name in pkg.get(key,[]): paths.add((directory/name).relative_to(repo).as_posix())
content={p:(repo/p).read_bytes() for p in sorted(paths)}
receipt={'source_files':{p:sha(b) for p,b in content.items()},'target':'linux/amd64','cgo_enabled':False,'go_version':subprocess.check_output(['go','version'],text=True).strip(),'source_scope':'Go-resolved Linux production files and embeds; go.mod/go.sum'}
archive=root/'core-source-v3.tar.gz'
with archive.open('wb') as raw:
    with gzip.GzipFile(fileobj=raw,mode='wb',mtime=0,filename='') as gz:
        with tarfile.open(fileobj=gz,mode='w') as tar:
            for name,data in content.items():
                info=tarfile.TarInfo(name);info.size=len(data);info.mode=0o644
                tar.addfile(info,io.BytesIO(data))
receipt['source_archive_sha256']=sha(archive.read_bytes())
receipt['builds']=[]
for platform,name in [('linux','gateway-v3-linux-amd64'),('windows','gateway-v3-candidate.exe')]:
    env['GOOS']=platform
    cmd=['go','build','-trimpath','-buildvcs=false','-o',str(root/name),'./cmd/gateway']
    result=subprocess.run(cmd,cwd=repo,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8')
    (root/('v3-build-'+platform+'.log')).write_text(result.stdout,encoding='utf-8')
    receipt['builds'].append({'command':cmd,'exit_code':result.returncode,'sha256':sha((root/name).read_bytes()) if result.returncode==0 else None})
    if result.returncode:raise RuntimeError(result.stdout)
receipt['source_unchanged']=all((repo/p).read_bytes()==b for p,b in content.items())
if not receipt['source_unchanged']:raise RuntimeError('source changed during build')
(root/'v3-build-receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
before=root/'v3-before'
changed=[p.relative_to(before).as_posix() for p in before.rglob('*') if p.is_file()]
added=['internal/cache/semantic_service_admission.go','internal/cache/semantic_service_admission_test.go','internal/config/semantic_service_admission.go','internal/config/semantic_service_admission_test.go']
patch=[]
for p in sorted(changed+added):
    old=(before/p).read_text(encoding='utf-8').splitlines(keepends=True) if (before/p).exists() else []
    new=(repo/p).read_text(encoding='utf-8').splitlines(keepends=True)
    patch.extend(difflib.unified_diff(old,new,fromfile='a/'+p if old else '/dev/null',tofile='b/'+p))
(root/'core-v3.patch').write_bytes(''.join(patch).replace('\r\n','\n').encode('utf-8'))
print(json.dumps({'production_files':len(content),'source_archive_sha256':receipt['source_archive_sha256'],'linux_binary_sha256':receipt['builds'][0]['sha256'],'source_unchanged':receipt['source_unchanged']}))
