"""Report closed acquire004 exports; never starts load or decodes raw SSE."""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import psutil
from round_report import resource_summary, ROLES, ROLE_NAMES

BASE=Path(__file__).resolve().parent
ROLE_NAMES_LOCAL=('control-2ms','treatment-8ms')
GATES=('workflow/capacity','rerank/acquire_timeout','embedding/pool_full')


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def binding(path):return {'path':str(path),'bytes':Path(path).stat().st_size,'sha256':sha(path)}
def number(value,digits=6):return 'null/未测' if value is None else f'{value:.{digits}f}'


def stats(values):
    values=list(values)
    numeric=sorted(v for v in values if type(v) in (int,float) and math.isfinite(v))
    n=len(numeric)
    return {'n':n,'missing':len(values)-n,'mean':math.fsum(numeric)/n if n else None,
        **{'p'+str(p):numeric[math.ceil(n*p/100)-1] if n else None for p in (50,90,95,99)},
        'min':numeric[0] if n else None,'max':numeric[-1] if n else None,'quantiles':'nearest_rank'}


def semantic(row,name):return (row.get('semantic_observation') or {}).get(name)


def phases(rows):
    result={}
    for name in ('admission','embedding','vector','rerank'):
        objects=[semantic(r,name) for r in rows]
        entered=[o for o in objects if o and (o.get('site') if name=='admission' else o.get('mode') or o.get('status') or o.get('caller_ns') is not None)]
        keys=('wait_ns','remaining_ns') if name=='admission' else ('caller_ns','gate_wait_ns','shared_wait_ns','work_ns','remaining_ns')
        result[name]={'entered':len(entered),'unknown':len(rows)-len(entered),'milliseconds':{
            key:stats(o[key]/1e6 if type(o.get(key)) is int else None for o in entered) for key in keys}}
    return result


def occupancy(rows):
    result={}
    for name in ('workflow','workflow_pool','rerank_pool'):
        objects=[semantic(r,name) for r in rows];present=[o for o in objects if o is not None]
        keys=('selected_limit','active_keys','memo_hit') if name=='workflow' else ('used','limit','continuations')
        result[name]={'observed':len(present),'unknown':len(rows)-len(present),'fields':{
            key:{'distribution':dict(Counter(str(o.get(key)) for o in present)),
                 'numeric':stats(o.get(key) for o in present)} for key in keys}}
    return result


def group(rows,total):
    tpot=[(r.get('client_timing') or {}).get('tpot_ms') for r in rows]
    measured=stats(tpot)
    return {'requests':len(rows),'cohorts':dict(Counter(r['cohort'] for r in rows)),
        'TTFT_ms':stats((r.get('client_timing') or {}).get('ttft_ms') for r in rows),
        'TPOT_ms':measured,'ideal_TPOT_zero_contribution_ms':math.fsum(tpot)/total if measured['missing']==0 else None,
        'phases':phases(rows),'occupancy':occupancy(rows)}


def slots(captures):
    before,after=captures.get('before'),captures.get('after')
    if not before or not after or before.get('epoch')!=after.get('epoch'):
        return {'same_epoch':False,'classes':None,'limitation':'Missing or changed epoch; no delta invented.'}
    result=[]
    for current in after['classes']:
        old=next((v for v in before['classes'] if v['class']==current['class']),None)
        if old is None:raise ValueError('Slot class population changed')
        delta={k:current[k]-old[k] for k in ('acquire_calls','hold_started','hold_finished','active','hold_ns')}
        first,last=current.get('first_acquire_call_elapsed_ns'),current.get('last_acquire_call_elapsed_ns')
        result.append({'class':current['class'],'pool':current['pool'],'before':old,'after':current,'delta':delta,
            'finished_lifetime_mean_ms':delta['hold_ns']/delta['hold_finished']/1e6 if delta['hold_finished']>0 else None,
            'observed_first_last_call_span_seconds':(last-first)/1e9 if first is not None and last is not None else None,
            'actual_capture_arrival_rate':None,'time_weighted_occupancy':None,'occupancy_while_waiter_present':None,'unique_RPC_count':None})
    return {'same_epoch':True,'epoch':after['epoch'],'coverage':after['coverage'],'classes':result,
        'limitation':'Independently atomic samples; completed hold lifetimes may cross the front boundary and exclude unfinished owners. Helper calls are not requests, shared workers or RPC totals. Profile first stamp may include primes. First/last span is not a complete arrival window.'}


