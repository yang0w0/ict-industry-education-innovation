"""Complete native tables plus queue-specific B24/B25 comparisons, closed only."""
import csv
import gzip
import html
import json
import math
from pathlib import Path
import statistics
import sys
import types

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
from helpers import save,sha
import bench


def read(path):
    path=Path(path)
    if not path.exists():path=Path(str(path)+'.gz')
    opener=gzip.open if path.suffix=='.gz' else open
    with opener(path,'rt',encoding='utf-8') as f:return json.load(f)


source=(BASE/'overhead-c64-20261105/report.py').read_text('utf-8')
old='BASE / f\'{"ov05m3" if kind=="min" else "ov05"}/a{index:02d}\''
assert source.count(old)==1
source=source.replace(old,"runtime_root(index)")
anchor='    summary, detail = original.arm(batch, verification, batch/\'record-end-observation-verification.json\')'
assert source.count(anchor)==1
source=source.replace(anchor,"    if not verification.exists(): verification=Path(str(verification)+'.gz')\n"+anchor)
source=source.replace("('admission','embedding','vector','rerank')","('admission','embedding','vector','rerank','metadata')")
reporter=types.ModuleType('_queue_same_native_tables');reporter.__file__=str(BASE/'overhead-c64-20261105/report.py')
exec(compile(source,reporter.__file__+'::new-owned-queue-roots','exec'),reporter.__dict__)
reporter.HERE=HERE;reporter.read=read;reporter.original.read=read
def runtime_root(index):
    return BASE / (f'q25f3/a{index-4:02d}' if index>4 else f'{"q25r2" if index in (3,4) else "q25"}/a{index:02d}')
reporter.runtime_root=runtime_root


