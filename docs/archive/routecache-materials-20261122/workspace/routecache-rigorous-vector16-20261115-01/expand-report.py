"""Post-run diagnostics only; never change frozen performance inputs or runtime."""
import collections,csv,datetime,hashlib,html,json,math,re,time
from pathlib import Path
import psutil
from prepare import R,read,save,sha
from paired_stats import nr,mean,write_csv

def f(x):return '未观测' if x is None else f'{x:.3f}'
def main():
    assert read(R/'finished.json')['status']=='COMPLETE','run must finish before supplementary analysis'
    assert read(R/'verification.json')['status']=='PASS'
    started=time.monotonic();s=read(R/'summary.json');p=read(R/'paired-analysis.json');m=s['manifest']
    indexed={a['name']:a for a in s['arms']};comparisons=[];timings=[];counter_rows=[];tail_rows=[];composition=[]
    for a in s['arms']:
        if a['phase']=='module-screen':
            ref=a['reference']
            if a['name'].endswith('_D1'):ref=f'C{a["concurrency"]}_D0'
            if ref:
                b=indexed[ref]
                for key,x,y,higher in [
                    *[(f'ttft_{q}',b['raw_wire_ttft_ms'][q],a['raw_wire_ttft_ms'][q],False) for q in ['mean','p55','p95','p99']],
                    ('tpot_all',b['all']['tpot_ms']['mean'],a['all']['tpot_ms']['mean'],False),
                    ('tpot_origin',b['origin']['tpot_ms']['mean'],a['origin']['tpot_ms']['mean'],False),
                    ('rps',b['native_request_rps'],a['native_request_rps'],True)]:
                    delta=(y-x) if higher else (x-y)
                    comparisons.append(dict(window=a['name'],reference=ref,metric=key,reference_value=x,value=y,
                        absolute_improvement=delta,improvement_percent=delta/x*100,scope='single-window descriptive only'))
        t=a['timings'];drain=t.get('post_client_origin_drain_seconds')
        row=dict(window=a['name'],configured_dispatch_seconds=60,actual_dispatch_span_seconds=t.get('request_dispatch_span_seconds'),
            group_wall_seconds=t.get('total_seconds'),dependency_start_seconds=t.get('semantic_dependency_start_seconds'),
            mock_start_seconds=t.get('mock_start_seconds'),proxy_start_seconds=t.get('proxy_start_seconds'),warmup_seconds=t.get('warmup_seconds'),
            settle_seconds=t.get('settle_seconds'),aiperf_process_seconds=t.get('aiperf_process_seconds'),
            origin_drain_seconds=drain,snapshots_excluding_drain_seconds=t['final_snapshots_seconds']-drain if drain is not None else None,
            teardown_seconds=t.get('teardown_seconds'),analysis_outside_group_seconds=t.get('analysis_seconds'),
            nested_client_bootstrap_seconds=t.get('client_start_to_first_request_seconds'),
            nested_response_drain_seconds=t.get('drain_after_configured_window_seconds'),
            nested_client_exit_seconds=t.get('last_response_to_client_exit_seconds'))
        components=['dependency_start_seconds','mock_start_seconds','proxy_start_seconds','warmup_seconds','settle_seconds','aiperf_process_seconds','origin_drain_seconds','snapshots_excluding_drain_seconds','teardown_seconds']
        assert all(row[k] is not None for k in components)
        row['other_in_group_seconds']=row['group_wall_seconds']-sum(row[k] for k in components)
        assert row['other_in_group_seconds']>-.1
        timings.append(row)
        if a.get('semantic'):
            before=a.get('cache_before',{}).get('semantic_l3',{});after=a.get('cache_after',{}).get('semantic_l3',{})
            for section in ['rejections','skips']:
                for key in sorted(set(before.get(section,{}))|set(after.get(section,{}))):
                    x=before.get(section,{}).get(key,0);y=after.get(section,{}).get(key,0)
                    if isinstance(x,(int,float)) and isinstance(y,(int,float)):
                        counter_rows.append(dict(window=a['name'],counter=section+'.'+key,delta=y-x,scope='counter after minus before; cohort attribution unavailable if request trace absent'))
    for cell in p['cells']:
        c,scene=cell['concurrency'],cell['scenario']
        for letter in ['A','B']:
            selected=[a for a in s['arms'] if a['concurrency']==c and a['scenario']==scene and a['arm']==letter]
            rr=[r for a in selected for r in read(R/'runs'/a['name']/'requests-audited.json') if r['success']]
            rr.sort(key=lambda r:r['raw_ttft_ms']);tail=rr[(len(rr)*99+99)//100-1:]
            observed=[r for r in tail if r['origin'] and (r.get('stage') or {}).get('first_content_elapsed_ms',-1)>=0]
            def avg(fn):return mean([fn(r) for r in observed])
            tail_rows.append(dict(concurrency=c,scenario=scene,arm=letter,tail_requests=len(tail),observed_origin_tail=len(observed),
                tail_backend_counts=json.dumps(collections.Counter(r['backend'] for r in tail)),
                client_ttft_mean_ms=avg(lambda r:r['raw_ttft_ms']),queue_mean_ms=avg(lambda r:r['stage']['queue_wall_ms']),
                prefill_mean_ms=avg(lambda r:r['stage']['prefill_wall_ms']),
                first_content_wait_mean_ms=avg(lambda r:r['stage']['first_content_elapsed_ms']-r['stage']['prefill_end_elapsed_ms']),
                client_minus_backend_mean_ms=avg(lambda r:r['raw_ttft_ms']-r['stage']['first_content_elapsed_ms'])))
        a,b=cell['pooled']['A'],cell['pooled']['B'];h=b['hits']/b['successes']
        assert a['hits']==0
        origin_shift=a['tpot_origin']-b['tpot_origin'];zero_mix=h*b['tpot_origin'];total=a['tpot_all']-b['tpot_all']
        assert abs(total-origin_shift-zero_mix)<1e-8
        composition.append(dict(concurrency=c,scenario=scene,tpot_total_improvement_ms=total,
            origin_mean_difference_ms=origin_shift,cached_zero_mix_at_B_origin_mean_ms=zero_mix,hit_fraction=h,
            interpretation='arithmetic composition, not independent causal compute savings'))
    write_csv('module-improvements-primary.csv',comparisons);write_csv('timing-accounting.csv',timings)
    write_csv('l3-counter-deltas.csv',counter_rows);write_csv('same-tail-decomposition.csv',tail_rows);write_csv('tpot-composition.csv',composition)
    owned_orphans=[];unreadable=[]
    for proc in psutil.process_iter(['pid','name','create_time']):
        if proc.info['name'].lower() not in ['python.exe','pythonw.exe','aiperf.exe','gateway.exe','baseline.exe','mock-backend.exe','llama-server.exe','qdrant.exe']:continue
        try:
            env=proc.environ()
            if env.get('TEMP')==str(R/'temp') and env.get('TMP')==str(R/'temp'):
                owned_orphans.append(proc.info)
        except (psutil.NoSuchProcess,psutil.AccessDenied):unreadable.append(proc.info)
    save('post-run-runtime-audit.json',dict(owned_orphans=owned_orphans,unreadable_candidates=unreadable,
        no_foreign_process_touched=True,status='PASS' if not owned_orphans else 'FAIL',created_unix=time.time()))
    assert not owned_orphans,'owned processes remain; inspect ownership before cleanup'
    cache_cells=[c for c in p['cells'] if c['scenario']!='OVERALL']
    lines=['# 本轮成绩、归因与后续方案','',f'72/72 窗口完成，业务请求 {sum(a["requests"] for a in s["arms"])}；原始证据校验 PASS。',
        '', '本页是原冻结报告的补充；未更改协议、性能窗口或原始结果。生成后端为固定 Mock，L3 为本机真实 Qdrant 与 CPU 模型；业务语义正确性 UNKNOWN，真实生成模型/GPU性能 NOT_RUN。重排为 CPU 16 线程/批处理 16 线程/16 槽；embedding 保持 4 线程/8 槽，Qdrant 服务保持最多 8 个检索工作线程，网关侧独立向量请求池为 16。',
        '', '## 主要对照成绩（合并原始请求）','', '| 并发 / 场景 | A P99 → B P99 ms | A TPOT → B TPOT | A RPS → B RPS | 配对整体稳定收益 |','|---|---:|---:|---:|---|']
    for c in p['cells']:
        a,b=c['pooled']['A'],c['pooled']['B']
        lines.append(f'| {c["concurrency"]} / {c["scenario"]} | {f(a["ttft_ms"]["p99"])} → {f(b["ttft_ms"]["p99"])} | {f(a["tpot_all"])} → {f(b["tpot_all"])} | {f(a["rps"])} → {f(b["rps"])} | {c["overall_status"]} |')
    lines+=['','ISO_CACHE：其他可选模块关闭、缓存关/开；FULL_CACHE：其他主模块固定开启、缓存关/开；OVERALL：四后端轮询代理基线 / 全开网关。缓存开关的净效果不能与整个网关的总效果混为一谈。',
        '', 'A 不启动语义依赖，B 启动 embedding/Qdrant/重排服务，所以这里是整套缓存启用的净效果，包含资源与调度状态变化；不是单独的线程数实验。不能用跨批次结果断言 4→16 线程的独立贡献。',
        '', '各场景 P95/P55、回源 TPOT、四对窗口提升率及小样本区间见 [完整冻结报告](report.md) 和 [配对数据](paired-analysis.json)。六场景区间未作多重比较校正，属于固定 Mock 的探索性结论，不是正式性能资格。',
        '', '## 同一批最慢约 1% 请求的耗时分解','', '| 并发 / 场景 / 条件 | 尾部 N / 可观测回源 N | 后端排队均值 | Prefill 均值 | 首块等待均值 | 客户端其他时间均值 |','|---|---:|---:|---:|---:|---:|']
    for t in tail_rows:
        lines.append(f'| {t["concurrency"]} / {t["scenario"]} / {t["arm"]} | {t["tail_requests"]} / {t["observed_origin_tail"]} | {f(t["queue_mean_ms"])} | {f(t["prefill_mean_ms"])} | {f(t["first_content_wait_mean_ms"])} | {f(t["client_minus_backend_mean_ms"])} |')
    lines+=['','单位 ms。这里是同一批尾部请求的分段平均值，不是各阶段 P99 相加；其他时间包含转发、连接、网关等待及网络等，不能全部视作输入预处理。未观测阶段不填零。完整解码大部分发生在首块之后，不能计入 TTFT。',
        '', '## TPOT 改善的组成','', '| 并发 / 场景 | 全请求均值改善 ms | 回源均值差 ms | 回放零值影响 ms | B 命中占比 |','|---|---:|---:|---:|---:|']
    for x in composition:
        lines.append(f'| {x["concurrency"]} / {x["scenario"]} | {f(x["tpot_total_improvement_ms"])} | {f(x["origin_mean_difference_ms"])} | {f(x["cached_zero_mix_at_B_origin_mean_ms"])} | {x["hit_fraction"]*100:.3f}% |')
    lines+=['','以上是按 B 回源均值拆分的算术组成，不能把回源均值变化都解释成缓存跳过生成，不能把单帧回放的 TPOT=0 解释为模型加速。',
        '', '## 每组及整轮耗时','', f'配置发压总时长：72 × 60 = 4320 秒；执行及原始离线分析总耗时：{read(R/"finished.json")["elapsed_seconds"]:.3f} 秒。准备与第一次配置预检不在该总计时内。',
        '', '| 互不重复的组内阶段 | 72 组累计秒数 |','|---|---:|']
    phase_fields=['dependency_start_seconds','mock_start_seconds','proxy_start_seconds','warmup_seconds','settle_seconds','aiperf_process_seconds','origin_drain_seconds','snapshots_excluding_drain_seconds','teardown_seconds','other_in_group_seconds']
    for key in phase_fields:lines.append(f'| {key} | {sum(t[key] for t in timings):.3f} |')
    lines+=['','AIPerf 总耗时包含启动注册、60 秒发压、响应排空和客户端退出；这些嵌套阶段在 [timing-accounting.csv](timing-accounting.csv) 另列，不能再与 AIPerf 总耗时相加。原始 final_snapshots_seconds 含 post_client_origin_drain_seconds，本补充已扣除重叠。',
        '', '## 主要问题和下一步方案','',
        '1. **尾延迟与命中须分开验收。** 对 P99 未稳定改善的场景，优先用上面的同请求分段定位排队、首块输出或客户端其他等待。128 全开环境应重点核对调度使用的负载、每次真实回源尝试、取消后的在途工作与计数释放；是否存在取消后负载低估，仍需单变量诊断确认，不能仅凭时延断言代码缺陷。',
        '2. **重排加速没有消除所有漏命中。** 对照 [L3 服务计数差值](l3-counter-deltas.csv) 区分 timeout、busy、low_score、low_margin 与槽位/目标拒绝。对 low_margin 的 REPEAT，检查前两候选是否只是同围栏、同可验证答案的副本；只有证据成立才考虑去重后比较不同答案候选，并保留正负样本回归。不能直接放宽 0.92/0.08 校验换命中。',
        '3. **减少重复推理优先于继续堆并发。** 检查已有重排结果缓存/请求合并的实际复用与失效键；若仍是服务计算主导，再独立比较线程/槽位或推理后端。当前重排候选已经是 2，继续削减可能影响候选分差，不能称为等价提速。',
        '4. **筛查结果不直接当成稳定模块贡献。** 日志、指标、调度等单窗口成绩与 [主口径提升 CSV](module-improvements-primary.csv) 仅描述本轮观测；模块差值不能简单相加为全开收益。若需改动某个非缓存模块，应先按同一输入做该模块配对重复，避免修复噪声。',
        '', f'四个缓存场景是否全部支持整体稳定收益：**{all(c["overall_status"]=="STABLE_GAIN" for c in cache_cells)}**。未全部通过时继续保留缓存稳定性门槛，不进入后续 Prefill/新调度优化。',
        '', '本轮所有不利窗口均保留；两处离线准备核验失败未启动服务，相关记录保留在 preparation-attempt-01.json 与 offline-self-check-attempt-01.json。全部测试进程的闭合见原验收与 [运行后审计](post-run-runtime-audit.json)。',
        '', '[完整原报告](report.html) · [主指标 CSV](metrics-primary.csv) · [模块提升 CSV](module-improvements-primary.csv) · [计时 CSV](timing-accounting.csv) · [相同尾部拆分](same-tail-decomposition.csv) · [协议](protocol.json) · [验收](verification.json)']
    text='\n'.join(lines)+'\n';(R/'conclusions.md').write_text(text,encoding='utf-8')
    def inline(t):return re.sub(r'\[([^\]]+)\]\(([^)]+)\)',r'<a href="\2">\1</a>',html.escape(t))
    rendered=[];table=False;row=0
    for line in lines:
        if line.startswith('|'):
            if re.fullmatch(r'[| :\-]+',line):continue
            if not table:rendered.append('<table>');table=True;row=0
            tag='th' if row==0 else 'td';rendered.append('<tr>'+''.join(f'<{tag}>{inline(t.strip())}</{tag}>' for t in line.strip('|').split('|'))+'</tr>');row+=1
        else:
            if table:rendered.append('</table>');table=False
            if line.startswith('#'):
                n=len(line)-len(line.lstrip('#'));rendered.append(f'<h{n}>{inline(line[n:].strip())}</h{n}>')
            elif line:rendered.append('<p>'+inline(line)+'</p>')
    if table:rendered.append('</table>')
    (R/'conclusions.html').write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>16 并发严格压测结论</title><style>body{font:16px system-ui;max-width:1500px;margin:2em auto;padding:0 1em}table{border-collapse:collapse;display:block;overflow:auto}th,td{padding:.5em;border-bottom:1px solid #aaa;text-align:right}th:first-child,td:first-child{text-align:left}p{line-height:1.6}</style>'+'\n'.join(rendered)+'</html>',encoding='utf-8')
    outputs=['conclusions.md','conclusions.html','module-improvements-primary.csv','timing-accounting.csv','l3-counter-deltas.csv','same-tail-decomposition.csv','tpot-composition.csv']
    save('supplement-receipt.json',dict(status='COMPLETE',analysis_seconds=time.monotonic()-started,script_sha256=sha(Path(__file__)),source_summary_sha256=sha(R/'summary.json'),
        output_sha256={n:sha(R/n) for n in outputs},no_new_load_tests=True,no_frozen_harness_changes=True))
    print(json.dumps(dict(status='SUPPLEMENT_COMPLETE',groups=72,primary_module_rows=len(comparisons),same_tail_rows=len(tail_rows),runtime_orphans=len(owned_orphans),seconds=time.monotonic()-started)))

if __name__=='__main__':main()
