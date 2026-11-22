"""Same-request slowest1% attribution using existing native and stage evidence."""
from collections import Counter,defaultdict
import csv
import gzip
import json
import math
from pathlib import Path
import shutil
import sys

HERE=Path(__file__).resolve().parent;BASE=HERE.parent
sys.path[:0]=[str(HERE),str(BASE)]
from report import read,module
from helpers import save,sha

summaries=[];evidence=[];sources={}
if (HERE/'tail-evidence.json').exists():
    for name in ('tail-evidence.json','tail-requests.csv'):
        previous=HERE/(name+'.initial')
        assert not previous.exists()
        shutil.copyfile(HERE/name,previous)
for index in (1,2,3,4):
    request_path=HERE/f'arm-{index:02d}/requests.csv'
    stage_path=HERE/f'arm-{index:02d}/stage-requests.csv.gz'
    cost_path=BASE/f'h64/a{index:02d}/batches/c064-gateway/backend-cost-verification.json.gz'
    for path in (request_path,stage_path,cost_path):sources[str(path)]=sha(path)
    with request_path.open(encoding='utf-8-sig',newline='') as f:requests=list(csv.DictReader(f))
    selected=sorted(requests,key=lambda r:float(r['ttft_ms']),reverse=True)[:math.ceil(len(requests)*.01)]
    chosen={r['response_request_id'] for r in selected};dispatch=defaultdict(list)
    with gzip.open(stage_path,'rt',encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['request_id'] in chosen and 'handler_to_dispatch' in r['stage']:dispatch[r['request_id']].append(float(r['ms']))
    gateway_log=BASE/f'h64/a{index:02d}/batches/c064-gateway/native/gateway.stdout.log.gz'
    sources[str(gateway_log)]=sha(gateway_log)
    for line in gzip.open(gateway_log,'rt',encoding='utf-8'):
        try:record=json.loads(line)
        except json.JSONDecodeError:continue
        rid=record.get('request_id')
        if record.get('msg')!='request' or rid not in chosen:continue
        attempts=(record.get('gateway_observation') or {}).get('attempts') or []
        if len(attempts)==1:
            measured=(attempts[0].get('adapter_dispatch') or {}).get('elapsed_ns')
            if type(measured) is int and measured>=0 and not dispatch[rid]:dispatch[rid].append(measured/1e6)
    physical={r['request_id']:r for r in read(cost_path)['requests']}
    rows=[]
    for request in selected:
        rid=request['response_request_id'];raw=physical[rid]['raw_stage_records']
        assert len(raw)<=1 and len(dispatch[rid])<=1
        stage=raw[0] if raw else {};first=stage.get('first_content_elapsed_ms');prefill_end=stage.get('prefill_end_elapsed_ms')
        row={'arm':index,'request_id':rid,'cohort':request['cohort'],'cache_path':request['path'],
             'backend_id':stage.get('backend_id'),'client_TTFT_ms':float(request['ttft_ms']),
             'gateway_pre_dispatch_ms':dispatch[rid][0] if dispatch[rid] else None,
             'backend_queue_ms':stage.get('queue_wall_ms'),'backend_prefill_ms':stage.get('prefill_wall_ms'),
             'post_prefill_to_first_content_ms':first-prefill_end if isinstance(first,(int,float)) and isinstance(prefill_end,(int,float)) else None}
        rows.append(row);evidence.append(row)
    summaries.append({'arm':index,'tail_count':len(rows),'native_requests':len(requests),
        'cohorts':dict(Counter(r['cohort'] for r in rows)),'cache_paths':dict(Counter(r['cache_path'] for r in rows)),
        'backends':dict(Counter(str(r['backend_id']) for r in rows)),
        'phases':{key:module.distribution([r[key] for r in rows if r[key] is not None]) for key in
                  ('client_TTFT_ms','gateway_pre_dispatch_ms','backend_queue_ms','backend_prefill_ms','post_prefill_to_first_content_ms')}})
module.write_csv(HERE/'tail-requests.csv',evidence)
save(HERE/'tail-evidence.json',{'source_sha256':sources,'summaries':summaries,
    'selection':'Each arm top ceil(N*0.01) by actual per-request TTFT; no trimming or cross-arm count alignment',
    'clocks':'Each gateway span uses gateway monotonic clock; backend spans use same-request Mock monotonic clock. Cross-clock subtraction is not performed.',
    'unknown':'No precise per-request entry occupancy exported; missing dispatch/stage stays null. Stage percentiles not added.'})
print(json.dumps([{'arm':r['arm'],'tail_n':r['tail_count'],'nodes':r['backends'],'paths':r['cache_paths']} for r in summaries]))
