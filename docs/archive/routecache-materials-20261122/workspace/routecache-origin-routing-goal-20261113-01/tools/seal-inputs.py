"""Seal tested source and lightweight review inputs for the parallel workstreams."""
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'handoff/sealed-inputs-01';OUT.mkdir(parents=True,exist_ok=False)
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda p:json.loads(p.read_text('utf-8-sig'))
def pack(label,files):
    path=OUT/(label+'.zip');mapping={}
    with zipfile.ZipFile(path,'x',allowZip64=True) as z:
        for name,p in sorted(files.items()):
            assert not Path(name).is_absolute() and '..' not in Path(name).parts
            data=p.read_bytes();mapping[name]=sha(data)
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0))
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=3)
    with zipfile.ZipFile(path) as z:assert {n:sha(z.read(n)) for n in z.namelist()}==mapping
    (OUT/(label+'-FILES.json')).write_text(json.dumps(mapping,indent=2),encoding='utf-8')
    return dict(path=str(path),sha256=sha(path.read_bytes()),files=len(mapping),file_map=label+'-FILES.json')
original={p.relative_to(ROOT/'source').as_posix():p for p in (ROOT/'source').rglob('*') if p.is_file()}
build=read(ROOT/'build-v5/RECEIPT.json')
old_go={k.replace('\\','/'):v for k,v in build['source_sha256'].items()}
mismatches=[k for k,v in old_go.items() if sha(original[k].read_bytes())!=v]
assert all(k.endswith('_test.go') for k in mismatches),'runtime source drift from tested original build'
integration=read(ROOT/'INTEGRATION-v7.json');source=ROOT/'integration-v7-source'
integrated={k:source/k for k in integration['output_sha256'] if k not in integration['sealed_v1_documentation_extras']}
assert all(sha(p.read_bytes())==integration['output_sha256'][k] for k,p in integrated.items())
result=dict(original=pack('source-original-v5',original),integrated=pack('source-integrated-v7',integrated),
    original_test_only_drift=mismatches,
    integrated_binary='build-integrated-v7-v1/gateway.exe',
    integrated_binary_sha256=read(ROOT/'build-integrated-v7-v1/RECEIPT.json')['binaries']['gateway.exe'],
    status='Full Go/build/structure/targeted race passed; integrated native/E2E not yet run; P1 adaptive update not in this source',
    structure_support='Minimal archives omit inherited support documents. Use the separately sealed v6-structure-support-01/source-support.zip with its verified SHA, or the sealed v1 documentation map in INTEGRATION-v7.json; no Go substitutions.',
    original_runtime_binary='build-v5/gateway.exe',original_runtime_binary_sha256=build['binaries']['gateway.exe'])
tools={f'tools/{p.name}':p for p in (ROOT/'tools').glob('*.py')}
tools['tools/full-profile.json']=ROOT/'tools/full-profile.json'
result['harness']=pack('review-tools',tools)
for name in ['INTEGRATION-v7.json','FROZEN-CANDIDATE.json','FROZEN-WC08.json','SOURCE-PROVENANCE.json','TASK-STATE.json']:
    shutil.copy2(ROOT/name,OUT/name)
for directory,name in [('build-v5','build-original-RECEIPT.json'),('build-integrated-v7-v1','build-integrated-RECEIPT.json')]:
    shutil.copy2(ROOT/directory/'RECEIPT.json',OUT/name)
shutil.copy2(ROOT/'build-integrated-v7-v1/race-integration-v7.json',OUT/'race-integration-v7.json')
result['metadata_sha256']={p.name:sha(p.read_bytes()) for p in OUT.glob('*.json')}
(OUT/'SEALED.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
