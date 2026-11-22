import difflib
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parent
REPO = Path(sys.argv[1]).resolve()
sha = lambda b: hashlib.sha256(b).hexdigest()
env = dict(os.environ, GOOS='linux', GOARCH='amd64', CGO_ENABLED='0', GOWORK='off', GOFLAGS='')
listed = subprocess.check_output(['go','list','-deps','-json','./cmd/gateway'],cwd=REPO,env=env,text=True,encoding='utf-8')
decoder = json.JSONDecoder()
paths = {'go.mod','go.sum'}
while listed.strip():
    pkg,end = decoder.raw_decode(listed.lstrip())
    listed = listed.lstrip()[end:]
    directory = Path(pkg.get('Dir','/'))
    if not directory.is_relative_to(REPO): continue
    for field in ['GoFiles','CgoFiles','CFiles','CXXFiles','MFiles','HFiles','FFiles','SFiles','SwigFiles','SwigCXXFiles','SysoFiles','EmbedFiles']:
        paths.update((directory/name).relative_to(REPO).as_posix() for name in pkg.get(field,[]))
content = {p:(REPO/p).read_bytes() for p in sorted(paths)}
receipt = {'source_files':{p:sha(b) for p,b in content.items()},'target':'linux/amd64','cgo_enabled':False,
           'go_version':subprocess.check_output(['go','version'],text=True).strip(),
           'source_scope':'Go-resolved Linux production files and embeds; go.mod/go.sum','builds':[]}
archive = ROOT/'core-source.tar.gz'
with archive.open('wb') as raw, gzip.GzipFile(fileobj=raw,mode='wb',mtime=0,filename='') as gz, tarfile.open(fileobj=gz,mode='w') as tar:
    for name,data in content.items():
        info=tarfile.TarInfo(name);info.size=len(data);info.mode=0o644
        tar.addfile(info,io.BytesIO(data))
receipt['source_archive_sha256']=sha(archive.read_bytes())
for platform,name in [('linux','gateway'),('windows','gateway.exe')]:
    env['GOOS']=platform
    cmd=['go','build','-trimpath','-buildvcs=false','-o',str(ROOT/name),'./cmd/gateway']
    result=subprocess.run(cmd,cwd=REPO,env=env,capture_output=True,text=True,encoding='utf-8')
    (ROOT/('build-'+platform+'.log')).write_text(result.stdout+result.stderr,encoding='utf-8')
    if result.returncode: raise RuntimeError(result.stderr)
    receipt['builds'].append({'command':cmd,'exit_code':0,'sha256':sha((ROOT/name).read_bytes())})
receipt['source_unchanged']=all((REPO/p).read_bytes()==data for p,data in content.items())
if not receipt['source_unchanged']: raise RuntimeError('source changed during build')
(ROOT/'build-receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
before=ROOT/'before'
modified=[p.relative_to(before).as_posix() for p in before.rglob('*') if p.is_file() and p.relative_to(before).parts[0] in {'internal','docs','config'}]
added=['internal/api/tail_race.go','internal/api/tail_race_probe.go','internal/api/tail_race_probe_test.go',
       'internal/api/tail_race_test.go','internal/api/tail_race_selection_test.go',
       'internal/config/semantic_tail_race.go','internal/config/semantic_tail_race_test.go']
patch=[]
for p in sorted(set(modified+added)):
    old=(before/p).read_text(encoding='utf-8').splitlines(keepends=True) if (before/p).is_file() else []
    new=(REPO/p).read_text(encoding='utf-8').splitlines(keepends=True)
    patch.extend(difflib.unified_diff(old,new,fromfile='a/'+p if old else '/dev/null',tofile='b/'+p))
(ROOT/'tail-race.patch').write_bytes(''.join(patch).replace('\r\n','\n').encode('utf-8'))
print(json.dumps({'files':len(content),'binary':receipt['builds'][0]['sha256'],'source':receipt['source_archive_sha256']}))
