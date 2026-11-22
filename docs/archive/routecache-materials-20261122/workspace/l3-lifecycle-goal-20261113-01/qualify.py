import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import benchlib as b

version=sys.argv[1]
out=b.ROOT/'qualified'/version
out.mkdir(parents=True,exist_ok=False)
source=b.ROOT.parent/'routecache-final-engineering-20261106'
prior=b.a.read(b.ROOT/'baseline-source.json')
names=set(prior)
for tree in ('internal','cmd'):
    names.update(path.relative_to(source).as_posix() for path in (source/tree).rglob('*.go'))
fixture='internal/cache/testdata/answer_guard_counterexample.json'
if (source/fixture).is_file():names.add(fixture)
files={name:b.a.sha(source/name) for name in names}
assert set(prior)<=set(files)
shutil.copyfile(b.ROOT/'gateway.exe',out/'gateway.exe')
with zipfile.ZipFile(out/'tested-source.zip','x',compression=zipfile.ZIP_DEFLATED) as archive:
    for name in sorted(files):archive.write(source/name,name)
b.save(out/'QUALIFIED.json',dict(source_sha256=files,binary_sha256=b.a.sha(out/'gateway.exe'),
    source_zip_sha256=b.a.sha(out/'tested-source.zip'),pre_goal_source_files=len(prior),current_source_files=len(files),
    modified=[name for name in sorted(prior) if prior[name]!=files[name]],added=sorted(set(files)-set(prior)),
    full_checks=sys.argv[2] if len(sys.argv)>2 else 'checks-05',race_check=sys.argv[3] if len(sys.argv)>3 else 'race-lifecycle-01.json'))
print(json.dumps(dict(files=len(files),binary_sha256=b.a.sha(out/'gateway.exe'))))
