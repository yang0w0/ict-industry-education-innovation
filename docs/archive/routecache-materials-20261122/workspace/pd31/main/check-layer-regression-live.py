"""Extract the actual formerly wrong request after a full independent pass."""
import argparse,base64,gzip,hashlib,json
from pathlib import Path
B=Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser();ap.add_argument('--batch',type=Path,required=True);ap.add_argument('--summary',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
s=json.loads(a.summary.read_bytes());assert s['passed'] and not s['errors']
p=json.loads((a.batch/'frozen-plan.json').read_bytes())
phase=next(x for x in p['phases'] if x['name']=='formal')
trace=next(json.loads(line) for line in Path(phase['trace_path']).read_bytes().splitlines() if json.loads(line)['i']==12931)
assert trace['intent_id']=='S1'
found=[]
with gzip.open(a.batch/'formal/responses.jsonl.gz','rb') as f:
    for line in f:
        r=json.loads(line)
        if r['trace_index']==12931:found.append(r)
assert len(found)==1
r=found[0];request=json.loads(base64.b64decode(r['request_body_base64'],validate=True))
assert request['messages']==[dict(role='user',content=trace['prompt'])]
headers={k.lower():v for k,v in r['response_headers_redacted'].items()}
def single(k):
    v=headers.get(k)
    if isinstance(v,list):assert len(v)==1;return v[0]
    return v
status,layer=single('x-cache-status'),single('x-cache-layer')
assert status=='MISS' and not layer or status=='HIT' and layer=='L3'
out=dict(schema='pd31_actual_layer_regression_request_v1',run_id=p['run_id'],global_i=12931,intent_id='S1',
    frozen_prompt=trace['prompt'],actual_cache_status=status,actual_cache_layer=layer,
    prior_bad_S4_value_reused=False,complete_independent_raw_native_physical_passed=True,
    proof='MISS is independently validated generation; any L3 HIT has the S1 origin required by the already-complete independent native proof.',
    response_entity_sha256=r['response_entity_sha256'],request_body_sha256=r['request_body_sha256'],
    independent_summary_path=str(a.summary),independent_summary_sha256=hashlib.sha256(a.summary.read_bytes()).hexdigest(),
    no_new_business_request=True)
with a.out.open('x',encoding='utf-8') as f:json.dump(out,f,ensure_ascii=False,indent=2)
print(json.dumps(dict(run_id=p['run_id'],trace_index=12931,status=status,layer=layer,independent_full_pass=True)))
