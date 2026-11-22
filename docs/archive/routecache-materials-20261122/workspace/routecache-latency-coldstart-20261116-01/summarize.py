import json, math, collections, hashlib
from pathlib import Path
R=Path(__file__).resolve().parent
records=[]
for p in sorted(R.glob('C*/results.json')):
 d=json.loads(p.read_text(encoding='utf-8')); a=p.parent; m=json.loads((a/'manifest.json').read_text(encoding='utf-8')); c=json.loads((a/'closed.json').read_text(encoding='utf-8'))
 records.append(dict(arm=a.name,requests=d['requests'],ttft_p50=d['raw_wire_ttft_ms']['p50'],ttft_p95=d['raw_wire_ttft_ms']['p95'],ttft_p99=d['raw_wire_ttft_ms']['p99'],tpot_mean=d['all']['tpot_ms']['mean'],tpot_p99=d['all']['tpot_ms']['p99'],rps=d['native_request_rps'],correct_hits=d['correct_hits'],hit_rate=d['correct_hit_rate'],repeat_hit_rate=d['correct_repeat_hit_rate'],errors=d['errors'],audit=d['audit'],policy=d['policy_observation'],smoke_pass=d['smoke_pass'],binary=m['gateway_sha256'],fixture=m['fixture_sha256'],closed=c))
lookup={x['arm']:x for x in records}
comparisons=[]
for candidate,reference in [('C256F-v2','C256Q-v2'),('C256F-v2','C256C-v2'),('C256E-v2','C256Q-v2'),('C64F-v2','C64C-v2'),('C64F-v3','C64C-v2'),('C256F-v3','C256C-v2'),('C256F-v3','C256Q-v2'),('C256F-v4','C256C-v2'),('C256F-v4','C256Q-v2'),('C64F-v4','C64C-v4'),('C256F-v4-repeat','C256Q-v2'),('C256F-v4-repeat','C256C-v2'),('C256F-v6','C256Q-v2'),('C256F-v6-repeat','C256Q-v2'),('C64F-v6','C64C-v4')]:
 if candidate not in lookup or reference not in lookup: continue
 c,b=lookup[candidate],lookup[reference]
 comparisons.append(dict(candidate=candidate,reference=reference,ttft_p99_reduction_pct=100*(1-c['ttft_p99']/b['ttft_p99']),tpot_mean_reduction_pct=100*(1-c['tpot_mean']/b['tpot_mean']),tpot_p99_reduction_pct=100*(1-c['tpot_p99']/b['tpot_p99']),rps_increase_pct=100*(c['rps']/b['rps']-1)))
result=dict(scope='native AIPerf 60-second fixed-truth Mock screens; no direct baseline rerun or formal acceptance',records=records,comparisons=comparisons,requests=sum(x['requests'] for x in records),source_identity_consistent=all(len({x['binary'] for x in records if x['arm'].endswith(rev)})<=1 for rev in ['-v2','-v3','-v4','-v5','-v6']),quality_pass=all(x['smoke_pass'] and x['errors']==0 and x['audit']['truth_wrong_reuse']==0 and x['audit']['new_reused']==0 for x in records),resources_closed=all(x['closed']['complete'] and not x['closed']['remaining_owned_processes'] and x['closed']['global_lease_released'] for x in records))
(R/'comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for x in records:
 print(x['arm'],x['requests'],'TTFT',round(x['ttft_p50'],2),round(x['ttft_p95'],2),round(x['ttft_p99'],2),'TPOT',round(x['tpot_mean'],2),round(x['tpot_p99'],2),'RPS',round(x['rps'],2),'HIT',round(x['hit_rate']*100,2))
print(json.dumps(comparisons,indent=2));print('TOTAL',result['requests'],'QUALITY',result['quality_pass'],'CLOSED',result['resources_closed'],'IDENTITY',result['source_identity_consistent'])
