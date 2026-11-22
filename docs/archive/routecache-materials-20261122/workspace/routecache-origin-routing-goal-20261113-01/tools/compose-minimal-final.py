"""Compose a sealed cache baseline, two routing tests and sealed docs only."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sha=lambda b:hashlib.sha256(b).hexdigest()
def unpack(path, expected):
    assert sha(path.read_bytes())==expected,path
    result={}
    with zipfile.ZipFile(path) as z:
        for item in z.infolist():
            if item.is_dir():continue
            name=item.filename.replace('\\','/')
            assert not Path(name).is_absolute() and '..' not in Path(name).parts and ':' not in name
            assert name.casefold() not in {k.casefold() for k in result}
            result[name]=z.read(item)
    return result

ap=argparse.ArgumentParser()
ap.add_argument('--archive',type=Path,required=True)
ap.add_argument('--expected-sha',required=True)
ap.add_argument('--source-map',type=Path)
ap.add_argument('--target',required=True)
ap.add_argument('--packet',required=True)
args=ap.parse_args()
incoming=unpack(args.archive,args.expected_sha)
if args.source_map:
    expected=json.loads(args.source_map.read_text('utf-8-sig'))
    assert {k:sha(v) for k,v in incoming.items()}=={k.replace('\\','/'):v for k,v in expected.items()}
identity=json.loads((ROOT/'analysis/M7-M4-PRODUCTION-IDENTITY.json').read_text('utf-8-sig'))['files_sha256']
production={k:sha(v) for k,v in incoming.items() if k.startswith(('internal/routing/','internal/registry/')) and k.endswith('.go') and not k.endswith('_test.go')}
assert production==identity,'Review unexpected routing/registry production drift before composition'
data=dict(incoming);added=[]
tests=unpack(ROOT/'handoff/sealed-inputs-01/source-original-v5.zip','0dec1e67c6ec92c94af3c3e4e6022aa8718cebd09288a6674d2ebca0bbe3fa77')
for name in ('internal/routing/origin_weight_test.go','internal/routing/origin_first_token_test.go'):
    if name in data:assert data[name]==tests[name],name
    else:data[name]=tests[name];added.append(name)
peer=ROOT.parent/'l3-lifecycle-goal-20261113-01'
support=unpack(peer/'handoff/v6-structure-support-01/source-support.zip','447b78b57d01d12b6637ecc9c73f4c2b3ac945b97feb56f3ba552d30c61334a5')
for name,content in support.items():
    assert not name.endswith('.go') and Path(name).name not in ('go.mod','go.sum')
    if name not in data:data[name]=content;added.append(name)
assert sha(data['tests/p1-routing.ps1'])=='8e1a9aac8a458ab67e66be25e5567d02d8f97aac9d7d4f369b251f1fa770e9f8','Only the sealed adaptive M16 probe is admitted'
runtime=lambda d:{k:sha(v) for k,v in d.items() if (k.endswith('.go') and not k.endswith('_test.go')) or Path(k).name in ('go.mod','go.sum')}
assert runtime(incoming)==runtime(data),'Composition may not change any production Go/module bytes'
out=(ROOT/args.target).resolve();packet=(ROOT/args.packet).resolve()
assert out.is_relative_to(ROOT) and packet.is_relative_to(ROOT)
assert not out.exists() and not packet.exists()
out.mkdir(parents=True);packet.mkdir(parents=True)
for name,content in data.items():
    p=out/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(content)
with zipfile.ZipFile(packet/'source.zip','x',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
    for name,content in sorted(data.items()):z.writestr(name,content)
mapping={k:sha(v) for k,v in sorted(data.items())}
(packet/'FILES-SHA256.json').write_text(json.dumps(mapping,indent=2),encoding='utf-8')
receipt=dict(status='MINIMAL_COMPOSED_NOT_BUILT_OR_RUN',output_source=str(out),
    incoming_sealed_source=str(args.archive.resolve()),incoming_source_sha256=args.expected_sha,
    source_files=len(data),source_zip_sha256=sha((packet/'source.zip').read_bytes()),
    source_map_sha256=sha((packet/'FILES-SHA256.json').read_bytes()),
    added_only=added,source_map=mapping,runtime_production_identical_to_incoming=True,
    M7_M4_identical_to_original_tested_archive=True,
    experimental_delay_interface_already_in_baseline=any(b'SpeculativeStartDelayMS' in v for k,v in incoming.items() if k.endswith('.go') and not k.endswith('_test.go')),
    no_experimental_delay_added_or_removed=True,
    limitations='Upstream integer HTTP evidence must match its own binary; this composition still requires exact build/race/binary binding and the sole public E2E gate. No native performance started.')
(packet/'INTEGRATION.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in receipt.items() if k!='source_map'},ensure_ascii=False))
