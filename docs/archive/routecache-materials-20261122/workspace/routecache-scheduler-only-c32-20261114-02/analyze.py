import collections,hashlib,json,statistics
from pathlib import Path
R=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8-sig'))
def metric(values):
 v=sorted(values)
 def q(t):
  f=(len(v)-1)*t;i=int(f);return v[i]+(v[min(i+1,len(v)-1)]-v[i])*(f-i)
 return dict(n=len(v),mean=statistics.mean(v),p50=q(.5),p95=q(.95),p99=q(.99),max=v[-1])
def summary(arms):
 rows=[];seconds=0;origins=collections.Counter()
 for arm in arms:
  side='D' if arm.startswith('D') else 'G';p=R/'runs'/arm/side
  a=read(p/'audit.json');assert a['status']=='PASS_CACHE_BYPASSED_SINGLE_ORIGIN_PER_REQUEST'
  rs=read(p/'joined.json');rows.extend(rs);seconds+=a['receive_seconds'];origins.update(a['origin_replicas'])
 return dict(arms=arms,n=len(rows),TTFT_ms=metric(v['TTFT_ms'] for v in rows),TPOT_ms=metric(v['TPOT_ms'] for v in rows),RPS=len(rows)/seconds,receive_seconds=seconds,origins=dict(origins))
def compare(a,b):
 return dict(TTFT_mean_reduction_pct=(1-b['TTFT_ms']['mean']/a['TTFT_ms']['mean'])*100,TTFT_P99_reduction_pct=(1-b['TTFT_ms']['p99']/a['TTFT_ms']['p99'])*100,TPOT_mean_reduction_pct=(1-b['TPOT_ms']['mean']/a['TPOT_ms']['mean'])*100,RPS_gain_pct=(b['RPS']/a['RPS']-1)*100)
result=read(R/'result.json');assert result['status']=='PASS_SCHEDULER_ONLY_C32_DIAGNOSIS' and result['all_ports_free'] and result['monitors_joined']
groups={'D':summary(['D0','D1']),'R':summary(['R1','R2']),'S':summary(['S1','S2'])}
out=dict(status='PASS_OFFLINE_SCHEDULER_ONLY_ANALYSIS',groups=groups,scheduler_vs_round_robin=compare(groups['R'],groups['S']),scheduler_vs_direct=compare(groups['D'],groups['S']),pairs=[dict(baseline=a,candidate=b,comparison=compare(summary([a]),summary([b]))) for a,b in [('R1','S1'),('R2','S2'),('D0','S1'),('D1','S2')]],limitations=['estimated sharedGPU Mock; no real weights/GPU calibration','C32 closed-loop fixed ordered workload/128 output units; 60s dispatch per arm; startup retained; four identical neutral primes excluded per arm','n2 per variant; aggregate quantiles pooled from raw samples, not averaged per-arm quantiles; RPS=sum(n)/sum(receive windows)','R-vs-S isolates configured scheduler stack including collection/guards/queue; prefix and all response caching absent','direct has no gateway and uses fixed physical endpoint round-robin; same aliases/config in both gateway variants','no formal score or causal extrapolation to other loads/concurrency'])
(R/'analysis.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
manifest={str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [R/n for n in ['request.json','prepared.json','config.json','result.json','analysis.json','run.py','analyze.py','source-gates.json','configuration-repair.json','offline-validation.json','lease-granted.json','preflight/result.json']]}
for arm in result['request']['order']:
 side='D' if arm.startswith('D') else 'G';p=R/'runs'/arm/side
 for n in ['audit.json','joined.json','summary.json','raw/requests.jsonl','raw/primes.json','cleanup.json','shared-closure.json','iterations.jsonl','G0.json','processes.json','backend-initial.json','backend-final.json']+(['cache-before.json','cache-after.json','debug-instances.json','routing-audit.json','closures.json','logs/gateway.log'] if side=='G' else []):
  f=p/n;manifest[str(f.relative_to(R))]=hashlib.sha256(f.read_bytes()).hexdigest()
(R/'evidence-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in out.items() if k!='limitations'},ensure_ascii=False,indent=2))
