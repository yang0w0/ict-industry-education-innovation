"""Tag only the owned ordinary clone; preserve every semantic field/vector."""
import hashlib
import json
import shutil
import struct
from collections import defaultdict

import benchlib as b

source=b.ROOT/'banks/raw-template'
folder=b.ROOT/'banks/tagged-template'
folder.mkdir(exist_ok=False)
for role in ('storage_path','snapshots_path','temp_path'):shutil.copytree(source/role,folder/role)
b.qconfig(folder)
proc,log=b.start_q(folder)
def scan():
    digest=hashlib.sha256();groups=defaultdict(list);created={};count=0
    for point in b.points(True):
        payload={k:v for k,v in point['payload'].items() if not k.startswith('lifecycle_')}
        digest.update(json.dumps(dict(id=point['id'],payload=payload),sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
        digest.update(b'\n');digest.update(struct.pack('<512f',*point['vector']));digest.update(b'\n')
        # An imported answer identity includes the complete response bytes,
        # all fences and slots. Paraphrase-only variants share its lifecycle.
        identity={k:v for k,v in payload.items() if k not in ('question','stored_at','expires_at')}
        group=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
        groups[group].append(point['id'])
        created[group]=min(created.get(group,payload['stored_at']),payload['stored_at'])
        count+=1
    return dict(points=count,semantic_id_payload_float32_sha256=digest.hexdigest()),groups,created
try:
    before,groups,created=scan()
    print(f'tagging {len(groups)} groups/{before["points"]} points',flush=True)
    items=sorted(groups.items())
    for start in range(0,len(items),128):
        operations=[]
        for group,ids in items[start:start+128]:
            operations.append(dict(set_payload=dict(points=ids,payload=dict(lifecycle_owner=b.OWNER,lifecycle_group=group,
                lifecycle_created_ms=created[group]*1000,lifecycle_last_hit_ms=0,lifecycle_frequency=0,lifecycle_frequency_at_ms=0))))
        b.qrequest('POST',f'/collections/{b.COLLECTION}/points/batch?wait=true',dict(operations=operations))
    after,after_groups,_=scan()
    assert before==after and groups==after_groups
    b.save(folder/'TAG-RECEIPT.json',dict(before=before,after=after,semantic_fields_and_vectors_unchanged=True,
        owner=b.OWNER,groups=len(groups),group_sizes={str(size):sum(len(ids)==size for ids in groups.values()) for size in sorted(set(map(len,groups.values())))},
        grouping='SHA256 of all original payload fields except question/stored_at/expires_at; includes complete answer bytes, fences and slots. Only private clone is tagged.',
        default_heat='zero history; conservative recovery grace on each process restart'))
    print(json.dumps(dict(groups=len(groups),**before)),flush=True)
finally:b.a.close_owned(proc,log,folder/'qdrant-closed.json')
