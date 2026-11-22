"""Apply six exact reviewed M8 files to the frozen integer/M16 combination."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PEER = ROOT.parent/'l3-lifecycle-goal-20261113-01/handoff/v10-memo-overlay'
sha = lambda b: hashlib.sha256(b).hexdigest()
read = lambda p: json.loads(p.read_text('utf-8-sig'))
def unpack(path, expected):
    assert sha(path.read_bytes()) == expected
    with zipfile.ZipFile(path) as z:
        result = {}
        for item in z.infolist():
            if item.is_dir(): continue
            name = item.filename.replace('\\','/')
            assert not Path(name).is_absolute() and '..' not in Path(name).parts and name not in result
            result[name] = z.read(item)
        return result

parent_sha = 'b26502c45fd5047eff4b4766c9ed922af31d4fe963581f0bd301163a0d3d8f83'
delta_sha = '63f8176374fa2339dc47fa4d2aa6ee77b572a6f6d12c3e2289dff33d57e7006f'
parent = ROOT/'handoff/sealed-integer-v9-combination-01'
data = unpack(parent/'source.zip', parent_sha)
assert {k:sha(v) for k,v in data.items()} == read(parent/'FILES-SHA256.json')
export = read(PEER/'EXPORT.json')
assert export['source_delta_zip_sha256'] == delta_sha
delta = unpack(PEER/'source-delta.zip',delta_sha)
assert set(delta) == set(export['changed_files']) and len(delta)==6
for name, content in delta.items():
    entry = export['changed_files'][name]
    assert (sha(data[name]) if name in data else None)==entry['before'], name
    assert sha(content)==entry['after'], name
    data[name]=content
out = ROOT/'integration-memo-v10-source'
packet = ROOT/'handoff/sealed-memo-v10-combination-01'
assert not out.exists() and not packet.exists()
out.mkdir(); packet.mkdir(parents=True)
for name, content in data.items():
    path=out/name; path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(content)
with zipfile.ZipFile(packet/'source.zip','w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
    for name, content in sorted(data.items()):z.writestr(name,content)
mapping={k:sha(v) for k,v in sorted(data.items())}
(packet/'FILES-SHA256.json').write_text(json.dumps(mapping,indent=2),encoding='utf-8')
receipt=dict(status='OFFLINE_EXACT_OVERLAY_NOT_BUILT_OR_RUN',output_source=str(out),
    source_files=len(data),source_zip_sha256=sha((packet/'source.zip').read_bytes()),
    file_map_sha256=sha((packet/'FILES-SHA256.json').read_bytes()),
    parent_source_zip_sha256=parent_sha,overlay_sha256=delta_sha,
    changed=export['changed_files'],source_map=mapping,
    preserved='v9 integer guard/test + M16 exact bytes; M7/M0/production config unchanged; memo/eviction disabled',
    upstream_export=export,validation='Exact ZIP/map/preimage/postimage SHA checks only; no compiler, service or load')
(ROOT/'INTEGRATION-memo-v10.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
(packet/'SEALED.json').write_text(json.dumps({k:v for k,v in receipt.items() if k!='source_map'},indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_map','upstream_export','changed')},ensure_ascii=False))
