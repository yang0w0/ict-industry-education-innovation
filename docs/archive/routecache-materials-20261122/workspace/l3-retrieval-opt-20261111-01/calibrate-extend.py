"""Pre-registered final threshold extension, before independent holdout."""
import json
import harness as h
from experiment import run

prefix='calibration-v4';path=h.OUT/(prefix+'-quality-selection.json')
original=json.loads(path.read_text(encoding='utf-8'));items=original['all']
rows=h.lines(h.OUT/'corpus-1k/train-queries.jsonl')+h.lines(h.OUT/'corpus-1k/adversarial-same-numbers.jsonl')
for threshold in (.70,.65):
    options={'max_concurrent_queries':16,'acquire_timeout_ms':50,'score.margin':.06,'score.threshold':threshold}
    result=run(f'{prefix}-m60-t{round(threshold*1000)}','opt_n1000_v3',rows,**options)
    items.append(dict(options=options,result=result['groups']['ALL'],rps=result['rps']))
eligible=[x for x in items if not x['result']['wrong_hits'] and not x['result']['errors']]
target=[x for x in eligible if x['result']['positive_hit_rate']>=.90]
best=max(target,key=lambda x:(x['options']['score.threshold'],x['options']['score.margin'])) if target else max(eligible,key=lambda x:(x['result']['positive_hit_rate'],x['options']['score.threshold'],x['options']['score.margin']))
h.save(h.OUT/(prefix+'-extended-quality-selection.json'),dict(selection=best,target_reached=bool(target),all=items,
    note='Final calibration extension completed before any large holdout outcome; production defaults unchanged.'))
