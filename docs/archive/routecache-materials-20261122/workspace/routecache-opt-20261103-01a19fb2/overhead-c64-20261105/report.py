"""Closed-arm native metric tables; all native fields and every request retained."""
import csv
from collections import Counter, defaultdict
import gzip
import html
import json
import math
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
import matrix_report_v1 as original
from helpers import sha, save
import bench

ORDER = ('D','F','F','D','F','min','min','F','F','legacy','legacy','F')
STATS = ('avg','min','max','p1','p5','p10','p25','p50','p75','p90','p95','p99','std','count','sum')


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def distribution(values):
    values = sorted(v for v in values if type(v) in (float,int) and math.isfinite(v))
    if not values:
        return {'count': 0, **{k: None for k in STATS if k != 'count'}}
    return {'count': len(values), 'avg': statistics.fmean(values), 'min': values[0], 'max': values[-1],
            'sum': sum(values), 'std': statistics.pstdev(values),
            **{p: values[math.ceil(float(p[1:])/100*len(values))-1] for p in STATS if p.startswith('p')}}


def rows(path):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        for line in stream:
            try:
                d = json.loads(line)
                if isinstance(d, dict):
                    yield d
            except json.JSONDecodeError:
                continue


def write_csv(path, records, columns=None):
    if columns is None:
        columns = list(dict.fromkeys(k for r in records for k in r))
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'wt', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for r in records:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()})


