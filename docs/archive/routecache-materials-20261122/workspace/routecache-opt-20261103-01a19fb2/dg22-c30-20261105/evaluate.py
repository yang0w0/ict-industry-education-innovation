"""C30 ABBA gates only; UNKNOWN never passes and pairs are never averaged."""
import argparse
import ast
import csv
import json
import math
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
GIB=1<<30


def read(path):return json.loads(Path(path).read_text('utf-8'))


def quantitative_evaluator():
    path=BASE/'scheduler-c64-20261105-infra2/analyze.py'
    tree=ast.parse(path.read_text('utf-8'))
    funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('numeric','evaluate')]
    assert len(funcs)==2
    context={'math':math};exec(compile(ast.Module(body=funcs,type_ignores=[]),str(path)+'::unchanged-C30-quantitative-gates','exec'),context)
    return context['evaluate']


def evaluate(summary,reg,validated,plan=None):
    verdict=quantitative_evaluator()(summary,reg,validated)
    gates=(plan or {}).get('memory_gates',{})
    for arm in summary['arms']:
        i=arm['index']
        if arm.get('configured_concurrency')!=30 or arm.get('observed_read_marker_concurrency',{}).get('peak')!=30:
            verdict['failed_gates'].append(f'arm_{i}:actual_concurrency_30_unproven')
        layout=arm.get('layout',{})
        if not (layout.get('passed') is True and layout.get('concurrency')==30 and layout.get('workers')==4 and layout.get('record_processors')==2 and layout.get('issue_seconds')==60):
            verdict['failed_gates'].append(f'arm_{i}:C30_w4_RP2_60s_layout_UNKNOWN_or_wrong')
        witness=arm.get('effective_client_layout_witness')
        if not (isinstance(witness,dict) and witness.get('passed') is True and witness.get('concurrency')==30 and witness.get('workers')==4 and witness.get('record_processors')==2):
            verdict['failed_gates'].append(f'arm_{i}:effective_client_process_layout_UNKNOWN_or_failed')
        memory=arm.get('memory_phases',{});stable=memory.get('prearm_stable',{});native=memory.get('native_start',{});runtime=memory.get('native_running_drain_and_export',{})
        if stable.get('passed') is not True or not isinstance(stable.get('available_memory_min_bytes'),int) or stable['available_memory_min_bytes']<max(13.5*GIB,gates.get('prearm_available_bytes',0)) or not isinstance(stable.get('seconds'),(int,float)) or stable['seconds']<max(30,gates.get('prearm_stable_seconds',0)):
            verdict['failed_gates'].append(f'arm_{i}:prearm_30s_13_5GiB_UNKNOWN_or_failed')
        if not isinstance(native.get('available_memory_bytes'),int) or native['available_memory_bytes']<max(12*GIB,native.get('required_bytes') or 0,gates.get('native_start_available_bytes',0)):
            verdict['failed_gates'].append(f'arm_{i}:native_start_12GiB_or_stricter_UNKNOWN_or_failed')
        if not isinstance(runtime.get('available_memory_min_bytes'),int) or runtime['available_memory_min_bytes']<max(7.5*GIB,gates.get('runtime_available_bytes',0)):
            verdict['failed_gates'].append(f'arm_{i}:runtime_7_5GiB_or_stricter_UNKNOWN_or_failed')
        if any(v.get('issues') for v in memory.values() if isinstance(v,dict)):
            verdict['failed_gates'].append(f'arm_{i}:PID_creation_RSS_evidence_issues')
        if arm.get('strict_initialization_passed') is not True:
            verdict['failed_gates'].append(f'arm_{i}:four_initial_requests_no_retry_UNKNOWN_or_failed')
        if arm.get('dual_backend_quiescence_passed') is not True:
            verdict['failed_gates'].append(f'arm_{i}:actual_backend_work_release_UNKNOWN_or_leaked')
        if arm.get('variant')=='DG22':
            guard=arm.get('decode_guard',{})
            if guard.get('missing_guard_context')!=0 or guard.get('phase_population_closed') is not True or guard.get('phase_counts',{}).get('UNKNOWN',0)!=0:
                verdict['failed_gates'].append(f'arm_{i}:DG22_actual_guard_decision_evidence_UNKNOWN_or_missing')
    for row in verdict['comparisons']:
        row['DG22_arm']=row.pop('S1_arm');row['DG22']=row.pop('S1')
        known=all(type(row.get(k)) in (int,float) and math.isfinite(row[k]) for k in ('B24','DG22','relative_change','limit_fraction'))
        row['status']='PASS' if row['passed'] else 'FAIL' if known else 'UNKNOWN'
    verdict['main_quantitative_gate_passed']=not verdict['failed_gates']
    verdict['candidate']='S1-DG22';verdict['concurrency']=30;verdict['workers']=4;verdict['record_processors']=2
    verdict['recommendation']='proceed_to_predeclared_independent_C30_confirmation' if verdict['main_quantitative_gate_passed'] else 'reject_C30_DG22_keep_B24_no_parameter_sweep'
    verdict['first_failed_gate']=verdict['failed_gates'][0] if verdict['failed_gates'] else None
    verdict['candidate_retained']=False
    verdict['retention_note']='C30 only. Even a passing first ABBA requires unused-input independent C30 confirmation. No C64 inference.'
    verdict['metric_denominators']={'native_RPS':'unchanged AIPerf observation_duration','work':'sum all successful Mock work units/native benchmark_duration','TPOT':'arithmetic mean over every native request, no truncation'}
    return verdict


