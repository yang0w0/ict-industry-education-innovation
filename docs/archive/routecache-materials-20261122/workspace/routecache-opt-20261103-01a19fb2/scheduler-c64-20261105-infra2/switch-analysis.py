"""Offline request-linked switching evidence; no services, load, or source edits."""
import argparse
from collections import Counter,defaultdict
import csv
import datetime as dt
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import statistics

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
NODES=('mock-a','mock-b')
SIGNALS=('ewma_ttft_ms','effective_tpot_ms','backend_tpot_ms','queue_depth','decode_queue_depth',
    'gateway_concurrency','effective_inflight','concurrency_scale','active_decode','backend_running','decoding_tokens')

def choose(path):return path if path.exists() else path.with_name(path.name+'.gz')
def read(path):
    path=choose(Path(path))
    with gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8') as f:return json.load(f)
def rows(path):
    path=choose(Path(path))
    with gzip.open(path,'rt',encoding='utf-8') if path.suffix=='.gz' else path.open(encoding='utf-8') as f:
        for line in f:
            try:r=json.loads(line[line.index('{'):])
            except (ValueError,json.JSONDecodeError):continue
            if isinstance(r,dict):yield r
def sha(path):return hashlib.sha256(choose(Path(path)).read_bytes()).hexdigest()
def save(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n','utf-8')
def dist(values):
    values=sorted(v for v in values if type(v) in (int,float) and math.isfinite(v))
    return {'count':len(values),'low_sample':len(values)<100,
        'quantile_scope':'nearest-rank descriptive order statistics; no inferential tail claim; low_sample denotes fewer than 100 observations',
        'mean':statistics.fmean(values) if values else None,
        'min':values[0] if values else None,'max':values[-1] if values else None,
        **{'p'+str(p):values[math.ceil(len(values)*p/100)-1] if values else None for p in (50,95,99)}}
def write_csv(path,records):
    columns=list(dict.fromkeys(k for r in records for k in r))
    with gzip.open(path,'wt',encoding='utf-8-sig',newline='') if path.suffix=='.gz' else path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader()
        for row in records:writer.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in row.items()})
def value(field):return field.get('value') if field and field.get('valid') is True else None

def candidate_rows(decision,config):
    weights=config['routing']['weights'];weight_sum=sum(v for k,v in weights.items() if k!='prefix_affinity')
    inputs=defaultdict(dict)
    for signal in decision.get('fields',[]):
        if signal['field'] in SIGNALS:inputs[signal['candidate_backend_id']][signal['field']]=signal
    candidates={}
    for score in decision['candidate_scores']:
        node=score['backend_id'];signals=inputs[node];parts=score['contributions'];raw=value(signals.get('gateway_concurrency'))
        effective=value(signals.get('effective_inflight'));scale=value(signals.get('concurrency_scale'))
        scale_source='recorded_S1'
        if scale is None:
            scale=max(config['routing']['max_concurrency_per_instance'],*[value(inputs[n].get('gateway_concurrency')) or 0 for n in inputs],1)
            scale_source='derived_B24_frozen_ceiling_formula; raw snapshot max below ceiling'
        normalized={k:(v if k=='error_penalty' else v/weight_sum) for k,v in parts.items()}
        residual=score['cost']-sum(normalized.values())
        candidates[node]={'cost':score['cost'],'raw_contributions':parts,'normalized_contributions':normalized,
            'post_normalization_adjustment_residual':residual,'signal_evidence':signals,
            'source_explained_exploration_cost_adjustment':residual if config['routing'].get('hysteresis_bonus',0)==0 and -.02-1e-10<=residual<=1e-10 else None,
            'exploration_scope':'DefaultConfig exploration 0.02, no configured hysteresis/fairshare/guard; residual follows source formula. Exact idle time is not inferred from residual.',
            'effective_inflight':effective,'raw_gateway_inflight':raw,
            'derived_uncommitted_reservation_difference':effective-raw if effective is not None and raw is not None else None,
            'reservation_difference_scope':'effective minus raw snapshot; derived non-atomic difference, may include concurrent registry updates',
            'concurrency_scale':scale,'concurrency_scale_source':scale_source}
    minimum=min(c['cost'] for c in candidates.values());eps=config['routing']['tie_epsilon']
    eligible={n:eps-(c['cost']-minimum)+1e-9 for n,c in candidates.items() if c['cost']-minimum<=eps}
    total=sum(eligible.values())
    for node,entry in candidates.items():entry['tie_weight_probability_if_random_rule_applies']=eligible.get(node,0)/total
    counterfactual_scale=max([1]+[c['effective_inflight'] for c in candidates.values() if c['effective_inflight'] is not None])
    for entry in candidates.values():
        inflight=entry['effective_inflight'];old=entry['raw_contributions'].get('concurrency')
        entry['s1_scale_sensitivity_approximate_cost']=entry['cost']-old/weight_sum+weights['concurrency']*min(1,max(0,inflight/counterfactual_scale))/weight_sum if inflight is not None and old is not None else None
    return candidates,sorted(eligible),weight_sum

