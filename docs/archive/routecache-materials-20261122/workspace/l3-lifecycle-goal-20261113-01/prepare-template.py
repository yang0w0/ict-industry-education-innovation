"""Copy the closed original bank, qualify the copy, then inspect only the copy."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import time

import psutil
import benchlib as b

folder=b.ROOT/'banks/raw-template'
folder.mkdir(parents=True,exist_ok=False)
assert not any('qdrant' in (p.info['name'] or '').lower() for p in psutil.process_iter(['name']))
settings=b.a.read(b.OLD/'dependencies/qdrant.yaml')
sources={key:Path(settings['storage'][key]).resolve() for key in ('storage_path','snapshots_path','temp_path')}
def inventory():
    files={}
    for role,source in sources.items():
        assert source.is_dir()
        for base,dirs,names in os.walk(source,followlinks=False):
            for name in dirs+names:
                p=Path(base)/name
                assert not (p.lstat().st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT)
            for name in names:
                p=Path(base)/name
                files[role+'/'+p.relative_to(source).as_posix()]=dict(bytes=p.stat().st_size,sha256=b.a.sha(p))
    return files
before=inventory()
assert psutil.disk_usage(str(folder)).free>sum(v['bytes'] for v in before.values())+8*2**30
b.save(folder/'source-before.json',dict(paths={k:str(v) for k,v in sources.items()},files=before))
for role,source in sources.items():shutil.copytree(source,folder/role)
for relative,item in before.items():
    p=folder/relative
    assert p.stat().st_size==item['bytes'] and b.a.sha(p)==item['sha256']
assert inventory()==before
b.save(folder/'COPY-RECEIPT.json',dict(original_unchanged=True,independent_copy_verified=True,files=len(before),bytes=sum(v['bytes'] for v in before.values())))
b.qconfig(folder)
proc,log=b.start_q(folder)
try:
    point=next(b.points(False))
    b.save(folder/'first-point.json',point)
    print(json.dumps(dict(count=b.a.h.count(b.COLLECTION),first_point=point),ensure_ascii=True),flush=True)
finally:b.a.close_owned(proc,log,folder/'qdrant-closed.json')
