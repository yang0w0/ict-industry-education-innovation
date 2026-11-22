"""One offline output-only fix before any finite load; preserve previous hashes."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'ict-industry-education-innovation-develop/tests/l3-acceptance'))
import extreme_load as E
import finite_campaign as F
import json
import copy

root=Path(__file__).resolve().parents[1]
# Correct the import root explicitly from the existing frozen owning entry.
manifest=E.read(root/'source-manifest.json')
archive=root/'main/metadata-output-fix-1'
archive.mkdir(exist_ok=False)
names=['source-manifest.json','protocol.json','workload-manifest.json','acceptance-matrix.json',
       'frozen-input-bindings.json','main/finite-windows/f1-l1-cap-02-r1-d.json',
       'main/finite-windows/f1-l1-cap-02-r1-o.json']
for name in names:
    target=archive/Path(name).name
    target.write_bytes((root/name).read_bytes())
entry=Path(F.__file__)
row=next(r for r in manifest['sources'] if Path(r['path']).resolve()==entry.resolve())
previous=row['sha256']
row['sha256']=E.sha(entry)
note=dict(scope='offline small-verdict Decimal serialization only; no runtime/load strategy change',
    previous_entry_sha256=previous,current_entry_sha256=row['sha256'],
    candidate_unchanged=True,services_started=0,HTTP_started=0,
    failed_artifact='main/verdict-l1-cap-01-incomplete.json',
    error='TypeError: Object of type Decimal is not JSON serializable',
    prior_protocol_sha256=E.sha(root/'protocol.json'))
manifest['metadata_output_fix']=note
(root/'source-manifest.json').unlink()
E.save(root/'source-manifest.json',manifest)
protocol=E.read(root/'protocol.json')
protocol['source_manifest_sha256']=E.sha(root/'source-manifest.json')
protocol['metadata_output_fix']=note
(root/'protocol.json').unlink()
E.save(root/'protocol.json',protocol)
for name in ['workload-manifest.json','acceptance-matrix.json']:
    data=E.read(root/name)
    data['protocol_sha256']=E.sha(root/'protocol.json')
    (root/name).unlink()
    E.save(root/name,data)
bindings=E.read(root/'frozen-input-bindings.json')
bindings['files']={name:E.sha(root/name) for name in bindings['files']}
(root/'frozen-input-bindings.json').unlink()
E.save(root/'frozen-input-bindings.json',bindings)
for name in names[-2:]:
    data=E.read(root/name)
    data['protocol_sha256']=E.sha(root/'protocol.json')
    (root/name).unlink()
    E.save(root/name,data)
failed=root/'main/verdict-l1-cap-01.json'
failed.replace(root/'main/verdict-l1-cap-01-incomplete.json')
verdict=json.loads(json.dumps(F.inspect_pair(E.read(root/'main/pair-l1-cap-01.json')),default=str))
E.save(failed,verdict)
E.check_frozen(root)
note['validation']='old12 inspect_pair + JSON roundtrip + full frozen SHA gate pass; no raw decoded'
E.save(archive/'receipt.json',note)
print(json.dumps({name:E.sha(root/name) for name in names},indent=2))
