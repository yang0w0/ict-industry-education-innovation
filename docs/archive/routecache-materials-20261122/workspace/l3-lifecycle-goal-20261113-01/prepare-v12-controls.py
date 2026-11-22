"""Offline only: freeze unchanged control bytes and final888 binary identities."""
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

r=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
d=r.parent/'routecache-origin-routing-goal-20261113-01/handoff/qualified-final-v12-01'
assert sha(d/'QUALIFIED.json')=='b096b47183c7bf46b3757ab657f5ca5d56ea0ab2daf440644a7a6b7d0e29863b'
seal=read(d/'QUALIFIED.json')
assert all(sha(d/n)==h for n,h in seal['files_sha256'].items())
mapping=read(d/'FILES-SHA256.json')
with zipfile.ZipFile(d/'source.zip') as z:
    assert {n:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist() if not n.endswith('/')}==mapping
out=r/'qualified/v12-final-controls';out.mkdir(exist_ok=False)
qualified=dict(status='FINAL888_BUILD_STRUCTURE_BOUND_FUNCTIONAL_RECEIPT_REQUIRED_NO_NATIVE_RUN',
    source_sha256=mapping,source_zip_sha256=seal['source_zip_sha256'],binary_sha256=seal['gateway_sha256'],
    mock_binary_sha256=seal['mock_sha256'],gateway_path=str(d/'gateway.exe'),mock_binary_path=str(d/'mock-backend.exe'),
    source_archive_path=str(d/'source.zip'),owner_qualification_path=str(d/'QUALIFIED.json'),owner_qualification_sha256=sha(d/'QUALIFIED.json'),
    note='Read-only immutable artifact references, no hardlinks or source/binary mutation. service_binding requires same-source final888 FUNCTIONAL-GATE.json before benchmark. Pinned1 owns scheduling.')
(out/'QUALIFIED.json').write_text(json.dumps(qualified,indent=2),encoding='utf-8')
old=r/'control-profiles-v11';controls=r/'control-profiles-v12';controls.mkdir(exist_ok=False)
frozen=read(old/'FROZEN.json')
for item in frozen['profiles'].values():
    assert sha(old/item['path'])==item['sha256']
    shutil.copy2(old/item['path'],controls/item['path'])
frozen.update(status='FROZEN_V12_SAME_CONFIG_BYTES_E2E_AND_NATIVE_PENDING',
    parent_manifest_sha256=sha(old/'FROZEN.json'),source_export=str(d/'source.zip'),
    source_zip_sha256=seal['source_zip_sha256'],qualified_map='qualified/v12-final-controls/QUALIFIED.json',
    binary_sha256=seal['gateway_sha256'],mock_binary_sha256=seal['mock_sha256'],
    scheduling='Only pinned1 may allocate native time; this artifact is not a ticket.',
    limits=['Six configurations remain byte-identical to v7/v8/v11. No parameter or default changed.',
        'Full final888 E2E receipt not yet received; service_binding prevents launch without matching passed receipt.',
        'Model-screen results do not establish native D/L/weight optimum; zero-heat ranking and quota exposure require actual timelines.',
        'Original pool is development-only; fresh heldout and independent repetitions remain required.',
        'Native old/newMock schema controls do not establish mathematical correctness or performance.'])
(controls/'FROZEN.json').write_text(json.dumps(frozen,indent=2),encoding='utf-8')
print(json.dumps(dict(status=frozen['status'],profiles=len(frozen['profiles']),source_files=len(mapping),gateway=seal['gateway_sha256'],mock=seal['mock_sha256']),ensure_ascii=True))
