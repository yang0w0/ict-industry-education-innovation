"""Read-only full-population C32 P50 diagnosis; Python standard library only.
Run: python analyze_p50.py  (all output stays alongside this script).
"""
from pathlib import Path
from collections import Counter, defaultdict
import csv, gzip, hashlib, importlib.util, json, math, sys

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent.parent
VENV = ROOT.parent / 'aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Lib/site-packages'
INPUTS = {}
WORKLOAD = {}
LABELS = {}

def identify(p):
    p=Path(p)
    if str(p) not in INPUTS:
        with p.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
        INPUTS[str(p)]={'path':str(p),'bytes':p.stat().st_size,'sha256':digest}
    return p

def actual(p):
    p=Path(str(p).removesuffix('.gz'))
    choices=[x for x in (p,Path(str(p)+'.gz')) if x.is_file()]
    assert len(choices)==1,(p,choices)
    return identify(choices[0])

def opened(p):
    p=actual(p)
    with p.open('rb') as f: compressed=f.read(2)==b'\x1f\x8b'
    return gzip.open(p,'rt',encoding='utf-8-sig') if compressed else p.open(encoding='utf-8-sig')

def load(p):
    with opened(p) as f:return json.load(f)

def rows(p, marker=None):
    with opened(p) as f:
        for l in f:
            if not l.strip() or marker and marker not in l:continue
            if marker:l=l[l.index('{'):]
            yield json.loads(l)

def digest(o):return hashlib.sha256(json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def stats(v):
    v=sorted(x for x in v if x is not None);n=len(v)
    if not n:return {'n':0}
    def q(p):
        z=(n-1)*p;l=int(z);h=math.ceil(z)
        return v[l]+(v[h]-v[l])*(z-l)
    return dict(n=n,mean=math.fsum(v)/n,min=v[0],p25=q(.25),p50=q(.5),p75=q(.75),p95=q(.95),p99=q(.99),max=v[-1])

def summary(rr):
    fields=('ttft_ms','tpot_ms','queue_ms','prefill_ms','first_content_ms','post_prefill_first_ms','decode_wall_ms','backend_d_ms','client_minus_backend_first_ms','gateway_first_visible_ms','client_minus_gateway_first_ms','gateway_dispatch_elapsed_ms','gateway_lookup_elapsed_ms','selected_raw_inflight','output_units')
    return {'n':len(rr),**{k:stats(r.get(k) for r in rr) for k in fields}}

def write_csv(name,rr):
    rr=list(rr)
    if not rr:return
    fields=list(dict.fromkeys(k for r in rr for k in r))
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rr)

spec=importlib.util.spec_from_file_location('frozen_independent_verify',identify(ROOT/'independent_verify.py'))
native=importlib.util.module_from_spec(spec);spec.loader.exec_module(native)