def streaks(records,key):
    ordered=sorted(records,key=lambda r:(r[key],r['dispatch_unix_ns'] or 0,r['request_id']));runs=[];current=[]
    for row in ordered:
        if current and current[-1]['selected_backend']!=row['selected_backend']:runs.append(current);current=[]
        current.append(row)
    if current:runs.append(current)
    return [{'backend_id':run[0]['selected_backend'],'requests':len(run),'duration_ms':(run[-1][key]-run[0][key])/1e6,
        'start_gateway_s':run[0]['gateway_elapsed_s'],'first_request':run[0]['request_id'],'last_request':run[-1]['request_id'],
        'client_TTFT_ms':dist([r['client_native_TTFT_ms'] for r in run]),
        'subsequent_backend_queue_ms':dist([r.get('backend_stage',{}).get('queue_wall_ms') for r in run])} for run in runs]

def time_bins(records,width,axis='gateway_elapsed_s'):
    grouped=defaultdict(list)
    for row in records:
        if row.get(axis) is not None:grouped[math.floor(row[axis]/width)].append(row)
    output=[]
    for index,group in sorted(grouped.items()):
        node_state={}
        for node in NODES:
            selected=[r for r in group if r['selected_backend']==node]
            candidates=[r['candidates'][node] for r in group if node in r['candidates']]
            node_state[node]={'assigned_requests':len(selected),'assigned_fraction':len(selected)/len(group),
                'effective_inflight':dist([c['effective_inflight'] for c in candidates]),
                'derived_reservation_difference':dist([c['derived_uncommitted_reservation_difference'] for c in candidates]),
                'cost':dist([c['cost'] for c in candidates]),
                'subsequent_backend_queue_ms':dist([r.get('backend_stage',{}).get('queue_wall_ms') for r in selected]),
                'client_TTFT_ms':dist([r['client_native_TTFT_ms'] for r in selected]),
                'native_inter_token_latency_ms':dist([r['client_native_inter_token_latency_ms'] for r in selected]),
                'signal_ages_ms':{name:dist([c['signal_evidence'].get(name,{}).get('age_at_decision_ms') for c in candidates]) for name in SIGNALS},
                'signal_valid_counts':{name:sum(c['signal_evidence'].get(name,{}).get('valid') is True for c in candidates) for name in SIGNALS}}
        output.append({'gateway_axis':axis,'start_gateway_s':round(index*width,6),'end_gateway_s':round((index+1)*width,6),
            'total_requests':len(group),'low_sample':len(group)<100,
            'tail_inference':'unknown; window quantiles are descriptive order statistics only','node_state':node_state})
    return output