def main():
    arms=[]
    for i,k in enumerate(('B24','B25','B25','B24','B24','B25'),1):
        a=reporter.arm(i,k)
        if a is not None:arms.append(a)
    comparisons=[];mapped={a['index']:a for a in arms}
    def value(a,key):
        if key in ('TTFT_mean','TTFT_P95','TTFT_P99'):return a['native_TTFT_ms'][{'TTFT_mean':'avg','TTFT_P95':'p95','TTFT_P99':'p99'}[key]]
        if key=='TPOT_all_mean':return a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg']
        if key=='NEW_window_P99':return a['groups']['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99']
        if key=='RPS':return a['native_request_throughput']['avg']
        if key=='completed':return a['issued']
    for order,(x,y) in enumerate(((1,2),(4,3),(5,6)),1):
        if x not in mapped or y not in mapped:continue
        for key in ('TTFT_mean','TTFT_P95','TTFT_P99','TPOT_all_mean','NEW_window_P99','RPS','completed'):
            control,candidate=value(mapped[x],key),value(mapped[y],key)
            comparisons.append({'order':order,'matching_observer_primary_pair':x!=1,'metric':key,'B24_arm':x,'B25_arm':y,'B24':control,'B25':candidate,'change_B25_minus_B24':candidate-control,'relative_change':(candidate-control)/control})
    failures=[{'experiment':'q25/a03','result':read(BASE/'q25/a03/result.json'),
               'resource_failure':read(BASE/'q25/a03/batches/c064-gateway/live-inventory-failure.json'),
               'charged_seconds':250,'valid_performance_arm':False}]
    result={'schema':'queue_C64_B24_B25_v1','arms':arms,'comparisons':comparisons,'completed_arms':len(arms),'invalid_attempts':failures,
            'matching_observer_primary_arms':[3,4,5,6],'initial_pair_retained':[1,2],
            'charged_seconds':bench.charged(),'round_charge_seconds':bench.charged()-44512,'protected_seconds':14640,
            'unreserved_remaining_seconds':86400-bench.charged()-14640,'formal_pairs_added':0}
    save(HERE/'SUMMARY.json',result);reporter.write_csv(HERE/'comparisons.csv',comparisons)
    headers=['arm','variant','N','TTFT avg','P95','P99','all TPOT avg','NEW TPOT P99','RPS','backend calls','backend work','unused HIT calls']
    keyrows=[[a['index'],a['variant'],a['issued'],a['native_TTFT_ms']['avg'],a['native_TTFT_ms']['p95'],a['native_TTFT_ms']['p99'],
              a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],a['groups']['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99'],
              a['native_request_throughput']['avg'],a['real_backend_calls'],a['backend_work_Mock_units'],a['unused_backend_calls_for_HIT']] for a in arms]
    reporter.write_csv(HERE/'key-metrics.csv',[dict(zip(headers,r)) for r in keyrows],headers)
    body=['<!doctype html><meta charset="utf-8"><title>C64排队优化对照</title><style>body{font:14px system-ui;margin:24px}table{border-collapse:collapse;margin:16px 0;font-size:12px}td,th{border:1px solid #bbb;padding:6px;white-space:nowrap}th{background:#e8eef8}pre{white-space:pre-wrap}details{margin:20px 0}</style>',
          '<h1>C64 B24/B25：排队、派发与端到端全指标</h1><p>每臂60秒、C64/w8/RP4，不截齐、不删尾、不循环。臂3/4（反序）与5/6（正序）使用完全相同修订库存观测器；最初臂1/2仍全部保留，不能通过排除其不利结果宣称成功。全部原生字段保留；N/A为原生未提供或不适用。Mock工作单位不是实际模型token。P99差值不是组件开销，重叠阶段不相加。</p>',
          reporter.table(headers,keyrows),reporter.table(list(comparisons[0]) if comparisons else [],[list(r.values()) for r in comparisons])]
    evidence=[]
    for a in arms:
        i=a['index'];batch=Path(a['source_native_json']).parent.parent
        native=read(a['source_native_json']);metrics=[{'metric':k,**v} for k,v in native.items() if isinstance(v,dict)]
        fields=list(dict.fromkeys(k for r in metrics for k in r))
        resource=read(batch/'window.json');launch=read(batch/'launch.json')
        meta=[]
        for line in gzip.open(batch/'native/gateway.stdout.log.gz','rt',encoding='utf-8'):
            try:r=json.loads(line)
            except json.JSONDecodeError:continue
            if r.get('msg')=='request' and (r.get('semantic_observation') or {}).get('metadata') is not None:
                meta.append({'request_id':r['request_id'],'phase':r['semantic_observation']['metadata'],
                             'reason':r.get('semantic_reason'),'cache_status':r.get('cache_status')})
        with (HERE/f'arm-{i:02d}/requests.csv').open(encoding='utf-8',newline='') as f:
            native_ids={r['response_request_id'] for r in csv.DictReader(f)}
        def meta_counts(rows):
            return {'operations':len(rows),'actual_RPC_started':sum(m['phase'].get('rpc_started') is True for m in rows),
                    'actual_RPC_returned':sum(m['phase'].get('rpc_done') is True for m in rows),
                    'final_reasons':dict(__import__('collections').Counter(m['reason'] for m in rows)),
                    'status_counts':dict(__import__('collections').Counter(m['phase']['status'] for m in rows))}
        metadata={'entered_including_initialization':len(meta),'actual_RPC_started':sum(m['phase'].get('rpc_started') is True for m in meta),
                  'actual_RPC_returned':sum(m['phase'].get('rpc_done') is True for m in meta),'status_counts':dict(__import__('collections').Counter(m['phase']['status'] for m in meta)),
                  'native':meta_counts([m for m in meta if m['request_id'] in native_ids]),
                  'initialization_or_non_native':meta_counts([m for m in meta if m['request_id'] not in native_ids]),
                  'scope':'Every direct metadata operation is non-shared; initialization shown separately in raw files. Full stage distributions use only selected native request IDs.'}
        a['metadata_observations']=metadata
        save(HERE/f'arm-{i:02d}/summary.json',a)
        paths={'native_JSON':Path(a['source_native_json']),'native_CSV':Path(a['source_native_csv']),
               'raw_JSONL':Path(a['raw_requests']),'raw_HTTP_trace':Path(a['raw_HTTP_trace']),
               'CLI':batch/'launch.json','window':batch/'window.json','resources':batch/'resources.jsonl'}
        evidence.append({'arm':i,'variant':a['variant'],'started_at_utc':resource['started_at_utc'],'native_started_at_utc':resource.get('benchmark_started_at_utc'),
                         'finished_at_utc':resource['finished_at_utc'],'CLI_argv_redacted':launch['argv'],
                         'runtime':read(batch.parent.parent/'protocol.json')['runtime_binary_sha256'],
                         **{k:str(p) for k,p in paths.items()},'sha256':{k:sha(p) for k,p in paths.items()}})
        body += [f'<details><summary>臂{i} {a["variant"]}：全部原生指标/分组/阶段/资源</summary>',
                 f'<p><a href="{Path(a["source_native_json"]).as_uri()}">原生JSON</a> · <a href="{Path(a["source_native_csv"]).as_uri()}">原生CSV</a> · <a href="arm-{i:02d}/native-all-metrics.csv">全字段CSV</a> · <a href="arm-{i:02d}/requests.csv">逐请求</a> · <a href="arm-{i:02d}/group-metrics.csv">全部分组</a></p>',
                 reporter.table(fields,[[r.get(k,'N/A (native not provided)') for k in fields] for r in metrics]),
                 reporter.table(['stage','kind',*reporter.STATS],[[r['stage'],r['kind'],*[r.get(k) for k in reporter.STATS]] for r in a['stage_distributions']]),
                 '<pre>'+html.escape(json.dumps({k:a[k] for k in ('completion_counts','cache_status_counts','cache_layer_counts','groups','metadata_observations','resources','unknown')},ensure_ascii=False,indent=2))+'</pre></details>']
    body += ['<h2>无效尝试（不进入性能比较，保留计费与原始证据）</h2><pre>'+html.escape(json.dumps(failures,ensure_ascii=False,indent=2))+'</pre>']
    save(HERE/'SUMMARY.json',result);save(HERE/'evidence-index.json',evidence);reporter.write_csv(HERE/'evidence-index.csv',evidence)
    (HERE/'complete-metrics.html').write_text('\n'.join(body),'utf-8')
    print(json.dumps({'completed':len(arms),'charged':bench.charged(),'metadata':[a.get('metadata_observations') for a in arms]}))


if __name__=='__main__':main()
