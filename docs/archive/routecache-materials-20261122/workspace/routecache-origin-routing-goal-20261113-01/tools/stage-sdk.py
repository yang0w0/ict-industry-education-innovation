"""Copy the peer's frozen SDK data into an ordinary private directory."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]
PEER=ROOT.parent/'l3-lifecycle-goal-20261113-01/e2e-dependencies-03'
OUT=ROOT/'runtime/e2e-site'
ARCHIVE_SHA='f6af7fa3ef9513ae003f1ab76b3d8c101a120702ee4291c07f54e4d4c8ba003f'
MAP_SHA='996d8517008e2d3e279c33ce259cb390050d39cabb017e1e606633a2863275e4'
sha=lambda b:hashlib.sha256(b).hexdigest()
archive=PEER/'sdk-packages.zip';manifest=PEER/'FILES-SHA256.json'
assert sha(archive.read_bytes())==ARCHIVE_SHA and sha(manifest.read_bytes())==MAP_SHA
expected=json.loads(manifest.read_text('utf-8-sig'));assert len(expected)==1357
OUT.mkdir(exist_ok=False)
with zipfile.ZipFile(archive) as z:
    actual={}
    for item in z.infolist():
        if item.is_dir():continue
        name=item.filename.replace('\\','/');relative=Path(name)
        assert not relative.is_absolute() and '..' not in relative.parts
        assert '__pycache__' not in relative.parts and relative.suffix!='.pyc'
        data=z.read(item);actual[name]=sha(data)
        p=OUT/relative;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
        assert p.stat().st_nlink==1
    assert actual==expected
assert {p.relative_to(OUT).as_posix():sha(p.read_bytes()) for p in OUT.rglob('*') if p.is_file()}==expected
metadata=ROOT/'runtime/sdk-frozen';metadata.mkdir(exist_ok=False)
for name in ['sdk-packages.zip','FILES-SHA256.json','VERSIONS.json','FROZEN.json']:
    shutil.copy2(PEER/name,metadata/name)
python=ROOT.parent/'aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Scripts/python.exe'
env=dict(os.environ,PYTHONPATH=str(OUT),PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8',
         TEMP=str(ROOT/'runtime/temp'),TMP=str(ROOT/'runtime/temp'))
probe='import sys,json,openai; from pathlib import Path; p=Path(openai.__file__).resolve(); assert p.is_relative_to(Path(sys.argv[1])); print(json.dumps(dict(python=sys.version,openai=openai.__version__,module=str(p))))'
result=subprocess.run([str(python),'-B','-c',probe,str(OUT)],env=env,capture_output=True,text=True,encoding='utf-8')
receipt=dict(archive_sha256=ARCHIVE_SHA,manifest_sha256=MAP_SHA,verified_files=len(actual),
    ordinary_private_copy=True,source_archive=str(archive),child_python=str(python),
    import_exit_code=result.returncode,import_stdout=result.stdout,import_stderr=result.stderr)
(metadata/'VERIFIED.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
assert result.returncode==0, result.stderr
print(result.stdout)
