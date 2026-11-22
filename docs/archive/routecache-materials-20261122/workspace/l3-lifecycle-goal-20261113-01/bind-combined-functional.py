"""Bind the exact combined build for a functional fixture before E2E full Go."""
import argparse
import json
from pathlib import Path
import shutil
import zipfile
import benchlib as b

parser=argparse.ArgumentParser();parser.add_argument('name',nargs='?',default='v10-combined-functional');args=parser.parse_args()
delivery=b.ROOT.parent/'routecache-origin-routing-goal-20261113-01/handoff/qualified-memo-v10-combination-01'
seal=b.a.read(delivery/'QUALIFIED.json');build=b.a.read(delivery/'BUILD.json');race=b.a.read(delivery/'RACE.json')
assert b.a.sha(delivery/'QUALIFIED.json')=='d9958a46f7ddd782f5c4584a75b02512b32396686db257f6d2db46f3f723b9f8'
assert all(b.a.sha(delivery/n)==h for n,h in seal['bundle_map'].items())
mapping=b.a.read(delivery/'FILES-SHA256.json')
assert len(mapping)==883 and b.a.sha(delivery/'source.zip')==seal['source_zip_sha256']=='f368513a3d3e130459b7876548e3b7de33440a24d61a56132443542463206b37'
with zipfile.ZipFile(delivery/'source.zip') as archive:
    import hashlib
    assert {n:hashlib.sha256(archive.read(n)).hexdigest() for n in archive.namelist() if not n.endswith('/')}==mapping
go_map={n:h for n,h in mapping.items() if n.endswith('.go') or n in ['go.mod','go.sum']}
normalize=lambda values:{n.replace('\\','/'):h for n,h in values.items()}
assert normalize(build['source_sha256'])==go_map and build['source_unchanged_during_checks']
assert normalize(race['source_sha256'])=={n:h for n,h in go_map.items() if n.endswith('.go')}
assert race['exit_code']==0
assert all(command['exit_code']==0 for command in build['commands'])
assert {'structure','gateway','mock'}<=set(c['name'] for c in build['commands'])
binary=delivery/'gateway.exe'
assert b.a.sha(binary)==seal['binaries']['gateway.exe']==build['binaries']['gateway.exe']
live=b.ROOT.parent/'routecache-final-engineering-20261106'
assert all(b.a.sha(live/n)==h for n,h in mapping.items() if n.startswith('internal/cache/'))
out=b.ROOT/'qualified'/args.name;out.mkdir(exist_ok=False)
shutil.copy2(delivery/'source.zip',out/'tested-source.zip');shutil.copy2(binary,out/'gateway.exe')
result=dict(source_sha256=mapping,binary_sha256=b.a.sha(binary),source_zip_sha256=b.a.sha(delivery/'source.zip'),
    status='FUNCTIONAL_BUILD_STRUCTURE_NARROW_RACE_ONLY_FULL_GO_E2E_PENDING',
    full_checks='PENDING exact combined original run-all; not authorized for performance adoption',
    build_receipt=dict(path=str(delivery/'BUILD.json'),sha256=b.a.sha(delivery/'BUILD.json')),
    race_receipt=dict(path=str(delivery/'RACE.json'),sha256=b.a.sha(delivery/'RACE.json')),
    limitations='This binding allows only the new integer HTTP/cache functional fixture. Full Go/vet/E2E and native performance remain pending; never call it final qualification.')
b.save(out/'QUALIFIED.json',result)
print('exact883 combined build bound for functional fixture; fullGo/E2E pending')
