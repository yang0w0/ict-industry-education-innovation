"""Export and checksum the owned native knowledge collection after measurements."""
import hashlib
import argparse
import json
import re
import tarfile
from pathlib import Path
import httpx
import harness as h

parser=argparse.ArgumentParser();parser.add_argument('--selection',default='selected-profile-v3.json');parser.add_argument('--output',default='bank-backup')
args=parser.parse_args()
selected=json.loads((h.OUT/args.selection).read_text(encoding='utf-8'))
name=selected['collection'];assert name.startswith('opt_')
folder=(h.OUT/args.output).resolve();assert folder.is_relative_to(h.OUT) and folder!=h.OUT
folder.mkdir(exist_ok=False)
before=h.qrequest('GET','/collections/'+name)
snapshot=h.qrequest('POST',f'/collections/{name}/snapshots?wait=true',timeout=300)
h.save(folder/'snapshot-api.json',snapshot)
value=snapshot['result'];filename=value['name']
assert Path(filename).name==filename and filename.endswith('.snapshot')
path=folder/filename;digest=hashlib.sha256()
with httpx.Client(trust_env=False,timeout=300) as client,client.stream('GET',h.Q+f'/collections/{name}/snapshots/{filename}') as response:
    response.raise_for_status()
    with path.open('xb') as output:
        for chunk in response.iter_bytes():output.write(chunk);digest.update(chunk)
actual=digest.hexdigest()
if re.fullmatch('[a-fA-F0-9]{64}',value.get('checksum','')):assert actual==value['checksum'].lower()
if isinstance(value.get('size'),int):assert path.stat().st_size==value['size']
archive_members=None
if tarfile.is_tarfile(path):
    with tarfile.open(path) as archive:archive_members=len(archive.getmembers())
h.save(folder/'manifest.json',dict(collection=name,points=h.count(name),snapshot_file=str(path),sha256=actual,
    bytes=path.stat().st_size,tar_members=archive_members,api=snapshot,collection_before=before,
    restore_test='NOT_RUN; exported file checksum and archive structure verified',
    official_create_api='https://api.qdrant.tech/v-1-15-x/api-reference/snapshots/create-snapshot',
    official_download_api='https://api.qdrant.tech/v-1-15-x/api-reference/snapshots/get-snapshot'))
print(json.dumps(dict(snapshot=str(path),sha256=actual,bytes=path.stat().st_size)),flush=True)
