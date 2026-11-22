"""Closed-only full native export and request/stage reports for C30 routing."""
import csv
import gzip
import html
import json
from pathlib import Path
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
    with (gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8')) as f:return json.load(f)

source=(BASE/'overhead-c64-20261105/report.py').read_text('utf-8')
old='BASE / f\'{"ov05m3" if kind=="min" else "ov05"}/a{index:02d}\''
assert source.count(old)==1
source=source.replace(old,"BASE / f'h30/a{index:02d}'").replace('c064-gateway','c030-gateway')
anchor="    summary, detail = original.arm(batch, verification, batch/'record-end-observation-verification.json')"
assert source.count(anchor)==1
source=source.replace(anchor,"    if not verification.exists(): verification=Path(str(verification)+'.gz')\n"+anchor)
module=types.ModuleType('_hetero_complete_tables');module.__file__=str(BASE/'overhead-c64-20261105/report.py')
exec(compile(source,__file__+'::same-native-tables','exec'),module.__dict__)
module.HERE=HERE;module.read=read;module.original.read=read

def main():
    arms=[]
    for i,kind in enumerate(('RR','DYN','DYN','RR'),1):
        a=module.arm(i,kind)
        if a is None:continue
        cost=read(BASE/f'h30/a{i:02d}/batches/c030-gateway/backend-cost-verification.json')
        native_rows=[r for r in cost['requests'] if not r.get('is_prime')]
        per_node={}
        for node in ('mock-a','mock-b'):
            records=[s for r in native_rows for s in r['raw_stage_records'] if s['backend_id']==node]
            per_node[node]={'origin_calls':len(records),'work_Mock_units':sum(r['output_work_units'] for r in records),
                            'queue_ms':module.distribution([r['queue_wall_ms'] for r in records]),
                            'prefill_ms':module.distribution([r['prefill_wall_ms'] for r in records])}
        a['per_node']=per_node
        save(HERE/f'arm-{i:02d}/summary.json',a);arms.append(a)
    comparisons=[]
    for order,(r,d) in enumerate(((1,2),(4,3)),1):
        rr=next((a for a in arms if a['index']==r),None);dy=next((a for a in arms if a['index']==d),None)
        if rr is None or dy is None:continue
        for name,get in (('TTFT_avg',lambda a:a['native_TTFT_ms']['avg']),('TTFT_P95',lambda a:a['native_TTFT_ms']['p95']),('TTFT_P99',lambda a:a['native_TTFT_ms']['p99']),
                         ('TPOT_all_mean',lambda a:a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg']),('NEW_window_P99',lambda a:a['groups']['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99']),
                         ('RPS',lambda a:a['native_request_throughput']['avg']),('completed',lambda a:a['issued'])):
            x,y=get(rr),get(dy);comparisons.append({'order':order,'metric':name,'RR':x,'DYN':y,'DYN_minus_RR':y-x,'relative_change':(y-x)/x})
    summary={'arms':arms,'comparisons':comparisons,'charged_seconds':bench.charged(),'round_charge_seconds':bench.charged()-46262,
             'protected_seconds':14640,'unreserved_seconds':86400-bench.charged()-14640,
             'scope':'Routing dependency group only; same full cache. Not direct D/O, not C64 acceptance.'}
    save(HERE/'SUMMARY.json',summary);module.write_csv(HERE/'comparisons.csv',comparisons)
    headers=['arm','routing','N','TTFT avg','P95','P99','all TPOT mean','NEW window P99','RPS','fast calls','slow calls']
    rows=[[a['index'],a['variant'],a['issued'],a['native_TTFT_ms']['avg'],a['native_TTFT_ms']['p95'],a['native_TTFT_ms']['p99'],
           a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],a['groups']['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99'],a['native_request_throughput']['avg'],a['per_node']['mock-a']['origin_calls'],a['per_node']['mock-b']['origin_calls']] for a in arms]
    module.write_csv(HERE/'key-metrics.csv',[dict(zip(headers,r)) for r in rows],headers)
    body=['<!doctype html><meta charset="utf-8"><title>C30快慢节点调度对照</title><style>body{font:14px system-ui;margin:24px}table{border-collapse:collapse}td,th{border:1px solid #aaa;padding:5px;white-space:nowrap}pre{white-space:pre-wrap}</style><h1>C30快慢节点：动态调度/轮询</h1><p>原生AIPerf C30/w8/RP4，每臂60秒；完整缓存相同。快120ms/8ms，慢240ms/16ms；其他Mock曲线、种子与分块规则相同。Mock工作单位不是真实模型token。缺测不补零，重叠阶段不相加。全部原生字段和单位原样保留。</p>',module.table(headers,rows)]
    index=[]
    for a in arms:
        i=a['index'];batch=Path(a['source_native_json']).parent.parent;native=read(a['source_native_json'])
        metrics=[{'metric':k,**v} if isinstance(v,dict) else {'metric':k,'native_value':v} for k,v in native.items()]
        fields=list(dict.fromkeys(k for r in metrics for k in r))
        paths={k:Path(a[k]) for k in ('source_native_json','source_native_csv','raw_requests','raw_HTTP_trace')}
        paths.update(CLI=batch/'launch.json',window=batch/'window.json',resources=batch/'resources.jsonl',protocol=batch.parent.parent/'protocol.json')
        index.append({'arm':i,'routing':a['variant'],**{k:str(v) for k,v in paths.items()},'sha256':{k:sha(v) for k,v in paths.items()}})
        body += [f'<details><summary>臂{i} {a["variant"]}全部指标</summary><p><a href="arm-{i:02d}/native-all-metrics.csv">全字段CSV</a> · <a href="arm-{i:02d}/requests.csv">逐请求</a> · <a href="arm-{i:02d}/group-metrics.csv">交叉分组</a></p>',
                 module.table(fields,[[r.get(k,'N/A (native not provided)') for k in fields] for r in metrics]),
                 module.table(['stage','kind',*module.STATS],[[r['stage'],r['kind'],*[r.get(k) for k in module.STATS]] for r in a['stage_distributions']]),
                 '<pre>'+html.escape(json.dumps({k:a[k] for k in ('per_node','groups','completion_counts','observed_read_marker_concurrency','cache_status_counts','cache_layer_counts','resources','unknown')},ensure_ascii=False,indent=2))+'</pre></details>']
    save(HERE/'evidence-index.json',index)
    (HERE/'complete-metrics.html').write_text('\n'.join(body),'utf-8')
    print(json.dumps({'completed_arms':len(arms),'charged':bench.charged(),'unreserved':summary['unreserved_seconds']}))

if __name__=='__main__':main()