def local_new_phases(rows):
    new=[r for r in rows if r['cohort']=='NEW'];result={}
    for name in ('handler_to_finalize_ns','upstream_to_downstream_visible_ns','downstream_visible_to_terminal_ns','terminal_to_finalize_ns'):
        result[name]=stats((r.get('segments_ns') or {}).get(name)/1e6 if type((r.get('segments_ns') or {}).get(name)) is int else None for r in new)
    for name in ('handler_to_dispatch_ns','dispatch_to_first_write_callback_ns','first_to_last_write_callback_ns'):
        # One value per request only; retries remain explicitly unmeasured here.
        values=[]
        for r in new:
            attempts=(r.get('segments_ns') or {}).get('attempts')
            v=attempts[0].get(name) if attempts and len(attempts)==1 else None
            values.append(v/1e6 if type(v) is int else None)
        result[name]=stats(values)
    values=[]
    for r in new:
        obs=r.get('gateway_observation') or {};attempts=obs.get('attempts') or []
        begin=attempts[0].get('adapter_dispatch') if len(attempts)==1 else None
        visible=obs.get('upstream_first_visible')
        values.append((visible['elapsed_ns']-begin['elapsed_ns'])/1e6 if visible and begin else None)
    result['dispatch_to_upstream_first_visible_ms']=stats(values)
    return {'unit':'ms','NEW_requests':len(new),'stages':result,'overlap_warning':'Per-request local segments overlap. Do not sum all stages or subtract population P99s; no cross-process clock residual is clipped.'}


def backend_samples(samples):
    keys=('mock_running','mock_completed_total','mock_failed_total','mock_rejected_total')
    return {'samples':len(samples),'counters':{k:{'first':samples[0].get(k),'last':samples[-1].get(k),
        'sample_statistics':stats(r.get(k) for r in samples)} for k in keys},
        'counter_samples':[{k:r.get(k) for k in ('at_utc','mock_poll_begin_unix_ns','mock_poll_end_unix_ns',*keys)} for r in samples],
        'exact_backend_arrival_rate':None,'backend_queue_prefill_decode_request_distributions':None,
        'semantics':'Independent non-atomic polls. Cancellations do not necessarily enter completed/failed; capacity rejection can overlap failed. C+I and generated/client-duration do not establish exact arrivals. No per-request backend stage distributions are inferred from the configured Mock curve.'}


def assert_closed(root):
    checkpoint=read(root/'checkpoint.json')
    if checkpoint.get('state')!='complete' or checkpoint.get('completed_windows')!=2 or checkpoint.get('expected_windows')!=2:
        return False,checkpoint,'checkpoint is not complete2/2'
    for name in ('nc','nt'):
        receipt=read(root/name/'role-closed.json')
        if receipt.get('closed') is not True or receipt.get('surviving_owned_pids') or receipt.get('error') is not None:
            return False,checkpoint,'role closure not complete'
        processes=receipt.get('processes',[])
        if len(processes)!=5 or {p.get('name') for p in processes}!={'qdrant','embedding','reranker','mock','gateway'} or len({(p.get('pid'),p.get('create_time')) for p in processes})!=5:
            return False,checkpoint,'role closure population incomplete'
        for item in processes:
            if item.get('stopped') is not True:return False,checkpoint,'producer not stopped'
            try:
                if psutil.Process(item['pid']).create_time()==item['create_time']:
                    return False,checkpoint,'owned producer still running'
            except psutil.NoSuchProcess:pass
    return True,checkpoint,None