def arm(index, kind):
    root = BASE / f'{"ov05m3" if kind=="min" else "ov05"}/a{index:02d}'
    recovered=sorted(root.glob('result-recovered-v*.json'))
    statefile=recovered[-1] if recovered else root/'result.json'
    if not statefile.exists() or read(statefile)['state'] != 'complete':
        return None
    batch = root / ('batches/c064-direct' if kind=='D' else 'batches/c064-gateway')
    recovered=sorted(batch.glob('matrix-integrity-verification-recovered-v*.json'))
    verification=recovered[-1] if recovered else batch/'matrix-integrity-verification.json'
    summary, detail = original.arm(batch, verification, batch/'record-end-observation-verification.json')
    native = read(batch/'artifacts/profile_export_aiperf.json')
    gate = read(verification)
    physical = read(batch/'backend-cost-verification.json')
    by_server = {r['response_request_id'] if kind!='D' else r['client_uuid']: r for r in detail}
    stages = defaultdict(list)
    stage_records = []
    groups = defaultdict(list)
    for r in detail:
        if kind=='min':
            r['path'] = 'DISABLED'
        r['native_last_SSE_latency_ms'] = (r['last_SSE_perf_ns']-r['start_perf_ns'])/1e6
        for group in ('ALL',r['cohort'],r['path'],r['cohort']+'/'+r['path']):
            groups[group].append(r)
    for path in ('DIRECT_MOCK','MISS','DISABLED','L1','L2','L3','MERGED'):
        groups.setdefault(path,[])
        for cohort in ('NEW','REPEAT'):
            groups.setdefault(cohort+'/'+path,[])
    if kind!='D':
        for scalar in gate.get('gateway_scalar_observations',{}).get('scalar_records',[]):
            for field,value in (scalar.get('segments_ns') or {}).items():
                if type(value) in (int,float):
                    name='gateway_scalar/'+field
                    stages[name].append(value/1e6)
                    stage_records.append({'request_id':scalar['request_id'],'cohort':by_server[scalar['request_id']]['cohort'],
                                          'stage':name,'ms':value/1e6})
                elif field=='attempts' and isinstance(value,list):
                    for attempt in value:
                        for event,duration in attempt.items():
                            if type(duration) in (int,float):
                                stages['gateway_scalar/attempt/'+event].append(duration/1e6)
            semantic=scalar.get('semantic_observation') or {}
            for component in ('admission','embedding','vector','rerank'):
                observed=semantic.get(component) or {}
                for field in ('wait_ns','caller_ns','gate_wait_ns','shared_wait_ns','work_ns'):
                    value=observed.get(field)
                    if type(value) not in (int,float):
                        continue
                    if component!='admission' and field in ('caller_ns','work_ns') and observed.get('rpc_started') is not True:
                        continue
                    name=f'semantic/{component}/{field}'
                    stages[name].append(value/1e6)
                    stage_records.append({'request_id':scalar['request_id'],'cohort':by_server[scalar['request_id']]['cohort'],
                                          'stage':name,'ms':value/1e6})
        for r in rows(batch/'native/gateway.stdout.log.gz'):
            identity = r.get('request_id')
            if r.get('msg') != 'request' or identity not in by_server:
                continue
            for name, value in (r.get('phase_segments') or {}).items():
                if isinstance(value,dict):
                    value = value.get('ms')
                if type(value) in (int,float):
                    stages['gateway_phase/'+name].append(value)
                    stage_records.append({'request_id': identity, 'cohort': by_server[identity]['cohort'], 'stage': name, 'ms': value})
            # These are same-request monotonic offsets; preserve duration scope.
            for name in ('semantic_query_ms','queue_wait_ms','conn_wait_ms'):
                if type(r.get(name)) in (int,float):
                    stages['gateway_field/'+name].append(r[name])
    backend_units = backend_calls = wasted_units = wasted_calls = 0
    for row in physical.get('requests', []):
        if row.get('is_prime'):
            continue
        rid = row['request_id']
        client = by_server.get(rid)
        if client is None:
            raise ValueError('Native/backend identity missing in report')
        calls = row.get('Do_calls', row.get('actual_HTTP_requests'))
        backend_calls += calls or 0
        for raw, measured in zip(row['raw_stage_records'], row['observed_stage_costs']):
            units = raw['output_work_units']
            backend_units += units
            if client['cache_status']=='HIT':
                wasted_calls += 1
                wasted_units += units
            for name, value in measured.items():
                if value is not None:
                    stages['backend/'+name].append(value)
                    stage_records.append({'request_id':rid,'cohort':client['cohort'],'stage':'backend/'+name,'ms':value})
    group_stats = {name:{'requests':len(group), 'TTFT_ms':distribution([r['ttft_ms'] for r in group]),
                        'delivery_TPOT_ms_per_Mock_unit':distribution([r['tpot_ms_per_Mock_unit'] for r in group]),
                        'last_SSE_latency_ms':distribution([r['native_last_SSE_latency_ms'] for r in group]),
                        'output_Mock_units':sum(r['output_Mock_units'] for r in group)}
                   for name,group in groups.items()}
    out = HERE / f'arm-{index:02d}'
    out.mkdir(exist_ok=True)
    all_metrics = []
    for name, metric in native.items():
        if isinstance(metric,dict):
            all_metrics.append({'metric':name,**metric})
        else:
            all_metrics.append({'metric':name,'native_value':metric})
    columns = ['metric','unit',*STATS,*sorted(set(k for r in all_metrics for k in r)-{'metric','unit',*STATS})]
    csv_rows = [{k:r.get(k,'N/A (native not provided)') for k in columns} for r in all_metrics]
    write_csv(out/'native-all-metrics.csv', csv_rows, columns)
    write_csv(out/'requests.csv', detail)
    write_csv(out/'group-metrics.csv', [
        {'group':name,'metric':metric,'unit':'ms' if metric!='delivery_TPOT_ms_per_Mock_unit' else 'ms/Mock work unit',
         'method':'derived nearest_rank quantiles; request arithmetic mean',**value[metric]}
        for name,value in group_stats.items() for metric in ('TTFT_ms','delivery_TPOT_ms_per_Mock_unit','last_SSE_latency_ms')])
    def stage_kind(name):
        if 'prefill_interference' in name or 'batch_wait' in name:
            return 'proxy; not direct component cost or additive'
        if 'gate_wait' in name or 'queue' in name or 'shared_wait' in name or '/admission/wait' in name:
            return 'observed wait; may overlap'
        if name.startswith('semantic/'):
            return 'request-observed RPC interval; shared work can appear in multiple requests; not unique RPC count'
        if name.startswith('backend/'):
            return 'backend monotonic wall interval; sleep and nested intervals overlap'
        if name.startswith('gateway_scalar/'):
            return 'same-request monotonic boundary span; delivery spans include upstream waiting; finalize span is cleanup upper bound, not a writeback timer'
        return 'gateway monotonic wall interval; nested intervals may overlap'
    stage_stats = [{'stage':name,'kind':stage_kind(name),'unit':'ms',**distribution(v)} for name,v in sorted(stages.items())]
    write_csv(out/'stages.csv', stage_stats)
    write_csv(out/'stage-requests.csv.gz', stage_records)
    save(out/'native-all-metrics.json', native)
    summary.update(index=index,variant=kind,groups=group_stats,stage_distributions=stage_stats,
                   original_validated_scalar_distributions=summary['stage_ms'],
                   real_backend_calls=backend_calls,backend_work_Mock_units=backend_units,
                   unused_backend_calls_for_HIT=wasted_calls,unused_backend_units_for_HIT=wasted_units,
                   issued_native_credits=gate['native_counters'],
                   completion_counts={'issued':gate['native_counters']['issued'],
                                      'completed_including_errors':gate['native_counters']['completed_including_errors'],
                                      'successful_complete':gate['strict_result']['counts']['successful_complete'],
                                      'native_errors':gate['native_counters']['errors'],
                                      'cancelled':gate['native_counters']['cancelled'],
                                      'timeouts':0,'failed':0,
                                      'missing_request_records':gate['native_counters']['issued']-len(detail),
                                      'missing_TPOT':gate['native_counters']['issued']-gate['strict_result']['valid_tpot_requests'],
                                      'basis':'Accepted whole-population gate: every issued HTTP200, complete SSE, no trace error; stage missingness remains per-field coverage'},
                   cross_groups={k:len(v) for k,v in groups.items() if '/' in k},
                   cache_status_counts={name:sum(r['cache_status']==name for r in detail)
                                        for name in ('HIT','MISS','MERGED','DISABLED','BYPASS','ERROR')},
                   cache_layer_counts={name:sum((r['layer'] or '').upper()==name for r in detail)
                                       for name in ('L1','L2','L3')},
                   unknown={'full_HTTP_resource_release':None,'lock_contention':None,
                            'CPU_on_CPU_work_from_wall_phase':None,'connections_current_count':None},
                   source_native_json=str(batch/'artifacts/profile_export_aiperf.json'),
                   source_native_csv=str(batch/'artifacts/profile_export_aiperf.csv'),
                   raw_requests=str(batch/'artifacts/profile_export_raw.jsonl.gz'),
                   raw_HTTP_trace=str(batch/'artifacts/profile_export.jsonl.gz'),
                   table_csv=str(out/'native-all-metrics.csv'),request_csv=str(out/'requests.csv'))
    save(out/'summary.json', summary)
    return summary


