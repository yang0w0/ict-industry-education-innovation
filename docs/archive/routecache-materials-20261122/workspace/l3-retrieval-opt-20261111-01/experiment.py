"""Reproducible calibration runner. Evaluation never writes to the knowledge bank."""
import argparse
import json
import time
from pathlib import Path
import harness as h


def run(case, collection, rows, concurrency=1, diagnostics=False, expected=None, revision=None, executable=None, **options):
    cfg=h.configuration(collection,readonly=True,**options)
    if revision:
        for model in cfg['models']:model['cache_revision']=revision
    before=h.count(collection)
    with h.Gateway(case,cfg,diagnostics=diagnostics,executable=executable) as gateway:
        gateway.wait_index(expected or before)
        started=time.monotonic()
        result=h.evaluate(gateway,rows,concurrency)
        result['elapsed_seconds']=time.monotonic()-started
        result['rps']=len(rows)/result['elapsed_seconds']
        result['collection']=collection
        result['options']=options
        result['bank_count_before']=before
        result['bank_count_after']=h.count(collection)
        result['cache_after']=gateway.stats()
        h.save(gateway.folder/'result.json',result)
        assert before==result['bank_count_after'],'evaluation mutated bank'
        assert result['cache_after']['semantic_l3']['stores']==0,'evaluation wrote profiles'
        assert not any(result['cache_after']['layer_hits'].values()),'evaluation promoted exact cache'
        print(json.dumps(dict(case=case,**result['groups']['ALL']),ensure_ascii=True),flush=True)
        return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['import','preview','quality','pool'])
    parser.add_argument('--collection',required=True)
    parser.add_argument('--corpus',required=True)
    parser.add_argument('--prefix',required=True)
    parser.add_argument('--threshold',type=float,default=.75)
    parser.add_argument('--writer',type=Path)
    args=parser.parse_args();corpus=h.OUT/args.corpus
    if args.mode=='import':
        h.import_native(args.collection,corpus,args.prefix,executable=args.writer);return
    rows=h.lines(corpus/'train-queries.jsonl')+h.lines(corpus/'adversarial-same-numbers.jsonl')
    options={'score.margin':.08,'max_concurrent_queries':16,'acquire_timeout_ms':50}
    result=[]
    if args.mode in ('preview','quality'):
        for threshold in (.92,.86,.80,.75):
            options['score.threshold']=threshold
            item=run(args.prefix+'-t'+str(round(threshold*1000)),args.collection,rows,
                diagnostics=args.mode=='preview',**options)
            result.append(dict(threshold=threshold,**item['groups']['ALL']))
    else:
        options['score.threshold']=args.threshold
        # Same fixed calibration rows; interleaved ordering is deterministic.
        for pool,wait in ((4,2),(8,25),(16,50),(32,100)):
            options.update(max_concurrent_queries=pool,acquire_timeout_ms=wait)
            item=run(args.prefix+'-p'+str(pool),args.collection,rows,concurrency=64,**options)
            result.append(dict(pool=pool,wait_ms=wait,**item['groups']['ALL'],rps=item['rps']))
    h.save(h.OUT/(args.prefix+'-summary.json'),result)


if __name__=='__main__':main()
