"""Compare 4/8 CPU reranker threads on exposed inputs, before gateway calibration."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import threading
import time
import httpx
import harness as h

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--threads',type=int,choices=[4,8],required=True)
    parser.add_argument('--output',required=True);parser.add_argument('--run',action='store_true');args=parser.parse_args()
    folder=(h.OUT/args.output).resolve();assert folder.is_relative_to(h.OUT) and folder!=h.OUT
    positives=defaultdict(list)
    for row in h.lines(h.OUT/'fresh-v4/heldout-queries.jsonl'):
        if row.get('expected_l3_hit'):positives[row['family']].append(row)
    anchors=defaultdict(list)
    for row in h.lines(h.OUT/'fresh-v4/anchors.jsonl'):anchors[row['intent_id']].append(row)
    pairs=[]
    for family in sorted(positives):
        seen=set()
        for row in positives[family]:
            if row['intent_id'] in seen:continue
            seen.add(row['intent_id']);docs=anchors[row['intent_id']][:2];assert len(docs)==2
            pairs.append(dict(record_id=row['record_id'],family=family,query=row['prompt'],documents=[x['prompt'] for x in docs]))
            if len(seen)==5:break
    assert len(pairs)==50
    if not args.run:
        print(json.dumps(dict(state='PREPARED_ONLY',exposed_pairs=50,threads=args.threads,network_requests=0)));return
    dependency=json.loads((h.OUT/'epoch-v5/dependencies-current.json').read_text(encoding='utf-8'))
    assert dependency['rerank_threads']==args.threads and dependency['all_gpu_layers']==0
    folder.mkdir(parents=True,exist_ok=False)
    h.save(folder/'protocol.json',dict(threads=args.threads,dependencies=dependency,concurrency=[1,16],rounds=2,
        pairs_sha256=hashlib.sha256(json.dumps(pairs,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
        source='Exposed V4 queries and corresponding stored training Questions; never future heldout.',
        timing='Client monotonic HTTP completion; warmup excluded and separately stored; scores not calibrated probabilities.'))
    model=h.configuration('opt_n11000_v4_hnsw32')['cache']['l3']['reranker']['model']
    client=httpx.Client(trust_env=False,timeout=15,limits=httpx.Limits(max_connections=20,max_keepalive_connections=20))
    lock=threading.Lock();active=0;peak=0
    def one(item):
        nonlocal active,peak
        index,row=item
        with lock:active+=1;peak=max(peak,active)
        start=time.perf_counter_ns()
        try:
            response=client.post('http://127.0.0.1:28182/rerank',json=dict(model=model,query=row['query'],documents=row['documents'],texts=row['documents']))
            elapsed=(time.perf_counter_ns()-start)/1e6
        finally:
            with lock:active-=1
        record=dict(index=index,record_id=row['record_id'],http_status=response.status_code,milliseconds=elapsed,body=response.text)
        if response.status_code==200:
            try:
                body=response.json();results=body if isinstance(body,list) else body.get('results',body.get('data',[]))
                record['scores']={str(x.get('index',i)):x.get('relevance_score',x.get('score')) for i,x in enumerate(results)}
                record['valid']=set(record['scores'])=={'0','1'} and all(type(x) in (float,int) and math.isfinite(x) for x in record['scores'].values())
            except (ValueError,TypeError,AttributeError):record.update(valid=False,parse_error='invalid_score_response')
        else:record['valid']=False
        return record
    try:
        warmup=[one((index,row)) for index,row in enumerate(pairs[:5])]
        h.save(folder/'warmup.json',warmup);assert all(x['valid'] for x in warmup)
        phases=[]
        for concurrency in (1,16):
            for repeat in range(2):
                active=0;peak=0;began=time.perf_counter_ns()
                with ThreadPoolExecutor(max_workers=concurrency) as pool:records=list(pool.map(one,enumerate(pairs)))
                seconds=(time.perf_counter_ns()-began)/1e9
                value=dict(concurrency=concurrency,repeat=repeat+1,requests=len(records),seconds=seconds,rps=len(records)/seconds,
                    peak=peak,latency_ms=h.stats([x['milliseconds'] for x in records]),records=records)
                h.save(folder/f'c{concurrency}-r{repeat+1}.json',value);phases.append(value)
                assert all(x['valid'] for x in records) and peak<=concurrency
        h.save(folder/'summary.json',dict(threads=args.threads,phases=[{k:v for k,v in p.items() if k!='records'} for p in phases],
            all_requests_valid=True,pair_count=50,dependency_manifest=dependency))
    finally:client.close()

if __name__=='__main__':main()