def markdown(summary,verdict):
    def fmt(v):return f'{v:.5f}' if type(v) in (int,float) and math.isfinite(v) else 'UNKNOWN'
    text=['# C30/w4/RP2 原生60秒 ABBA','',
          '仅对应冻结双Mock的C30结果。全部原生请求保留，不截齐完成数；固定Mock工作单位不是模型token。',
          '[全部原生JSON/CSV/CLI/每请求索引](evidence-index.json) · [全部指标](complete-metrics.html) · [逐配对门](comparisons.csv)','',
          '|臂|策略|成功/完成/错误/取消/超时|实际峰并发|TTFT均值/P50/P95/P99 ms|全请求均值TPOT|NEW窗口P99|原生成功RPS|Mock工作单位/s|gateway CPU s/成功|gateway峰RSS MiB|',
          '|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|']
    for a in summary['arms']:
        c=a['completion_counts'];t=a['native_TTFT_ms'];counts='/'.join(str(c.get(k,'UNKNOWN')) for k in ('successful_complete','completed_including_errors','native_errors','cancelled','timeouts'))
        text.append(f'|{a["index"]}|{a["variant"]}|{counts}|{a.get("observed_read_marker_concurrency",{}).get("peak","UNKNOWN")}|'+ '/'.join(fmt(t.get(k)) for k in ('avg','p50','p95','p99'))+'|'+ '|'.join(fmt(v) for v in (a['groups']['ALL']['delivery_TPOT_ms_per_Mock_unit']['avg'],a['groups']['NEW']['delivery_TPOT_ms_per_Mock_unit']['p99'],a['native_request_throughput']['avg'],a['work_units_throughput'],a['gateway_cpu_seconds_per_success'],a['gateway_peak_rss_bytes']/(1<<20)))+'|')
    text += ['', 'TPOT/NEW窗口单位ms/Mock工作单位；全请求均值为请求算术均值。原生RPS沿用AIPerf observation_duration；工作吞吐按完整工作量/native benchmark_duration。阶段可能重叠，不能相减总体P99解释组件。','',
             '|臂|启动前连续30s最小可用GiB|启动前最后可用GiB|native启动可用GiB|运行/排空/导出最小可用GiB|归属全部进程同步RSS和峰MiB|','|---|---:|---:|---:|---:|---:|']
    for a in summary['arms']:
        m=a.get('memory_phases',{});s=m.get('prearm_stable',{});r=m.get('native_running_drain_and_export',{})
        vals=[s.get('available_memory_min_bytes'),s.get('available_memory_last_bytes'),m.get('native_start',{}).get('available_memory_bytes'),r.get('available_memory_min_bytes')]
        text.append(f'|{a["index"]}|'+ '|'.join(fmt(v/GIB) if type(v) is int else 'UNKNOWN' for v in vals)+'|'+fmt(r.get('owned_process_rss_sum_sample_peak_bytes',0)/(1<<20))+'|')
    text += ['', '主机可用内存含其他软件影响。各PID+creation的RSS峰及对应时间、各role同步RSS和峰在每臂summary和owned-pid-creation-rss.csv，不能把不同时间的单进程峰相加当同步峰；gateway-only RSS门单列。','',
             '|DG22臂|初始化|native fit/cal/enforce|enforce双节点支撑/分母|规则实际改选|方向|实际最长串/切换|','|---|---:|---|---|---:|---|---|']
    for a in summary['arms']:
        if a['variant']!='DG22':continue
        g=a['decode_guard'];c=a['actual_dispatch_concentration'];p=g['phase_counts'];support=g['phase_supported_both_nodes'].get('enforce',0)
        text.append(f'|{a["index"]}|{g["initialization_requests"]}|'+ '/'.join(str(p.get(k,0)) for k in ('fit','cal','enforce'))+f'|{support}/{p.get("enforce",0)}|{g["actual_redirects"]}|{g["directions"]}|{c["longest_run_in_completion_clock_order"]}/{c["switches"]}|')
    text += ['', '上述为本轮实际闭环的最终派发；同刻/重叠顺序的不确定性及100ms/1s浓度保留在各臂actual-dispatch-concentration.json。旧weighted lottery只解释原首选，不能解释guard最终选择。B24→DG22包含S1及guard，触发稀疏时不把整体差异归因于guard。','',
             '|配对|指标|B24|DG22|变化|门|状态|','|---|---|---:|---:|---:|---:|---|']
    for r in verdict['comparisons']:
        text.append(f'|{r["pair"]}|{r["metric"]}|{fmt(r["B24"])}|{fmt(r["DG22"])}|{fmt(r["relative_change"])}|{fmt(r["limit_fraction"])}|{r["status"]}|')
    text += ['', f'B24 P99噪声={fmt(verdict["baseline_noise_fraction"])}；每对最小P99收益={fmt(verdict["required_p99_gain_fraction"])}。',
             f'首个未过门：{verdict["first_failed_gate"] or "无；仍需独立未用顺序C30复验"}。',f'结论：{verdict["recommendation"]}；运行基线B24，候选尚未正式保留。',
             f'账本累计{summary.get("charged_seconds","UNKNOWN")}/86400秒；本轮{summary.get("round_charge_seconds","UNKNOWN")}秒，保护预留14640秒。','']
    budget=summary.get('budget',{})
    text += [f'扣保护后未花{budget.get("nonprotected_unspent_seconds","UNKNOWN")}秒；独立待用C64预留{budget.get("C64_separately_pending_seconds","UNKNOWN")}秒，C30未激活待用{budget.get("C30_pending_seconds","UNKNOWN")}秒；真正未预留{budget.get("unreserved_seconds","UNKNOWN")}秒。C30停止后未激活部分释放{budget.get("C30_unactivated_reservation_released_seconds","UNKNOWN")}秒。','']
    return '\n'.join(text)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--report-dir',type=Path,default=HERE);args=parser.parse_args();output=args.report_dir.resolve()
    if not output.is_relative_to(HERE):raise ValueError('Only this C30 report directory or recovery subdirectories allowed')
    summary=read(output/'SUMMARY.json');reg=read(HERE/'preregistration.json');seal=read(HERE/'source-candidate.json')
    admission_path=HERE/'native-admission.json'
    admission=read(admission_path) if admission_path.exists() else read(BASE/'scheduler-followup-20261105/native-dg22/native-admission.json')
    validation=(seal.get('validation',{}).get('build_all_exit_code')==0 and seal.get('validation',{}).get('go_test_all_exit_code')==0 and admission.get('online_tests_passed') is True)
    verdict=evaluate(summary,reg,validation,read(HERE/'plan.json'))
    path=output/'verdict.json'
    if path.exists():raise FileExistsError('Preserve earlier postprocessing verdict; use a new report recovery directory')
    path.write_text(json.dumps(verdict,ensure_ascii=False,indent=2,allow_nan=False)+'\n','utf-8')
    with (output/'comparisons.csv').open('w',encoding='utf-8-sig',newline='') as f:
        columns=list(verdict['comparisons'][0]) if verdict['comparisons'] else ['no_complete_pairs'];writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader();writer.writerows(verdict['comparisons'])
    (output/'ANALYSIS.md').write_text(markdown(summary,verdict),'utf-8')
    print(json.dumps({'C':30,'main_pass':verdict['main_quantitative_gate_passed'],'first_failed_gate':verdict['first_failed_gate'],'retained_baseline':'B24'}))


if __name__=='__main__':main()
