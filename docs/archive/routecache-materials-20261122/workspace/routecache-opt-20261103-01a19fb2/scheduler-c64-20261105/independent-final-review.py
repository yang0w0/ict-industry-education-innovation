"""Independent closed-arm table/population/gate checks; never starts load."""
from collections import Counter
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

BASE=Path(__file__).resolve().parent.parent
REPORT=BASE/'scheduler-c64-20261105-infra2'
issues=[];checks=0

def read(path):
    path=Path(path)
    if not path.exists():path=Path(str(path)+'.gz')
    with (gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8')) as f:return json.load(f)

def csvrows(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def check(ok,label):
    global checks
    checks+=1
    if not ok:issues.append(label)

def close(a,b,label):
    check(type(a) in (float,int) and type(b) in (float,int) and math.isfinite(a) and math.isfinite(b) and math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10),label)

def main():
    if read(BASE/'dispatch-owner.json').get('state')!='closed':raise RuntimeError('Read-only review waits for all owned load to close')
    summary=read(REPORT/'SUMMARY.json');verdict=read(REPORT/'verdict.json');reg=read(REPORT/'preregistration.json')
    arms={a['index']:a for a in summary['arms']}
    if set(arms)!={1,2,3,4}:raise RuntimeError('All four closed arms required')
    table={int(r['arm']):r for r in csvrows(REPORT/'key-metrics.csv')}
    outputs=[]
    for i,a in arms.items():
        native=read(a['source_native_json']);out=REPORT/f'arm-{i:02d}';rows=csvrows(out/'requests.csv')
        check(native==read(out/'native-all-metrics.json'),f'arm{i}: every native metric/unit/statistic preserved')
        check(a['native_TTFT_ms']==native['time_to_first_token'],f'arm{i}: TTFT untouched')
        n=len(rows);check(n==a['issued']==a['completion_counts']['issued']==a['completion_counts']['successful_complete'],f'arm{i}: all-request denominator')
        check(len({r['response_request_id'] for r in rows})==n,f'arm{i}: request IDs unique')
        check(len({r['label_id'] for r in rows})==n,f'arm{i}: input never looped')
        check(Counter(r['cohort'] for r in rows).total()==n and all(r['cohort'] in ('NEW','REPEAT') for r in rows),f'arm{i}: cohorts complete')
        for key in ('native_errors','cancelled','timeouts','failed','missing_request_records','missing_TPOT'):
            check(a['completion_counts'][key]==0,f'arm{i}: {key}')
        for col,key in (('TTFT avg','avg'),('P50','p50'),('P90','p90'),('P95','p95'),('P99','p99')):
            close(float(table[i][col]),native['time_to_first_token'][key],f'arm{i}: key table {col}')
        tpot=[float(r['tpot_ms_per_Mock_unit']) for r in rows]
        close(statistics.fmean(tpot),a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],f'arm{i}: all-request TPOT arithmetic mean')
        close(float(table[i]['all TPOT avg']),statistics.fmean(tpot),f'arm{i}: table TPOT')
        units=sum(int(r['output_Mock_units']) for r in rows)
        check(units==a['backend_work_Mock_units']==sum(v['work_Mock_units'] for v in a['per_node'].values()),f'arm{i}: full output workload')
        check(sum(v['origin_calls'] for v in a['per_node'].values())==n==a['real_backend_calls'],f'arm{i}: node call denominator')
        duration=native['benchmark_duration']['avg'];unit=native['benchmark_duration']['unit']
        if unit in ('ms','milliseconds'):duration/=1000
        elif unit not in ('s','sec','seconds'):raise ValueError('Unknown duration unit '+unit)
        close(units/duration,a['work_units_throughput'],f'arm{i}: work throughput denominator')
        check(a['native_request_throughput']==native['request_throughput'],f'arm{i}: native RPS field preserved; observation_duration differs from benchmark_duration')
        close(float(table[i]['RPS']),native['request_throughput']['avg'],f'arm{i}: native RPS table unchanged')
        resource=a['resources']['roles']['gateway']
        close(resource['observed_cpu_delta_sum_seconds']/n,a['gateway_cpu_seconds_per_success'],f'arm{i}: CPU denominator')
        check(resource['rss_sum_sample_peak_bytes']==a['gateway_peak_rss_bytes'],f'arm{i}: sampled RSS')
        raw_resource=next(r for r in read(REPORT/'independent-raw-resource-review.json') if r['arm']==i)
        close(resource['observed_cpu_delta_sum_seconds'],raw_resource['sampled_cpu_delta'],f'arm{i}: original resource PID-epoch CPU deltas')
        check(resource['rss_sum_sample_peak_bytes']==raw_resource['sampled_peak_rss_bytes'],f'arm{i}: original resource sampled RSS peak')
        switch=read(out/'switch-summary.json')
        check(switch['requests']==n==sum(switch['node_counts'].values()),f'arm{i}: switch full population')
        check(switch['top_one_percent_requests']==math.ceil(n*.01)==sum(switch['top_one_percent_nodes'].values()),f'arm{i}: tail denominator')
        close(switch['slow_requests_above_fast_node_max']/n,switch['slow_requests_above_fast_node_max_fraction_of_all'],f'arm{i}: descriptive slow fraction denominator')
        check(switch['reconstructed_tie_eligibility_violations']==0,f'arm{i}: chosen node in reconstructed tie band')
        outputs.append({'arm':i,'requests':n,'cohorts':dict(Counter(r['cohort'] for r in rows)),'output_units':units,
            'P99_ms':native['time_to_first_token']['p99'],'TPOT_all_mean':statistics.fmean(tpot),
            'RPS':native['request_throughput']['avg'],'CPU_seconds_per_success':a['gateway_cpu_seconds_per_success'],
            'sampled_peak_RSS_bytes':a['gateway_peak_rss_bytes'],'top_one_percent_nodes':switch['top_one_percent_nodes'],
            'slow_above_fast_max_fraction':switch['slow_requests_above_fast_node_max_fraction_of_all']})
    x,y=arms[1]['native_TTFT_ms']['p99'],arms[4]['native_TTFT_ms']['p99']
    noise=abs(x-y)/statistics.fmean((x,y));required=max(.05,2*noise)
    close(noise,verdict['baseline_noise_fraction'],'noise independently reconstructed')
    close(required,verdict['required_p99_gain_fraction'],'required gain independently reconstructed')
    metrics={
        'TTFT_P99_ms':(lambda a:a['native_TTFT_ms']['p99'],'gain',required),
        'TTFT_P50_ms':(lambda a:a['native_TTFT_ms']['p50'],'increase',reg['max_ttft_p50_regression_fraction']),
        'TTFT_P95_ms':(lambda a:a['native_TTFT_ms']['p95'],'increase',reg['max_ttft_p95_regression_fraction']),
        'TPOT_all_request_mean_ms_per_Mock_unit':(lambda a:a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],'increase',reg['max_all_request_mean_tpot_regression_fraction']),
        'native_success_RPS':(lambda a:a['native_request_throughput']['avg'],'decrease',reg['max_success_rps_regression_fraction']),
        'Mock_work_units_per_second':(lambda a:a['work_units_throughput'],'decrease',reg['max_work_units_throughput_regression_fraction']),
        'gateway_sampled_CPU_seconds_per_success':(lambda a:a['gateway_cpu_seconds_per_success'],'increase',reg['max_gateway_cpu_seconds_per_success_regression_fraction']),
        'gateway_sampled_peak_RSS_bytes':(lambda a:a['gateway_peak_rss_bytes'],'increase',reg['max_gateway_peak_rss_regression_fraction'])}
    for row in verdict['comparisons']:
        old,new=((1,2),(4,3))[row['pair']-1];getter,direction,limit=metrics[row['metric']]
        check(row['B24_arm']==old and row['S1_arm']==new,'pair arm identity '+row['metric'])
        close(getter(arms[old]),row['B24'],'pair original value '+row['metric'])
        close(getter(arms[new]),row['S1'],'pair candidate value '+row['metric'])
        close(limit,row['limit_fraction'],'frozen threshold '+row['metric'])
        check(direction==row['criterion'],'gate direction '+row['metric'])
        delta=(row['S1']-row['B24'])/row['B24'];close(delta,row['relative_change'],'pair delta '+row['metric'])
        if row['criterion']=='gain':ok=-delta>=required
        elif row['criterion']=='increase':ok=delta<=row['limit_fraction']
        else:ok=delta>=-row['limit_fraction']
        check(ok==row['passed'],'pair gate '+str(row['pair'])+'/'+row['metric'])
    check(len(verdict['comparisons'])==16,'two full eight-metric paired comparisons')
    check(noise<=reg['max_baseline_noise_fraction'] or 'baseline_P99_noise_exceeds_preregistered_limit' in verdict['failed_gates'],'baseline noise limit enforced')
    ledger=[json.loads(line) for line in (BASE/'load-ledger.jsonl').read_text('utf-8').splitlines()]
    charged=sum(r.get('charged_seconds',0)+r.get('inherited_charged_seconds',0) for r in ledger)
    close(charged,summary['charged_seconds'],'current ledger summed charges')
    close(86400-charged-14640,summary['unreserved_seconds'],'protected reserve intact')
    result={'passed':not issues,'checks':checks,'issues':issues,'arms':outputs,'baseline_noise_fraction':noise,
        'required_p99_gain_fraction':required,'charged_seconds':charged,'no_load_started':True,
        'review_scope':'Independent original native JSON preservation, complete per-request populations and arithmetic denominators, key table, paired gates, tail counts. CPU/RSS checked against independent original resource sample review. Native RPS uses AIPerf observation_duration, whereas frozen Mock-work throughput formula uses native benchmark_duration; both original fields/formula preserved.',
        'source_sha256':{name:hashlib.sha256((REPORT/name).read_bytes()).hexdigest() for name in ('SUMMARY.json','verdict.json','key-metrics.csv','switch-summary.json')}}
    (REPORT/'independent-final-review.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'passed':result['passed'],'checks':checks,'issues':issues,'charged':charged}))
    if issues:sys.exit(1)

if __name__=='__main__':main()
