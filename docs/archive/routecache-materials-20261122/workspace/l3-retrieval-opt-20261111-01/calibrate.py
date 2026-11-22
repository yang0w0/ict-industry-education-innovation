"""Quality-first, calibration-only parameter selection; no heldout reads."""
import argparse
from collections import defaultdict
import json
import harness as h
from experiment import run

parser=argparse.ArgumentParser();parser.add_argument('--collection',default='opt_n1000_v3')
parser.add_argument('--prefix',required=True);parser.add_argument('--stage',choices=['quality','latency'],required=True)
parser.add_argument('--quality-selection',type=h.Path)
args=parser.parse_args()
rows=h.lines(h.OUT/'corpus-1k/train-queries.jsonl')+h.lines(h.OUT/'corpus-1k/adversarial-same-numbers.jsonl')
common={'max_concurrent_queries':16,'acquire_timeout_ms':50,'score.margin':.08}
items=[]
if args.stage=='quality':
    for margin in (.08,.06):
        for threshold in (.92,.86,.80,.75):
            options=dict(common,**{'score.margin':margin,'score.threshold':threshold})
            result=run(f'{args.prefix}-m{round(margin*1000)}-t{round(threshold*1000)}',args.collection,rows,**options)
            items.append(dict(options=options,result=result['groups']['ALL'],rps=result['rps']))
    eligible=[x for x in items if x['result']['wrong_hits']==0 and x['result']['errors']==0]
    if not eligible:raise RuntimeError('no safe calibration candidate')
    # First meet 90% if possible, then retain the strictest measured threshold/margin.
    target=[x for x in eligible if x['result']['positive_hit_rate']>=.90]
    if target:best=max(target,key=lambda x:(x['options']['score.threshold'],x['options']['score.margin']))
    else:best=max(eligible,key=lambda x:(x['result']['positive_hit_rate'],x['options']['score.threshold'],x['options']['score.margin']))
    h.save(h.OUT/(args.prefix+'-quality-selection.json'),dict(selection=best,target_reached=bool(target),all=items,
        note='Only calibration outcomes used; scope tests and independent large holdout still required.'))
else:
    extended=h.OUT/(args.prefix+'-extended-quality-selection.json')
    quality_path=args.quality_selection or (extended if extended.exists() else h.OUT/(args.prefix+'-quality-selection.json'))
    selection=json.loads(quality_path.read_text(encoding='utf-8'))['selection']
    common=selection['options']
    # Rerank count is varied alone, before admission tuning.
    strata=defaultdict(list)
    for row in rows:strata[(row['family'],row['kind'])].append(row)
    screen=[row for key in sorted(strata) for row in strata[key][::10]]
    assert len(screen)==260
    for index,rerank in enumerate((2,4,8,2)):
        options=dict(common,rerank_candidates=rerank)
        result=run(f'{args.prefix}-rerank{rerank}-screen{index+1}',args.collection,screen,**options)
        items.append(dict(kind='rerank',options=options,result=result['groups']['ALL'],rps=result['rps']))
    safe=[x for x in items if not x['result']['wrong_hits'] and not x['result']['errors']]
    best=max(safe,key=lambda x:(x['result']['positive_hit_rate'],-x['result']['positive_l3_ms']['p95']))
    common=best['options']
    for pool,wait in ((4,2),(8,25),(16,50),(32,100)):
        options=dict(common,max_concurrent_queries=pool,acquire_timeout_ms=wait)
        result=run(f'{args.prefix}-pool{pool}',args.collection,rows,concurrency=64,**options)
        items.append(dict(kind='pool',options=options,result=result['groups']['ALL'],rps=result['rps'],
            admission_skips=result['cache_after']['semantic_l3']['skips']))
    h.save(h.OUT/(args.prefix+'-latency-matrix.json'),items)