def arm(index,role,expected):
    root=ROOT/f'l32fx/a{index:02}'
    batch=root/f'batches/c032-{"direct" if role=="D" else "gateway"}'
    art=batch/'artifacts'
    stages={}
    for name in ('mock.stderr.log','mock-slow.stderr.log'):
        for s in rows(batch/'native'/name,'mock_request_stages'):
            if s.get('event')!='mock_request_stages':continue
            rid=s['request_id'];assert rid not in stages
            stages[rid]=s
    gateways={}
    if role=='G':
        for g in rows(batch/'native/gateway.stdout.log','"msg":"request"'):
            if g.get('msg')!='request':continue
            rid=g['request_id'];assert rid not in gateways
            d=g.get('decode_guard_decision') or {};node=next((n for n in d.get('nodes',[]) if n.get('instance_id')==g.get('backend_id')),{})
            gateways[rid]={
                'guard_phase':d.get('phase'),'guard_reason':d.get('reason'),'guard_redirected':d.get('redirected'),
                'gateway_first_visible_ms':g.get('first_visible_ttft_ms'),
                'gateway_dispatch_elapsed_ms':g.get('gateway_dispatch_started_elapsed_ms'),
                'gateway_lookup_elapsed_ms':g.get('request_execution_lookup_finished_elapsed_ns',0)/1e6,
                'selected_raw_inflight':node.get('raw_inflight'),'selected_projected_inflight':node.get('projected_inflight'),
                'gateway_handler_ns':g.get('handler_enter_unix_ns'),'gateway_cache_status':g.get('cache_status'),
                'gateway_backend':g.get('backend_id'),'Do_calls':g.get('semantic_overlap_do_calls'),
                **{'phase_'+k:v for k,v in (g.get('phase_segments') or {}).items()},
            }
    traces={}
    for t in rows(art/'profile_export.jsonl'):
        m=t['metadata'];uid=m['x_request_id'];assert uid not in traces
        h={k.lower():v for k,v in t['trace_data'].get('response_headers',{}).items()}
        traces[uid]={'rid':h.get('x-request-id') if role=='G' else uid,'status':h.get('x-cache-status') if role=='G' else 'DIRECT',
                     'ttft_ms':native.native_value(t,'time_to_first_token'),'native_tpot_ms':native.native_value(t,'inter_token_latency'),
                     'label':m['conversation_id'],'native_error':bool(t.get('error'))}
    rr=[];seen=set()
    for raw in rows(art/'profile_export_raw.jsonl'):
        m=raw['metadata'];uid=m['x_request_id'];t=traces[uid];label=m['conversation_id'];assert label==t['label'] and label not in seen
        seen.add(label);z=native.decode_sse(raw);assert not z['errors'],(label,z['errors'])
        assert not t['native_error'] and math.isclose(t['native_tpot_ms'],z['tpot_ms'],abs_tol=1e-8)
        rid=t['rid'];s=stages.get(rid);g=gateways.get(rid,{})
        assert digest(raw['payload'])==WORKLOAD[label]['payload_sha256']
        if role=='G':assert g and g['gateway_cache_status']==t['status']
        if t['status'] in ('DIRECT','MISS'):
            assert s and s['status']=='completed' and s['output_work_units']==z['completion_units']
            if g:assert g['gateway_backend']==s['backend_id'] and g['Do_calls']==1
        elif t['status']=='HIT':assert not s and g['Do_calls']==0
        else:raise AssertionError(t['status'])
        row=dict(arm=role,label=label,input_index=WORKLOAD[label]['index'],uid=uid,rid=rid,cohort=LABELS[label],status=t['status'],
            node=s['backend_id'] if s else 'HIT',payload_sha256=digest(raw['payload']),content_sha256=z['content_sha256'],
            ttft_ms=t['ttft_ms'],tpot_ms=z['tpot_ms'],output_units=z['completion_units'],credit_ns=m['credit_issued_ns'],start_perf_ns=raw['start_perf_ns'],
            queue_ms=s.get('queue_wall_ms') if s else None,prefill_ms=s.get('prefill_wall_ms') if s else None,
            first_content_ms=s.get('first_content_elapsed_ms') if s else None,decode_wall_ms=s.get('decode_wall_ms') if s else None,
            backend_d_ms=s['decode_wall_ms']/s['output_work_units'] if s else None,
            backend_generation_ms=s.get('generation_done_elapsed_ms') if s else None,
            **g)
        row['client_minus_backend_first_ms']=row['ttft_ms']-row['first_content_ms'] if s else None
        row['post_prefill_first_ms']=row['first_content_ms']-row['queue_ms']-row['prefill_ms'] if s else None
        row['client_minus_gateway_first_ms']=row['ttft_ms']-g['gateway_first_visible_ms'] if g.get('gateway_first_visible_ms') is not None else None
        rr.append(row)
    assert len(rr)==len(traces)==expected
    assert seen==set(list(WORKLOAD)[:expected])
    aggregate=load(art/'profile_export_aiperf.json')
    for native_key,key in [('time_to_first_token','ttft_ms'),('inter_token_latency','tpot_ms')]:
        st=stats(r[key] for r in rr)
        for q in ('p50','p95','p99'):
            assert math.isclose(st[q],aggregate[native_key][q],abs_tol=1e-7),(role,key,q,st[q],aggregate[native_key][q])
    write_csv(f'requests-{role}.csv',rr)
    return rr,aggregate

def paired_summary(pp):
    dr=[p['D'] for p in pp];gr=[p['G'] for p in pp]
    return {'n':len(pp),'share_common_pct':len(pp)/11807*100,'share_G_pct':len(pp)/20028*100,
        'D':summary(dr),'G':summary(gr),
        'delta':{k:stats(p['G'][k]-p['D'][k] for p in pp if p['G'].get(k) is not None and p['D'].get(k) is not None)
                 for k in ('ttft_ms','tpot_ms','queue_ms','prefill_ms','first_content_ms','post_prefill_first_ms','backend_d_ms','client_minus_backend_first_ms')},
        'ttft_worse':sum(p['G']['ttft_ms']>p['D']['ttft_ms'] for p in pp),
        'tpot_worse':sum(p['G']['tpot_ms']>p['D']['tpot_ms'] for p in pp),
        'both_worse':sum(p['G']['ttft_ms']>p['D']['ttft_ms'] and p['G']['tpot_ms']>p['D']['tpot_ms'] for p in pp),
        'output_units_equal':sum(p['G']['output_units']==p['D']['output_units'] for p in pp)}