def selection(control,treatment):
    base=control['main'];new=treatment['main']
    if any(type(v) not in (int,float) or not math.isfinite(v) for d in (base,new) for v in d.values()):
        raise ValueError('Selection metrics must be fully observed finite values')
    ct=control['gate_groups']['rerank/acquire_timeout']['requests']
    tt=treatment['gate_groups']['rerank/acquire_timeout']['requests']
    counts=(control['expected_requests'],treatment['expected_requests'])
    timeout_reduction=1-(tt/counts[1])/(ct/counts[0]) if ct else None
    gates={'true_L3_HIT_increase':treatment['cache']['real_L3_hits']>control['cache']['real_L3_hits'],
        'rerank_timeout_fraction_reduction_at_least20pct':ct>0 and 5*tt*counts[0]<=4*ct*counts[1],
        'whole_TPOT_mean_drop_at_least_0_25ms':base['TPOT_mean_ms']-new['TPOT_mean_ms']>=.25,
        'throughput_at_least98pct':new['requests_per_second']>=.98*base['requests_per_second'],
        'TTFT_P99_at_most101pct':new['TTFT_P99_ms']<=1.01*base['TTFT_P99_ms'],
        'NEW_window_P99_at_most100_5pct':new['NEW_window_P99_ms']<=1.005*base['NEW_window_P99_ms']}
    return {'support_gates':gates,'hypothesis_supported':all(gates.values()),
        'timeout_fraction_denominators':list(counts),'timeout_fraction_reduction':timeout_reduction,
        'TPOT_absolute_drop_ms':base['TPOT_mean_ms']-new['TPOT_mean_ms'],
        'eligible_only_to_consider_full_screen':all(gates.values()) and base['TPOT_mean_ms']-new['TPOT_mean_ms']>=1,
        'performance_acceptance':False,'formal_pairs_added':0,'note':'Pre-frozen diagnostic selection only, not baseline comparison or causal/stability certification. Failing this comparison rejects the2→8 direction; do not scan more wait values to select a favorable result.'}


