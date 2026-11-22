"""Closed native populations only; preserve every native field and request."""
import csv
from collections import Counter, defaultdict
import gzip
import hashlib
import html
import json
from pathlib import Path
import re
import sys
import types

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
from helpers import save,sha
import bench

ORDER=('B24','S1','S1','B24')
CAMPAIGN=Path(json.loads((HERE/'plan.json').read_text('utf-8'))['campaign_root'])
SOURCE_EVIDENCE=Path(json.loads((HERE/'source-candidate-reference.json').read_text('utf-8'))['path']).parent

def read(path):
    path=Path(path)
    if not path.exists(): path=Path(str(path)+'.gz')
    with (gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8')) as f:return json.load(f)

def lines(path):
    path=Path(path)
    if not path.exists(): path=Path(str(path)+'.gz')
    with (gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8')) as f:
        for line in f:
            try:r=json.loads(line)
            except json.JSONDecodeError:continue
            if isinstance(r,dict):yield r

def completion_receipt(root):
    recovered=sorted(root.glob('revalidated-v*.json'),key=lambda p:int(re.search(r'-v(\d+)',p.name)[1]))
    if recovered:
        restored=recovered[-1]
        value=read(restored)
        if value.get('passed') is True and value.get('state')=='complete' and value.get('new_business_requests')==0:return restored
        return None
    original=root/'result.json'
    if original.exists() and read(original).get('state')=='complete':return original
    return None

def load_tables():
    path=BASE/'overhead-c64-20261105/report.py'
    source=path.read_text('utf-8')
    old='BASE / f\'{"ov05m3" if kind=="min" else "ov05"}/a{index:02d}\''
    assert source.count(old)==1
    source=source.replace(old,"CAMPAIGN / f'a{index:02d}'")
    old_check="    if not statefile.exists() or read(statefile)['state'] != 'complete':\n        return None"
    assert source.count(old_check)==1
    source=source.replace(old_check,"    if completion_receipt(root) is None:\n        return None")
    source=source.replace("if kind=='min':", "if r.get('cache_status')=='DISABLED':")
    anchor="    summary, detail = original.arm(batch, verification, batch/'record-end-observation-verification.json')"
    assert source.count(anchor)==1
    source=source.replace(anchor,"    receipt=completion_receipt(root)\n    if receipt.name.startswith('revalidated-v'):\n        revision=receipt.stem.split('-v')[-1]\n        restored=root/('revalidation-v'+revision)/('matrix-integrity-verification-v'+revision+'.json.gz')\n        if restored.exists(): verification=restored\n    if not verification.exists(): verification=Path(str(verification)+'.gz')\n"+anchor)
    module=types.ModuleType('_scheduler_native_tables');module.__file__=str(path)
    exec(compile(source,str(path)+'::scheduler-adapter','exec'),module.__dict__)
    module.HERE=HERE;module.CAMPAIGN=CAMPAIGN;module.read=read;module.original.read=read;module.completion_receipt=completion_receipt
    return module

def per_node(cost, by_request, distribution):
    output={}
    for node in ('mock-a','mock-b'):
        records=[(r,s) for r in cost['requests'] if not r.get('is_prime') for s in r['raw_stage_records'] if s['backend_id']==node]
        output[node]={'origin_calls':len(records),'work_Mock_units':sum(s['output_work_units'] for _,s in records),
            'queue_ms':distribution([s['queue_wall_ms'] for _,s in records]),
            'prefill_ms':distribution([s['prefill_wall_ms'] for _,s in records]),
            'decode_ms':distribution([s['decode_wall_ms'] for _,s in records]),
            'client_TTFT_ms':distribution([by_request[r['request_id']]['ttft_ms'] for r,_ in records])}
    return output

def decisions(batch,detail,out,module):
    by_request={r['response_request_id']:r for r in detail}
    first=min(r['start_perf_ns'] for r in detail)
    signals=defaultdict(lambda:{'values':[],'ages':[],'count':0,'valid':0,'participated':0,'fallback':0})
    bins=defaultdict(lambda:{'count':0,'selected':0,'cost':[],'inflight':[],'concurrency_scale':[],'contributions':defaultdict(list)})
    selection=[];selected_nodes={};seen=set();decision_count=0;unknown_age=0
    with gzip.open(out/'decision-evidence.jsonl.gz','wt',encoding='utf-8') as dest:
        for row in lines(batch/'native/gateway.stdout.log'):
            rid=row.get('request_id')
            if row.get('msg')!='request' or rid not in by_request:continue
            seen.add(rid);client=by_request[rid]
            bucket=int((client['start_perf_ns']-first)/5e9)*5
            begin=row.get('gateway_decision_started_elapsed_ms');end=row.get('gateway_decision_completed_elapsed_ms')
            elapsed=end-begin if type(begin) in (int,float) and type(end) in (int,float) and end>=begin else None
            if elapsed is not None:selection.append(elapsed)
            selected_nodes[rid]=row.get('backend_id')
            evidence=row.get('route_decision_evidence') or []
            dest.write(json.dumps({'request_id':rid,'label_id':client['label_id'],'client_start_bin_s':bucket,
                'selection_interval_ms':elapsed,'route_decision_evidence':evidence},ensure_ascii=False)+'\n')
            for decision in evidence:
                decision_count+=1
                for candidate in decision.get('candidate_scores',[]):
                    node=candidate['backend_id'];b=bins[(bucket,node)]
                    b['count']+=1;b['selected']+=int(candidate.get('selected_by_scheduler') is True)
                    if type(candidate.get('cost')) in (int,float):b['cost'].append(candidate['cost'])
                    for name,value in (candidate.get('contributions') or {}).items():b['contributions'][name].append(value)
                for field in decision.get('fields',[]):
                    node=field['candidate_backend_id'];key=(bucket,node,field['field'],field.get('source'))
                    s=signals[key];s['count']+=1;s['valid']+=int(field.get('valid') is True)
                    s['participated']+=int(field.get('participated') is True);s['fallback']+=int(field.get('fallback_used') is True)
                    if type(field.get('value')) in (int,float) and field.get('valid') is True:s['values'].append(field['value'])
                    if type(field.get('age_at_decision_ms')) in (int,float):s['ages'].append(field['age_at_decision_ms'])
                    else:unknown_age+=1
                    if field['field'] in ('effective_inflight','concurrency_scale') and type(field.get('value')) in (int,float):
                        bins[(bucket,node)]['inflight' if field['field']=='effective_inflight' else 'concurrency_scale'].append(field['value'])
    signal_rows=[]
    for (bucket,node,field,source),s in sorted(signals.items(),key=lambda x:str(x[0])):
        signal_rows.append({'start_s':bucket,'end_s':bucket+5,'backend_id':node,'field':field,'source':source,
            'observations':s['count'],'valid':s['valid'],'participated':s['participated'],'fallback':s['fallback'],
            'unknown_age':s['count']-len(s['ages']),'valid_values':module.distribution(s['values']),'age_at_decision_ms':module.distribution(s['ages'])})
    score_rows=[]
    for (bucket,node),b in sorted(bins.items()):
        score_rows.append({'start_s':bucket,'end_s':bucket+5,'backend_id':node,'candidate_count':b['count'],
            'chosen_count':b['selected'],'cost':module.distribution(b['cost']),
            'effective_inflight':module.distribution(b['inflight']), 'concurrency_scale':module.distribution(b['concurrency_scale']),
            'contributions':{k:module.distribution(v) for k,v in b['contributions'].items()}})
    module.write_csv(out/'decision-signals-by-5s.csv.gz',signal_rows)
    module.write_csv(out/'decision-scores-by-5s.csv.gz',score_rows)
    ages=defaultdict(lambda:{'ages':[],'count':0,'valid':0,'participated':0,'fallback':0})
    for (_,node,field,source),signal in signals.items():
        aggregate=ages[(node,field,source)];aggregate['ages'].extend(signal['ages'])
        for key in ('count','valid','participated','fallback'):aggregate[key]+=signal[key]
    signal_summary=[{'backend_id':node,'field':field,'source':source,'observations':value['count'],
        'valid':value['valid'],'participated':value['participated'],'fallback':value['fallback'],
        'unknown_age':value['count']-len(value['ages']),'age_at_decision_ms':module.distribution(value['ages'])}
        for (node,field,source),value in sorted(ages.items(),key=lambda x:str(x[0]))]
    return {'selected_request_records':len(seen),'decisions':decision_count,'unknown_signal_ages':unknown_age,
        'selection_interval_ms':module.distribution(selection),'selection_interval_scope':'same-request monotonic begin-to-end; includes Pick and necessary orchestration and any queue/redispatch; not pure Pick',
        'exact_pick_elapsed_ms':None,'controlled_congestion_recovery_time_ms':None,
        'bin_scope':'5-second client request-start bins, linked by request ID; no cross-process clock subtraction',
        'signal_age_by_node':signal_summary,'signal_table':str(out/'decision-signals-by-5s.csv.gz'),
        'score_table':str(out/'decision-scores-by-5s.csv.gz'),'signal_rows':len(signal_rows),'score_rows':len(score_rows)},selected_nodes

def native_duration_seconds(native):
    metric=native.get('benchmark_duration') or {};value=metric.get('avg');unit=metric.get('unit')
    if type(value) not in (int,float) or value<=0:return None
    if unit in ('s','sec','seconds'):return value
    if unit in ('ms','milliseconds'):return value/1000
    raise ValueError('Unknown native duration unit: '+str(unit))

def main():
    module=load_tables();arms=[];details={};failure=[]
    labels={r['session_id']:r for r in lines(CAMPAIGN/'data/labels.jsonl')}
    for i,kind in enumerate(ORDER,1):
        root=CAMPAIGN/f'a{i:02d}'
        receipt=completion_receipt(root)
        if receipt is None:
            failure.append({'index':i,'variant':kind,'result':read(root/'result.json') if (root/'result.json').exists() else None});continue
        a=module.arm(i,kind);out=HERE/f'arm-{i:02d}';batch=Path(a['batch'])
        a['completion_receipt']={'path':str(receipt),'sha256':sha(receipt),'original_result_preserved':str(root/'result.json'),
            'original_result_sha256':sha(root/'result.json'),'offline_revalidated_without_replay':receipt.name.startswith('revalidated-v')}
        with (out/'requests.csv').open(encoding='utf-8-sig',newline='') as f: detail=list(csv.DictReader(f))
        for r in detail:
            for key in ('start_perf_ns','output_Mock_units'):r[key]=int(r[key])
            for key in ('ttft_ms','tpot_ms_per_Mock_unit'):r[key]=float(r[key])
        cost=read(batch/'backend-cost-verification.json');by_request={r['response_request_id']:r for r in detail}
        a['per_node']=per_node(cost,by_request,module.distribution)
        a['decision_evidence'],nodes=decisions(batch,detail,out,module)
        first=min(r['start_perf_ns'] for r in detail);timebins=defaultdict(list)
        for row in cost['requests']:
            if row.get('is_prime'):continue
            r=by_request[row['request_id']]
            for stage in row['raw_stage_records']:
                r['backend_id']=stage['backend_id'];r['queue_rule_ms']=stage['queue_rule_ms']
                r['queue_slope_ms']=stage['queue_slope_ms'];r['max_queue_delay_ms']=stage['max_queue_delay_ms']
                rule=stage['queue_rule_ms'];slope=stage['queue_slope_ms'];cap=stage['max_queue_delay_ms']
                r['identifiable_queue_jitter_us']=round(rule*1000)%round(slope*1000) if slope>0 and 0<rule<cap else None
                r['backend_queue_ms']=stage['queue_wall_ms'];r['backend_prefill_ms']=stage['prefill_wall_ms']
                timebins[(int((r['start_perf_ns']-first)/5e9)*5,stage['backend_id'])].append(r)
        temporal=[{'start_s':bucket,'end_s':bucket+5,'backend_id':node,'requests':len(rows),
            'work_Mock_units':sum(r['output_Mock_units'] for r in rows),'client_TTFT_ms':module.distribution([r['ttft_ms'] for r in rows]),
            'backend_queue_ms':module.distribution([r['backend_queue_ms'] for r in rows])} for (bucket,node),rows in sorted(timebins.items())]
        a['allocation_by_5s']=temporal;module.write_csv(out/'allocation-by-5s.csv',temporal)
        a['input_prompt_characters']=module.distribution([len(labels[r['label_id']]['prompt']) for r in detail])
        a['input_prompt_utf8_bytes']=module.distribution([len(labels[r['label_id']]['prompt'].encode('utf-8')) for r in detail])
        native=read(a['source_native_json']);duration=native_duration_seconds(native)
        a['work_units_throughput']=a['backend_work_Mock_units']/duration if duration else None
        a['work_units_throughput_unit']='Mock output work units/s; complete native population / native benchmark_duration'
        resource=a['resources']['roles']['gateway'];cpu=resource['observed_cpu_delta_sum_seconds']
        a['gateway_cpu_seconds_per_success']=cpu/a['completion_counts']['successful_complete'] if cpu is not None else None
        a['gateway_peak_rss_bytes']=resource['rss_sum_sample_peak_bytes']
        module.write_csv(out/'requests.csv',detail);save(out/'summary.json',a)
        arms.append(a);details[i]={r['label_id']:r for r in detail}
    common=[]
    if len(details)==4:
        for label in sorted(set.intersection(*(set(x) for x in details.values()))):
            values=[details[i][label] for i in range(1,5)]
            jitter=[r.get('identifiable_queue_jitter_us') for r in values]
            observed=[v for v in jitter if v is not None]
            common.append({'label_id':label,'cohort':values[0]['cohort'],'text_sha256':values[0]['text_sha256'],
                'work_units':[r['output_Mock_units'] for r in values],'backend_ids':[r.get('backend_id') for r in values],
                'identifiable_queue_jitter_us':jitter,'jitter_comparison_covered':len(observed)>=2,
                'same_identifiable_jitter':len(set(observed))<=1 if len(observed)>=2 else None,
                'cross_node_jitter_comparison_covered':len({r.get('backend_id') for r,j in zip(values,jitter) if j is not None})>1,
                'same_output_work':len({r['output_Mock_units'] for r in values})==1,
                'same_input':len({r['text_sha256'] for r in values})==1})
    module.write_csv(HERE/'common-input-work.csv',common)
    plan=read(HERE/'plan.json');charged=bench.charged()
    summary={'arms':arms,'failures':failure,'charged_seconds':charged,
        'round_charge_seconds':charged-plan['initial_charge_seconds'],'protected_seconds':14640,
        'unreserved_seconds':86400-charged-14640,'common_input_count':len(common),
        'common_input_work_mismatches':sum(not r['same_output_work'] or not r['same_input'] for r in common),
        'common_inputs_routed_to_both_nodes':sum(len(set(r['backend_ids']))>1 for r in common),
        'jitter_comparison_covered_inputs':sum(r['jitter_comparison_covered'] for r in common),
        'jitter_comparison_cross_node_inputs':sum(r['cross_node_jitter_comparison_covered'] for r in common),
        'jitter_comparison_mismatches':sum(r['same_identifiable_jitter'] is False for r in common),
        'jitter_verification_scope':'For positive unsaturated queue-rule samples, integer microseconds(queue_rule_ms) modulo integer microseconds(queue_slope_ms) identifies request-keyed jitter truncated to microseconds. Zero-queue and capped samples are not identifiable; no equality claim for wall time or load-dependent integer excess.',
        'scope':'B24 vs S1 same dynamic assembly, deterministic Mock, caches disabled. No formal real-model qualification.',
        'report_adapter_source_sha256':sha(BASE/'overhead-c64-20261105/report.py')}
    summary['infrastructure_preflight_failures']=[{'path':str(p),'sha256':sha(p),'receipt':read(p)} for base in (SOURCE_EVIDENCE,HERE) for p in sorted(base.glob('preflight-denied-*/receipt.json'))]
    prior=Path(plan['prior_failed_activation'])
    summary['prior_failed_activation']={'path':str(prior),'charge_seconds':plan['prior_failed_activation_charge_seconds'],
        'result':read(prior/'result.json'),'result_sha256':sha(prior/'result.json')}
    summary['task_charge_seconds']=summary['round_charge_seconds']+plan['prior_failed_activation_charge_seconds']
    save(HERE/'SUMMARY.json',summary)
    headers=['arm','variant','issued','TTFT avg','P50','P90','P95','P99','all TPOT avg','NEW window P99','RPS','Mock work/s','gateway CPU s/request','gateway sampled peak RSS bytes']
    tab=[[a['index'],a['variant'],a['issued'],*[a['native_TTFT_ms'][k] for k in ('avg','p50','p90','p95','p99')],
        a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],a['groups']['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99'],a['native_request_throughput']['avg'],a['work_units_throughput'],a['gateway_cpu_seconds_per_success'],a['gateway_peak_rss_bytes']] for a in arms]
    module.write_csv(HERE/'key-metrics.csv',[dict(zip(headers,row)) for row in tab],headers)
    body=['<!doctype html><meta charset="utf-8"><title>B24/S1 C64</title><style>body{font:14px system-ui;margin:24px}table{border-collapse:collapse}td,th{border:1px solid #aaa;padding:5px;white-space:nowrap}pre{white-space:pre-wrap}</style><h1>B24 / S1 C64：相同动态装配、缓存关闭</h1><p>全部原生单位和统计字段原样保留。衍生TPOT单位ms/Mock工作单位；不是实际模型token。缺测保持未知；阶段可重叠，不相加，不相减总体P99。</p>',module.table(headers,tab)]
    index=[]
    for a in arms:
        i=a['index'];batch=Path(a['batch']);native=read(a['source_native_json']);metrics=[{'metric':k,**v} if isinstance(v,dict) else {'metric':k,'native_value':v} for k,v in native.items()];fields=list(dict.fromkeys(k for r in metrics for k in r))
        paths={k:Path(a[k]) for k in ('source_native_json','source_native_csv','raw_requests','raw_HTTP_trace')}
        paths.update(CLI=batch/'launch.json',window=batch/'window.json',resources=batch/'resources.jsonl',protocol=batch.parent.parent/'protocol.json',decision_evidence=HERE/f'arm-{i:02d}/decision-evidence.jsonl.gz')
        index.append({'arm':i,'variant':a['variant'],'files':{k:str(v) for k,v in paths.items()},'sha256':{k:sha(v) for k,v in paths.items()}})
        body += [f'<details><summary>臂{i} {a["variant"]} 全部指标与证据</summary>',module.table(fields,[[r.get(k,'N/A (native not provided)') for k in fields] for r in metrics]),
            '<pre>'+html.escape(json.dumps({k:a[k] for k in ('per_node','groups','completion_counts','observed_read_marker_concurrency','input_prompt_characters','input_prompt_utf8_bytes','output_length_Mock_units','stage_distributions','allocation_by_5s','decision_evidence','resources','unknown')},ensure_ascii=False,indent=2))+'</pre></details>']
    save(HERE/'evidence-index.json',index);(HERE/'complete-metrics.html').write_text('\n'.join(body),'utf-8')
    print(json.dumps({'completed_arms':len(arms),'failed_or_missing_arms':len(failure),'charged':charged,'common_input_work_mismatches':summary['common_input_work_mismatches']}))

if __name__=='__main__':main()
