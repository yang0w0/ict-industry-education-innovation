"""Window-level inference; exact rational NR pooling; never average P99s as pooled."""
import collections,csv,json,math
from fractions import Fraction
from pathlib import Path
from prepare import R,read,save

def nr(values,q):
    a=sorted(values)
    if not a:return None
    p=Fraction(str(q));rank=(len(a)*p.numerator+p.denominator-1)//p.denominator
    return a[rank-1]
def mean(a):return sum(a)/len(a) if a else None
def summarize(a):
    if not a:return dict(n=0,mean=None,p55=None,p95=None,p99=None)
    return dict(n=len(a),mean=mean(a),p55=nr(a,.55),p95=nr(a,.95),p99=nr(a,.99))
def values(a):
    return dict(ttft_p99=a['raw_wire_ttft_ms']['p99'],ttft_p95=a['raw_wire_ttft_ms']['p95'],ttft_p55=a['raw_wire_ttft_ms']['p55'],
        tpot_all=a['all']['tpot_ms']['mean'],tpot_origin=a['origin']['tpot_ms']['mean'],rps=a['native_request_rps'])
def paired(a,b,key):
    direction=1 if key=='rps' else -1
    gains=[direction*(y-x)/x*100 for x,y in zip(a,b)]
    delta=[direction*(y-x) for x,y in zip(a,b)]
    avg=mean(gains);std=(sum((g-avg)**2 for g in gains)/3)**.5;half=3.182446305284263*std/2
    interval=[avg-half,avg+half]
    status='STABLE_GAIN' if all(g>0 for g in gains) and interval[0]>0 else 'REGRESSION' if interval[1]<0 else 'NOT_DEMONSTRATED'
    return dict(a=a,b=b,paired_gain_percent=gains,mean_gain_percent=avg,ci95_percent=interval,
        mean_absolute_improvement=mean(delta),status=status,pairs=4,df=3,small_n=True)
def write_csv(name,rows):
    if not rows:return
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with (R/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fields);w.writeheader();w.writerows(rows)

def main():
    s=read(R/'summary.json');arms=s['arms'];cells=[];windows=[];diagnostics=[]
    for a in arms:
        windows.append(dict(name=a['name'],phase=a['phase'],concurrency=a['concurrency'],scenario=a['scenario'],
            variant=a['arm'],requests=a['requests'],errors=a['errors'],**values(a),native_ttft_p99=(a['native_percentiles'].get('time_to_first_token') or {}).get('p99')))
        if a.get('semantic'):
            rows=read(R/'runs'/a['name']/'requests-audited.json')
            repeat=[r for r in rows if r['cohort']=='REPEAT'];new=[r for r in rows if r['cohort']=='NEW']
            reasons=collections.Counter((r.get('gateway_observation') or {}).get('semantic_reason','UNOBSERVED') for r in repeat)
            dep=a.get('cache_after',{}).get('semantic_l3',{});stage=dep.get('stage',{})
            diagnostics.append(dict(name=a['name'],repeat=len(repeat),new=len(new),repeat_hits=sum(r['cached'] for r in repeat),new_hits=sum(r['cached'] for r in new),
                repeat_reasons=json.dumps(reasons,ensure_ascii=False),service_counter_scope='includes 4 primes',
                **{k:stage.get(k) for k in ['embed_p95_ms','vector_p95_ms','rerank_p95_ms','embed_samples','vector_samples','rerank_samples']},
                timeouts=dep.get('timeouts'),busy=dep.get('skips',{}).get('busy')))
    for c in [32,128]:
        for scenario in ['ISO_CACHE','FULL_CACHE','OVERALL']:
            aa=[a for a in arms if a['concurrency']==c and a['scenario']==scenario]
            if len(aa)!=8:continue
            pairs=[]
            for pair_id in dict.fromkeys(a['pair_id'] for a in aa):
                pair=[a for a in aa if a['pair_id']==pair_id]
                assert len(pair)==2 and {a['arm'] for a in pair}=={'A','B'}
                pairs.append({a['arm']:a for a in pair})
            metrics={key:paired([values(p['A'])[key] for p in pairs],[values(p['B'])[key] for p in pairs],key) for key in values(aa[0])}
            pool={}
            for letter in ['A','B']:
                selected=[a for a in aa if a['arm']==letter]
                rows=[r for a in selected for r in read(R/'runs'/a['name']/'requests-audited.json')]
                success=[r for r in rows if r['success']]
                origins=[r for r in success if r['origin']]
                repeat=[r for r in success if r['cohort']=='REPEAT'];new=[r for r in success if r['cohort']=='NEW']
                pool[letter]=dict(requests=len(rows),successes=len(success),errors=len(rows)-len(success),ttft_ms=summarize([r['raw_ttft_ms'] for r in success]),
                    tpot_all=mean([r['tpot_ms'] for r in success]),tpot_origin=mean([r['tpot_ms'] for r in origins]),
                    rps=sum(a['native_request_count'] for a in selected)/sum(a['native_benchmark_seconds'] for a in selected),
                    repeat=len(repeat),new=len(new),hits=sum(r['cached'] for r in success),repeat_hits=sum(r['cached'] for r in repeat),new_hits=sum(r['cached'] for r in new),
                    semantic_correctness='UNKNOWN',quantile='exact rational nearest-rank over pooled successful raw-wire requests')
            core=['ttft_p99','tpot_all','rps']
            status='STABLE_GAIN' if all(metrics[k]['status']=='STABLE_GAIN' for k in core) and not any(metrics[k]['status']=='REGRESSION' for k in ['ttft_p95','tpot_origin']) else 'NOT_DEMONSTRATED'
            cells.append(dict(concurrency=c,scenario=scenario,metrics=metrics,pooled=pool,overall_status=status,pair_ids=list(dict.fromkeys(a['pair_id'] for a in aa))))
    save('paired-analysis.json',dict(scope='fixed Mock; window-level paired inference; no real-model/semantic correctness certification',
        completed=s['completed'],planned=s['planned'],cells=cells,all_cells_stable=len(cells)==6 and all(c['overall_status']=='STABLE_GAIN' for c in cells),
        multiple_comparisons='6 cells; intervals are nominal unadjusted and exploratory, not family-wise formal acceptance',small_n=True))
    write_csv('metrics-primary.csv',windows);write_csv('l3-diagnostics.csv',diagnostics)
    write_csv('paired-metrics.csv',[dict(concurrency=c['concurrency'],scenario=c['scenario'],metric=k,mean_gain_percent=v['mean_gain_percent'],
        ci95_lower=v['ci95_percent'][0],ci95_upper=v['ci95_percent'][1],mean_absolute_improvement=v['mean_absolute_improvement'],status=v['status']) for c in cells for k,v in c['metrics'].items()])
    print(json.dumps(dict(status='ANALYZED',windows=len(windows),paired_cells=len(cells),all_cells_stable=len(cells)==6 and all(c['overall_status']=='STABLE_GAIN' for c in cells)),ensure_ascii=False))

if __name__=='__main__':main()
