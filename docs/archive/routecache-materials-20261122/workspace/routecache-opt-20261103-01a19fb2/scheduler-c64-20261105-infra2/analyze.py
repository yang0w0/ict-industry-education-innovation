"""Apply only the pre-registered ABBA gates; no result-dependent retries."""
import json
import math
from pathlib import Path
import re
import statistics
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from report import read,save,sha,load_tables,SOURCE_EVIDENCE

def numeric(value):return type(value) in (int,float) and math.isfinite(value)

def fmt(value):return f'{value:.5f}' if numeric(value) else '未知'

def evaluate(summary,reg,validation):
    arms={a['index']:a for a in summary['arms']};failures=[];pairs=[]
    if len(arms)!=4 or set(arms)!={1,2,3,4}:failures.append('four_complete_verified_arms_required')
    if summary.get('common_input_count',0)<=0:failures.append('no_four_arm_common_input_work_verification')
    if summary.get('common_input_work_mismatches')!=0:failures.append('deterministic_common_input_work_mismatch')
    if summary.get('common_inputs_routed_to_both_nodes',0)<=0:failures.append('no_observed_cross_node_same_input_comparison')
    if summary.get('jitter_comparison_mismatches')!=0:failures.append('request_keyed_jitter_mismatch_or_unverified')
    if summary.get('jitter_comparison_covered_inputs',0)<=0 or summary.get('jitter_comparison_cross_node_inputs',0)<=0:
        failures.append('request_keyed_jitter_empirical_coverage_missing')
    if not validation:failures.append('correctness_identity_or_offline_tests_missing_or_failed')
    noise=None;required=None
    if 1 in arms and 4 in arms:
        x=arms[1]['native_TTFT_ms']['p99'];y=arms[4]['native_TTFT_ms']['p99']
        if numeric(x) and numeric(y) and x+y>0:
            noise=abs(x-y)/((x+y)/2)
            required=max(reg['min_ttft_p99_improvement_fraction'],reg['noise_multiplier']*noise)
            if noise>reg['max_baseline_noise_fraction']:failures.append('baseline_P99_noise_exceeds_preregistered_limit')
        else:failures.append('baseline_noise_unavailable')
    for i,a in arms.items():
        counts=a['completion_counts']
        for key in ('native_errors','cancelled','timeouts','failed','missing_request_records','missing_TPOT'):
            if counts.get(key)!=0:failures.append(f'arm_{i}:{key}')
        if counts.get('issued')!=counts.get('successful_complete') or a['real_backend_calls']!=counts.get('issued'):
            failures.append(f'arm_{i}:population_or_backend_work_did_not_close')
        evidence=a.get('decision_evidence') or {}
        if evidence.get('selected_request_records')!=counts.get('issued') or evidence.get('decisions',0)<counts.get('issued'):
            failures.append(f'arm_{i}:decision_evidence_missing')
        if evidence.get('selection_interval_ms',{}).get('count')!=counts.get('issued'):
            failures.append(f'arm_{i}:selection_timing_missing')
        if a['resources'].get('issues') or a['resources'].get('inventory_error_samples'):
            failures.append(f'arm_{i}:resource_evidence_issues')
    metrics=[
        ('TTFT_P99_ms',lambda a:a['native_TTFT_ms']['p99'],'gain',None),
        ('TTFT_P50_ms',lambda a:a['native_TTFT_ms']['p50'],'increase','max_ttft_p50_regression_fraction'),
        ('TTFT_P95_ms',lambda a:a['native_TTFT_ms']['p95'],'increase','max_ttft_p95_regression_fraction'),
        ('TPOT_all_request_mean_ms_per_Mock_unit',lambda a:a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],'increase','max_all_request_mean_tpot_regression_fraction'),
        ('native_success_RPS',lambda a:a['native_request_throughput']['avg'],'decrease','max_success_rps_regression_fraction'),
        ('Mock_work_units_per_second',lambda a:a['work_units_throughput'],'decrease','max_work_units_throughput_regression_fraction'),
        ('gateway_sampled_CPU_seconds_per_success',lambda a:a['gateway_cpu_seconds_per_success'],'increase','max_gateway_cpu_seconds_per_success_regression_fraction'),
        ('gateway_sampled_peak_RSS_bytes',lambda a:a['gateway_peak_rss_bytes'],'increase','max_gateway_peak_rss_regression_fraction')]
    for pair_index,(old,new) in enumerate(reg['pairs'],1):
        if old not in arms or new not in arms:continue
        for name,fn,direction,threshold_key in metrics:
            x,y=fn(arms[old]),fn(arms[new]);delta=(y-x)/x if numeric(x) and numeric(y) and x>0 else None
            limit=required if direction=='gain' else reg[threshold_key]
            passed=False
            if delta is not None and limit is not None:
                passed=(-delta>=limit if direction=='gain' else delta<=limit if direction=='increase' else delta>=-limit)
            row={'pair':pair_index,'B24_arm':old,'S1_arm':new,'metric':name,'B24':x,'S1':y,
                'relative_change':delta,'limit_fraction':limit,'criterion':direction,'passed':passed}
            pairs.append(row)
            if not passed:failures.append(f'pair_{pair_index}:{name}')
    return {'baseline_noise_fraction':noise,'required_p99_gain_fraction':required,'comparisons':pairs,
        'failed_gates':failures,'main_quantitative_gate_passed':not failures,
        'recommendation':'proceed_to_predeclared_independent_confirmation' if not failures else 'reject_S1_do_not_expand_scenarios',
        'retained_baseline':'B24','candidate_retained':False,
        'retention_note':'Passing the main comparison alone cannot freeze S1. Independent unused-input confirmation, full-cache integration and requested non-regression checks remain required.'}

