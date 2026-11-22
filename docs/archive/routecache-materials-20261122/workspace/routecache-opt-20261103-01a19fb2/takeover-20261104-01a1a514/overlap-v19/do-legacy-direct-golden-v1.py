"""One legacy closed-D artifact compatibility read; never new-candidate cost/performance evidence."""
from pathlib import Path
from collections import defaultdict
import gzip,hashlib,json,re
import overlap_do_cost_v1 as cost
from matrix_timed_verify_v2 import rows

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
batch=BASE/'matrix-w8-001/batches/c064-direct'
cost.prior.strict.require_closed(batch)
sources={}
def bind(p):
 p=Path(p);sources[str(p)]=cost.prior.sha(p);return p
def read(p):
 p=bind(cost.prior.strict.choose_file(p));opener=gzip.open if cost.prior.strict.gzip_encoded(p) else open
 with opener(p,'rt',encoding='utf-8') as f:return json.load(f)
native={}
for row in rows(bind(cost.prior.strict.choose_file(batch/'artifacts/profile_export.jsonl'))):
 h={str(k).lower():str(v) for k,v in row['trace_data']['request_headers'].items()};rid=h.get('x-request-id')
 if not rid or rid!=row['metadata']['x_request_id'] or rid in native:raise ValueError('Legacy actual native sent-ID conflict')
 native[rid]=row['metrics']['usage_completion_tokens']['value']
prime_result=read(batch/'native/prime/result.json');prime=[]
for p in sorted((batch/'native/prime').glob('source-??.json')):
 v=read(p);body=bind(cost.prior.strict.choose_file(p.with_name(p.stem+'-response.sse')));opener=gzip.open if cost.prior.strict.gzip_encoded(body) else open
 with opener(body,'rb') as f:raw=f.read(8*1024**2+1)
 if v.get('status')!=200 or v.get('sse_done') is not True or hashlib.sha256(raw).hexdigest()!=v['response_sha256']:raise ValueError('Legacy original prime bytes/HTTP mismatch')
 prime.append(cost.prior.prime_completion_units(raw))
if prime_result.get('source_requests')!=len(prime) or len(prime)!=4:raise ValueError('Legacy actual initialized prime population')
stages=defaultdict(list);p=bind(cost.prior.strict.choose_file(batch/'native/mock.stderr.log'));opener=gzip.open if cost.prior.strict.gzip_encoded(p) else open
with opener(p,'rt',encoding='utf-8') as f:
 for line in f:
  line=re.sub(r'^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2} ','',line,count=1)
  if not line.lstrip().startswith('{'):continue
  r=json.loads(line)
  if isinstance(r,dict) and r.get('event')=='mock_request_stages':stages[r.get('request_id')].append(r)
before=read(batch/'native-snapshots/before/mock-status.txt');after=read(batch/'native-snapshots/after/mock-status.txt')
# The old capture has no new bounded-quiescence receipt. Exercise that missing gate honestly.
value=cost.analyze_direct(native,prime,stages,before,after,False)
compatible=value['issues']==['real_Mock_quiescence_missing_before_stop']
receipt={'schema':'legacy_direct_artifact_hybrid_population_compatibility_v1','population_compatibility_passed':compatible,
 'new_candidate_measurement':False,'new_cost_qualification':False,'performance_valid':False,'formal_pairs_added':0,
 'actual_native_requests':len(native),'actual_prime_requests':len(prime),'actual_anonymous_stage_count':len(stages[None]),
 'analysis_with_unverified_new_quiescence':value,'source_sha256':sources,
 'boundary':'Original closed legacy artifacts establish parser/count/unit/ID compatibility only. New bounded quiescence was not captured; new complete-cost acceptance remains false. No historic performance is reused.'}
for p,h in sources.items():
 if cost.prior.sha(p)!=h:raise ValueError('Legacy source changed during read')
out=HERE/'DO-LEGACY-DIRECT-GOLDEN-v1.json'
with out.open('x',encoding='utf-8') as f:json.dump(receipt,f,indent=2)
print(json.dumps({'population_compatibility_passed':compatible,'native':len(native),'primes':len(prime),'anonymous':len(stages[None]),'new_cost_qualification':False,'report':str(out)}))
raise SystemExit(not compatible)
