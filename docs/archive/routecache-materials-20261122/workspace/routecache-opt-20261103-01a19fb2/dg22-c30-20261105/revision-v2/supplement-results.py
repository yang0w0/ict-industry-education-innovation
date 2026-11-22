"""Read-only descriptive supplement from the closed four-arm artifacts."""
from collections import Counter
import csv
import gzip
import json
import math
from pathlib import Path
import statistics

HERE=Path(__file__).resolve().parent
OUT=HERE/'postprocess-recovery-01'


def read(path):return json.loads(Path(path).read_text('utf-8'))
def rows(path):
    with gzip.open(path,'rt',encoding='utf-8') as f:
        for line in f:yield json.loads(line)
def stat(values):
    a=sorted(v for v in values if type(v) in (int,float) and math.isfinite(v))
    return {'count':len(a),'avg':statistics.fmean(a) if a else None,**{k:a[math.ceil(q*len(a))-1] if a else None for k,q in [('p50',.5),('p95',.95),('p99',.99)]}}
def fmt(x):return f'{x:.4f}' if type(x) in (int,float) else 'UNKNOWN'


def main():
    summary=read(OUT/'SUMMARY.json');verdict=read(OUT/'verdict.json');derived=[]
    text=['# C30补充数值与逐对总裁决','',
          '**两对overall均未通过：共同的B24 P99噪声门先失败。** 两臂B24 P99为828.544444与757.044680 ms，绝对差/均值=9.0187001%，超过预注册5%。每对各8项性能/资源相对门均数值PASS，不能越过共同噪声门判胜。保持B24，本轮不继续发压或独立复验。','',
          '|配对|P99变化|TPOT变化|8项数值门|首个未过项|overall|','|---|---:|---:|---|---|---|']
    pairs=[]
    for pair in (1,2):
        data=[r for r in verdict['comparisons'] if r['pair']==pair];p99=next(r for r in data if r['metric']=='TTFT_P99_ms');tpot=next(r for r in data if r['metric'].startswith('TPOT_'))
        pairs.append({'pair':pair,'numerical_gates_passed':all(r['passed'] for r in data),'overall_passed':False,'first_failed_gate':'baseline_P99_noise_exceeds_preregistered_limit'})
        text.append(f'|{pair}|{p99["relative_change"]:.3%}|{tpot["relative_change"]:.3%}|8/8 PASS|B24噪声9.0187% > 5%|未通过|')
    text += ['', '## 直接分段（各行均为mean/P99 ms）','',
             '以request_id逐条关联同请求边界，四臂6类分段覆盖分别为1279/1279、1541/1541、1562/1562、1346/1346。网关“派发前”是进入handler至首次adapter派发的整体历时，不冒充纯CPU或纯等待；选点→首正文已包含该请求后端排队/prefill等，以下不是可加分解，不减总体P99。','',
             '|臂|网关派发前|网关选点区间|选点→首正文|后端排队|后端prefill|后端decode|','|---|---|---|---|---|---|---|']
    for a in summary['arms']:
        index=a['index'];stages=list(rows(OUT/f'arm-{index:02d}/request-stage-index.jsonl.gz'))
        fields=['gateway_before_first_dispatch_ms','gateway_selection_ms','selection_to_first_visible_body_ms','backend_queue_ms','backend_prefill_ms','backend_decode_ms']
        stage_stats={k:stat(r.get(k) for r in stages) for k in fields}
        text.append(f'|{index}|'+ '|'.join(f'{fmt(stage_stats[k]["avg"])}/{fmt(stage_stats[k]["p99"])}' for k in fields)+'|')
        derived.append({'arm':index,'stages_ms':stage_stats,'stage_denominator':a['issued']})
    text += ['', '## DG22实际闭环与浓度','',
             '|臂|初始化|fit/cal/enforce|enforce双方支撑|实际改选/enforce|方向|最长串/切换|','|---|---:|---|---|---|---|---|']
    for a in summary['arms']:
        if a['variant']!='DG22':continue
        g=a['decode_guard'];p=g['phase_counts'];support=g['phase_supported_both_nodes'].get('enforce',0);n=p['enforce'];c=a['actual_dispatch_concentration']
        text.append(f'|{a["index"]}|{g["initialization_requests"]}|{p["fit"]}/{p["cal"]}/{n}|{support}/{n} ({support/n:.2%})|{g["actual_redirects"]}/{n} ({g["actual_redirects"]/n:.2%})|mock-b→mock-a|{c["longest_run_in_completion_clock_order"]}/{c["switches"]}|')
    text += ['', '完整对照最长串/切换：B24①80/309、DG22②20/680、DG22③15/719、B24④84/306。这些是本轮实际最终节点序列；相同时间戳/重叠选点的严格全局先后仍未知，逐条歧义保留。旧weighted lottery只用于原首选，不能解释guard最终choice。B24→DG22包含S1基础与guard，不隔离证明guard贡献。','',
             '|臂|100ms请求数最多窗口 N/最大节点份额|1s请求数最多窗口 N/最大节点份额|选点区间重叠相邻对|','|---|---|---|---:|']
    for a in summary['arms']:
        c=a['actual_dispatch_concentration'];best={}
        for width in (100,1000):
            windows=[w for w in c['windows'] if w['window_ms']==width];w=max(windows,key=lambda w:w['requests']);best[width]=w
        text.append(f'|{a["index"]}|{best[100]["requests"]}/{best[100]["maximum_share"]:.2%}|{best[1000]["requests"]}/{best[1000]["maximum_share"]:.2%}|{c["selection_overlapping_adjacent_pairs"]}|')
        derived[a['index']-1]['peak_count_windows']=best
    text += ['', '## 节点工作量、排队与最慢1%','',
             '|臂/节点|回源请求|Mock工作单位|后端queue mean/P99 ms|节点内请求均值TPOT|最慢1%请求数|','|---|---:|---:|---|---:|---:|']
    for a in summary['arms']:
        for node,n in a['per_node'].items():
            text.append(f'|{a["index"]}/{node}|{n["origin_calls"]}|{n["work_Mock_units"]}|{fmt(n["queue_ms"]["avg"])}/{fmt(n["queue_ms"]["p99"])}|{fmt(n["client_all_request_mean_TPOT_ms_per_Mock_unit"]["avg"])}|{a["slowest_one_percent"]["nodes"].get(node,0)}|')
    text += ['', '最慢1%各取ceil(N×1%)：13/1279、16/1541、16/1562、14/1346。分配构成、实际占用及闭环请求数均改变，节点内均值也不能当独立因果效应；C30闭环不等于固定到达率。','',
             '## 客户端节奏与资源边界','',
             '|臂|相邻native请求开始间隔 mean/P50/P99 ms|原生HTTP trace waiting_ns mean/P99→ms|实际worker同步RSS和峰 MiB|实际RP同步RSS和峰 MiB|','|---|---|---|---:|---:|']
    for a in summary['arms']:
        batch=Path(a['batch']);request_rows=[]
        with (OUT/f'arm-{a["index"]:02d}/requests.csv').open(encoding='utf-8-sig',newline='') as f:request_rows=list(csv.DictReader(f))
        times=sorted(int(r['start_perf_ns']) for r in request_rows);cadence=stat((b-a)/1e6 for a,b in zip(times,times[1:]));waiting=stat(v.get('trace_data',{}).get('waiting_ns')/1e6 for v in rows(batch/'artifacts/profile_export.jsonl.gz') if type(v.get('trace_data',{}).get('waiting_ns')) in (int,float))
        witness=a['effective_client_layout_witness'];workers={(v['pid'],v['create_time']) for v in witness['actual_worker_pids_with_creation']};processors={(v['pid'],v['create_time']) for v in witness['actual_record_processor_pids_with_creation']};wp=[];pp=[]
        for line in (batch/'resources.jsonl').open(encoding='utf-8'):
            sample=json.loads(line);procs=sample.get('processes',[]);wp.append(sum(v['rss'] for v in procs if (v.get('pid'),v.get('create_time')) in workers));pp.append(sum(v['rss'] for v in procs if (v.get('pid'),v.get('create_time')) in processors))
        derived[a['index']-1].update(native_start_gap_ms=cadence,HTTP_trace_waiting_ms=waiting,worker_simultaneous_RSS_peak_bytes=max(wp),RP_simultaneous_RSS_peak_bytes=max(pp),client_internal_waiting='UNKNOWN')
        text.append(f'|{a["index"]}|{fmt(cadence["avg"])}/{fmt(cadence["p50"])}/{fmt(cadence["p99"])}|{fmt(waiting["avg"])}/{fmt(waiting["p99"])}|{max(wp)/(1<<20):.3f}|{max(pp)/(1<<20):.3f}|')
    text += ['', '相邻请求间隔仅描述原生闭环实际节奏，分母N−1，不是固定外部到达率。trace.waiting_ns是原生HTTP观察字段，含上游等待，不能冒充AIPerf内部队列/调度等待；内部等待及其精确瓶颈归因保持UNKNOWN。资源使用真实service PID+creation与resource trace关联，非CLI推断；所有臂实际峰并发30、worker4、RP2。','',
             '**生命周期边界**：原生完整SSE记录、Mock工作量/请求计数核对、双节点排空和结束零残留均通过；`precise_remote_lifetime_complete=false`，精确远端全生命周期齐全性没有成立，不冒称完整socket/远端RPC/HTTP资源释放均已观测。原生read marker在SSE reader循环后、HTTP context退出前。未知项不填成零。','',
             '## 资源、预算与恢复','',
             '|臂|运行/排空/导出主机最小可用 GiB|全部owned同步RSS和峰 MiB|gateway单独峰RSS MiB（验收15%门）|gateway CPU ms/成功|','|---|---:|---:|---:|---:|']
    for a in summary['arms']:
        m=a['memory_phases']['native_running_drain_and_export'];text.append(f'|{a["index"]}|{m["available_memory_min_bytes"]/(1<<30):.5f}|{m["owned_process_rss_sum_sample_peak_bytes"]/(1<<20):.3f}|{a["gateway_peak_rss_bytes"]/(1<<20):.3f}|{a["gateway_cpu_seconds_per_success"]*1000:.5f}|')
    text += ['', '全部5728条原生请求成功，错误/超时/取消及缺失关联均为0；不截齐、不删尾。资源为采样结果，非连续真峰；主机可用内存包括其他软件影响，不能直接归为本实验内存。',
             '旧首次初始化证据失败计250秒、无AIPerf性能数据；本轮有效四臂1000秒，共1250秒。累计50762/86400秒，保护14640秒不动；扣保护后未花20998秒，C64独立待用1000秒，当前C30待用0秒，真正未预留19998秒；旧未激活750秒已释放。',
             '冻结wrapper的唯一后处理缺口为plan未含scope字段；已核对登记及4份protocol的scope/plan SHA，仅在内存plan视图补同值。原始输入、冻结文件、门槛与数据未改；恢复没有新业务请求。',
             '[完整指标和配对门](ANALYSIS.md) · [原生/CLI/逐请求证据索引](evidence-index.json) · [完整指标HTML](complete-metrics.html) · [恢复证明](report-recovery-receipt.json)','']
    payload={'schema':'C30_readonly_descriptive_supplement_v1','pairs':pairs,'arms':derived,'native_requests':sum(a['issued'] for a in summary['arms']),'precise_remote_lifetime_complete':False,'new_business_requests':0,'frozen_files_mutated':False}
    for name,value in [('SUPPLEMENT.md','\n'.join(text)),('supplement.json',json.dumps(payload,ensure_ascii=False,indent=2)+'\n')]:
        p=OUT/name
        if p.exists():raise FileExistsError('retain existing supplement')
        p.write_text(value,'utf-8')
    print(json.dumps({'supplement':str(OUT/'SUPPLEMENT.md'),'pairs_overall_passed':[p['overall_passed'] for p in pairs],'stage_coverage_complete':all(all(v['count']==a['stage_denominator'] for v in a['stages_ms'].values()) for a in derived),'requests':payload['native_requests']}))


if __name__=='__main__':main()
