"""Requalify large-bank answer quality independently from admission shedding."""
from collections import defaultdict
import json
import harness as h
from experiment import run

rows=h.lines(h.OUT/'corpus-1k/train-queries.jsonl')+h.lines(h.OUT/'corpus-1k/adversarial-same-numbers.jsonl')
strata=defaultdict(list)
for row in rows:strata[(row['family'],row['kind'])].append(row)
screen=[row for key in sorted(strata) for row in strata[key][::10]]
base={'score.threshold':.70,'score.margin':.06,'max_concurrent_queries':16,'acquire_timeout_ms':50}
items=[]
for index,count in enumerate((2,4,8,2)):
    options=dict(base,rerank_candidates=count)
    value=run(f'geometry-v2-rerank{count}-{index+1}','opt_n10000_v3',screen,**options)
    items.append(dict(kind='rerank',options=options,result=value['groups']['ALL']))
safe=[item for item in items if not item['result']['wrong_hits'] and not item['result']['errors']]
if not safe:raise RuntimeError('no safe candidate in large-bank calibration')
best=max(safe,key=lambda item:(item['result']['positive_hit_rate'],-item['result']['positive_l3_ms']['p95']))
full=run('geometry-v2-full-quality','opt_n10000_v3',rows,**best['options'])
value=full['groups']['ALL']
h.save(h.OUT/'geometry-v2-quality.json',dict(selection=best,full=value,all=items,
    binary_sha256=h.sha(h.OUT/'bin/candidate-gateway.exe'),cache=full['cache_after']))
assert not value['wrong_hits'] and not value['errors'],'C1 full quality calibration failed; independent holdout remains closed'