def build(root):
    root=Path(root).resolve(strict=True)
    if root!=BASE/'diagnostic-acquire-004':raise ValueError('Only explicitly owned closed004 may be reported')
    closed,checkpoint,reason=assert_closed(root)
    result={'schema':'closed_acquire004_pair_summary_v1','at_utc':datetime.now(timezone.utc).isoformat(),
        'scope':'non_score_gateway2ms8ms_diagnostic','pair_valid':False,'performance_comparison_permitted':False,
        'checkpoint':checkpoint,'formal_pairs_added':0,'score_eligible':False,'summary_script':binding(Path(__file__))}
    if not closed:return {**result,'invalid_reason':reason}
    verified_path=root/'acquire-observation-verification.json';verified=read(verified_path)
    if verified.get('passed') is not True:return {**result,'invalid_reason':'closed scalar paired verification failed','paired_verification':binding(verified_path),'issues':verified.get('issues')}
    protocol=read(root/'protocol.json');expected=protocol['requests_per_arm']
    if expected!=8192 or protocol['concurrency']!=1024 or protocol['workers']!=16 or protocol['planned_cohorts']!={'NEW':4096,'REPEAT':4096}:
        raise ValueError('Frozen diagnostic protocol mismatch')
    result.update(protocol=binding(root/'protocol.json'),paired_verification=binding(verified_path),
        source_and_configuration={'candidate':protocol['candidate'],'configuration_overlay':protocol['configuration_overlay'],
        'input_sha256':protocol['input_sha256'],'labels_sha256':protocol['labels_sha256'],'script_sha256':protocol['script_sha256']},arms={})
    for role in ROLE_NAMES_LOCAL:
        batch=root/'batches'/('acquire-'+role);window=read(batch/'window.json')
        strict=read(batch/'independent-verification.json');native=read(batch/'artifacts/profile_export_aiperf.json')
        facts=verified['arms'][role];rows=facts['rows']
        if window.get('state')!='complete' or window.get('exit_code')!=0 or strict.get('passed') is not True or strict.get('integrity_issues') or strict.get('expected_count')!=expected:
            raise ValueError('Window/strict verification not accepted')
        if native.get('is_complete') is not True or native.get('was_cancelled') is not False or native.get('error_summary')!=[]:
            raise ValueError('Native completion/error gate failed')
        if len(rows)!=expected or strict['cohort_counts']!={'NEW':4096,'REPEAT':4096} or strict['counts']['successful_complete']!=expected or strict['valid_tpot_requests']!=expected:
            raise ValueError('Fixed complete denominator or TPOT coverage mismatch')
        metrics={k:v for k,v in native.items() if isinstance(v,dict) and 'unit' in v}
        mean=strict['independent_request_arithmetic_mean_tpot_ms']
        if not math.isclose(mean,metrics['inter_token_latency']['avg'],abs_tol=1e-8):raise ValueError('Native/independent whole mean TPOT mismatch')
        resource=resource_summary(batch/'resources.jsonl');resource['roles']={k:{a:b for a,b in v.items() if a!='identity_intervals'} for k,v in resource['roles'].items()}
        final=read(batch/'final-role-resource-check.json')
        if final.get('passed') is not True or resource['issues'] or resource['inventory_error_samples']:
            raise ValueError('Final/sample resource gate failed')
        samples=[json.loads(line) for line in (batch/'resources.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
        cache={'real_L3_hits':sum(r.get('cache_status')=='HIT' and r.get('cache_layer')=='L3' for r in rows),
            'repeat_denominator':4096,'NEW_reuse':sum(r['cohort']=='NEW' and r.get('cache_status') in ('HIT','MERGED') for r in rows),
            'L1':sum(r.get('cache_layer')=='L1' for r in rows),'L2':sum(r.get('cache_layer')=='L2' for r in rows),
            'MERGED':sum(r.get('cache_status')=='MERGED' for r in rows),'status_counts':dict(Counter(r.get('cache_status') for r in rows))}
        if any(cache[k] for k in ('NEW_reuse','L1','L2','MERGED')):raise ValueError('Unexpected reuse/pollution')
        cache['repeat_real_L3_rate']=cache['real_L3_hits']/4096
        gate_keys={((semantic(r,'admission') or {}).get('site') or 'unknown')+'/'+((semantic(r,'admission') or {}).get('subgate') or 'unknown') for r in rows}
        gate_keys.update(GATES)
        gate_groups={k:group([r for r in rows if ((semantic(r,'admission') or {}).get('site') or 'unknown')+'/'+((semantic(r,'admission') or {}).get('subgate') or 'unknown')==k],expected) for k in sorted(gate_keys)}
        new_tpot=stats((r.get('client_timing') or {}).get('tpot_ms') for r in rows if r['cohort']=='NEW')
        if new_tpot['missing']:raise ValueError('NEW delivery window timing missing')
        result['arms'][role]={'expected_requests':expected,'native_metrics':metrics,'native_export':binding(batch/'artifacts/profile_export_aiperf.json'),
            'strict_verification':binding(batch/'independent-verification.json'),'main':{'TTFT_P99_ms':metrics['time_to_first_token']['p99'],
                'TPOT_mean_ms':mean,'NEW_window_P99_ms':new_tpot['p99'],'requests_per_second':metrics['request_throughput']['avg']},
            'NEW_window_TPOT_ms':new_tpot,'counts':strict['counts'],'cohort_counts':strict['cohort_counts'],'path_counts':strict['path_counts'],
            'cohort_and_path_groups':strict['groups'],'request_errors':strict['request_error_classification'],'HTTP_status_counts':strict['http_status_counts'],
            'native_error_summary':native.get('error_summary'),'native_error_request_count':native.get('error_request_count'),
            'actual_HTTP_concurrency':strict['http_observed_concurrency_all_responses'],'actual_native_seconds':metrics['benchmark_duration']['avg'],
            'actual_window_wall_seconds':window.get('benchmark_wall_seconds'),'cache':cache,'gate_groups':gate_groups,
            'all_phase_coverage':phases(rows),'all_occupancy_samples':occupancy(rows),'NEW_same_process_phases':local_new_phases(rows),
            'semantic_reasons':dict(Counter(r.get('semantic_reason') for r in rows)),'scalar_coverage':facts['coverage'],
            'slot_stats':slots(facts['slot_observations']),'slot_stats_coverage':facts['slot_stats_coverage'],
            'resources':resource,'final_role_resource_check':binding(batch/'final-role-resource-check.json'),'backend':backend_samples(samples),
            'policy':facts['workflow_policy'],'observer_config_verification':read(batch/'observer-config-verification.json')}
    result.update(pair_valid=True,performance_comparison_permitted=True,selection=selection(result['arms']['control-2ms'],result['arms']['treatment-8ms']),
        limitations=['No direct baseline arm exists in this diagnostic; no frozen50%/20%/30% acceptance or cross-round gateway improvement is asserted.',
        'TPOT is complete-request arithmetic mean over real first/last content/(Mock units-1), true one-body replay0 retained; no missing timestamp becomes0.',
        'Native metrics remain complete in the metric-only annex; private input config is never copied.',
        'Sampled HTTP-operation concurrency includes connection establishment; not sustained socket or backend concurrency.',
        'Request-local workflow/pool facts are sequential samples; do not establish free capacity, while-waiter occupancy or unique worker/RPC counts.',
        'Both roles have fresh sequential services, same frozen8192-prefix/four primes/Mock resources; CPU/OS startup drift remains possible. A single comparison cannot establish stability.',
        'Backend arrivals and per-request queue/prefill/decode distributions remain unmeasured here. Do not subtract overall P99s or interpret delivery speed as model generation acceleration.'])
    return result


def render(result):
    lines=['# acquire004闭合配对诊断','',f"配对有效：{result['pair_valid']}；正式新增0，非65536筛选或600秒验收。",'']
    if not result['pair_valid']:return '\n'.join(lines+[f"无效原因：{result.get('invalid_reason')}；不计算两臂改善，不拼接历史窗口。",''])
    lines+=['|指标|control2ms|treatment8ms|变化（treatment/control）|','|---|---:|---:|---:|']
    arms=result['arms'];a=arms['control-2ms'];b=arms['treatment-8ms']
    for label,key,field in [('TTFT均值','time_to_first_token','avg'),('TTFT P50','time_to_first_token','p50'),('TTFT P90','time_to_first_token','p90'),('TTFT P95','time_to_first_token','p95'),('TTFT P99','time_to_first_token','p99'),('请求吞吐','request_throughput','avg'),('交付吞吐Mock单位/s','output_token_throughput','avg')]:
        x,y=(arm['native_metrics'][key][field] for arm in (a,b))
        lines.append(f'|{label}|{number(x)}|{number(y)}|{number(y/x if x else None)}|')
    for label,key in [('全请求TPOT算术均值ms/Mock单位','TPOT_mean_ms'),('NEW窗口P99 ms/Mock单位','NEW_window_P99_ms')]:
        x,y=(arm['main'][key] for arm in (a,b));lines.append(f'|{label}|{number(x)}|{number(y)}|{number(y/x if x else None)}|')
    lines+=['','## 完整人群、输出、错误和并发','']
    for role,arm in arms.items():
        c=arm['counts'];http=arm['actual_HTTP_concurrency'];native=arm['native_metrics']
        lines += [f"{role}：完整成功{c['successful_complete']}/{arm['expected_requests']}；NEW/REPEAT={arm['cohort_counts']}，cache={arm['cache']}。",
            f"交付{c['completion_units']}Mock单位，其中后端新生成{c['backend_new_mock_work_units_observed']}、缓存交付{c['cache_delivery_units']}；正文UTF8 {c['output_bytes']}B/字符{c['output_characters']}/事件{c['content_events']}。输出长度{native['output_sequence_length']}。",
            f"失败/超时/取消/拒绝完整分类={arm['request_errors']}；HTTP={arm['HTTP_status_counts']}，native error_summary={arm['native_error_summary']}，缺省native error_request_count={arm['native_error_request_count']}（null不补0）。",
            f"实际原生时长{arm['actual_native_seconds']}秒，client/window wall={arm['actual_window_wall_seconds']}秒；HTTP均{http['average']}、峰{http['peak']}、跨度{http['span_seconds']}秒；持续情况={http['thresholds']}。包含建连，不是持续1024声明。",'',
            '|人群/路径|n|TTFT均/P50/P90/P95/P99 ms（最近秩）|TPOT均 ms|交付单位|','|---|---:|---|---:|---:|']
        for g in arm['cohort_and_path_groups']:
            q=' / '.join(number(g['ttft_ms'][k],3) for k in ('mean','p50','p90','p95','p99'))
            lines.append(f"|{g['cohort']}/{g['path']}|{g['requests']}|{q}|{number(g['request_mean_tpot_ms'])}|{g['completion_units']}|")
        lines+=['',f"L1/L2/MERGED及NEW错误复用={arm['cache']['L1']}/{arm['cache']['L2']}/{arm['cache']['MERGED']}/{arm['cache']['NEW_reuse']}；零计数分别保留，空组TPOT未测。",'',
            '## '+role+'阶段、门与覆盖','',f"所有semantic原因：{arm['semantic_reasons']}",
            '|门来源|请求数|NEW/REPEAT|TPOT均 ms|理想全归零贡献ms（非收益预测）|','|---|---:|---|---:|---:|']
        for key,g in arm['gate_groups'].items():lines.append(f"|{key}|{g['requests']}|{g['cohorts']}|{number(g['TPOT_ms']['mean'])}|{number(g['ideal_TPOT_zero_contribution_ms'])}|")
        lines+=['','|helper|entered/unknown|caller均ms|取槽wait均ms|共享wait均ms|work均ms|','|---|---|---:|---:|---:|---:|']
        for key,v in arm['all_phase_coverage'].items():
            values=v['milliseconds']
            cells=[number(values.get(k,{}).get('mean')) for k in ('caller_ns','gate_wait_ns','shared_wait_ns','work_ns')]
            lines.append(f"|{key}|{v['entered']}/{v['unknown']}|"+'|'.join(cells)+'|')
        lines+=['',f"实际workflow/model pool请求采样覆盖（非同锁）：{arm['all_occupancy_samples']}。memo查询/投机/后台worker无法观察的事实保持null，完整字段分母保留JSON，不等待迟到worker补齐。"]
        lines+=['',f"共享/取槽/memo/实际work/调用者覆盖：`pair-summary.json` arms.{role}.all_phase_coverage、gate_groups各组phase/occupancy；所有null、unknown和分母完整保留，字段不补0。",'',
            '|NEW本地阶段 ms|n/缺测|均/P99|','|---|---:|---:|']
        for key,v in arm['NEW_same_process_phases']['stages'].items():lines.append(f"|{key}|{v['n']}/{v['missing']}|{number(v['mean'])} / {number(v['p99'])}|")
        lines+=['','|持槽类别|调用Δ/startΔ/finishΔ|active前→后|完成持槽均ms|','|---|---|---|---:|']
        for s in arm['slot_stats'].get('classes') or []:
            d=s['delta'];lines.append(f"|{s['class']}|{d['acquire_calls']}/{d['hold_started']}/{d['hold_finished']}|{s['before']['active']}→{s['after']['active']}|{number(s['finished_lifetime_mean_ms'])}|")
        lines+=['','持槽寿命可跨前边界、未结束owner右删失；独立atomic读不等于占用积分。实际阶段到达率/有waiter时占用/唯一RPC均null。', '',
            '## '+role+'资源与后端','', '|角色|RSS采样均/峰MiB|已观测CPU增量秒|覆盖身份|','|---|---:|---:|---:|']
        for key in ROLES:
            v=arm['resources']['roles'][key]
            lines.append(f"|{ROLE_NAMES[key]}|{number(v['rss_sum_sample_mean_bytes']/2**20 if v['rss_sum_sample_mean_bytes'] is not None else None)} / {number(v['rss_sum_sample_peak_bytes']/2**20 if v['rss_sum_sample_peak_bytes'] is not None else None)}|{number(v['observed_cpu_delta_sum_seconds'])}|{v['cpu_delta_measured_identities']}/{v['identities']}|")
        lines += ['',f"资源采样{arm['resources']['samples']}次、跨度{arm['resources']['observed_span_seconds']}秒；最低RAM{arm['resources']['minimum_available_memory_bytes']}B、盘{arm['resources']['minimum_volume_free_bytes']}B，库存错误{arm['resources']['inventory_error_samples']}。RSS非唯一物理内存，CPU不含未采样创建/退出尾部，GPU未测。",
            f"后端实际poll计数及在途：{arm['backend']['counters']}；精确工作到达率/排队/prefill/decode逐请求分布未测，完整poll时间戳保留JSON。取消及拒绝计数口径不闭合，不由生成数÷业务时长推到达率。",'']
    lines+=['## 预设假设判定','',json.dumps(result['selection'],ensure_ascii=False), '',
        '本次只有两Gateway臂，无同轮直连基线；不以R3或历史24/36RPS拼接改善率。v16是观测构建，2→8只改变acquire_timeout，仍可能把等待转移至后端；需看完整端到端和资源、吞吐保护。原50% TTFT、20%全请求TPOT及NEW窗口30%门不变。', '',
        '所有原生性能指标完整保留 `pair-summary.json` 各臂native_metrics及关联原导出；源码/二进制/配置/输入/labels和采集脚本SHA在source_and_configuration。实际阈值/评分和Mock曲线未在报告修改。全部限制：', '']
    lines += ['- '+s for s in result['limitations']]
    return '\n'.join(lines)+'\n'


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,default=BASE/'diagnostic-acquire-004')
    args=parser.parse_args();result=build(args.root)
    root=args.root.resolve();out=root/'pair-summary.json';details=root/'PAIR-DETAILS.md'
    for path in (out,details):
        if path.exists():raise FileExistsError('Never overwrite report or failure evidence: '+str(path))
    with out.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2);stream.write('\n')
    with details.open('x',encoding='utf-8') as stream:stream.write(render(result))
    print(json.dumps({'pair_valid':result['pair_valid'],'summary':binding(out),'details':binding(details)},ensure_ascii=False))


if __name__=='__main__':main()
