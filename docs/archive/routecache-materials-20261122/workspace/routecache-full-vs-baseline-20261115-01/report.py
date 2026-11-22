"""Present directly measured joint-module effects, without adding ablation gains."""
import collections,csv,html,json,math,time
from datetime import datetime,timezone,timedelta
from prepare import R,save
from analyze import improvements,stats,finite

def read(p):return json.loads(p.read_text('utf-8'))
def esc(v):return html.escape(str(v))
def n(v,d=2):return '未观测' if v is None else f'{v:,.{d}f}'
def pct(v):return '—' if v is None else f'{v:+.2f}%'
def table(head,rows):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+esc(v)+'</th>' for v in head)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+str(v)+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table></div>'
def p(v):return '<p>'+v+'</p>'

def main():
    started=time.perf_counter();s=read(R/'summary.json');m=read(R/'manifest.json');arms=s['arms'];by={a['name']:a for a in arms}
    blocks=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>网关模块全开与基线对照</title>',
        '<style>body{font:15px/1.7 system-ui,Segoe UI,sans-serif;color:#172033;margin:0;background:#f1f5f9}main{max-width:1440px;margin:auto;background:white;padding:30px}h1{font-size:29px}h2{margin-top:32px;border-bottom:2px solid #cbd5e1}table{border-collapse:collapse;width:100%;font-size:13px;margin:16px 0}td,th{border:1px solid #cbd5e1;padding:8px;text-align:right;vertical-align:top}th{background:#e2e8f0;white-space:nowrap}td:first-child,th:first-child{text-align:left}.scroll{overflow:auto}tr:nth-child(even){background:#f8fafc}.note{padding:14px;background:#eff6ff;border-left:4px solid #0284c7}a{color:#0369a1}code{font-family:Consolas,monospace}</style><main>',
        '<h1>网关主模块全开与基线：C32 / C128</h1>',
        p('2026-11-15 · Asia/Shanghai · 发布源码 <code>'+esc(m['source_commit'])+'</code> · AIPerf '+esc(m['aiperf_version'])),
        '<div class="note">'+p('本报告使用本轮直接测得的联合结果，不相加先前单模块提升。模块全开包含动态调度、L1/L2/请求合并/L3、前缀亲和、限流、重试、日志和指标，并开启默认 L1 准入与 L3 stage1。本轮明确区分 legacy 串行与 staged 协调两种执行核心。')+'</div>',
        '<h2>冻结条件</h2>',
        table(['项目','设置'],[['请求负载','C32 / C128 分别顺序运行；两快两慢；NEW/REPEAT 交替各 50%；逐字重复为 0'],
            ['Mock 曲线','快×2：base=120ms、TPOT=8ms；慢×2：base=260ms、TPOT=14ms；输出 128 工作单位'],
            ['队列/batch','queue threshold=16、slope=40ms、cap=1500ms、max inflight=200；legacy batch threshold=6、slope=.08、max multiple=4'],
            ['AIPerf','每组发压 60 秒，最多 120 秒排空；4 workers / 2 record processors；相同冻结输入与 seed'],
            ['状态隔离','每组重新启动自有 Mock/网关；全开组独立 Qdrant、CPU embedding/reranker；每组 4 条相同预热请求不计入压测'],
            ['基线 B0/B1','同一网关，优化主模块关闭，按相同权重轮询；B1 检查结束漂移'],
            ['直连 D0','同条件直连轮询代理，不经过业务网关，作为附加参照'],
            ['L3 参数','4 个查询并发、2ms acquire timeout、1000ms query budget、threshold=.92、margin=.08；stage1 开启，legacy/staged 分开测试'],
            ['限流/重试','限流开启且额度 1,000,000；零故障负载，不用 429 或失败请求抬高 RPS'],
            ['前缀覆盖','模块开启；原冻结负载无 system/历史共享前缀，Mock physical prefix cache=0，不主张已测出亲和收益'],
            ['保留实验默认','query_memo、eviction、answer_guard、reuse judge、decode_guard、output pools、phase observer 关闭；两种核心均 overlap_upstream=false'],
            ['计量','TTFT 为首个非空正文；分位数 nearest-rank；TPOT 为 ms/Mock 工作单位；RPS 采用 AIPerf 原生值']]),
        p('“主模块全开”按上述可复核配置定义，不代表每个可选实验开关都启用。Mock 只提供协议/工程性能，不证明真实目标 LLM/GPU 性能或答案质量。')]
    comparisons=[]
    for c in [32,128]:
        selected=[a for a in arms if a['concurrency']==c]
        blocks.append('<h2>C'+str(c)+' 结果</h2>')
        blocks.append(table(['组','配置','N','NEW/REPEAT','TTFT P99 ms','P95 ms','P55 ms','P50 ms','全请求平均 TPOT','回源平均 TPOT','AIPerf RPS','业务错误'],[
            [a['name'],esc(a['title']),str(a['requests']),str(a['cohort_counts'].get('NEW',0))+'/'+str(a['cohort_counts'].get('REPEAT',0)),
             *[n(a['all']['ttft_ms'][k]) for k in ['p99','p95','p55','p50']],n(a['all']['tpot_ms']['mean']),n(a['origin']['tpot_ms']['mean']),n(a['success_rps']),str(a['errors'])] for a in selected]))
        base=by.get(f'C{c}_B0');direct=by.get(f'C{c}_D0')
        if base:
            rows=[]
            for a in selected:
                if not a.get('full'):continue
                for ref in [base,by.get(f'C{c}_B1'),direct]:
                    if not ref:continue
                    changes=improvements(a,ref)
                    rows.append([a['name'],ref['name'],*[pct(changes[k]['percent']) for k in ['ttft_p99_ms','ttft_p95_ms','ttft_p55_ms','ttft_p50_ms','tpot_mean_ms','origin_tpot_mean_ms','success_rps']]])
                    for k,v in changes.items():comparisons.append(dict(arm=a['name'],concurrency=c,reference=ref['name'],metric=k,absolute_improvement=v['absolute'],improvement_percent=v['percent']))
            blocks.append(table(['全开组','参照','P99 改善','P95 改善','P55 改善','P50 改善','全请求 TPOT 改善','回源 TPOT 改善','RPS 改善'],rows))
        if base and f'C{c}_B1' in by:
            d=improvements(by[f'C{c}_B1'],base)
            blocks.append(p('结束基线相对 B0：P99 改善 '+pct(d['ttft_p99_ms']['percent'])+'；TPOT 改善 '+pct(d['tpot_mean_ms']['percent'])+'；RPS 改善 '+pct(d['success_rps']['percent'])+'。与漂移同量级的小变化不能据此认定优化或回归。'))
    blocks.append('<h2>联合路径与实际生效情况</h2>'+table(['组','缓存路径','L3 busy 增量','stage1 definite miss 增量','推测重排 started/reused/discarded','HIT 仍启动上游','亲和实际查询','限流拒绝'],[
        [a['name'],esc(json.dumps(a['cache_paths'],ensure_ascii=False)),str(a.get('cache_delta',{}).get('semantic_l3',{}).get('skips',{}).get('busy',0)),
         str(a.get('cache_delta',{}).get('semantic_l3',{}).get('stage',{}).get('stage1_definite_miss',0)),
         '/'.join(str(a.get('cache_delta',{}).get('semantic_l3',{}).get('stage',{}).get(k,0)) for k in ['speculation_started','speculation_reused','speculation_discarded']),
         str(a['audit'].get('cache_upstream_started',0)),str(a.get('affinity_after',{}).get('stats',{}).get('lookups',0)),str(a.get('ratelimit_after',{}).get('rejected',0))] for a in arms if a.get('full')]))
    blocks.append(p('缓存回放包含在全请求 TPOT；回源 TPOT 另列，不能把交付加速称为 decode 加速。staged 中命中前已启动的上游工作单独计数，不能从 HIT 推断零生成成本。stage1 的确定性 MISS 与推测重排需看实际计数，不能只凭配置声称已生效。'))
    tails=[]
    for a in arms:
        if not a.get('full'):continue
        requests=read(R/'runs'/a['name']/'requests-audited.json')
        selected=sorted(requests,key=lambda x:x['ttft_ms'],reverse=True)[:max(1,math.ceil(len(requests)*.01))]
        ids={x['request_id'] for x in selected};logged=[]
        for line in (R/'runs'/a['name']/'gateway.log').read_text('utf-8').splitlines():
            if line.startswith('{'):
                item=json.loads(line)
                if item.get('msg')=='request' and item.get('request_id') in ids:logged.append(item)
        assert len(logged)==len(ids)
        tails.append(dict(arm=a['name'],n=len(ids),
            stage1_verdicts=dict(collections.Counter(x.get('request_execution_stage1_verdict','not_exposed') for x in logged)),
            before_dispatch_ms=stats(x.get('gateway_dispatch_started_elapsed_ms') for x in logged),
            staged_dispatch_wait_ms=stats(x['request_execution_dispatch_wait_ns']/1e6 for x in logged if finite(x.get('request_execution_dispatch_wait_ns'))),
            semantic_query_ms=stats(x.get('semantic_query_ms') for x in logged)))
    save('full-tail-analysis.json',tails)
    def timing_cell(v):return str(v['n'])+' / '+n(v['mean'])+' / '+n(v['p99'])
    blocks.append('<h2>最慢 1% 的网关内等待</h2>'+table(['组','尾部 N','stage1 决策','入口到开始回源 N/均值/P99 ms','staged 派发前等待 N/均值/P99 ms','L3 查询 N/均值/P99 ms'],[
        [a['arm'],str(a['n']),esc(json.dumps(a['stage1_verdicts'],ensure_ascii=False)),timing_cell(a['before_dispatch_ms']),timing_cell(a['staged_dispatch_wait_ms']),timing_cell(a['semantic_query_ms'])] for a in tails]))
    blocks.append(p('这些字段来自同一网关进程单调时钟，窗口有包含/重叠关系，不相加。当前 staged + overlap_upstream=false 在 stage1 给出 candidates 时仍等待完整查询，再决定是否回源；这与显式 overlap_upstream=true 的并行策略不同。完整原始等待统计见 <a href="full-tail-analysis.json">尾部等待审计</a>。'))
    blocks.append('<h2>每组耗时与顺序</h2>')
    rows=[]
    for a in arms:
        r=read(R/'runs'/a['name']/'receipt.json');t=a['timings']
        clock=lambda v:datetime.fromtimestamp(v,timezone(timedelta(hours=8))).strftime('%H:%M:%S')
        rows.append([a['name'],clock(r['started_unix']),clock(r['finished_unix']),*[n(t.get(k),3) for k in ['semantic_dependency_start_seconds','mock_start_seconds','proxy_start_seconds','warmup_seconds','client_start_to_first_request_seconds','configured_dispatch_seconds','drain_after_configured_window_seconds','last_response_to_client_exit_seconds','teardown_seconds','total_seconds']]])
    blocks.append(table(['组','开始','结束','依赖启动 s','Mock 启动 s','网关启动 s','预热 s','客户端初始化 s','发压 s','60s 后排空 s','导出退出 s','关闭 s','总墙钟 s'],rows))
    blocks.append(p('每组 60 秒指发压窗口；启动、预热、排空和导出另计。单次短测、非同时配对、同序列不同长度前缀，不能给出统计显著性或正式性能验收。'))
    blocks.append('<h2>证据与校验</h2>'+table(['组','审计','I/O 峰值','epoch 峰值','比例差','输入不符','NEW 复用','错误'],[
        [a['name'],a['status'],str(a['audit']['peak_client_inflight']),str(a['audit']['metadata_epoch_peak']),str(a['audit']['cohort_count_difference']),str(a['audit']['payload_mismatch']),str(a['audit']['new_reused']),str(a['errors'])] for a in arms]))
    blocks.append(p('<a href="metrics.csv">原始指标</a> · <a href="full-vs-baseline.csv">全开提升完整表</a> · <a href="phase-times.csv">分阶段耗时</a> · <a href="summary.json">全量统计</a> · <a href="manifest.json">冻结定义与源文件哈希</a> · <a href="verification.json">核验收据</a> · <a href="execution.json">流程墙钟耗时</a>。各组 runs 目录保留 AIPerf raw/native 导出、HTTP trace、实际配置、进程和关闭记录。'))
    blocks.append('</main></html>')
    (R/'report.html').write_text('\n'.join(blocks),encoding='utf-8')
    with (R/'full-vs-baseline.csv').open('w',newline='',encoding='utf-8-sig') as f:
        keys=['arm','concurrency','reference','metric','absolute_improvement','improvement_percent'];w=csv.DictWriter(f,keys);w.writeheader();w.writerows(comparisons)
    save('report-generation.json',dict(seconds=time.perf_counter()-started,groups=len(arms)))
    print('FULL_COMPARISON_REPORT',len(arms),flush=True)

if __name__=='__main__':main()
