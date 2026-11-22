"""Recompute only persisted application timestamps and closed logs. No network."""
import collections,hashlib,json,math,re,sys
from pathlib import Path
R=Path(__file__).resolve().parent
A=R/(sys.argv[1] if len(sys.argv)>1 else 'attempt-02')
def read(p):return json.loads(p.read_text('utf-8-sig'))
def rows(p):return [json.loads(l) for l in p.read_text('utf-8').splitlines() if l.strip()] if p.exists() else []
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,o):p.write_text(json.dumps(o,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def quant(values,q):
    x=sorted(v for v in values if isinstance(v,(int,float)) and math.isfinite(v))
    if not x:return None
    p=(len(x)-1)*q;i=int(p);j=min(i+1,len(x)-1);return x[i]+(x[j]-x[i])*(p-i)
def stats(values):
    x=[v for v in values if isinstance(v,(int,float)) and math.isfinite(v)]
    return dict(n=len(x),mean=sum(x)/len(x) if x else None,p50=quant(x,.5),p95=quant(x,.95),p99=quant(x,.99),max=max(x) if x else None)
def stages(arm):
    found={};duplicates=[]
    for p in sorted((A/'logs').glob(arm+'-mock-*.log')):
        for lineno,l in enumerate(p.read_text('utf-8',errors='replace').splitlines(),1):
            i=l.find('{')
            if i<0:continue
            try:o=json.loads(l[i:])
            except ValueError:continue
            if o.get('event')!='mock_request_stages':continue
            key=o.get('request_id');o['evidence_file']=str(p);o['evidence_line']=lineno
            if key in found:duplicates.append(key)
            found[key]=o
    return found,duplicates
summaries={};audited={}
for arm in ('D','G'):
    source=rows(A/'raw'/f'{arm}.jsonl');stage,dups=stages(arm);out=[]
    for n,o in enumerate(source,1):
        h={k.lower():v for k,v in o.get('headers',{}).items()};used=o.get('cache_status') in ('HIT','MERGED')
        content=[]
        for packet in o.get('packets',[]):
            raw=packet['line']
            if not raw.startswith('data:'):continue
            value=raw[5:].strip()
            if value=='[DONE]':continue
            try:b=json.loads(value)
            except ValueError:continue
            for choice in b.get('choices',[]):
                s=(choice.get('delta') or {}).get('content')
                if isinstance(s,str) and s:content.append((packet['perf_ns'],s))
        first=content[0][0] if content else None;last=content[-1][0] if content else None;units=o.get('completion_units')
        correct=bool(o.get('success')) and used and o.get('cohort')=='REPEAT' and ''.join(s for t,s in content)==str(o['expected_answer'])
        replay_zero=correct and len(content)==1
        tpot=0 if replay_zero else (last-first)/1e6/(units-1) if len(content)>=2 and isinstance(units,int) and units>1 else None
        rid=h.get('x-request-id',o['request_id']);s=stage.get(rid)
        row=dict(raw_line=n,request_id=o['request_id'],upstream_attempt_id=rid,sequence=o['sequence'],cohort=o.get('cohort'),
            success=o.get('success'),http_status=o.get('http_status'),error=o.get('error'),cache_status=o.get('cache_status'),cache_layer=h.get('x-cache-layer'),
            correct_reuse=correct,wrong_reuse=used and not correct,new_reuse=used and o.get('cohort')=='NEW',
            origin_answer_matches_GT='NOT_APPLICABLE_MOCK_SIMULATED_BODY' if not used else None,
            content_ttft_ms=(first-o['start_perf_ns'])/1e6 if first else None,tpot_ms=tpot,proven_replay_zero=replay_zero,
            request_mean_itl_ms=(last-first)/1e6/(len(content)-1) if len(content)>=2 else 0 if replay_zero else None,
            content_events=len(content),completion_units=units,backend=h.get('x-backend-id') or h.get('x-mock-node'),
            semantic_query_ms=float(h['x-semantic-query-ms']) if h.get('x-semantic-query-ms') else None,
            origin_stage=s,body_sha256=hashlib.sha256(''.join(t for stamp,t in content).encode()).hexdigest())
        out.append(row)
    audited[arm]=out
    duration=(max(o['end_perf_ns'] for o in source)-min(o['start_perf_ns'] for o in source))/1e9 if source else None
    summaries[arm]=dict(dispatched=len(out),complete_success=sum(bool(o['success']) for o in out),errors=sum(not o['success'] for o in out),
        measured_receive_seconds=duration,rps_including_drain=len(out)/duration if duration else None,dispatch_rps=len(out)/60,
        TTFT_ms=stats(o['content_ttft_ms'] for o in out),all_request_TPOT_ms=stats(o['tpot_ms'] for o in out),
        equally_weighted_request_mean_ITL_ms=stats(o['request_mean_itl_ms'] for o in out),
        cohorts=dict(collections.Counter(o['cohort'] for o in out)),cache_paths=dict(collections.Counter(str(o['cache_status'])+'/'+str(o['cache_layer']) for o in out)),
        origin_backend_counts=dict(collections.Counter(o['origin_stage']['backend_id'] for o in out if o['origin_stage'] and not o['correct_reuse'])),
        wrong_reuse=sum(o['wrong_reuse'] for o in out),NEW_reuse=sum(o['new_reuse'] for o in out),correct_reuse=sum(o['correct_reuse'] for o in out),
        replay_zero_n=sum(o['proven_replay_zero'] for o in out),missing_TPOT=sum(o['tpot_ms'] is None for o in out),
        stage_joined=sum(bool(o['origin_stage']) for o in out),stage_duplicate_ids=dups,
        valid_contiguous_prefix=sorted(o['sequence'] for o in out)==list(range(len(out))),
        raw_file=str(A/'raw'/f'{arm}.jsonl'),raw_sha256=sha(A/'raw'/f'{arm}.jsonl') if source else None)
    save(A/f'{arm}-requests-audited.json',out)
line=.6*summaries['D']['TTFT_ms']['p99'] if summaries['D']['TTFT_ms']['p99'] else None
g=audited['G'];over=[o for o in g if line is not None and o['content_ttft_ms'] is not None and o['content_ttft_ms']>line]
group=lambda o:('REPLAY' if o['correct_reuse'] else (o['origin_stage'] or {}).get('backend_id','UNKNOWN_ORIGIN'))+' '+str(o['cohort'])
tailrank=collections.Counter(group(o) for o in over)
for o in over:
    o['comparison_line_ms']=line
save(A/'G-over-line.json',over)
cache=read(A/'G/cache-after.json') if (A/'G/cache-after.json').exists() else None
drains=[]
if (A/'logs/G-gateway.log').exists():
    for i,l in enumerate((A/'logs/G-gateway.log').read_text('utf-8',errors='replace').splitlines(),1):
        try:o=json.loads(l)
        except ValueError:continue
        if o.get('msg')=='semantic_shutdown_drained':o['line']=i;drains.append(o)
execution=read(A/'execution.json') if (A/'execution.json').exists() else {'status':'RUNNING'}
complete=execution.get('status')=='COMPLETE_ENGINEERING_ONLY'
reductions={}
for key,metric,field in [('TTFT_P99','TTFT_ms','p99'),('all_request_mean_TPOT','all_request_TPOT_ms','mean'),('equal_request_mean_ITL','equally_weighted_request_mean_ITL_ms','mean')]:
    d=summaries['D'][metric][field];v=summaries['G'][metric][field]
    reductions[key]=1-v/d if d and v is not None else None
summary=dict(status='CLOSED_ENGINEERING_DIAGNOSTIC' if complete else 'INCOMPLETE_DO_NOT_ACCEPT',attempt=str(A),execution=execution,
    formal_pairs=0,formal_qualification=False,arms=summaries,diagnostic_reductions=reductions,
    D_relative_40percent_TTFT_line_ms=line,G_over_line_count=len(over),G_over_line_by_actual_origin_and_cohort=dict(tailrank),
    G_over_line_actual_queue_nonzero=sum(bool(o['origin_stage'] and o['origin_stage'].get('queue_wall_ms',0)>0) for o in over),
    G_over_line_semantic_query_ge1000=sum((o['semantic_query_ms'] or 0)>=1000 for o in over),
    G_cache_after=cache,G_shutdown_drains=drains,cleanup=read(A/'cleanup.json') if (A/'cleanup.json').exists() else None,
    limitations=['single D/G order,60s engineering65536 pool,not formal48K/600s3pairs','custom synchronous SSE client; native perf_counter raw records,not formal accepted timing adapter','G0 routing.log_decisions=false preserved: unselected endpoints and decision-time queue UNKNOWN','body Mock text is not an LLM answer correctness claim','all parameters and units remain frozen; only private port remap and identical Mock diagnostic-timings observation'])
save(R/'diagnosis.json',summary)
print(json.dumps(dict(status=summary['status'],arms=summaries,reductions=reductions,line_ms=line,over_count=len(over),over_groups=dict(tailrank),drain_count=len(drains)),ensure_ascii=False))
