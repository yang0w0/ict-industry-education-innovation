import json, math, hashlib
from pathlib import Path
from collections import Counter,defaultdict
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'members/D-audit/s11-runs/S11-20261115-01/service_curve'
rr=json.loads((ROOT/'reference/S11-root-review.json').read_text())['RR']
a=json.loads((D/'audit.json').read_text())['records'];by={x['client_RID']:x for x in a}
trace=D/'aiperf/profile_export.jsonl';rows=[json.loads(x) for x in trace.open(encoding='utf-8')]
groups=defaultdict(list);nlow=Counter();br=Counter();bins=defaultdict(Counter);seen=set()
for row in rows:
    t=row['trace_data'];rid=t['request_headers']['X-Request-ID'];x=by[rid]
    assert rid not in seen;seen.add(rid)
    h={k.lower():v for k,v in t['response_headers'].items()}
    assert h['x-request-id']==x['actual_RID'] and h['x-backend-id']==x['backend']
    role=h['x-route-strategy'];groups[role].append(x['ttft_ns']);nlow[role]+=x['ttft_ns']<=rr['p50_ns'];br[(role,x['backend'])]+=1;bins[x['sequence']//128][role]+=1
assert len(seen)==len(a)==len(rows)
def q(v,p):return sorted(v)[math.ceil(len(v)*p)-1]
out={'status':'ACTUAL_SAME_RID_RESPONSE_TRACE_PROVEN','trace_sha256':hashlib.sha256(trace.read_bytes()).hexdigest(),'n':len(rows),'roles':{k:len(v) for k,v in groups.items()},'role_ttft':{k:{'n':len(v),'p50_ms':q(v,.5)/1e6,'p99_ms':q(v,.99)/1e6,'at_or_below_fresh_RR_median':nlow[k]} for k,v in groups.items()},'backend_role':[{'role':k[0],'backend':k[1],'n':v} for k,v in br.items()],'sequence_bins_128':{str(k):dict(v) for k,v in bins.items()},'limits':'ExactallRID traceheaders->rawns/auditorigin. Rolegroupdescriptive, notcausal; loggingOFFhasnoforecast/fallbackreason. FreshS11RRonlycomparator; noS10controlreuse.'}
p=ROOT/'reference/S11-actual-role-root-review.json';p.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:v for k,v in out.items() if k not in ['backend_role','sequence_bins_128']},ensure_ascii=False))
