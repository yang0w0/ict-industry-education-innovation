"""Freeze split identities and synthetic lifecycle inputs for policy screening."""
import hashlib
import itertools
import json
from pathlib import Path
import random

RUN=Path(__file__).resolve().parent
PRIOR=RUN.parent/'l3-retrieval-opt-20261111-01/aiperf-full-c32-2round-20261113-03/r1'
OUT=RUN/'search/coarse-01'
OUT.mkdir(parents=True,exist_ok=False)

def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

labels=[json.loads(line) for line in (PRIOR/'labels.jsonl').open(encoding='utf-8')]
intents={row['intent_id']:row['family'] for row in labels if row['cohort']=='REPEAT'}
partition={key:('holdout' if int(hashlib.sha256(('lifecycle-v1/'+key).encode()).hexdigest(),16)%4==0 else 'tuning') for key in intents}
tuning=sorted(key for key in intents if partition[key]=='tuning')
holdout=sorted(key for key in intents if partition[key]=='holdout')
save(RUN/'dataset-split.json',dict(method='SHA256(lifecycle-v1/intent_id) mod 4; paired NEW record follows its REPEAT record',
    source_labels_sha256=sha(PRIOR/'labels.jsonl'),source_inputs_sha256=sha(PRIOR/'inputs.jsonl'),
    tuning_intents=tuning,holdout_intents=holdout,original_pool_records=len(labels),holdout_outcomes_inspected=False))

candidates=[]
for delete,low in itertools.product([.05,.10,.20,.30,.40,.50],[.40,.50,.60,.65,.70,.75]):
    for a,f,n in itertools.product(range(5),repeat=3):
        if a+f+n!=4:continue
        candidates.append(dict(id=f'coarse-{len(candidates):03d}',delete_ratio=delete,low_watermark=low,
            weights=[a/4,f/4,n/4],strategy='weighted',control=''))
assert len(candidates)==540
for name,control in [('no-delete-unbounded','unbounded'),('no-delete-bounded','bounded')]:
    candidates.append(dict(id=name,delete_ratio=0,low_watermark=.6,weights=[1,0,0],strategy='weighted',control=control))
for low in [.60,.65]:
    candidates.append(dict(id=f'idle-ratio-L{low:.2f}',delete_ratio=.3,low_watermark=low,weights=[1,0,0],strategy='idle_ratio',control=''))

randomizer=random.Random(20261113)
families={family:[] for family in sorted(set(intents.values()))}
for key in tuning:families[intents[key]].append(key)
active=[]
while len(active)<128:
    for values in families.values():
        if len(active)>=128:break
        key=values[randomizer.randrange(len(values))]
        if key not in active:active.append(key)
scenarios=[]
for number,name in enumerate(['stable-hotset','one-time-new-flood','hotset-shift','long-gap-reuse','capacity-pressure']):
    rng=random.Random(20261113+number)
    seeds=[]
    for i in range(200):
        key=active[i] if i<64 else f'cold/{number}/{i}'
        seeds.append(dict(key=key,created_seconds=-1800,expires_seconds=86400,
                          frequency=(32 if i<16 else 0),frequency_at_seconds=0,last_hit_seconds=(0 if i<16 else None)))
    events=[]
    for pair in range(600):
        start=pair*(10 if name=='long-gap-reuse' else 2)
        events.append(dict(at_seconds=start,key=f'unique/{number}/{pair}',cohort='NEW'))
        if name=='hotset-shift':
            pool=active[:32] if pair<300 else active[64:96]
        elif name=='one-time-new-flood':
            pool=active
        elif name=='long-gap-reuse':
            pool=active[:32] if pair<100 or pair>=500 else active[64:96]
        elif name=='capacity-pressure':
            pool=active[(pair//100)*16:(pair//100)*16+32]
        else:
            pool=active[:16] if rng.random()<.8 else active[16:64]
        events.append(dict(at_seconds=start+1,key=pool[rng.randrange(len(pool))],cohort='REPEAT'))
    scenarios.append(dict(name=name,initial=seeds,events=events))

spec=dict(schema='routecache-policy-screen-v1',capacity=256,high_watermark=.8,new_grace_seconds=40,
    hit_grace_seconds=20,age_scale_seconds=240,half_life_seconds=600,frequency_scale=4,
    ttl_seconds=86400,maintenance_every_seconds=20,batch_size=16,
    tuning_seed=20261113,candidates=candidates,scenarios=scenarios,
    evidence_scope='Synthetic sequential metadata lifecycle replay using production M8 policy functions. No measured HTTP latency, RPC load, semantic accuracy or service CPU.',
    holdout_seed=20261114,holdout_generated=False)
save(OUT/'spec.json',spec)
save(RUN/'search-space.json',dict(coarse_combinations=540,controls=4,delete_ratios=[.05,.1,.2,.3,.4,.5],
    stopping_watermarks=[.4,.5,.6,.65,.7,.75],weight_step=.25,high_watermark=.8,
    protocol_sha256=sha(OUT/'spec.json'),dataset_split_sha256=sha(RUN/'dataset-split.json'),
    code_policy_sha256=sha(RUN.parent/'routecache-final-engineering-20261106/internal/cache/semantic_eviction.go'),
    primary_system_metric='native TTFT P99',correctness='zero wrong reuse and zero NEW reuse',
    selection='Pareto screening, then paired real measurements; retain uncertain candidates',
    system_metric_fields_unknown_during_screen=['TTFT','ITL','RPS','CPU/request','RPC/request','semantic accuracy'],
    independent_validation='held-out intents and independently reset real benchmark batches',
    convergence='joint neighborhood refinement, applicable boundary extension, two rounds without safe improvement beyond frozen noise reference'))
print(json.dumps(dict(coarse_candidates=540,controls=4,scenarios=len(scenarios),events=sum(len(s['events']) for s in scenarios),tuning_intents=len(tuning),heldout_intents=len(holdout),spec_sha256=sha(OUT/'spec.json'))))
