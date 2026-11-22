"""Read-only raw-result index and standalone finite-load plots; run after load exits."""
import argparse
import csv
import json
from pathlib import Path


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=False)
    rows=[]
    for directory in sorted((args.root/'batches').iterdir()):
        result=directory/'independent-review.json'
        if not result.exists():
            continue
        item=json.loads(result.read_bytes())
        formal=item.get('phases',{}).get('formal',{})
        plan_path=directory/'plan.json'
        plan=json.loads(plan_path.read_bytes()) if plan_path.exists() else {}
        runtime_path=directory/'run/runtime-receipt.json'
        runtime=json.loads(runtime_path.read_bytes()) if runtime_path.exists() else {}
        rows.append(dict(cell=directory.name,arm=item['arm'],stage=plan.get('stage'),scenario=item.get('scenario'),
            seconds=item.get('formal_seconds'),planned_rps=item.get('rps'),
            experiment_valid=item.get('experiment_valid'),capacity_pass=item.get('capacity_pass'),
            all_business_planned=item.get('planned'),all_business_complete=item.get('complete_success'),
            formal_planned=formal.get('planned'),formal_success=formal.get('complete_success'),
            formal_failures=formal.get('failures'),formal_failure_rate=formal.get('failure_rate'),
            formal_failure_categories=json.dumps(formal.get('failure_categories'),sort_keys=True),
            actual_http_rate=formal.get('actual_HTTP_arrival_rate'),
            effective_throughput=formal.get('effective_throughput'),
            success_throughput=formal.get('complete_success_throughput'),
            success_TTFT_p50_ms=formal.get('TTFT_success_ms',{}).get('p50'),
            success_TTFT_p95_ms=formal.get('TTFT_success_ms',{}).get('p95'),
            success_TTFT_p99_ms=formal.get('TTFT_success_ms',{}).get('p99'),
            NEW_preregistered=formal.get('preregistered_NEW'),
            NEW_actual=formal.get('actual_NEW_generation_samples'),
            NEW_window_p99_ms_per_Mock_unit=formal.get('NEW_window_ms_per_Mock_workunit',{}).get('p99'),
            NEW_applicability=formal.get('NEW_window_applicability'),
            dispatch_lag_p99_ms=formal.get('dispatch_lateness_ms',{}).get('p99'),
            actual_inflight_peak=formal.get('actual_concurrency',{}).get('peak'),
            actual_inflight_mean=formal.get('actual_concurrency',{}).get('mean'),
            logical_peak_bytes=runtime.get('resources',{}).get('max_logical_bytes'),
            allocation_peak_bytes=runtime.get('resources',{}).get('max_allocated_bytes'),
            all_original_instances_exited=runtime.get('all_original_instances_exited'),
            unforced=runtime.get('unforced'),review=str(result.relative_to(args.root))))
    with (args.out/'all-batch-ledger.csv').open('x',encoding='utf-8-sig',newline='') as output:
        writer=csv.DictWriter(output,fieldnames=list(rows[0]))
        writer.writeheader();writer.writerows(rows)
    (args.out/'all-batch-ledger.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    figure,axes=plt.subplots(2,2,figsize=(12,8),layout='constrained')
    panels=[('success_TTFT_p99_ms','First nonempty TTFT P99 (ms; successes)'),
            ('NEW_window_p99_ms_per_Mock_unit','NEW window P99 (ms / Mock work unit)'),
            ('effective_throughput','Deadline-qualified complete throughput (req/s)'),
            ('formal_failure_rate','Failures / all planned requests')]
    selected=[row for row in rows if row['scenario']=='mixed' and row['seconds'] in (60,600)]
    colors={'D':'#64748b','G':'#2563eb','O':'#c2410c'}
    for axis,(key,title) in zip(axes.flat,panels):
        for arm in 'DGO':
            short=sorted((r for r in selected if r['arm']==arm and r['seconds']==60 and r[key] is not None),
                         key=lambda r:(r['planned_rps'],r['cell']))
            if short:
                axis.plot([r['planned_rps'] for r in short],[r[key] for r in short],
                    'o--',color=colors[arm],alpha=.65,label=arm+' 60s; separate original/ref probes')
            formal=[r for r in selected if r['arm']==arm and r['seconds']==600 and r[key] is not None]
            if formal:
                axis.scatter([r['planned_rps'] for r in formal],[r[key] for r in formal],
                    marker='*',s=125,color=colors[arm],label=arm+' 600s; each round separately')
            invalid=[r for r in short if not r['experiment_valid']]
            if invalid:
                axis.scatter([r['planned_rps'] for r in invalid],[r[key] for r in invalid],marker='x',color='red',s=90)
        axis.set_title(title);axis.set_xlabel('Same absolute planned arrival rate (RPS)')
        axis.grid(alpha=.2);axis.legend(fontsize=7)
    figure.suptitle('Frozen Mock only: failures retained; 60s probes are not 600s capacity confirmations',fontsize=11)
    figure.savefig(args.out/'load-latency-goodput-failures.png',dpi=180)
    plt.close(figure)
    print(json.dumps(dict(rows=len(rows),output=str(args.out),full_range_goal_complete=False)))


if __name__=='__main__':
    main()