def benchmark_rows():
    result=[]
    for path in sorted(SOURCE_EVIDENCE.glob('bench-*.log')):
        for line in path.read_text('utf-8-sig').splitlines():
            match=re.match(r'^(Benchmark\S+)\s+(\d+)\s+([\d.]+)\s+ns/op\s+([\d.]+)\s+B/op\s+([\d.]+)\s+allocs/op',line)
            if match:result.append({'source':path.name,'benchmark':match[1],'iterations':int(match[2]),'ns_per_op':float(match[3]),'bytes_per_op':float(match[4]),'allocations_per_op':float(match[5])})
    return result

def main():
    summary=read(HERE/'SUMMARY.json');reg=read(HERE/'preregistration.json');identity=read(HERE/'identity-audit.json');source=read(HERE/'source-candidate.json')
    validation=(identity['all_sealed_source_files_match'] and identity['rebuilt_b24_binary']['byte_identical_to_sealed_b24'] and
        all(v['passed'] for v in identity['tests'].values()) and source['validation'].get('build_all_exit_code')==0 and source['validation'].get('go_test_all_exit_code')==0)
    verdict=evaluate(summary,reg,validation);verdict['preregistration_sha256']=sha(HERE/'preregistration.json');verdict['summary_sha256']=sha(HERE/'SUMMARY.json')
    save(HERE/'verdict.json',verdict);module=load_tables();module.write_csv(HERE/'comparisons.csv',verdict['comparisons'])
    benchmarks=benchmark_rows();module.write_csv(HERE/'node-scaling-microbenchmarks.csv',benchmarks)
    arms={a['index']:a for a in summary['arms']}
    text=['# S1 当前负载尺度：冻结规则裁决','',
        ('主比较通过数值门，尚不能保留候选，需独立复验。' if verdict['main_quantitative_gate_passed'] else 'S1 未通过预注册保留门；B24 继续冻结，不扩大场景或扫描本机制参数。'),'',
        '|臂|策略|成功|TTFT 均值/P50/P90/P95/P99 ms|全请求 TPOT|NEW 窗口 P99|RPS|Mock 工作/s|','|---|---|---:|---|---:|---:|---:|---:|']
    for a in summary['arms']:
        t=a['native_TTFT_ms'];text.append(f'|{a["index"]}|{a["variant"]}|{a["issued"]}|'+ '/'.join(fmt(t[k]) for k in ('avg','p50','p90','p95','p99'))+'|'+ '|'.join(fmt(v) for v in (a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],a['groups']['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99'],a['native_request_throughput']['avg'],a['work_units_throughput']))+'|')
    text+=['','TPOT/NEW窗口单位 ms/Mock工作单位，不是真实模型token。完整原生字段、单位、统计项在 complete-metrics.html 和每臂 native-all-metrics.json/csv。', '',
        f'控制 P99 噪声 {verdict["baseline_noise_fraction"]}; 要求每对 P99 改善至少 {verdict["required_p99_gain_fraction"]}。数值均为相对比例，未按结果修改。','',
        '|配对|指标|B24|S1|S1相对变化|通过|','|---|---|---:|---:|---:|---|']
    for r in verdict['comparisons']:
        delta='未知' if r['relative_change'] is None else f'{100*r["relative_change"]:+.3f}%'
        text.append(f'|{r["pair"]}|{r["metric"]}|{r["B24"]}|{r["S1"]}|{delta}|{r["passed"]}|')
    text+=['','未通过项：'+(', '.join(verdict['failed_gates']) or '无。独立复验尚未完成。'),'',
        '|臂|节点|请求|Mock工作|后端排队均值/P99 ms|客户端TTFT均值/P99 ms|','|---|---|---:|---:|---|---|']
    for a in summary['arms']:
        for node,r in a['per_node'].items():text.append(f'|{a["index"]}|{node}|{r["origin_calls"]}|{r["work_Mock_units"]}|'+fmt(r['queue_ms']['avg'])+'/'+fmt(r['queue_ms']['p99'])+'|'+fmt(r['client_TTFT_ms']['avg'])+'/'+fmt(r['client_TTFT_ms']['p99'])+'|')
    text+=['',f'四臂共同输入 {summary["common_input_count"]} 条；输入/输出工作量不一致 {summary["common_input_work_mismatches"]} 条；实际跨节点的共同输入 {summary["common_inputs_routed_to_both_nodes"]} 条。全部请求保留，没有按完成数量截齐。', '',
        '每臂 allocation-by-5s.csv 以客户端请求开始划箱，关联真实 backend_id、工作量、客户端 TTFT 和后端直接 queue。decision-signals-by-5s.csv.gz 保留各节点各字段 valid/source/participated/fallback、样本年龄分布与缺测数量；decision-scores-by-5s.csv.gz 保留评分贡献和有效在途尺度，完整决策证据在 decision-evidence.jsonl.gz。未做受控扰动，精确拥堵恢复反应时间保持未知。', '',
        '选点区间用同请求 gateway_decision_completed_elapsed_ms 减 started 边界，包含 Pick 和必要编排/可能的重排等待，另列直接网关与后端阶段；这不是纯 Pick CPU 时间。node-scaling-microbenchmarks.csv 是离线微基准，不代表真实多节点端到端性能。', '',
        'CPU 为同 PID+creation 采样期间最后减首次累计值/成功请求，包含采样到的排空/导出；RSS 为采样峰值。原资源绝对门沿用运行器。完整取消/失败/超时、实际并发、输入输出分布、缺测、所有原生字段见 SUMMARY.json。组件阶段可能重叠；不相减总体 P99 推导组件代价。', '',
        f'最新账本累计 {summary["charged_seconds"]}/86400 秒，保护 14640 秒，未预留可用 {summary["unreserved_seconds"]} 秒。本轮计费 {summary["round_charge_seconds"]} 秒；失败/中止不退费。','',
        '本轮只裁决 S1；不能推导所有调度方案不可改进，也不声称全局最优。原 50%/20%/30% 目标及真实 PPU/Qwen 正式验收独立保留。','']
    if summary.get('infrastructure_preflight_failures'):
        text+=['资源入场拒绝独立保留：'+str(len(summary['infrastructure_preflight_failures']))+' 次，见 preflight-denied-* 及 SUMMARY.json。发生于服务/派发/业务负载激活前，不能作为 S1 性能失败；激活后的失败或中止仍按每臂250秒计费。','']
    text+=['请求级抖动规则核验：正且未截顶 queue_rule 对 queue_slope 取微秒整数余数，覆盖 '+str(summary.get('jitter_comparison_covered_inputs'))+' 个共同输入，其中跨节点 '+str(summary.get('jitter_comparison_cross_node_inputs'))+' 个，不同余数 '+str(summary.get('jitter_comparison_mismatches'))+' 个。无队列与截顶样本不可辨识；该校验不声称墙钟等待或不同负载的整数排队部分一致。','']
    text+=['前一已激活 B24 臂因缓存关闭后仍启用 Qdrant transient inventory witness 而失败，证据保留在 '+summary['prior_failed_activation']['path']+'，计费 '+str(summary['prior_failed_activation']['charge_seconds'])+' 秒不退。本次仅修复与关闭状态不符的资源见证条件，全库存扫描及资源门保持；本任务含失败总增量 '+str(summary['task_charge_seconds'])+' 秒。该基础设施失败不作为 S1 性能结果。','']
    recovered=[a['index'] for a in summary['arms'] if a.get('completion_receipt',{}).get('offline_revalidated_without_replay')]
    if recovered:text+=['原生负载完成但后处理契约失败的臂 '+str(recovered)+' 已使用实际双节点排空/实际时钟分辨率证据完整离线重验；原失败result/PHASE_CLOSED及重验失败记录保留，revalidated-vN.json为独立恢复回执，没有重发请求或重收性能样本。','']
    if (HERE/'switch-summary.json').exists():
        switching=read(HERE/'switch-summary.json')
        text+=['选点集中、实际切换、最低分翻转、信号年龄与TPOT构成见 [SWITCHING.md](SWITCHING.md)。S1缩短同节点连续派发段，但实际切换次数增加；慢节点约36.7%的份额是本次实测状态产生的比例，该比例本身不构成错误。RPS约1%的变化不能称吞吐大增。','']
    if not verdict['main_quantitative_gate_passed']:
        text+=['独立留出复验、完整缓存集成、5%/10%/20%/同质/角色互换和更多物理节点端到端均未执行：原因是S1主场景预注册门失败。这些未执行项目不记通过或失败。保留S1源码、二进制、测试与所有负结果供审阅，运行基线继续B24，不实现第二个调度机制。','']
    (HERE/'ANALYSIS.md').write_text('\n'.join(text),'utf-8')
    print(json.dumps({'main_gate_passed':verdict['main_quantitative_gate_passed'],'noise':verdict['baseline_noise_fraction'],'failed_gates':verdict['failed_gates']},ensure_ascii=False))

if __name__=='__main__':main()
