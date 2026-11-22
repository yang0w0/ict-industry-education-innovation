"""Offline reconstruction from closed arm packets and same-attempt physical logs."""
import json
from pathlib import Path
import controller as c
arms=[]
for name in ('A1','B1','B2','A2'):
    a=c.R/name
    if not (a/'execution.json').exists():continue
    if c.h.read(a/'execution.json')['status']!='COMPLETE':continue
    arms.append(c.summarize(a))
pairs=[]
byname={a['arm']:a for a in arms}
if 'A1' in byname and 'B1' in byname:pairs.append(c.pair(byname['A1'],byname['B1'],'A1_then_B1'))
if 'A2' in byname and 'B2' in byname:pairs.append(c.pair(byname['A2'],byname['B2'],'B2_then_A2'))
result=dict(status='OFFLINE_RECOMPUTED',completed_arms=list(byname),arms=arms,pairs=pairs,source='original raw/G.jsonl timestamps plus closed same-arm Mock/gateway logs; primes excluded')
c.save('recomputed.json',result)
print(json.dumps(dict(completed=result['completed_arms'],pairs=pairs),ensure_ascii=False))
