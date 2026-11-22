"""Offline C32 path/phase diagnosis. Never add nested or cross-clock spans."""
import collections,hashlib,json,math,statistics
from pathlib import Path
R=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def metrics(values):
 v=sorted(x for x in values if isinstance(x,(int,float)))
 if not v:return dict(n=0,mean=None,p50=None,p95=None,p99=None,max=None)
 def q(p):z=(len(v)-1)*p;i=int(z);return v[i]+(v[min(i+1,len(v)-1)]-v[i])*(z-i)
 return dict(n=len(v),mean=statistics.mean(v),p50=q(.5),p95=q(.95),p99=q(.99),max=max(v))
def ns(v):return v/1e6 if isinstance(v,(int,float)) else None
def point(obj,name):return ns((obj.get(name) or {}).get('elapsed_ns'))
def delta(a,b):return a-b if isinstance(a,(int,float)) and isinstance(b,(int,float)) else None

result=read(R/'result.json');assert result['status']=='PASS_C32_RAW_DIAGNOSIS' and result['all_ports_free']
out=dict(status='PASS_C32_PHASE_AND_TAIL_ANALYSIS',source_result_sha256=sha(R/'result.json'),arms={},limitations=['One D/Goff/Gon order only; no formal score or factor promotion.', 'Dependency caller/work/shared_wait spans can be nested or parallel and are never summed.', 'Speculative rerank caller is apply wait, not completed worker or service evaluation time.', 'Gateway/client/Mock clock origins are not subtracted across processes.', 'R07 detailed RPC boundaries, service enqueue/eval and request-specific CPU causes remain UNKNOWN.'])
for arm in result['arms']:
 name=arm['name'];s=arm['summary'];root=R/'runs'/name;d=root/name[0];joined=read(root/'requests-joined.json')
 assert s['quality']=='PASS' and s['wrong_reuse']==s['NEW_reuse']==s['errors']==0 and arm['capacity']['client_peak_inflight']==32
 assert read(d/'cleanup.json')['all_ports_free']
 shared=read(d/'shared-closure.json');assert not shared['forced'] and shared['exit_code']==0 and shared['job_after']['active_processes']==0
 trace=d/'iterations.jsonl';rows=[];footer=None
 with trace.open(encoding='utf-8') as f:
  for line in f:
   z=json.loads(line)
   if z['type']=='iteration':rows.append(z)
   elif z['type']=='footer':footer=z
 assert footer and not any(footer['dropped'].values()) and sum(footer['records'].values())==len(rows)
 trace_summary={}
 for gpu in ['gpu-0','gpu-1']:
  its=[v for v in rows if v['gpu']==gpu and not v['canceled']]
  trace_summary[gpu]=dict(n=len(its),planned_ms=metrics(v['planned_ns']/1e6 for v in its),wait_overrun_ms=metrics((v['actual_wait_ns']-v['planned_ns'])/1e6 for v in its),lock_wait_ms=metrics((v['initial_lock_ns']+v['relock_ns'])/1e6 for v in its))
 full={}
 if name[0]=='G':
  for line in (d/'logs/gateway.log').open(encoding='utf-8-sig'):
   if not line.startswith('{'):continue
   z=json.loads(line)
   if z.get('msg')=='request':assert z['request_id'] not in full;full[z['request_id']]=z
 enriched=[]
 for v in joined:
  z=full.get(v['actual_request_id'],{});o=z.get('semantic_observation') or {};go=z.get('gateway_observation') or {}
  start=ns(z.get('semantic_overlap_lookup_start_elapsed_ns'));end=ns(z.get('semantic_overlap_lookup_done_elapsed_ns'))
  observed=any((o.get(stage) or {}).get('caller_ns') is not None for stage in ['embedding','vector','rerank'])
  row=dict(sequence=v['sequence'],request_id=v['actual_request_id'],TTFT_ms=v['TTFT_ms'],reused=v['reused'],cohort=v['cohort'],semantic_reason=z.get('semantic_reason'),selected_outcome=z.get('request_execution_selected_outcome'),normal_phase_present=observed,lookup_ms=delta(end,start),rerank_mode=(o.get('rerank') or {}).get('mode'),dependencies={stage:{k:ns((o.get(stage) or {}).get(k)) for k in ['caller_ns','gate_wait_ns','shared_wait_ns','work_ns']} for stage in ['embedding','vector','rerank']},upstream_first_visible_ms=point(go,'upstream_first_visible'),downstream_first_flush_return_ms=point(go,'downstream_first_visible_flush_return'),lookup_done_to_cache_write_return_ms=delta(point(go,'response_terminal'),end) if v['reused'] and go.get('response_terminal_kind')=='cache_response_write_return' else None,conn_wait_ms=z.get('conn_wait_ms') if z.get('conn_wait_observed') else None,dispatch_ms=z.get('gateway_dispatch_started_elapsed_ms'),accept_to_active_ms=ns(z.get('gateway_accept_to_active_ns')),active_to_handler_ms=ns(z.get('gateway_active_to_handler_ns')),engine_stages=v['stages'],observation=o)
  row['upstream_visible_to_flush_ms']=delta(row['downstream_first_flush_return_ms'],row['upstream_first_visible_ms'])
  row['lookup_done_to_upstream_visible_ms']=delta(row['upstream_first_visible_ms'],end) if not v['reused'] else None
  enriched.append(row)
 def group(rs):
  return dict(n=len(rs),TTFT_ms=metrics(v['TTFT_ms'] for v in rs),lookup_ms=metrics(v['lookup_ms'] for v in rs),cache_write_after_lookup_ms=metrics(v['lookup_done_to_cache_write_return_ms'] for v in rs),lookup_to_upstream_visible_ms=metrics(v['lookup_done_to_upstream_visible_ms'] for v in rs),upstream_to_flush_ms=metrics(v['upstream_visible_to_flush_ms'] for v in rs),conn_wait_ms=metrics(v['conn_wait_ms'] for v in rs),semantic_reasons=dict(collections.Counter(v['semantic_reason'] for v in rs)),rerank_modes=dict(collections.Counter(v['rerank_mode'] for v in rs)),dependencies={stage:{k:metrics(v['dependencies'][stage][k] for v in rs) for k in ['caller_ns','gate_wait_ns','shared_wait_ns','work_ns']} for stage in ['embedding','vector','rerank']})
 groups={}
 for label,rs in [('all',enriched),('first32', [v for v in enriched if v['sequence']<32]),('after32',[v for v in enriched if v['sequence']>=32]),('HIT',[v for v in enriched if v['reused']]),('origin',[v for v in enriched if not v['reused']]),('normal_HIT_first32',[v for v in enriched if v['reused'] and v['normal_phase_present'] and v['sequence']<32]),('normal_HIT_after32',[v for v in enriched if v['reused'] and v['normal_phase_present'] and v['sequence']>=32]),('origin_first32',[v for v in enriched if not v['reused'] and v['sequence']<32]),('origin_after32',[v for v in enriched if not v['reused'] and v['sequence']>=32])]:groups[label]=group(rs)
 tail=sorted(enriched,key=lambda v:v['TTFT_ms'],reverse=True)[:math.ceil(len(enriched)*.01)]
 out['arms'][name]=dict(n=s['n'],TTFT_ms=s['TTFT_ms'],all_TPOT_ms=s['all_request_TPOT_ms']['mean'],RPS=s['RPS'],replays=s['replay_n'],actual_peak=arm['capacity']['client_peak_inflight'],phase_observer=arm['phase_observer'],groups=groups,tail_top1pct=dict(n=len(tail),first32=sum(v['sequence']<32 for v in tail),HIT=sum(v['reused'] for v in tail),rows=tail),trace_summary=trace_summary,raw_sha256=sha(d/'raw/requests.jsonl'),trace_sha256=sha(trace))
 (R/f'{name}-request-phases.json').write_text(json.dumps(enriched,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
d,c,o=[out['arms'][n] for n in ['D0','G0','G1']]
out['diagnostic_comparisons']=dict(control_gateway_vs_direct=dict(P99_reduction_pct=(1-c['TTFT_ms']['p99']/d['TTFT_ms']['p99'])*100,TPOT_reduction_pct=(1-c['all_TPOT_ms']/d['all_TPOT_ms'])*100,RPS_gain_pct=(c['RPS']/d['RPS']-1)*100),phaseON_vs_phaseOFF_single_order=dict(P99_change_pct=(o['TTFT_ms']['p99']/c['TTFT_ms']['p99']-1)*100,RPS_change_pct=(o['RPS']/c['RPS']-1)*100))
(R/'analysis.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(dict(status=out['status'],arms={n:dict(n=a['n'],P99_ms=a['TTFT_ms']['p99'],replays=a['replays'],top1_first32=a['tail_top1pct']['first32'],top1_HIT=a['tail_top1pct']['HIT']) for n,a in out['arms'].items()},comparison=out['diagnostic_comparisons']),ensure_ascii=False))