def main():
    identify(VENV/'aiperf/metrics/metric_dicts.py')
    for path in (OUT.parent/'mock-main.frozen.go.txt',OUT.parent/'mock-source-identity.json'):
        if path.is_file():identify(path)
    data=ROOT/'c32-long-20261106/data-plan/data'
    for i,row in enumerate(rows(data/'requests.jsonl')):
        assert row['session_id'] not in WORKLOAD
        WORKLOAD[row['session_id']]={'index':i,'payload_sha256':digest(row['payload'])}
    for row in rows(data/'labels.jsonl'):
        assert row['session_id'] not in LABELS
        LABELS[row['session_id']]=row['cohort']
    D,da=arm(1,'D',11807);G,ga=arm(2,'G',20028)
    dm={r['label']:r for r in D};gm={r['label']:r for r in G};assert dm.keys()<=gm.keys()
    common=[];groups=defaultdict(list);pair_csv=[]
    for label,d in dm.items():
        g=gm[label];assert d['payload_sha256']==g['payload_sha256']
        category=('correct_HIT' if g['status']=='HIT' else f'{d["node"]}_to_{g["node"]}_MISS')
        p={'D':d,'G':g,'category':category};common.append(p);groups[category].append(p)
        pair_csv.append({'label':label,'category':category,'cohort':d['cohort'],
                         **{f'{a}_{k}':r.get(k) for a,r in [('D',d),('G',g)] for k in ('uid','rid','node','status','ttft_ms','tpot_ms','queue_ms','prefill_ms','first_content_ms','backend_d_ms','client_minus_backend_first_ms','gateway_dispatch_elapsed_ms','gateway_lookup_elapsed_ms','selected_raw_inflight','credit_ns')},
                         'delta_ttft_ms':g['ttft_ms']-d['ttft_ms'],'delta_tpot_ms':g['tpot_ms']-d['tpot_ms']})
    new=[g for g in G if g['label'] not in dm];assert len(new)==8221
    all_groups={}
    for role,rr in [('D',D),('G',G)]:
        gg=defaultdict(list)
        for r in rr:
            for k in dict.fromkeys(('ALL',r['cohort'],r['status'],r['node'],r['cohort']+'/'+r['status'],r['cohort']+'/'+r['node'])):gg[k].append(r)
        for k,v in gg.items():all_groups[f'{role}/{k}']={'share_arm_pct':len(v)/len(rr)*100,**summary(v)}
        cc=[r for r in rr if r['label'] in dm]
        all_groups[f'{role}/COMMON']={'share_arm_pct':len(cc)/len(rr)*100,**summary(cc)}
    for k in ('ALL','NEW','REPEAT','HIT','MISS','mock-a','mock-b'):
        rr=[r for r in new if k=='ALL' or k in (r['cohort'],r['status'],r['node'])]
        all_groups['G/EXTRA/'+k]={'share_G_pct':len(rr)/len(G)*100,**summary(rr)}
    pairs={k:paired_summary(v) for k,v in groups.items()};pairs['ALL_COMMON']=paired_summary(common)
    pair_cohorts={co:{k:paired_summary([p for p in v if p['D']['cohort']==co]) for k,v in groups.items()} for co in ('NEW','REPEAT')}
    medians={};order=[]
    for role,rr in [('D',D),('G',G)]:
        medians[role]={}
        for metric in ('ttft_ms','tpot_ms'):
            sorted_rr=sorted(rr,key=lambda r:(r[metric],r['label']));n=len(rr);lo=(n-1)//2;hi=math.ceil((n-1)/2)
            at={r['label']:i+1 for i,r in enumerate(sorted_rr)}
            median=stats(r[metric] for r in rr)['p50']
            split={node:{'count':sum(r['node']==node for r in rr),'max_value':max((r[metric] for r in rr if r['node']==node),default=None),'min_value':min((r[metric] for r in rr if r['node']==node),default=None),'below_or_equal_median':sum(r['node']==node and r[metric]<=median for r in rr)} for node in ('HIT','mock-a','mock-b')}
            medians[role][metric]={'n':n,'zero_based_position':(n-1)/2,'one_based_ranks':[lo+1,hi+1],
                'endpoints':[{k:r.get(k) for k in ('label','node','status',metric,'queue_ms','selected_raw_inflight')} for r in (sorted_rr[lo],sorted_rr[hi])],
                'node_split':split,'quantile':stats(r[metric] for r in rr)['p50']}
            for i in range(max(0,lo-8),min(n,hi+9)):
                order.append({'arm':role,'metric':metric,'one_based_rank':i+1,**{k:sorted_rr[i].get(k) for k in ('label','uid','rid','node','status','ttft_ms','tpot_ms','queue_ms','prefill_ms','selected_raw_inflight')}})
    # Within fast->fast population: observed queue and decision snapshot are separate partitions.
    ff=groups['mock-a_to_mock-a_MISS'];busy={}
    for k,pred in [('all',lambda p:True),('G_queue_positive',lambda p:p['G']['queue_ms']>0),('G_queue_zero',lambda p:p['G']['queue_ms']==0),('both_metrics_worse',lambda p:p['G']['ttft_ms']>p['D']['ttft_ms'] and p['G']['tpot_ms']>p['D']['tpot_ms'])]:
        pp=[p for p in ff if pred(p)];busy[k]=paired_summary(pp)
    occupancy={}
    for value in sorted({p['G']['selected_raw_inflight'] for p in ff if p['G']['selected_raw_inflight'] is not None}):
        occupancy[str(value)]=paired_summary([p for p in ff if p['G']['selected_raw_inflight']==value])
    g_anchor=min(r['credit_ns'] for r in G)
    paired_late={k:paired_summary([p for p in pp if p['G']['credit_ns']-g_anchor>=120_000_000_000]) for k,pp in groups.items()}
    minute=[]
    for role,rr in [('D',D),('G',G)]:
        anchor=min(r['credit_ns'] for r in rr)
        for mi in range(10):
            m=[r for r in rr if (r['credit_ns']-anchor)//60_000_000_000==mi]
            for node in ('ALL','mock-a','mock-b','HIT'):
                v=[r for r in m if node=='ALL' or r['node']==node]
                minute.append({'arm':role,'minute':mi+1,'node':node,'n':len(v),'pct_minute':len(v)/len(m)*100,
                    **{f'{k}_{q}':val for k in ('ttft_ms','tpot_ms','queue_ms') for q,val in stats(r.get(k) for r in v).items() if q in ('mean','p50','p95','p99')}})
    native_values={role:{k:agg[k] for k in ('time_to_first_token','inter_token_latency')} for role,agg in [('D',da),('G',ga)]}
    acceptance=load(ROOT/'c32-toolchain-fixed-20261106/reporting/results/acceptance-result.json')
    assert acceptance['G_HIT_correct_SAFE_REPLAY']==sum(r['status']=='HIT' for r in G)==3746
    result={'schema':'full_population_P50_diagnosis_v1','native_percentile_definition':'sort values; linear interpolate at zero-based (n-1)*q; no trim; per-request samples',
        'native_metric_source':str(VENV/'aiperf/metrics/metric_dicts.py'),'native_values':native_values,'groups':all_groups,'paired':pairs,'paired_cohorts':pair_cohorts,
        'median_order':medians,'fast_to_fast':busy,'fast_to_fast_by_decision_raw_inflight':occupancy,'paired_G_minute3_onwards':paired_late,
        'counts':{'D':len(D),'G':len(G),'common':len(common),'G_extra':len(new),'D_only':0},
        'limitations':['Common input pairs do not hold occupancy, issuance time, history, output length or feedback fixed; no causal component attribution.',
            'TTFT minus backend first-content is a boundary difference containing multiple client/transport/gateway stages, not one component cost.',
            'Correct HIT classification uses exact status/Do/backend join here and retained full SAFE_REPLAY acceptance, not a new replay-quality audit.',
            'Decision raw_inflight is logged decision state; queue/decode output are completed-request observations, never supplied to routing.']}
    (OUT/'analysis.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    write_csv('paired-requests.csv',pair_csv);write_csv('median-neighborhood.csv',order);write_csv('per-minute-node.csv',minute)
    (OUT/'input-identities.json').write_text(json.dumps(list(INPUTS.values()),ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'counts':result['counts'],'paired':{k:{'n':v['n'],'D_ttft':v['D']['ttft_ms'],'G_ttft':v['G']['ttft_ms'],'D_tpot':v['D']['tpot_ms'],'G_tpot':v['G']['tpot_ms'],'ttft_worse':v['ttft_worse'],'tpot_worse':v['tpot_worse']} for k,v in pairs.items()}},ensure_ascii=False))

if __name__=='__main__':main()