def arm(index):
    plan=read(HERE/'plan.json');root=Path(plan['campaign_root'])/f'a{index:02d}';batch=root/'batches/c064-gateway'
    closed=read(batch/'native/closed.json')
    exits=closed.get('process_exits') or []
    if not exits or any(x.get('exit_code') is None or x.get('surviving_owned_pids') or x.get('unknown_owned_pids') for x in exits):raise RuntimeError('Owned native stack is not closed')
    config=read(batch/'native/gateway-config-redacted.json')
    request_csv=HERE/f'arm-{index:02d}/requests.csv'
    delivery_tpot={}
    if request_csv.exists():
        with request_csv.open(encoding='utf-8-sig',newline='') as f:
            delivery_tpot={r['response_request_id']:float(r['tpot_ms_per_Mock_unit']) for r in csv.DictReader(f)}
    trace_by_request={}
    for trace in rows(batch/'artifacts/profile_export.jsonl'):
        headers={k.lower():v for k,v in trace['trace_data']['response_headers'].items()}
        trace_by_request[headers['x-request-id']]=trace
    stage_by_request={}
    for name in ('mock.stderr.log','mock-slow.stderr.log'):
        for stage in rows(batch/'native'/name):
            if stage.get('event')=='mock_request_stages':stage_by_request[stage['request_id']]=stage
    records=[]
    for access in rows(batch/'native/gateway.stdout.log'):
        rid=access.get('request_id')
        if access.get('msg')!='request' or rid not in trace_by_request:continue
        trace=trace_by_request[rid];enter=access['handler_enter_unix_ns'];evidence=access.get('route_decision_evidence') or []
        start=enter+round(access['gateway_decision_started_elapsed_ms']*1e6)
        end=enter+round(access['gateway_decision_completed_elapsed_ms']*1e6)
        attempts=(access.get('gateway_observation') or {}).get('attempts') or []
        dispatch=[a.get('adapter_dispatch',{}).get('unix_ns') for a in attempts]
        decision=evidence[-1] if evidence else None
        if decision is None:raise ValueError('Missing decision '+rid)
        candidates,eligible,weight_sum=candidate_rows(decision,config)
        metrics=trace['metrics'];minimum=min(c['cost'] for c in candidates.values())
        records.append({'request_id':rid,'label_id':trace['metadata']['conversation_id'],'handler_enter_unix_ns':enter,
            'decision_started_unix_ns_derived':start,'decision_completed_unix_ns_derived':end,
            'decision_snapshot_timestamp':decision['decision_timestamp'],'selection_interval_ms':(end-start)/1e6,
            'dispatch_unix_ns':dispatch[0] if dispatch else None,'all_dispatch_unix_ns':dispatch,
            'decision_evidence_count':len(evidence),'selected_backend':access['backend_id'],
            'actual_strategy':access.get('route_strategy'),'actual_reason':access.get('route_explain'),
            'score_minimum_nodes':[node for node,c in candidates.items() if abs(c['cost']-minimum)<1e-12],
            'tie_eligible_nodes':eligible,'weight_sum':weight_sum,'candidates':candidates,
            'client_request_start_unix_ns_separate_axis':trace['metadata']['request_start_ns'],
            'client_native_TTFT_ms':metrics.get('time_to_first_token',{}).get('value'),
            'client_native_inter_token_latency_ms':metrics.get('inter_token_latency',{}).get('value'),
            'client_delivery_TPOT_ms_per_Mock_unit':delivery_tpot.get(rid),
            'client_native_request_latency_ms':metrics.get('request_latency',{}).get('value'),
            'backend_stage':stage_by_request.get(rid)})
    records.sort(key=lambda r:(r['decision_completed_unix_ns_derived'],r['dispatch_unix_ns'] or 0,r['request_id']))
    origin=records[0]['decision_completed_unix_ns_derived']
    for row in records:
        row['gateway_elapsed_s']=(row['decision_completed_unix_ns_derived']-origin)/1e9
        row['dispatch_gateway_elapsed_s']=(row['dispatch_unix_ns']-origin)/1e9 if row['dispatch_unix_ns'] is not None else None
    switches=[]
    for before,after in zip(records,records[1:]):
        chosen_switch=before['selected_backend']!=after['selected_backend']
        minimum_switch=before['score_minimum_nodes']!=after['score_minimum_nodes']
        if not chosen_switch and not minimum_switch:continue
        deltas={}
        if all(n in before['candidates'] and n in after['candidates'] for n in NODES):
            parts=set(before['candidates'][NODES[0]]['normalized_contributions'])|set(after['candidates'][NODES[0]]['normalized_contributions'])
            for part in parts:
                old=before['candidates'][NODES[1]]['normalized_contributions'].get(part,0)-before['candidates'][NODES[0]]['normalized_contributions'].get(part,0)
                new=after['candidates'][NODES[1]]['normalized_contributions'].get(part,0)-after['candidates'][NODES[0]]['normalized_contributions'].get(part,0)
                deltas[part]={'before_b_minus_a':old,'after_b_minus_a':new,'change':new-old}
            old=before['candidates'][NODES[1]]['post_normalization_adjustment_residual']-before['candidates'][NODES[0]]['post_normalization_adjustment_residual']
            new=after['candidates'][NODES[1]]['post_normalization_adjustment_residual']-after['candidates'][NODES[0]]['post_normalization_adjustment_residual']
            deltas['post_normalization_adjustment_residual']={'before_b_minus_a':old,'after_b_minus_a':new,'change':new-old}
        before_gap=before['candidates'][NODES[1]]['cost']-before['candidates'][NODES[0]]['cost'] if all(n in before['candidates'] for n in NODES) else None
        after_gap=after['candidates'][NODES[1]]['cost']-after['candidates'][NODES[0]]['cost'] if all(n in after['candidates'] for n in NODES) else None
        switches.append({'gateway_s':after['gateway_elapsed_s'],'selected_node_changed':chosen_switch,'score_minimum_changed':minimum_switch,
            'before_cost_gap_b_minus_a':before_gap,'after_cost_gap_b_minus_a':after_gap,
            'change_decomposition_error':after_gap-before_gap-sum(v['change'] for v in deltas.values()) if before_gap is not None and after_gap is not None else None,
            'before_request_id':before['request_id'],'after_request_id':after['request_id'],
            'time_order_ambiguous':after['decision_started_unix_ns_derived']<=before['decision_completed_unix_ns_derived'],
            'cost_gap_changes':dict(sorted(deltas.items(),key=lambda item:abs(item[1]['change']),reverse=True)),
            'before':before,'after':after})
    out=HERE/f'arm-{index:02d}';out.mkdir(exist_ok=True)
    with gzip.open(out/'switch-decisions.jsonl.gz','wt',encoding='utf-8') as f:
        for row in records:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    with gzip.open(out/'switch-boundaries.jsonl.gz','wt',encoding='utf-8') as f:
        for row in switches:f.write(json.dumps({**{k:v for k,v in row.items() if k not in ('before','after')},'snapshot_reference':'switch-decisions.jsonl.gz'},ensure_ascii=False)+'\n')
    bins100=time_bins(records,.1);bins1=time_bins(records,1)
    write_csv(out/'switch-bins-100ms.csv.gz',bins100);write_csv(out/'switch-bins-1s.csv.gz',bins1)
    write_csv(out/'dispatch-bins-100ms.csv.gz',time_bins(records,.1,'dispatch_gateway_elapsed_s'))
    write_csv(out/'dispatch-bins-1s.csv.gz',time_bins(records,1,'dispatch_gateway_elapsed_s'))
    runs=streaks(records,'decision_completed_unix_ns_derived');dispatch_runs=streaks([r for r in records if r['dispatch_unix_ns'] is not None],'dispatch_unix_ns')
    write_csv(out/'switch-runs.csv.gz',runs)
    tail=sorted(records,key=lambda r:r['client_native_TTFT_ms'],reverse=True)[:math.ceil(len(records)*.01)]
    top_minimum_switches=sorted([s for s in switches if s['score_minimum_changed']],key=lambda s:max([abs(x['change']) for x in s['cost_gap_changes'].values()] or [0]),reverse=True)
    fast_max=max((r['client_native_TTFT_ms'] for r in records if r['selected_backend']==NODES[0]),default=None)
    slow_above_fast_max=[r for r in records if r['selected_backend']==NODES[1] and fast_max is not None and r['client_native_TTFT_ms']>fast_max]
    slim=lambda r:{k:r[k] for k in ('gateway_s','selected_node_changed','score_minimum_changed','before_request_id','after_request_id','time_order_ambiguous','before_cost_gap_b_minus_a','after_cost_gap_b_minus_a','change_decomposition_error','cost_gap_changes')}
    recovered=sorted(root.glob('revalidated-v*.json'),key=lambda p:int(re.search(r'-v(\d+)',p.name)[1]))
    verified=recovered[-1] if recovered else root/'revalidated-v0.json'
    verification=read(verified) if verified.exists() else read(root/'result.json')
    summary={'arm':index,'variant':plan['order'][index-1],'requests':len(records),
        'population_gate_status':'offline revalidated original population; not replayed' if verified.exists() and verification.get('passed') is True else verification.get('state','unknown'),
        'population_gate_receipt':str(verified if verified.exists() else root/'result.json'),
        'main_axis':'gateway handler_enter_unix_ns + same-request decision_completed_elapsed_ms; dispatch is directly recorded gateway adapter_dispatch.unix_ns; client-start is separate',
        'precision_and_order':'elapsed decision fields quantized to microseconds; concurrent/identical completion timestamps are not an exact global Pick sequence; stable tie order dispatch then request ID',
        'same_completion_timestamp_extra':len(records)-len({r['decision_completed_unix_ns_derived'] for r in records}),
        'adjacent_selection_intervals_overlap_or_touch':sum(b['decision_started_unix_ns_derived']<=a['decision_completed_unix_ns_derived'] for a,b in zip(records,records[1:])),
        'dispatch_timestamp_missing_requests':sum(r['dispatch_unix_ns'] is None for r in records),
        'node_counts':dict(Counter(r['selected_backend'] for r in records)),'strategy_counts':dict(Counter(r['actual_strategy'] for r in records)),
        'candidate_signal_validity':{node:{name:{'observations':sum(node in r['candidates'] for r in records),
            'valid':sum(r['candidates'].get(node,{}).get('signal_evidence',{}).get(name,{}).get('valid') is True for r in records),
            'age_ms':dist([r['candidates'].get(node,{}).get('signal_evidence',{}).get(name,{}).get('age_at_decision_ms') for r in records])}
            for name in SIGNALS} for node in NODES},
        'candidate_exploration_adjustment':{node:dist([r['candidates'].get(node,{}).get('source_explained_exploration_cost_adjustment') for r in records]) for node in NODES},
        'candidate_exploration_active_count':{node:sum((r['candidates'].get(node,{}).get('source_explained_exploration_cost_adjustment') or 0)<-1e-10 for r in records) for node in NODES},
        'longest_decision_runs':sorted(runs,key=lambda r:r['requests'],reverse=True)[:10],
        'longest_dispatch_runs':sorted(dispatch_runs,key=lambda r:r['requests'],reverse=True)[:10],
        'selected_switches':sum(s['selected_node_changed'] for s in switches),'minimum_score_switches':len(top_minimum_switches),
        'largest_minimum_score_changes':[slim(s) for s in top_minimum_switches[:12]],
        'top_one_percent_requests':len(tail),'top_one_percent_nodes':dict(Counter(r['selected_backend'] for r in tail)),
        'top_one_percent_TTFT_ms':dist([r['client_native_TTFT_ms'] for r in tail]),
        'fast_node_max_TTFT_ms_descriptive_threshold':fast_max,
        'slow_requests_above_fast_node_max':len(slow_above_fast_max),
        'slow_requests_above_fast_node_max_fraction_of_all':len(slow_above_fast_max)/len(records),
        'tail_threshold_scope':'Descriptive within-arm separation above the maximum observed fast-node TTFT; not a preregistered acceptance threshold or a causal effect estimate',
        'top_one_percent_backend_queue_ms':dist([r.get('backend_stage',{}).get('queue_wall_ms') for r in tail]),
        'top_one_percent_backend_prefill_ms':dist([r.get('backend_stage',{}).get('prefill_wall_ms') for r in tail]),
        'node_client_TTFT_ms':{n:dist([r['client_native_TTFT_ms'] for r in records if r['selected_backend']==n]) for n in NODES},
        'node_native_inter_token_latency_ms':{n:dist([r['client_native_inter_token_latency_ms'] for r in records if r['selected_backend']==n]) for n in NODES},
        'node_delivery_TPOT_ms_per_Mock_unit':{n:dist([r['client_delivery_TPOT_ms_per_Mock_unit'] for r in records if r['selected_backend']==n]) for n in NODES},
        'all_delivery_TPOT_ms_per_Mock_unit':dist([r['client_delivery_TPOT_ms_per_Mock_unit'] for r in records]),
        'native_RPS':read(batch/'artifacts/profile_export_aiperf.json')['request_throughput'],
        'reconstructed_tie_eligibility_violations':sum(r['selected_backend'] not in r['tie_eligible_nodes'] for r in records),
        'counterfactual_scope':'Approximate sensitivity only: replace recorded concurrency contribution using maximum effective-inflight among recorded filtered candidates, floor1; hold other recorded terms/residual fixed. Full pre-filter model snapshot is unavailable and candidate effective counts may be read at different instants. Not exact historical S1 replay and not a performance measurement.',
        'cost_normalization':'10 weighted terms / positive weight sum (prefix affinity excluded from denominator), plus error_penalty; remaining cost adjustment retained as residual. Do not sum unnormalized terms and label residual random.',
        'sources':{str(p):sha(p) for p in (batch/'native/gateway.stdout.log',batch/'native/mock.stderr.log',batch/'native/mock-slow.stderr.log',batch/'artifacts/profile_export.jsonl',batch/'native/gateway-config-redacted.json')}}
    save(out/'switch-summary.json',summary)
    print(json.dumps({k:summary[k] for k in ('arm','requests','node_counts','strategy_counts','selected_switches','minimum_score_switches','reconstructed_tie_eligibility_violations','top_one_percent_nodes')},ensure_ascii=False))
    return summary

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--arm',type=int,action='append',required=True);args=parser.parse_args()
    owner=read(BASE/'dispatch-owner.json')
    if owner.get('state')!='closed':raise RuntimeError('Do not run offline parsing during active owned load')
    summaries=[arm(index) for index in args.arm]
    comparisons=[];by_index={a['arm']:a for a in summaries}
    for old,new in ((1,2),(4,3)):
        if old not in by_index or new not in by_index:continue
        a,b=by_index[old],by_index[new];mix=within=0;available=True
        for node in NODES:
            p=a['node_counts'].get(node,0)/a['requests'];q=b['node_counts'].get(node,0)/b['requests']
            x=a['node_delivery_TPOT_ms_per_Mock_unit'][node]['mean'];y=b['node_delivery_TPOT_ms_per_Mock_unit'][node]['mean']
            if x is None or y is None:available=False;continue
            mix+=(q-p)*x;within+=q*(y-x)
        comparisons.append({'B24_arm':old,'S1_arm':new,'valid_custom_TPOT_decomposition':available,
            'allocation_composition_term_ms_per_Mock_unit':mix if available else None,
            'within_node_term_ms_per_Mock_unit':within if available else None,
            'total_decomposed_TPOT_change_ms_per_Mock_unit':mix+within if available else None,
            'B24_RPS':a['native_RPS'],'S1_RPS':b['native_RPS'],
            'scope':'Exact arithmetic composition identity using all delivered requests; not causal because node workloads, contention and closed-loop issuance can also change. Does not decompose RPS.'})
    save(HERE/'switch-summary.json',{'arms':summaries,'paired_tpot_composition':comparisons})
    text=['# 网关实际选点与集中派发诊断','',
        '主轴为网关选点完成边界，adapter_dispatch使用同网关直接记录时间；客户端请求开始另列。没有全局Pick序号，同刻或区间重叠的先后保持不确定。100ms/1s箱标请求数和low_sample，分位数仅是描述性次序统计，不能作小窗口尾部推断。','',
        '|臂|策略|慢节点份额|实际切换次数|最低分翻转次数|最长同节点连续请求/时长|最慢1%节点|','|---|---|---:|---:|---:|---|---|']
    for a in summaries:
        run=a['longest_decision_runs'][0]
        text.append(f'|{a["arm"]}|{a["variant"]}|{100*a["node_counts"].get("mock-b",0)/a["requests"]:.3f}%|{a["selected_switches"]}|{a["minimum_score_switches"]}|{run["backend_id"]}: {run["requests"]}/{run["duration_ms"]:.3f}ms|{a["top_one_percent_nodes"]}|')
    text+=['','S1在本次两对实测中缩短连续集中派发，同时增加节点切换次数；两者分别报告，不能用其中一项替代另一项。分配比例来自状态，没有硬编码；某个比例本身不构成错误。','',
        '|配对|TPOT分配构成项|节点内变化项|合计变化|','|---|---:|---:|---:|']
    for row in comparisons:
        text.append(f'|{row["B24_arm"]}→{row["S1_arm"]}|{row["allocation_composition_term_ms_per_Mock_unit"]}|{row["within_node_term_ms_per_Mock_unit"]}|{row["total_decomposed_TPOT_change_ms_per_Mock_unit"]}|')
    text+=['','上述单位为ms/Mock工作单位。恒等式：Σ(p新−p旧)×μ旧 + Σp新×(μ新−μ旧)。它区分节点分配构成和各节点内均值变化；闭环工作量/竞争/请求构成仍变化，不能作为算法独立因果效应，也不分解RPS。','',
        '每臂switch-decisions.jsonl.gz保留原始cost、全部11项贡献、正确权重归一化后的贡献、探索修正、绝对epsilon=0.02候选范围与条件随机概率、实际策略/原因、两节点有效性/信号年龄/在途及非原子预留差。switch-boundaries.jsonl.gz保存每次实际切换或最低分翻转的前后request_id引用、贡献差变化和分解误差；完整前后快照由同目录switch-decisions.jsonl.gz逐ID无损重建，boundary-reference-verification.json保留逐项一致与规范化SHA验证；不是预设五秒采集或随机解释。','',
        '队列/decodequeue缺失保留invalid/null，不能视空闲。探索修正由冻结源码与cost残差核对，不由残差倒推精确空闲时间。B24分母依冻结1024规则标derived；S1读取实记scale。仅替换并发贡献的敏感性计算缺少过滤前完整快照，属于近似诊断，绝非S1历史精确重放或真实性能。','']
    for a in summaries:
        text.append(f'臂{a["arm"]} queue有效候选观测：'+', '.join(f'{n}={a["candidate_signal_validity"][n]["queue_depth"]["valid"]}/{a["requests"]}' for n in NODES)+f'；高于本臂快节点最大TTFT的慢节点请求 {a["slow_requests_above_fast_node_max"]}/{a["requests"]}（{100*a["slow_requests_above_fast_node_max_fraction_of_all"]:.3f}%），此为描述性分离阈值，不是保留门。')
    (HERE/'SWITCHING.md').write_text('\n'.join(text)+'\n','utf-8')