def table(headers, records):
    escape = lambda x: html.escape('N/A' if x is None else str(x))
    return '<table><thead><tr>'+''.join('<th>'+escape(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join(
        '<tr>'+''.join('<td>'+escape(x)+'</td>' for x in row)+'</tr>' for row in records)+'</tbody></table>'


def main():
    arms = [a for i,k in enumerate(ORDER,1) if (a:=arm(i,k)) is not None]
    comparisons = []
    for name,pairs in [('D/F',[(1,2),(4,3)]),('F/min',[(5,6),(8,7)]),('F/legacy',[(9,10),(12,11)])]:
        mapped = {a['index']:a for a in arms}
        for repetition,(a,b) in enumerate(pairs,1):
            if a not in mapped or b not in mapped:
                continue
            x,y = mapped[a],mapped[b]
            for metric, xv,yv,target in (
                ('TTFT_P99_ms',x['native_TTFT_ms']['p99'],y['native_TTFT_ms']['p99'],.5),
                ('all_request_TPOT_arithmetic_mean',x['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],y['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],.2),
                ('NEW_generation_window_P99',x['groups']['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99'],y['groups']['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99'],.3)):
                comparisons.append({'comparison':name,'repetition':repetition,'reference_arm':a,'variant_arm':b,
                                    'metric':metric,'reference':xv,'variant':yv,'reduction':(xv-yv)/xv,
                                    'target_only_DO':target if name=='D/F' else None,
                                    'original_target_pass':(xv-yv)/xv>=target if name=='D/F' else None})
    result = {'schema':'native_C64_overhead_complete_tables_v1','arms':arms,'comparisons':comparisons,
              'completed_arms':len(arms),'planned_arms':12,'charged_seconds':bench.charged(),
              'budget_total_seconds':86400,'protected_seconds':14640,
              'unreserved_remaining_seconds':86400-bench.charged()-14640,
              'formal_pairs_added':0,'backend':'frozen Mock work units; no real-model token claim',
              'retained_failures':[{'root':str(BASE/'ov05/a06'),'stage':'Gateway startup configuration rejected',
                                    'native_AIPerf_started':False,'charged_seconds':250,'performance_metrics':None}],
              'definitions':'Native TTFT stats unchanged; derived per-request delivery TPOT arithmetic mean; derived quantiles nearest-rank. Wall phases overlap and cannot be summed; endpoint P99 differences are not component P99.',
              'known_limits':'Two AB/BA comparisons per factor, descriptive drift only; read marker before HTTP context exit; cache-disabled group boundary, no isolated component causal claim.'}
    save(HERE/'SUMMARY.json',result)
    write_csv(HERE/'comparisons.csv', comparisons)
    evidence=[]
    for a in arms:
        batch=Path(a['source_native_json']).parent.parent
        window=read(batch/'window.json')
        launch=read(batch/'launch.json')
        paths={'native_json':Path(a['source_native_json']),'native_csv':Path(a['source_native_csv']),
               'raw_jsonl_gz':Path(a['raw_requests']),'HTTP_trace_jsonl_gz':Path(a['raw_HTTP_trace']),
               'CLI':batch/'launch.json','window':batch/'window.json','resources':batch/'resources.jsonl'}
        evidence.append({'arm':a['index'],'variant':a['variant'],
                         'started_at_utc':window['started_at_utc'],'native_started_at_utc':window.get('benchmark_started_at_utc'),
                         'finished_at_utc':window['finished_at_utc'],'CLI_argv_redacted':launch['argv'],
                         'input_sha256':launch['inputs_sha256'],
                         **{k:str(p) for k,p in paths.items()},
                         'sha256':{k:sha(p) for k,p in paths.items()}})
    save(HERE/'evidence-index.json',evidence)
    write_csv(HERE/'evidence-index.csv',evidence)
    headers = ['arm','role','issued','TTFT avg','P50','P90','P95','P99','all TPOT avg','TPOT P50','TPOT P90','TPOT P95','TPOT P99','NEW TPOT P99','latency avg','RPS','observed peak','backends','backend units','HIT waste calls']
    keyrows = [[a['index'],a['variant'],a['issued'],*[a['native_TTFT_ms'][k] for k in ('avg','p50','p90','p95','p99')],
                *[a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit'][k] for k in ('avg','p50','p90','p95','p99')],a['groups']['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99'],
                read(a['source_native_json']).get('request_latency',{}).get('avg'),a['native_request_throughput'].get('avg'),
                a['observed_read_marker_concurrency'].get('peak'),a['real_backend_calls'],a['backend_work_Mock_units'],a['unused_backend_calls_for_HIT']] for a in arms]
    write_csv(HERE/'key-metrics.csv',[dict(zip(headers,row)) for row in keyrows],headers)
    body = ['<!doctype html><meta charset="utf-8"><title>RouteCache C64 全指标</title><style>body{font:14px system-ui;margin:24px;color:#18243a}table{border-collapse:collapse;margin:16px 0;font-size:12px}th,td{border:1px solid #cbd5e1;padding:6px;white-space:nowrap}th{background:#e8eef8;position:sticky;top:0}details{margin:16px 0}pre{white-space:pre-wrap}a{color:#174db1}</style>',
            '<h1>RouteCache C64 原生 AIPerf：全部指标与消融</h1>',
            '<p>每臂60秒，C64/w8/RP4；全部原生字段保留，N/A表示原生未提供或不适用。闭环完成数不截齐。Mock 工作单位与真实模型 token 分开。点击各臂查看全部指标、阶段和资源。<a href="evidence-index.json">全部原始JSON/CSV/逐请求/CLI/起止时间与SHA256索引</a>。另有一次 min 配置启动拒绝（原生未启动），计费250秒保留；一次禁用语义观测的后处理拒绝已离线重验，初始拒绝原件保留。</p>',
            table(headers,keyrows),'<h2>全部配对</h2>',table(list(comparisons[0]) if comparisons else [],[list(r.values()) for r in comparisons])]
    for a in arms:
        n=a['index'];native=read(a['source_native_json'])
        records=[(k,v) for k,v in native.items() if isinstance(v,dict)]
        fields=list(dict.fromkeys(['unit',*STATS,*[k for _,v in records for k in v]]))
        body += [f'<details><summary>臂 {n:02d} {a["variant"]}：全部原生指标/阶段/分组/资源</summary>',
                 f'<p><a href="{Path(a["source_native_json"]).as_uri()}">原生 JSON</a> · <a href="{Path(a["source_native_csv"]).as_uri()}">原生 CSV</a> · <a href="arm-{n:02d}/native-all-metrics.csv">完整指标 CSV</a> · <a href="arm-{n:02d}/requests.csv">逐请求 CSV</a> · <a href="{Path(a["raw_requests"]).as_uri()}">原始 JSONL.gz</a></p>',
                 table(['metric',*fields],[[k,*[v.get(f,'N/A (native not provided)') for f in fields]] for k,v in records]),
                 '<h3>直接阶段分布及代理量（ms）</h3>',table(['stage','kind',*STATS],[[r['stage'],r['kind'],*[r.get(s) for s in STATS]] for r in a['stage_distributions']]),
                 '<h3>NEW/REPEAT × 实际路径（派生分位数 nearest-rank）</h3>',
                 f'<p><a href="arm-{n:02d}/group-metrics.csv">全部分组统计 CSV</a></p>',
                 table(['group','N','TPOT avg','TPOT P50','TPOT P90','TPOT P95','TPOT P99','TTFT avg','TTFT P99'],[[k,v['requests'],*[v['delivery_TPOT_ms_per_Mock_unit'][s] for s in ('avg','p50','p90','p95','p99')],v['TTFT_ms']['avg'],v['TTFT_ms']['p99']] for k,v in a['groups'].items()]),
                 '<h3>资源与计数（原始统计）</h3><pre>'+html.escape(json.dumps({k:a[k] for k in ('resources','completion_counts','success_failed_errors','issued_native_credits','cache_status_counts','cache_layer_counts','cross_groups','unknown')},ensure_ascii=False,indent=2))+'</pre></details>']
    body.append('<p>'+html.escape(result['definitions']+' '+result['known_limits'])+'</p>')
    (HERE/'complete-metrics.html').write_text('\n'.join(body),'utf-8')
    print(json.dumps({'completed':len(arms),'charged':bench.charged(),'report':str(HERE/'complete-metrics.html')}))


if __name__=='__main__':
    main()
