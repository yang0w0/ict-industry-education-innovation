"""Private Qdrant latency/scope probe, only after the peer releases its window."""
import json
import shutil
import statistics
import sys
import time
import uuid

import psutil
import benchlib as b

peer=b.ROOT.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json'
if peer.exists() and b.a.read(peer).get('state')=='ACTIVE':raise RuntimeError('peer owns the performance window; do not run this probe yet')
name=sys.argv[1] if len(sys.argv)>1 else 'heat-batch-probe-01'
folder=b.ROOT/'probes'/name
folder.mkdir(parents=True,exist_ok=False)
template=b.ROOT/'banks/tagged-template'
for role in ('storage_path','snapshots_path','temp_path'):shutil.copytree(template/role,folder/role)
b.qconfig(folder)
proc,log=b.start_q(folder)
try:
    seeds=[]
    for point in b.points(False):
        assert point['payload']['lifecycle_owner']==b.OWNER
        seeds.append(point)
        if len(seeds)==128:break
    records=[]
    for size in [1,4,8,16,32,64,128]:
        for repeat in range(3):
            ops=[]
            for point in seeds[:size]:
                p=point['payload']
                scope=dict(must=[dict(key='entry_kind',match=dict(value='routecache_semantic')),
                    dict(key='lifecycle_owner',match=dict(value=b.OWNER)),dict(has_id=[point['id']]),
                    dict(key='lifecycle_group',match=dict(value=p['lifecycle_group']))])
                heat={k:v for k,v in p.items() if k.startswith('lifecycle_') and k not in ('lifecycle_owner','lifecycle_group')}
                ops.append(dict(set_payload=dict(payload=heat,filter=scope)))
            start=time.perf_counter_ns()
            result=b.qrequest('POST',f'/collections/{b.COLLECTION}/points/batch?wait=true',dict(operations=ops))
            elapsed=(time.perf_counter_ns()-start)/1e6
            records.append(dict(size=size,repeat=repeat,client_ms=elapsed,qdrant_seconds=result.get('time'),result=result.get('result')))
    foreign=str(uuid.uuid5(uuid.NAMESPACE_DNS,'routecache-lifecycle-private-foreign-probe'))
    point=dict(id=foreign,vector=[1.0]+[0.0]*511,payload=dict(entry_kind='routecache_semantic',lifecycle_owner='foreign-owner',lifecycle_group='foreign'))
    b.qrequest('PUT',f'/collections/{b.COLLECTION}/points?wait=true',dict(points=[point]))
    before=b.a.h.count(b.COLLECTION)
    result=b.qrequest('POST',f'/collections/{b.COLLECTION}/points/delete?wait=true',dict(filter=dict(must=[
        dict(key='entry_kind',match=dict(value='routecache_semantic')),dict(key='lifecycle_owner',match=dict(value=b.OWNER)),
        dict(has_id=[seeds[0]['id'],foreign])])))
    after=b.a.h.count(b.COLLECTION)
    remaining=b.qrequest('POST',f'/collections/{b.COLLECTION}/points',dict(ids=[seeds[0]['id'],foreign],with_payload=True,with_vector=False))['result']
    assert before-after==1 and [p['id'] for p in remaining]==[foreign]
    b.save(folder/'RESULT.json',dict(scope='quiet private Qdrant API probe; not C32 service timing',
        heat_batches=records,summary={str(size):dict(median_ms=statistics.median(r['client_ms'] for r in records if r['size']==size),
            max_ms=max(r['client_ms'] for r in records if r['size']==size)) for size in [1,4,8,16,32,64,128]},
        cross_owner_delete=dict(before=before,after=after,foreign_point_retained=True,owned_point_removed=True),
        limitation='Configured budget/batch size still requires loaded service validation; quiet API timing cannot prove runtime health.'))
    print(json.dumps(dict(status='probe passed',folder=str(folder))),flush=True)
finally:b.a.close_owned(proc,log,folder/'qdrant-closed.json')
