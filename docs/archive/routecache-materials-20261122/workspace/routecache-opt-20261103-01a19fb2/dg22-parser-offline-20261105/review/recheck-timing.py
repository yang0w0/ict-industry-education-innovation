"""Read-only independent timing/group recheck of the closed infra3 four arms."""
from pathlib import Path
from collections import Counter
import csv
import datetime as dt
import gzip
import hashlib
import importlib.util
import json
import math
import statistics
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
CAMPAIGN=BASE/'dp30v3'
RESULTS=BASE/'dg22-parser-pair-20261105/interim/after-arm-04'
PAIRS=((1,2),(4,3))


def choose(p):return p if p.exists() else Path(str(p)+'.gz')
def read(p):
    p=choose(p)
    with (gzip.open(p,'rt',encoding='utf-8') if p.suffix=='.gz' else p.open(encoding='utf-8')) as f:return json.load(f)
def records(p):
    p=choose(p)
    with (gzip.open(p,'rt',encoding='utf-8') if p.suffix=='.gz' else p.open(encoding='utf-8')) as f:
        for number,s in enumerate(f,1):
            try:r=json.loads(s)
            except ValueError:continue
            if isinstance(r,dict):yield number,r
def sha(p):
    with choose(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def finite(v):return type(v) in (int,float) and math.isfinite(v)
def stats(xs):
    v=sorted(x for x in xs if finite(x))
    return {'N':len(v),'mean':statistics.fmean(v) if v else None,
      **{f'p{n}':v[math.ceil(len(v)*n/100)-1] if v else None for n in (50,95,99)}}
def ns_point(ob,name):
    value=ob.get(name)
    return value.get('elapsed_ns')/1e6 if isinstance(value,dict) and finite(value.get('elapsed_ns')) else None
def diff(a,b):return a-b if finite(a) and finite(b) else None
def point(v):return v/1e6 if finite(v) else None
def classify(o,p,line):
    a,b=o>line,p>line
    return 'BOTH_ABOVE' if a and b else 'CROSS_UP' if b else 'CROSS_DOWN' if a else 'BOTH_NOT_ABOVE'


def load_native():
    s=importlib.util.spec_from_file_location('independent_timing_decode_only',BASE/'independent_verify.py')
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m


def extract(index,native):
    batch=CAMPAIGN/f'a{index:02d}/batches/c030-gateway'
    with (RESULTS/f'arm-{index:02d}/requests.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    log={r['request_id']:(line,r) for line,r in records(batch/'native/gateway.stdout.log') if r.get('msg')=='request'}
    raw={r['metadata']['x_request_id']:(line,r) for line,r in records(batch/'artifacts/profile_export_raw.jsonl')}
    trace={r['metadata']['x_request_id']:(line,r) for line,r in records(batch/'artifacts/profile_export.jsonl')}
    costs={r['request_id']:r for r in read(batch/'backend-cost-verification.json')['requests'] if not r.get('is_prime')}
    assert len(rows)==len(raw)==len(trace)==len(costs)
    summary=Counter();errors=[];by_label={};anchors=set();phase_nodes=Counter();checks=Counter();max_error=Counter();selected_to_do=[]
    for row in rows:
        rid,uid,label=row['response_request_id'],row['client_uuid'],row['label_id']
        assert label not in by_label
        logline,g=log[rid];rawline,r=raw[uid];traceline,t=trace[uid];c=costs[rid]
        decoded=native.decode_sse(r);assert not decoded['errors']
        assert abs(decoded['ttft_ms']-float(row['ttft_ms']))<1e-6
        assert t['metadata']['conversation_id']==label
        dg=g.get('decode_guard_decision');phase=dg.get('phase') if isinstance(dg,dict) else None
        if isinstance(dg,dict):anchors.add(dg['AnchorAt'])
        summary[row['cache_status']]+=1;summary['phase_'+str(phase)]+=1
        if phase in ('fit','calibration'):
            summary['fitcal_redirected' if dg.get('redirected') else 'fitcal_not_redirected']+=1
        if dg:
            summary['redirected_'+str(phase)]+=int(dg.get('redirected') is True)
            summary['guard_reason_'+str(dg.get('reason'))]+=1
        ob=g.get('gateway_observation') or {};attempts=ob.get('attempts') or []
        pre=ns_point(attempts[0],'adapter_dispatch') if attempts else None
        start=point(g.get('semantic_overlap_do_start_elapsed_ns'));ret=point(g.get('semantic_overlap_do_return_elapsed_ns'))
        first=ns_point(ob,'upstream_first_visible');flush=ns_point(ob,'downstream_first_visible_flush_return')
        header_wait=diff(ret,pre);header_to_first=diff(first,ret);first_to_flush=diff(flush,first)
        top=g.get('phase_segments') or {};stage=c['raw_stage_records'][0] if c.get('raw_stage_records') else None
        node=g.get('backend_id') if stage else None
        if row['cache_status']=='MISS':
            assert c['Do_calls']==len(c['raw_stage_records'])==len(attempts)==1
            assert stage['backend_id']==node and stage['status']=='completed'
            assert isinstance(dg,dict) and dg['Chosen']==node
            if all(finite(v) for v in (pre,ret,first,flush)):
                checks['GW_complete_chain']+=1
                if not (pre<=ret<=first<=flush):errors.append({'rid':rid,'kind':'GW_event_order'})
                err=abs((pre+header_wait+header_to_first+first_to_flush)-flush)
                max_error['GW_telescoping_ms']=max(max_error['GW_telescoping_ms'],err)
            for name,a,b in [('GW_DoStart_vs_dispatch_ms',start,pre),
                ('GW_Do_wait_vs_phase_headers_ms',header_wait,top.get('upstream_headers_ms')),
                ('GW_header_to_first_vs_phase_first_ms',header_to_first,top.get('first_token_ms')),
                ('GW_first_vs_flat_ns_ms',first,point(g.get('first_visible_ttft_ns')))]:
                if finite(a) and finite(b):
                    checks[name]+=1;max_error[name]=max(max_error[name],abs(a-b))
                    if abs(a-b)>1e-3:errors.append({'rid':rid,'kind':name,'difference_ms':a-b})
            implied=diff(g.get('decode_guard_observed_t_ms'),diff(first,pre))
            if finite(implied):selected_to_do.append(implied)
            for name,left,right in [('Mock_queue_wall_vs_endpoints_ms','queue_end_elapsed_ms','queue_start_elapsed_ms'),
                                    ('Mock_prefill_wall_vs_endpoints_ms','prefill_end_elapsed_ms','prefill_start_elapsed_ms')]:
                wall=stage['queue_wall_ms' if name.startswith('Mock_queue') else 'prefill_wall_ms']
                delta=stage[left]-stage[right]-wall
                checks[name]+=1;max_error[name]=max(max_error[name],abs(delta))
            assert stage['first_content_elapsed_ms']>=stage['prefill_end_elapsed_ms']
            if g.get('decode_guard_observation_submitted'):
                summary['submitted_'+str(phase)]+=1
                d=stage['decode_wall_ms']/stage['output_work_units']
                assert abs(d-g['decode_guard_observed_d_ms'])<1e-6
            for n in dg.get('nodes',[]):
                phase_nodes[(phase,n['instance_id'],'FitSamples')]=max(phase_nodes[(phase,n['instance_id'],'FitSamples')],n.get('FitSamples',0))
                phase_nodes[(phase,n['instance_id'],'CalibrationSamples')]=max(phase_nodes[(phase,n['instance_id'],'CalibrationSamples')],n.get('CalibrationSamples',0))
        else:
            assert row['cache_status']=='HIT' and c['Do_calls']==0 and not c.get('raw_stage_records')
        chosen=next((n for n in dg.get('nodes',[]) if n['instance_id']==node),{}) if dg else {}
        by_label[label]={'arm':index,'label_id':label,'text_sha256':row['text_sha256'],'cohort':row['cohort'],
            'request_id':rid,'client_uuid':uid,'cache_status':row['cache_status'],'native_TTFT_ms':native.native_value(t,'time_to_first_token'),
            'client_first_body_TTFT_ms':decoded['ttft_ms'],'guard_phase':phase,'guard_sequence':dg.get('sequence') if dg else None,
            'guard_AnchorAt':dg.get('AnchorAt') if dg else None,'guard_SelectedAt':dg.get('SelectedAt') if dg else None,
            'guard_redirected':dg.get('redirected') if dg else None,'guard_reason':dg.get('reason') if dg else None,
            'guard_original':dg.get('Original') if dg else None,'guard_chosen':dg.get('Chosen') if dg else None,
            'guard_observation_submitted':g.get('decode_guard_observation_submitted'),
            **{'chosen_node_'+k:chosen.get(k) for k in ('raw_inflight','reserved','projected_inflight','occupancy_band','FitSamples','CalibrationSamples','TMS','DMS','ErrorTMS','ErrorDMS','supported','reason')},
            'node':node,'actual_Do':c['Do_calls'],'semantic_reason':g.get('semantic_reason'),
            'GW_preDo_ms':pre,'GW_DoReturn_ms':ret,'GW_Do_wait_ms':header_wait,'GW_header_to_first_ms':header_to_first,
            'GW_first_upstream_body_ms':first,'GW_first_downstream_flush_ms':flush,'GW_upbody_to_flush_ms':first_to_flush,
            'GW_guard_observed_TMS':g.get('decode_guard_observed_t_ms'),
            'GW_implied_SelectedAt_to_Do_ms':diff(g.get('decode_guard_observed_t_ms'),diff(first,pre)),
            'Mock_queue_ms':stage.get('queue_wall_ms') if stage else None,
            'Mock_prefill_ms':stage.get('prefill_wall_ms') if stage else None,
            'Mock_first_body_ms':stage.get('first_content_elapsed_ms') if stage else None,
            'Mock_postprefill_to_first_ms':diff(stage.get('first_content_elapsed_ms'),stage.get('prefill_end_elapsed_ms')) if stage else None,
            'Mock_decode_wall_ms':stage.get('decode_wall_ms') if stage else None,
            'gateway_log_line':logline,'native_raw_line':rawline,'native_trace_line':traceline}
    assert len(anchors)==1
    return by_label,{'arm':index,'requests':len(rows),'counts':dict(summary),'AnchorAt':next(iter(anchors)),
        'same_gateway_clock_checks':dict(checks),'maximum_absolute_difference_ms':dict(max_error),'boundary_field_differences_above1us':errors,
        'GW_implied_SelectedAt_to_Do_ms':stats(selected_to_do),
        'visible_node_sample_maxima_by_phase':[{'phase':k[0],'node':k[1],'kind':k[2],'max_visible':v} for k,v in phase_nodes.items()],
        'global_accepted_fit_calibration_counts':'UNKNOWN; submitted is not accepted and visible-cell maxima are not global totals'},batch


def main():
    output=HERE/'recheck-02'
    if output.exists():raise FileExistsError('Preserve prior diagnosis')
    native=load_native();arms={};armchecks=[];batches=[]
    for index in range(1,5):arms[index],review,batch=extract(index,native);armchecks.append(review);batches.append(batch)
    aggregate={i:read(batches[i-1]/'artifacts/profile_export_aiperf.json')['time_to_first_token']['p99'] for i in range(1,5)}
    expected=[{'LOST_HIT':35,'BOTH_MISS_SAME_NODE':749,'BOTH_MISS_SWITCH_NODE':582,'GAIN_HIT':257,'BOTH_HIT':479},
              {'LOST_HIT':81,'BOTH_MISS_SAME_NODE':789,'BOTH_MISS_SWITCH_NODE':525,'GAIN_HIT':235,'BOTH_HIT':407}]
    allrows=[];group_rows=[];pair_summaries=[]
    metrics=('native_TTFT_ms','client_first_body_TTFT_ms','GW_preDo_ms','GW_Do_wait_ms','GW_header_to_first_ms',
             'GW_first_downstream_flush_ms','Mock_queue_ms','Mock_prefill_ms','Mock_postprefill_to_first_ms','Mock_first_body_ms')
    for number,(oi,pi) in enumerate(PAIRS,1):
        common=sorted(set(arms[oi])&set(arms[pi]));paired=[];line=aggregate[oi];p_line=aggregate[pi]
        for label in common:
            o,p=arms[oi][label],arms[pi][label];assert (o['text_sha256'],o['cohort'])==(p['text_sha256'],p['cohort'])
            if o['cache_status']=='HIT':group='BOTH_HIT' if p['cache_status']=='HIT' else 'LOST_HIT'
            elif p['cache_status']=='HIT':group='GAIN_HIT'
            else:group='BOTH_MISS_SAME_NODE' if o['node']==p['node'] else 'BOTH_MISS_SWITCH_NODE'
            row={'pair':number,'label_id':label,'group':group,'cohort':o['cohort'],
                 'primary_O_native_P99_ms':line,'P_own_native_P99_ms':p_line,
                 'primary_crossing':classify(o['native_TTFT_ms'],p['native_TTFT_ms'],line),
                 'secondary479_crossing':classify(o['native_TTFT_ms'],p['native_TTFT_ms'],479),
                 'P_gt_own_native_P99':p['native_TTFT_ms']>p_line,
                 'FIT_FIT':o['guard_phase']==p['guard_phase']=='fit',
                 'CAL_CAL':o['guard_phase']==p['guard_phase']=='calibration',
                 'EVAL_EVAL':o['guard_phase']==p['guard_phase']=='evaluation',
                 'BOTH_GUARD_PHASE_CHANGED':o['guard_phase'] is not None and p['guard_phase'] is not None and o['guard_phase']!=p['guard_phase'],
                 'ANY_SIDE_FITCAL':o['guard_phase'] in ('fit','calibration') or p['guard_phase'] in ('fit','calibration'),
                 'P_FITCAL':p['guard_phase'] in ('fit','calibration')}
            for prefix,value in (('O',o),('P',p)):
                row.update({prefix+'_'+k:v for k,v in value.items() if k not in ('arm','label_id','cohort')})
            row.update({'P_minus_O_'+key:diff(p[key],o[key]) for key in metrics})
            paired.append(row)
        counts=dict(Counter(row['group'] for row in paired));assert counts==expected[number-1],counts
        pair_summaries.append({'pair':number,'O_arm':oi,'P_arm':pi,'common_N':len(paired),'groups':counts,
          'primary_threshold_native_O_full_precision':line,'P_own_threshold_native_full_precision':p_line,
          'primary_crossing_counts':dict(Counter(r['primary_crossing'] for r in paired)),
          'secondary479_crossing_counts':dict(Counter(r['secondary479_crossing'] for r in paired)),
          'common_P_above_own_native_P99':sum(r['P_gt_own_native_P99'] for r in paired),
          'all_P_window_above_own_native_P99':sum(v['native_TTFT_ms']>p_line for v in arms[pi].values()),
          'strata_counts':{key:sum(r[key] for r in paired) for key in ('FIT_FIT','CAL_CAL','EVAL_EVAL','BOTH_GUARD_PHASE_CHANGED','ANY_SIDE_FITCAL','P_FITCAL')}})
        for group in counts:
            for stratum in ('ALL','FIT_FIT','CAL_CAL','EVAL_EVAL','BOTH_GUARD_PHASE_CHANGED','ANY_SIDE_FITCAL','P_FITCAL'):
                part=[r for r in paired if r['group']==group and (stratum=='ALL' or r[stratum])]
                if not part:continue
                group_rows.append({'pair':number,'group':group,'stratum':stratum,'N':len(part),
                   'O_node_to_P_node':dict(Counter(str(r['O_node'])+'->'+str(r['P_node']) for r in part)),
                   'primary_crossings':dict(Counter(r['primary_crossing'] for r in part)),
                   'P_gt_own_native_P99':sum(r['P_gt_own_native_P99'] for r in part),
                   'deltas':{key:stats(r['P_minus_O_'+key] for r in part) for key in metrics},
                   'O':{key:stats(r['O_'+key] for r in part) for key in metrics},
                   'P':{key:stats(r['P_'+key] for r in part) for key in metrics}})
        allrows+=paired
    output.mkdir()
    target=output/'independent-common-timing.csv.gz'
    if target.exists():raise FileExistsError('Preserve prior diagnosis')
    fields=list(dict.fromkeys(k for row in allrows for k in row))
    with gzip.open(target,'wt',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(allrows)
    summary={'schema':'closed_OPPO_independent_clock_guard_group_review_v1','reviewed_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
      'source':'dp30v3 only; no old D27/46','all_native_requests':sum(len(x) for x in arms.values()),'pairs':pair_summaries,
      'arm_clock_guard_checks':armchecks,'group_stratum_statistics':group_rows,
      'selection':'All4139 common issued inputs retained including below-line controls; strata overlap and never replace whole populations.',
      'interpretation':['Gateway preDo + Do_wait + DoReturn_to_upstream_first_body + upstream_to_downstream_flush telescopes within one handler monotonic clock.',
       'DoReturn is the actual Adapter.Do return event for successful streaming response acquisition, not an invented first-header callback.',
       'Mock queue/prefill/postprefill-to-first-body are nested separate-clock facts, not terms to add to the gateway/client chain.',
       'HIT has no actual origin guard phase; preserve null. Serialized SelectedAt/AnchorAt have lost Go monotonic components; logged phase is authoritative.',
       'DoStart, adapter_dispatch, legacy phase headers/first-token intervals are separately sampled boundaries; small observed differences are retained, not normalized away.',
       'Observed TMS starts at SelectedAt before Adapter.Do; TMS minus upstream-first-minus-Do gives an implied same-gateway selection-to-dispatch interval, not a clock error.',
       'Fit/calibration retain S1 and do not redirect. Submitted callback and visible-cell counts do not prove a global accepted sample total.',
       'Paired fixed input under different cache/queue/training histories shows association, not individual causal treatment effects.'],
      'new_services_RPC_load_Go_ledger_or_original_evidence_changes':0,
      'evidence_SHA256':{str(choose(path)):sha(path) for batch in batches for path in
        (batch/'native/gateway.stdout.log',batch/'backend-cost-verification.json',batch/'artifacts/profile_export_raw.jsonl',batch/'artifacts/profile_export.jsonl',batch/'artifacts/profile_export_aiperf.json')}}
    (output/'timing-review.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'requests':summary['all_native_requests'],'pairs':pair_summaries,
      'GW_boundary_field_differences_above1us':[len(a['boundary_field_differences_above1us']) for a in armchecks],
      'output':str(output/'timing-review.json'),'new_load':0}))


if __name__=='__main__':main()
