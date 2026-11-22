"""Native quantiles, same-request joins, decision-time routing and drainage audit."""
import argparse
import collections
import csv
import json
from pathlib import Path
from recompute import audit_arm, lines, stats

ROOT=Path(__file__).resolve().parents[1]


def analyze(arm,target=None):
    face='baseline' if (arm/'baseline').exists() else 'gateway'
    folder=arm/face
    # Decode each closed gateway log once; do not reread large decision arrays
    # separately for native joins, score evidence and shutdown acknowledgement.
    request_logs=list(lines(folder/'instance/gateway.log'))
    rows,s=audit_arm(folder,arm/'labels.jsonl',target,request_logs=request_logs)
    config=json.loads((folder/'instance/config.json').read_text('utf-8-sig'))
    strategy=config['routing']['strategy']
    tie_epsilon=config['routing'].get('tie_epsilon',.02)
    audited=json.loads((folder/'requests-audited.json').read_text('utf-8-sig'))
    backend_work=json.loads((folder/'backend-work-audited.json').read_text('utf-8-sig'))
    receipts=json.loads((folder/'receipt.json').read_text('utf-8-sig'))
    native=json.loads((folder/'aiperf/profile_export_aiperf.json').read_text('utf-8-sig'))
    byid={r['gateway_id']:r for r in rows}
    route_counts=collections.Counter();decisions=[];node_load=collections.defaultdict(list)
    for log in request_logs:
        row=byid.get(log.get('request_id'))
        if row is None:continue
        for e in log.get('route_decision_evidence',[]):
            scores={c['backend_id']:c for c in e['candidate_scores']}
            fields={(f['candidate_backend_id'],f['field']):f for f in e['fields']}
            def val(n,k):return fields.get((n,k),{}).get('value')
            selected=e['selected_backend'];c=scores.get(selected,{})
            if selected not in scores:continue
            for n in scores:
                node_load[n].append(dict(inflight=val(n,'effective_inflight'),queue=val(n,'queue_depth'),
                                         ttft=val(n,'ewma_ttft_ms')))
            fast=[n for n in scores if n.endswith(('-1','-2'))]
            slow=selected.endswith(('-3','-4'))
            tag=[]
            if slow:
                route_counts['slow_selected']+=1
                if not fast:tag.append('no_fast_eligible')
                elif any(val(n,'effective_inflight') is not None and val(n,'effective_inflight')<16
                         and val(n,'queue_depth')==0 for n in fast):tag.append('fast_eligible_below_queue_knee')
                else:tag.append('fast_at_or_above_queue_knee_or_unknown')
                known_fast=[n for n in fast if fields.get((n,'ewma_ttft_ms'),{}).get('valid')]
                selected_valid=fields.get((selected,'ewma_ttft_ms'),{}).get('valid')
                if not selected_valid or not known_fast:tag.append('missing_or_fallback_ttft')
                elif val(selected,'ewma_ttft_ms')>min(val(n,'ewma_ttft_ms') for n in known_fast):
                    tag.append('known_slower_at_decision')
                else:tag.append('prior_ttft_did_not_rank_slow')
                if fast and strategy=='weighted_cost':
                    f=min(fast,key=lambda n:scores[n]['cost'])
                    gap=c['cost']-scores[f]['cost']
                    if gap<=0:tag.append('slow_cost_no_higher_than_fast')
                    elif gap<=tie_epsilon+1e-8:tag.append('slow_inside_fast_tie_band')
                    else:tag.append('slow_over_fast_tie_band')
                elif fast:tag.append('non_weighted_strategy_cost_ranking_not_inferred')
                for x in tag:route_counts[x]+=1
            decisions.append(dict(gateway_id=row['gateway_id'],cohort=row['cohort'],cache=row['cache'],
                 selected=selected,slow=slow,tags=';'.join(tag),candidate_count=len(scores),
                 rejected=json.dumps(e['rejected_candidates'],ensure_ascii=False),
                 selected_cost=c['cost'],selected_prior_ttft=val(selected,'ewma_ttft_ms'),
                 best_fast_cost=min((scores[n]['cost'] for n in fast),default=None),
                 fast_max_inflight=max((val(n,'effective_inflight') for n in fast if val(n,'effective_inflight') is not None),default=None),
                 affinity=c['contributions'].get('affinity'),
                 configured_strategy=strategy,weighted_cost_ranking_applicable=strategy=='weighted_cost',
                 weighted_tie_epsilon=tie_epsilon if strategy=='weighted_cost' else None,
                 timestamp=e['decision_timestamp'],snapshot_timestamp=e['snapshot_timestamp']))
    tele=list(lines(folder/'telemetry.jsonl'))
    s['policy']=arm.name.split('-',1)[1]
    s['native_rps']=native['request_throughput']['avg']
    s['native_itl']=native.get('inter_token_latency')
    s['route_counts']=dict(route_counts)
    s['decision_coverage']=dict(requests=len(rows),decisions=len(decisions),
                                zero_affinity=sum(d['affinity']==0 for d in decisions),
                                nonzero_affinity=sum(d['affinity'] not in (None,0) for d in decisions))
    s['nodes']={}
    for i in range(1,5):
        nid=f'bench-0-{i}';mid=f'mock-{i}'
        visible=[r for r in audited if r['body_origin_node']==mid and r['generated_origin']]
        all_selected=[r for r in rows if r['node']==nid]
        samples=[node for t in tele for node in t['nodes'] if node['node_id']==mid]
        loads=node_load[nid]
        # Per-node RPS uses the same measured native wall window as total RPS.
        window=len(rows)/s['native_rps']
        s['nodes'][mid]=dict(selected_including_speculative=len(all_selected),
           visible_origin=len(visible),visible_origin_rps=len(visible)/window,
           visible_native_ttft=stats([r['native_ttft_ms'] for r in visible]),
           visible_native_itl_ms=stats([r['itl_ms'] for r in all_selected if r['cache'] in ('MISS','DISABLED')]),
           visible_receive_tpot_ms=stats([r['receive_tpot_ms'] for r in visible]),
           mock_decode_ms_per_work_unit=stats([r['mock_decode_wall_per_work_unit_ms'] for r in visible]),
           decision_inflight=stats([x['inflight'] for x in loads]),
           sampled_inflight=stats([n['inflight'] for n in samples]),
           sampled_inflight_max=max((n['inflight'] for n in samples),default=None),
           sampled_waiting_max=max((n['waiting'] for n in samples),default=None),
           decision_queue_max=max((x['queue'] for x in loads if x['queue'] is not None),default=None),
           actual_mock_queue_wall_ms=stats([w.get('queue_wall_ms') for w in backend_work['records'] if w['backend_id']==mid]),
           actual_visible_queue_wall_ms=stats([w.get('queue_wall_ms') for w in backend_work['records'] if w['backend_id']==mid and w['classification']=='visible_origin']),
           rejected=receipts['final_status'][i-1]['rejected']-receipts['initial_status'][i-1]['rejected'],
           final_inflight=receipts['final_status'][i-1]['inflight'])
    backgrounds=[]
    for log in request_logs:
        if log.get('msg') in ('semantic_shutdown_complete','semantic_shutdown_failed') or 'shutdown' in log.get('msg',''):
            backgrounds.append(log)
    s['shutdown_logs']=backgrounds
    s['arm_process_closures']=receipts.get('process_closures')
    s['backend_work']=backend_work
    s['backend_work'].pop('records',None)
    s['all_existing_checks_pass']=json.loads((folder/'analysis.json').read_text('utf-8-sig'))['all_checks_pass']
    return rows,s,decisions


