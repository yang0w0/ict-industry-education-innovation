"""Warm a ready reranker before admitting gateway traffic; never writes cache entries."""
import argparse
import concurrent.futures
import hashlib
import http.client
import json
import math
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit

def warm(base_url, model, receipt):
    target=urlsplit(base_url)
    assert target.scheme in ('http','https') and target.hostname and not target.query and not target.fragment
    assert target.username is None and target.password is None
    receipt=Path(receipt)
    assert not receipt.exists(),'Startup receipt already exists'
    plan=[1,4,16,32,32]
    started=time.perf_counter()
    rounds=[]
    for round_index,concurrency in enumerate(plan):
        barrier=threading.Barrier(concurrency)
        def request(i):
            # Fixed, non-workload calibration text; no benchmark queries or answers.
            query='服务启动校准：请比较以下说明的主题。'+'校准文本。'*(1+i%8)
            documents=['第一段说明仅用于模型启动校准。'+'独立样例。'*(i%3),
                       '第二段材料用于检查服务就绪。'+'批量计算。'*((i+1)%3)]
            payload=dict(model=model,query=query,documents=documents,texts=documents)
            body=json.dumps(payload,ensure_ascii=False).encode()
            cls=http.client.HTTPSConnection if target.scheme=='https' else http.client.HTTPConnection
            conn=cls(target.hostname,target.port,timeout=20)
            barrier.wait(timeout=10)
            begin=time.perf_counter()
            try:
                conn.request('POST',target.path.rstrip('/')+'/rerank',body,{'Content-Type':'application/json'})
                response=conn.getresponse();raw=response.read()
                assert response.status==200,(response.status,raw[:200])
                result=json.loads(raw)
                scores=result if isinstance(result,list) else result.get('results',result.get('data',[]))
                field='relevance_score' if isinstance(result,dict) and 'results' in result else 'score'
                assert len(scores)==2 and {s['index'] for s in scores}=={0,1},result
                assert all(math.isfinite(s[field]) for s in scores),result
                return dict(index=i,ms=(time.perf_counter()-begin)*1000,payload_sha256=hashlib.sha256(body).hexdigest(),scores=scores)
            finally:conn.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
            rows=list(pool.map(request,range(concurrency)))
        rounds.append(dict(index=round_index,concurrency=concurrency,rows=rows))
    result=dict(ready=True,url=base_url,model=model,plan=plan,requests=sum(plan),
                elapsed_seconds=time.perf_counter()-started,rounds=rounds,cache_writes=0)
    with receipt.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url',default='http://127.0.0.1:19482')
    parser.add_argument('--model',default='BAAI/bge-reranker-base')
    parser.add_argument('--receipt',required=True)
    args=parser.parse_args()
    result=warm(args.base_url,args.model,args.receipt)
    print(json.dumps({k:v for k,v in result.items() if k!='rounds'}))
