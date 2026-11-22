"""Append fresh facts through the native fixture producer; do not touch V3 storage."""
import base64
from collections import Counter
import hashlib
import json
import math
import struct
import time
import harness as h

frozen=json.loads((h.OUT/'V4-SOURCE-FROZEN.json').read_text(encoding='utf-8'))
assert frozen['binary_sha256']==h.sha(h.OUT/'bin/candidate-gateway.exe')
collection='opt_n11000_v4';rows=h.lines(h.OUT/'fresh-v4/anchors.jsonl')
assert len(rows)==3000 and h.count(collection)==30000
assert len({row['prompt'] for row in rows})==3000
cfg=h.configuration(collection,readonly=False)
with h.Gateway('v4-import-new-facts',cfg) as gateway:
    initial=gateway.stats()['semantic_l3']['stores']
    began=time.monotonic()
    for start in range(0,len(rows),64):
        batch=rows[start:start+64]
        for row in batch:
            response=gateway.client.post(h.BASE+'/__test/cache/seed',json=row['seed_fixture'],headers={'Authorization':'Bearer '+h.KEY})
            response.raise_for_status()
        expected=initial+start+len(batch);deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            value=gateway.stats()['semantic_l3']
            assert not value['failures'] and not value['dropped_profiles'],value
            if value['stores']>=expected:break
            time.sleep(.1)
        else:raise TimeoutError('fresh native profile queue did not persist')
        print(f'native appended {start+len(batch)}/3000',flush=True)
    h.save(gateway.folder/'cache-after.json',gateway.stats())
points=h.scroll(collection);assert len(points)==33000
by_question={p['payload']['question']:p for p in points};assert len(by_question)==33000
hashes=Counter();old={p['id']:p for p in json.loads((h.OUT/'opt_n10000_v3-points.json').read_text(encoding='utf-8'))}
assert set(old).issubset({point['id'] for point in points})
for point in points:
    vector=point['vector'];assert len(vector)==512 and all(math.isfinite(v) for v in vector) and sum(v*v for v in vector)>0
    hashes[hashlib.sha256(struct.pack('<512f',*vector)).hexdigest()]+=1
    if point['id'] in old:
        prior=old[point['id']];payload=dict(point['payload']);payload.pop('closed_context_free',None)
        assert payload==prior['payload'] and struct.pack('<512f',*vector)==struct.pack('<512f',*prior['vector'])
for row in rows:
    point=by_question[row['prompt']];payload=point['payload']
    assert point['id'] not in old
    assert json.loads(base64.b64decode(payload['value']))==row['response']
    assert payload.get('session')=='' and payload.get('evidence')==''
    assert payload.get('closed_context_free') is True
assert {point['id'] for point in points}==set(old)|{by_question[row['prompt']]['id'] for row in rows}
h.save(h.OUT/(collection+'-points.json'),points)
h.save(h.OUT/(collection+'-import-audit.json'),dict(collection=collection,independent_facts=11000,native_points=33000,
    original_native_points_preserved=30000,new_facts=1000,new_native_real_embeddings=3000,vector_dimensions=512,
    unique_float32_vectors=len(hashes),maximum_duplicate_vector_count=max(hashes.values()),
    writer_sha256=frozen['binary_sha256'],new_inputs_sha256=h.sha(h.OUT/'fresh-v4/anchors.jsonl'),
    old_payload_only_allowed_change='verified boolean closed_context_free marker in new collection',
    old_collection_untouched=True,elapsed_seconds=time.monotonic()-began))
print('native bank audited: 11000 facts / 33000 points',flush=True)
