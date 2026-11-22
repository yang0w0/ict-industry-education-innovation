"""Offline exact composition of two sealed, separately exercised components."""
from pathlib import Path
import hashlib
import json
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sha=lambda b:hashlib.sha256(b).hexdigest()
def unpack(folder, expected):
    archive=folder/'source.zip'
    assert sha(archive.read_bytes())==expected
    mapping=json.loads((folder/'FILES-SHA256.json').read_text(encoding='utf-8-sig'))
    data={}
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if info.is_dir():continue
            name=info.filename.replace('\\','/')
            assert not Path(name).is_absolute() and '..' not in Path(name).parts and ':' not in name
            assert name.casefold() not in {k.casefold() for k in data}
            data[name]=z.read(info)
    assert {k:sha(v) for k,v in data.items()}==mapping
    return data

peer=ROOT.parent/'l3-lifecycle-goal-20261113-01/handoff/v12-drain'
drain=unpack(peer,'f1e5c1c24b0d7d32ef2bf08d2df2b7edf6df83bd6d036d5ec300e5a2668cfa73')
mock_dir=ROOT/'handoff/mock-stream-03-02-doc'
mock_meta=json.loads((mock_dir/'QUALIFIED.json').read_text(encoding='utf-8'))
mock=unpack(mock_dir,mock_meta['source_zip_sha256'])
base=unpack(ROOT/'handoff/sealed-minimal-v11-01','19aa363e39ae6f3fe3fc8e27f64799022147b7590a0979b9d2974776810680b4')
allowed=['docs/interfaces/mock-backend.md','services/mock-backend/main.go','services/mock-backend/stream_envelope_test.go']
assert sorted(k for k,v in mock.items() if base.get(k)!=v)==allowed
assert not set(base)-set(mock)
data=dict(drain)
for name in allowed:
    assert drain.get(name)==base.get(name), 'Overlapping component edit: '+name
    data[name]=mock[name]
identity=json.loads((ROOT/'analysis/M7-M4-PRODUCTION-IDENTITY.json').read_text(encoding='utf-8'))['files_sha256']
assert {k:sha(v) for k,v in data.items() if k.startswith(('internal/routing/','internal/registry/')) and k.endswith('.go') and not k.endswith('_test.go')}==identity
assert len(data)==888
assert all(data[k]==v for k,v in drain.items() if k!='services/mock-backend/main.go' and (k.endswith('.go') and not k.endswith('_test.go') or Path(k).name in ('go.mod','go.sum')))
source=ROOT/'minimal-v12-source';packet=ROOT/'handoff/sealed-final-v12-01'
source.mkdir(exist_ok=False);packet.mkdir(exist_ok=False)
for name,value in data.items():
    p=source/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(value)
with zipfile.ZipFile(packet/'source.zip','x',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
    for name,value in sorted(data.items()):z.writestr(name,value)
mapping={k:sha(v) for k,v in sorted(data.items())}
(packet/'FILES-SHA256.json').write_text(json.dumps(mapping,indent=2),encoding='utf-8')
receipt=dict(status='COMPOSED_NOT_BUILT_OR_E2E',source_files=len(data),source_zip_sha256=sha((packet/'source.zip').read_bytes()),source_map_sha256=sha((packet/'FILES-SHA256.json').read_bytes()),source_map=mapping,
    gateway_expected_sha256='d05564b1e59aecfb18ee092b2a735d7c5897767816e6ca5d6efeb563a885e996',mock_expected_sha256='28ea7e8989df5a69216199d68466ab87065b913eb5fc9ffb084a9d7ed676681a',
    sealed_components=[dict(path=str(peer),zip_sha256='f1e5c1c24b0d7d32ef2bf08d2df2b7edf6df83bd6d036d5ec300e5a2668cfa73'),dict(path=str(mock_dir),zip_sha256=mock_meta['source_zip_sha256'])],
    mock_overlays_only=allowed,M7_M4_original_production_identical=True,production_gateway_identical_to_native01=True,production_mock_identical_to_native03=True,
    component_evidence='01 four native signal cases and split race;03 Go old-negative/new-positive and real Qdrant schema three controls; final build/fullGo/vet/structure/E2E pending; no performance claim')
(packet/'INTEGRATION.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in receipt.items() if k!='source_map'}))
