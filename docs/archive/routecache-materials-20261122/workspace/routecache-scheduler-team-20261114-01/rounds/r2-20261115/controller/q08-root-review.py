import json, math, hashlib
from collections import Counter, defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'members/D-audit/q08-runs/Q08-20261115-01/service_curve'
L,U=628.9471,1549.99145
logs={}
for line in (D/'gateway.log').open(encoding='utf-8-sig'):
    try: e=json.loads(line[line.index('{'):])
    except (ValueError,TypeError): continue
    if e.get('msg')=='request':
        assert e['request_id'] not in logs
        logs[e['request_id']]=e
raw=[json.loads(x) for x in (D/'aiperf/profile_export_raw.jsonl').open(encoding='utf-8')]
audit=json.loads((D/'audit.json').read_text());records=audit['records']
assert len(raw)==len(records) and not audit['summary']['issues']
traces={x['trace_data']['request_headers']['X-Request-ID']:x for x in map(json.loads,(D/'aiperf/profile_export.jsonl').open(encoding='utf-8'))}
def positive(v): return isinstance(v,(int,float)) and math.isfinite(v) and v>0
def valid(c): return positive(c['conservative_ttft_ms']) and positive(c['predicted_ttft_ms']) and c['prediction_guard_mode']=='enforce' and c['ttft_signal_valid'] and c['signal_confidence']!='invalid'
def stats(v):
    if not v:return {'n':0}
    v=sorted(v);return {'n':len(v),'mean':sum(v)/len(v),'min':v[0],'p50':v[math.ceil(len(v)*.5)-1],'p95':v[math.ceil(len(v)*.95)-1],'max':v[-1]}
rows=[]
for x in records:
    e=logs[x['actual_RID']]; rr=raw[x['raw_index']];assert not x['issues'] and e['status']==200 and e['backend_generation_complete']
    first=next(y['perf_ns'] for y in rr['responses'] if any(any(c.get('delta',{}).get('content') for c in json.loads(p['value']).get('choices',[])) for p in y.get('packets',[]) if p.get('value','').startswith('{')))
    assert first-rr['start_perf_ns']==x['ttft_ns']
    trace=traces[x['client_RID']]['trace_data'];h={k.lower():v for k,v in trace['response_headers'].items()};role=h['x-route-strategy'];assert h['x-request-id']==x['actual_RID'] and h['x-backend-id']==x['backend']
    selected=[(d,c) for d in e['route_decision_evidence'] for c in d['candidate_scores'] if c['selected_by_scheduler']];assert len(selected)==1
    dec,c=selected[0];assert c['backend_id']==x['backend'] and c['selection_strategy']==role
    cs=dec['candidate_scores'];coverage=all(valid(z) and positive(z['predicted_prefill_ms']) for z in cs)
    qualifying=[z for z in cs if valid(z) and z['conservative_ttft_ms']<=(L if role.endswith('protected') else U) and (role.endswith('protected') or positive(z['predicted_prefill_ms']))]
    fallback_reason='TARGET_SUCCESS' if '_fallback_' not in role else 'PARTIAL_COVERAGE' if not coverage else 'NO_TARGET_QUALIFIES' if not qualifying else 'TARGET_RESERVE_FAILURE_REQUIRES_REJECT_PROOF'
    origin=x['origin'];row={'sequence':x['sequence'],'rid':x['actual_RID'],'backend':x['backend'],'role':role,'fallback_classification':fallback_reason,'wire_ttft_ms':x['ttft_ns']/1e6,'gateway_ttft_ms':e['first_visible_ttft_ms'],'origin_queue_ms':origin['queue_wall_ms'],'origin_prefill_ms':origin['prefill_wall_ms'],'origin_first_generation_ms':origin['first_content_elapsed_ms']-origin['prefill_end_elapsed_ms'],'client_gap_ms':x['ttft_ns']/1e6-origin['first_content_elapsed_ms'],'actual_tpot_ms':e['service_curve_tpot_ms'],'selected':c,'all_candidates':cs,'decision_fields':dec['fields'],'rejected_candidates':dec['rejected_candidates'],'complete_coverage':coverage,'qualifying_targets':len(qualifying)};rows.append(row)
summary={}
for role in sorted(set(x['role'] for x in rows)):
    g=[x for x in rows if x['role']==role]
    summary[role]={'n':len(g),'backend_counts':dict(Counter(x['backend'] for x in g)),'fallback_classification':dict(Counter(x['fallback_classification'] for x in g)),'guard_sources':dict(Counter(x['selected'].get('ttft_residual_source') for x in g)),'queue_sources':dict(Counter(x['selected']['queue_prediction_source'] for x in g)),'wire_ttft_ms':stats([x['wire_ttft_ms'] for x in g]),'conservative_ms':stats([x['selected']['conservative_ttft_ms'] for x in g]),'raw_ttft_residual_ms':stats([x['wire_ttft_ms']-x['selected']['predicted_ttft_ms'] for x in g]),'conservative_underestimate_ms':stats([x['wire_ttft_ms']-x['selected']['conservative_ttft_ms'] for x in g]),'queue_error_ms':stats([x['origin_queue_ms']-x['selected']['predicted_queue_wait_ms'] for x in g]),'prefill_error_ms':stats([x['origin_prefill_ms']-x['selected']['predicted_prefill_ms'] for x in g]),'first_generation_ms':stats([x['origin_first_generation_ms'] for x in g])}
out={'status':'ACTUAL_SINGLE_ARM_EXISTING_LOGS_DIAGNOSTIC_ONLY','n':len(rows),'other_request_logs':len(logs)-len(rows),'roles':summary,'rows':rows,'limits':'Own Q08 logged history only, not S10 history or paired performance. SameRID subtraction descriptive. Missing exact mixedtime operands not reconstructed. Admission snapshot predictions can change before backend execution.'}
p=ROOT/'reference/Q08-actual-prediction-root-review.json';p.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:v for k,v in out.items() if k!='rows'},ensure_ascii=False))
