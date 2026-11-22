"""Freeze finer joint neighborhoods and legal-edge extensions, tuning only."""
import itertools
import json
from pathlib import Path
import sys

root=Path(__file__).resolve().parent
parent=root/sys.argv[1]
output=root/sys.argv[2]
output.mkdir(exist_ok=False)
spec=json.loads((parent/'spec.json').read_text(encoding='utf-8'))
representatives=json.loads((parent/'representatives.json').read_text(encoding='utf-8'))
points=set()
for row in representatives:
    c=row['candidate'];d=c['delete_ratio'];l=c['low_watermark'];w=c['weights']
    ds={round(d+delta,6) for delta in [-.05,-.01,0,.01,.05]}
    ls={round(l+delta,6) for delta in [-.05,-.01,0,.01,.05]}
    if d<=.05:ds.update([.005,.01,.025])
    if d>=.95:ds.update([.9,.975,1])
    if l>=.75:ls.update([.775,.79,.795,.799])
    if l<=.25:ls.update([.05,.1,.15])
    ws={tuple(w)}
    for a,f,n in itertools.product(range(21),repeat=3):
        if a+f+n==20:
            proposed=(a/20,f/20,n/20)
            if sum(abs(x-y) for x,y in zip(proposed,w))<=.300001:ws.add(proposed)
    points.update((d0,l0,*w0) for d0,l0,w0 in itertools.product(ds,ls,ws) if 0<d0<=1 and 0<l0<spec['high_watermark'])
spec['candidates']=[dict(id=f'fine-{i:04d}',delete_ratio=d,low_watermark=l,weights=[a,f,n],strategy='weighted',control='')
                    for i,(d,l,a,f,n) in enumerate(sorted(points))]
spec['candidates'].extend(c for c in json.loads((parent/'spec.json').read_text(encoding='utf-8'))['candidates'] if c['control'] or c['strategy']=='idle_ratio')
spec.update(phase=output.name,parent_screen=str(parent.relative_to(root)),weight_step=.05,
    boundary_checks='D down to .005 and up to legal 1; L down to .05 and up to .799 below fixed H=.8; projection onto nonnegative weight simplex')
with (output/'spec.json').open('x',encoding='utf-8') as stream:json.dump(spec,stream,indent=2,ensure_ascii=False)
print(json.dumps(dict(candidates=len(spec['candidates']),phase=output.name)))
