"""Bind the independently tested answer delivery without rerunning its gate."""
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

ROOT=Path(__file__).resolve().parent
ANSWER=ROOT.parent/'routecache-parallel-20261113/answer'
OUT=ROOT/'qualified/v8-answer'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text(encoding='utf-8'))
export=read(ANSWER/'delivery/EXPORT.json')
full_path=ANSWER/'evidence/full-20261113-134033/RESULT.json'
race_path=ANSWER/'evidence/race-20261113-134240/RESULT.json'
full,race=read(full_path),read(race_path)
source=ANSWER/'delivery/source.zip';binary=ANSWER/'delivery/gateway.exe'
assert sha(source)==export['source_zip_sha256']=='63f4d5ae6d031f31d88277a79cbb0b8d1c86aa18b01222749ac07e366b20b3d9'
assert sha(binary)==full['binary_sha256']=='0b2c6ea297845cd0e48ae37d0667e507bbbc62933183ced98cf973aab22d892e'
with zipfile.ZipFile(source) as archive:
    actual={n:hashlib.sha256(archive.read(n)).hexdigest() for n in archive.namelist() if not n.endswith('/')}
assert actual==export['files_sha256'] and len(actual)==831
evidence={}
for label,path,result in [('full',full_path,full),('race',race_path,race)]:
    assert result['complete'] and result['all_pass']
    assert result['source_sha256']==actual
    logs={}
    for command in result['commands']:
        assert command['exit_code']==0
        log=path.parent/command['log'];assert log.is_file()
        logs[command['log']]=sha(log)
    evidence[label]=dict(path=str(path),sha256=sha(path),logs=logs)
old=read(ROOT/'qualified/v7-waterline/QUALIFIED.json')['source_sha256']
policy=['internal/cache/semantic_eviction.go','internal/cache/semantic_lifecycle.go','internal/cache/semantic_eviction_search_test.go']
assert all(old[n]==actual[n] for n in policy)
OUT.mkdir(exist_ok=False)
shutil.copy2(source,OUT/'tested-source.zip');shutil.copy2(binary,OUT/'gateway.exe')
result=dict(source_sha256=actual,binary_sha256=sha(binary),source_zip_sha256=sha(source),
    full_checks=str(full_path),race_check=str(race_path),independent_evidence=evidence,
    unchanged_v7_policy_sha256={n:actual[n] for n in policy},
    status='ENGINEERING_GATE_PASSED_NATIVE_LIFECYCLE_AND_PERFORMANCE_NOT_RUN',
    provenance='Exact answer delivery; reviewed raw SSE completion admission. No new compile, no root source tree replacement, no performance or blind-set claim.')
(OUT/'QUALIFIED.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print('qualified v8-answer: 831 files; full/build/structure/race source binding verified')
