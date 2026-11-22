"""Summarize metadata-only Pareto candidates and freeze the next local search."""
import hashlib
import itertools
import json
from pathlib import Path
import sys

RUN=Path(__file__).resolve().parent
folder=RUN/(sys.argv[1] if len(sys.argv)>1 else 'search/coarse-02')
spec=json.loads((folder/'spec.json').read_text(encoding='utf-8'))
rows=[json.loads(line) for line in (folder/'trials.jsonl').open(encoding='utf-8')]
assert len(rows)==len(spec['candidates'])
aggregates=[]
for row in rows:
    candidate=row['candidate']
    scenarios=row['scenarios']
    aggregates.append(dict(candidate=candidate,modeled_hits=sum(s['modeled_hits'] for s in scenarios),
        requests=sum(s['requests'] for s in scenarios),modeled_reaccess=sum(s['modeled_reaccess_after_deletion'] for s in scenarios),
        modeled_rejected=sum(s['modeled_write_rejected'] for s in scenarios),modeled_deleted=sum(s['modeled_deleted_groups'] for s in scenarios),
        mean_groups=sum(s['time_weighted_groups'] for s in scenarios)/len(scenarios),
        low_stops=sum(s['low_watermark_stops'] for s in scenarios),quota_stops=sum(s['quota_stops'] for s in scenarios),
        trace_signature=hashlib.sha256(''.join(s['modeled_action_trace_sha256'] for s in scenarios).encode()).hexdigest()))

policies=[row for row in aggregates if not row['candidate']['control'] and row['candidate']['strategy']=='weighted']
groups={}
def gentler(row):
    c=row['candidate']
    return (c['delete_ratio'],-c['low_watermark'],sum(v!=0 for v in c['weights']),row['modeled_deleted'],c['id'])
for row in sorted(policies,key=gentler):
    groups.setdefault(row['trace_signature'],row)
unique=list(groups.values())
def dominates(a,b):
    return (a['modeled_hits']>=b['modeled_hits'] and a['mean_groups']<=b['mean_groups']
            and a['modeled_rejected']<=b['modeled_rejected'] and a['modeled_deleted']<=b['modeled_deleted']
            and (a['modeled_hits']>b['modeled_hits'] or a['mean_groups']<b['mean_groups']
                 or a['modeled_rejected']<b['modeled_rejected'] or a['modeled_deleted']<b['modeled_deleted']))
front=[row for row in unique if not any(dominates(other,row) for other in unique)]
front.sort(key=lambda row:(row['mean_groups'],-row['modeled_hits']))
retention=min(front,key=lambda row:(-row['modeled_hits'],row['modeled_deleted'],gentler(row)))
small=min(front,key=lambda row:(row['mean_groups'],-row['modeled_hits']))
middle=front[len(front)//2]
representatives=[]
for role,row in [('retention',retention),('small-footprint',small),('middle-front',middle)]:
    if all(prior['candidate']['id']!=row['candidate']['id'] for prior in representatives):
        representatives.append(dict(role=role,**row))
for row in front:
    if len(representatives)>=3:break
    if all(prior['candidate']['id']!=row['candidate']['id'] for prior in representatives):representatives.append(dict(role='additional-front',**row))

summary=dict(scope='metadata-only screening; native latency, service CPU, RPC, semantic accuracy remain unmeasured',
    trials=len(rows),weighted_policies=len(policies),distinct_action_traces=len(unique),pareto_trace_groups=len(front),
    representatives=representatives,holdout_outcomes_inspected=False)
for name,value in [('aggregate.json',aggregates),('pareto.json',front),('representatives.json',representatives),('summary.json',summary)]:
    (folder/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')

if len(sys.argv)<=2 or sys.argv[2]!='--no-refine':
    output=RUN/(sys.argv[2] if len(sys.argv)>2 else 'search/refine-01')
    output.mkdir(exist_ok=False)
    points=set()
    for row in representatives:
        c=row['candidate'];d=c['delete_ratio'];l=c['low_watermark'];weights=c['weights']
        ds={round(d+delta,6) for delta in [-.05,-.025,0,.025,.05]}
        ls={round(l+delta,6) for delta in [-.05,-.025,0,.025,.05]}
        if d<=.05:ds.update([.01,.025])
        if d>=.5:ds.update([.6,.75,1])
        if l<=.4:ls.update([.2,.3,.35])
        if l>=.75:ls.update([.775,.79])
        ws={tuple(weights)}
        for a,f,n in itertools.product(range(11),repeat=3):
            if a+f+n==10:
                proposed=(a/10,f/10,n/10)
                if sum(abs(x-y) for x,y in zip(proposed,weights))<=.500001:ws.add(proposed)
        points.update((d0,l0,*w) for d0,l0,w in itertools.product(ds,ls,ws) if 0<d0<=1 and 0<l0<spec['high_watermark'])
    refined=[]
    for i,(d,l,a,f,n) in enumerate(sorted(points)):
        refined.append(dict(id=f'refine-{i:04d}',delete_ratio=d,low_watermark=l,weights=[a,f,n],strategy='weighted',control=''))
    refined.extend(c for c in spec['candidates'] if c['control'] or c['strategy']=='idle_ratio')
    spec['candidates']=refined
    spec['parent_screen']=str(folder.relative_to(RUN))
    spec['phase']='joint-neighborhood-refine-01'
    (output/'spec.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2),encoding='utf-8')
    summary['next_candidates']=len(refined)
    summary['next_phase']=str(output.relative_to(RUN))
print(json.dumps(summary,ensure_ascii=True),flush=True)
