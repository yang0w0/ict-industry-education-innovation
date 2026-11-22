"""Export compact review tables; missing observations remain empty, never zero."""
import csv
import collections
import argparse
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
read=lambda p:json.loads(p.read_text('utf-8-sig'))
ap=argparse.ArgumentParser();ap.add_argument('--ledger',default='analysis/local-arm-ledger.json');ap.add_argument('--suffix',default='');args=ap.parse_args()
ledger_path=(ROOT/args.ledger).resolve();assert ledger_path.is_relative_to(ROOT)
assert not any(x in args.suffix for x in ('/','\\',':'))
ledger=read(ledger_path)['arms']
arms=[];nodes=[];groups=[]
dispatch_coverage={}
role_path=ROOT/'analysis/wire-role-audit.json';role_nodes_path=ROOT/'analysis/wire-role-node-counts.json'
role_arms={(x['batch'],x['arm']):x['requests_with_explicit_invalid_delta_role'] for x in read(role_path)['arms']} if role_path.exists() else {}
role_nodes={(x['batch'],x['arm'],x['node']):x['strict_delta_role_violating_requests'] for x in read(role_nodes_path)['nodes']} if role_nodes_path.exists() else {}
for item in ledger:
    arm=ROOT/item['arm'];face=item['face']
    p=arm/face/'aiperf/profile_export_aiperf.json'
    if not p.exists():continue
    native=read(p);t=native['time_to_first_token'];itl=native['inter_token_latency']
    summary_path=arm.parent/'recomputed/summary.json'
    summary=read(summary_path).get(arm.name,{}) if summary_path.exists() else {}
    if arm.parent not in dispatch_coverage:
        request_path=arm.parent/'recomputed/requests.csv'
        if request_path.exists():
            with request_path.open(encoding='utf-8-sig',newline='') as f:
                dispatch_coverage[arm.parent]=collections.Counter(
                    (r['arm'],r['node'],r['cohort'],r['cache']) for r in csv.DictReader(f)
                    if r.get('dispatch_to_first_body_ms') not in (None,''))
        else:dispatch_coverage[arm.parent]=None
    arms.append(dict(batch=arm.parent.name,arm=arm.name,face=face,n=t['count'],
        TTFT_mean_ms=t['avg'],TTFT_P50_ms=t['p50'],TTFT_P95_ms=t['p95'],TTFT_P99_ms=t['p99'],
        native_mean_TPOT_ms=itl['avg'],native_TPOT_P99_ms=itl['p99'],
        native_RPS=native['request_throughput']['avg'],correct_L3=summary.get('correct_l3'),
        repeat_denominator=sum(x['n'] for x in summary.get('groups',[]) if x['cohort']=='REPEAT') if summary else None,
        wrong_reuse=summary.get('wrong_reuse'),NEW_reuse=summary.get('new_reuse'),
        HTTP_errors=summary.get('http_errors'),SSE_errors=summary.get('sse_errors'),
        current_zero_queue_stop=item['current_zero_queue_stop_pass'],pending=item['pending_semantic_tasks'],
        original_checks_pass=item['original_checks_pass'],recomputed_summary_available=bool(summary),
        binary_sha256=item['gateway_sha256']))
    arms[-1].update(ack_source=item.get('ack_source'),writeback_coverage=item.get('writeback_coverage'),l3_stores_before_shutdown=item.get('l3_stores_before_shutdown'))
    arms[-1].update(strict_delta_role_violating_requests=role_arms.get((arm.parent.name,arm.name)),SSE_error_contract='SSE_errors covers native JSON/terminal; strict delta role is separate')
    for node,d in summary.get('nodes',{}).items():
        nodes.append(dict(batch=arm.parent.name,arm=arm.name,node=node,
            selected_including_speculative=d['selected_including_speculative'],visible_origin=d['visible_origin'],
            visible_origin_RPS=d['visible_origin_rps'],
            visible_TTFT_mean_ms=d['visible_native_ttft'].get('mean'),visible_TTFT_P99_ms=d['visible_native_ttft'].get('p99'),
            visible_native_TPOT_mean_ms=d['visible_native_itl_ms'].get('mean'),
            mock_decode_ms_per_work_unit=d['mock_decode_ms_per_work_unit'].get('mean'),
            decision_inflight_P99=d['decision_inflight'].get('p99'),
            sampled_inflight_max=d['sampled_inflight_max'],sampled_waiting_max=d['sampled_waiting_max'],
            actual_queue_wall_P99_ms=d.get('actual_mock_queue_wall_ms',{}).get('p99'),
            rejected=d['rejected'],final_inflight=d['final_inflight'],
            assignment='Visible origin metrics exclude cache replay; selected count includes speculative calls'))
        nodes[-1]['strict_delta_role_violating_requests']=role_nodes.get((arm.parent.name,arm.name,node),0) if role_nodes else None
    for g in summary.get('groups',[]):
        target=summary.get('target_ms');n=g['n']
        over=g.get('over') if target is not None else None
        coverage=dispatch_coverage[arm.parent]
        measured=coverage[(arm.name,g['node'] or '',g['cohort'],g['cache'])] if coverage is not None else None
        dispatch_over=g.get('dispatch_over') if target is not None and measured else None
        groups.append(dict(batch=arm.parent.name,arm=arm.name,node=g['node'],cohort=g['cohort'],cache=g['cache'],n=n,
            target_ms=target,TTFT_P99_ms=g['ttft'].get('p99'),over=over,
            over_fraction=over/n if over is not None else None,
            dispatch_measured_n=measured,dispatch_over=dispatch_over,
            dispatch_over_fraction_when_measured=dispatch_over/measured if measured and dispatch_over is not None else None))
for name,rows in [('ARMS',arms),('NODES',nodes),('COHORTS',groups)]:
    p=ROOT/'analysis'/(name+args.suffix+'.csv')
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else ['UNKNOWN']);w.writeheader();w.writerows(rows)
print(json.dumps(dict(arms=len(arms),nodes=len(nodes),cohorts=len(groups))))