def main():
    ap=argparse.ArgumentParser();ap.add_argument('batch',type=Path);ap.add_argument('--target',type=float)
    ap.add_argument('--include-recovered',action='store_true')
    args=ap.parse_args();out=args.batch/'recomputed';out.mkdir(exist_ok=True)
    result={};pooled=collections.defaultdict(list);all_rows=[];all_decisions=[]
    for arm in sorted(args.batch.iterdir()):
        if not arm.is_dir():continue
        recovered=False
        if not (arm/'RESULT.json').exists():
            if not (args.include_recovered and ((arm/'RECOVERED-ANALYSIS.json').exists() or (args.batch/'RECOVERED-ANALYSIS.json').exists()) and
                    (arm/'gateway/analysis.json').exists()):continue
            recovered=True
        rows,s,d=analyze(arm,args.target);result[arm.name]=s;pooled[s['policy']]+=rows
        s['recovered_postprocessor_only']=recovered
        s['original_batch_failed']=(args.batch/'FAILED.json').exists()
        all_rows += [dict(arm=arm.name,**r) for r in rows]
        all_decisions += [dict(arm=arm.name,**x) for x in d]
    assert result, 'No native arm qualified for analysis; inspect retained startup/postprocessor evidence'
    result['pooled']={k:dict(n=len(v),ttft=stats([r['native_ttft_ms'] for r in v]),
                              correct_l3=sum(r['correct_reuse'] and r['layer']=='L3' for r in v),
                              repeat=sum(r['cohort']=='REPEAT' for r in v),
                              native_over=sum(r['native_over_target'] is True for r in v) if args.target else None,
                              http_errors=sum(r['http_status']!=200 for r in v),
                              wrong_reuse=sum(r['wrong_reuse'] for r in v)) for k,v in pooled.items()}
    (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    for name,rows in [('requests',all_rows),('decisions',all_decisions)]:
        if rows:
            with (out/(name+'.csv')).open('w',newline='',encoding='utf-8-sig') as f:
                w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    print(json.dumps({k:{x:v[x] for x in ['n','ttft']} for k,v in result['pooled'].items()}))


if __name__=='__main__':main()
