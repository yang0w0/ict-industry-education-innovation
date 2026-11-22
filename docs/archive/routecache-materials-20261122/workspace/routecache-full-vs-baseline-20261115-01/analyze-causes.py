"""Read-only post-run causal audit; no benchmark or production change."""
import collections,csv,json,math,time
from pathlib import Path
from prepare import R,SOURCE,save,sha
from analyze import stats
from report import table,p,n,esc

def read(path):return json.loads(path.read_text('utf-8'))

def main():
    started=time.perf_counter();manifest=read(R/'manifest.json');summary=read(R/'summary.json')
    assert read(R/'verification.json')['status']=='PASS_FULL_MAIN_MODULE_COMPARISON'
    source_paths=['internal/api/server.go','internal/api/request_execution.go','internal/registry/registry.go','internal/routing/scheduler.go']
    for path in source_paths:assert sha(SOURCE/path)==manifest['source_sha256'][path],path
    requests={a['name']:read(R/'runs'/a['name']/'requests-audited.json') for a in summary['arms']}
    results=[];joined=[]
    for a in summary['arms']:
        if a['name'].endswith('D0'):continue
        rows=requests[a['name']];origin=[x for x in rows if x['origin']]
        fast=[x for x in origin if x['backend'] in ['mock-1','mock-2']]
        slow=[x for x in origin if x['backend'] in ['mock-3','mock-4']]
        row=dict(arm=a['name'],n=len(rows),origin_n=len(origin),fast_origin_share=len(fast)/len(origin),
            fast_queue_ms=stats(x['stage']['queue_wall_ms'] for x in fast),slow_queue_ms=stats(x['stage']['queue_wall_ms'] for x in slow),
            full_tpot_ms=stats(x['tpot_ms'] for x in rows),origin_tpot_ms=stats(x['tpot_ms'] for x in origin),
            cohorts={c:dict(n=len([x for x in rows if x['cohort']==c]),
                ttft_ms=stats(x['ttft_ms'] for x in rows if x['cohort']==c),
                hits=sum(x['cached'] for x in rows if x['cohort']==c)) for c in ['NEW','REPEAT']})
        if a.get('full'):
            expected={x['request_id']:x for x in rows};logs={}
            for line in (R/'runs'/a['name']/'gateway.log').read_text('utf-8').splitlines():
                if line.startswith('{'):
                    v=json.loads(line)
                    if v.get('msg')=='request' and v.get('request_id') in expected:
                        assert v['request_id'] not in logs;logs[v['request_id']]=v
            assert len(logs)==len(expected)
            tail=sorted(rows,key=lambda x:x['ttft_ms'],reverse=True)[:math.ceil(len(rows)*.01)]
            tail_ids={x['request_id'] for x in tail};evidence=[]
            for rid,request in expected.items():
                log=logs[rid];wait=log.get('request_execution_dispatch_wait_ns')
                item=dict(arm=a['name'],sequence=request['sequence'],cohort=request['cohort'],request_id=rid,
                    backend=request['backend'],cached=request['cached'],ttft_ms=request['ttft_ms'],
                    gateway_first_visible_ms=log.get('first_visible_ttft_ms'),
                    before_dispatch_ms=log.get('gateway_dispatch_started_elapsed_ms'),
                    staged_wait_ms=None if wait is None else wait/1e6,
                    semantic_query_ms=log.get('semantic_query_ms'),semantic_reason=log.get('semantic_reason'),
                    stage1_verdict=log.get('request_execution_stage1_verdict'),tail=rid in tail_ids)
                joined.append(item)
                if item['tail']:evidence.append(item)
            row['tail']=dict(n=len(evidence),cohorts=dict(collections.Counter(x['cohort'] for x in evidence)),
                reasons=dict(collections.Counter(x['semantic_reason'] or 'not_exposed' for x in evidence)),
                verdicts=dict(collections.Counter(x['stage1_verdict'] or 'not_exposed' for x in evidence)),
                hits=sum(x['cached'] for x in evidence),before_dispatch_ms=stats(x['before_dispatch_ms'] for x in evidence),
                staged_wait_ms=stats(x['staged_wait_ms'] for x in evidence),query_ms=stats(x['semantic_query_ms'] for x in evidence))
            row['l3']=dict(paths=a['cache_paths'],delta=a['cache_delta']['semantic_l3'])
        results.append(row)
    common=[]
    for c in [32,128]:
        names=[f'C{c}_{suffix}' for suffix in ['B0','FULL_SERIAL','FULL_STAGED','B1']]
        count=min(len(requests[name]) for name in names)
        for name in names:
            selected=[x for x in requests[name] if x['sequence']<count]
            assert {x['sequence'] for x in selected}==set(range(count))
            common.append(dict(arm=name,n=count,ttft_ms=stats(x['ttft_ms'] for x in selected)))
    proof=dict(scope='Post-run analysis only; original full statistics remain primary. Common prefix controls composition, not arrival order or load pairing.',
        source_commit=manifest['source_commit'],source_sha256={k:sha(SOURCE/k) for k in source_paths},
        arms=results,common_prefix=common,joined_full_requests=len(joined),
        confirmed_code_path='handler start -> first visible duration includes L3 wait -> finishRequest -> Instance.OnRequestEnd -> EWMATTFTMS -> scheduler weighted TTFT score',
        unmeasured='Exact contribution of the EWMA coupling, and why this staged run had longer L3 dependency calls than legacy, require separate controlled diagnostics.',
        elapsed_seconds=time.perf_counter()-started)
    save('cause-analysis.json',proof)
    with (R/'cause-requests.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,list(joined[0]));writer.writeheader();writer.writerows(joined)
    document=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>全开网关性能原因分析</title><style>body{font:15px/1.75 system-ui;color:#172033;max-width:1400px;margin:30px auto;padding:0 24px}h2{margin-top:32px;border-bottom:2px solid #ddd}table{border-collapse:collapse;width:100%;font-size:13px}td,th{border:1px solid #ccd3dd;padding:9px;text-align:right}td:first-child,th:first-child{text-align:left}th{background:#edf2f7}.scroll{overflow:auto}a{color:#0369a1}</style>',
        '<h1>全开性能变化的原因</h1>',p('2026-11-15 · 只读分析 · '+manifest['source_commit']),
        p('<strong>C32 的低延迟基础路径叠加了低命中 L3 等待，拖慢尾部；C128 的主要收益与调度降低慢节点拥塞一致。吞吐/平均 TPOT 与 P99 指标可以向不同方向变化。</strong>'),
        '<h2>1. 按请求类型看：拖尾集中在语义重复请求</h2>',
        table(['组','类型','N','HIT','TTFT 平均 ms','P95 ms','P99 ms'],[[x['arm'],c,str(v['n']),str(v['hits']),n(v['ttft_ms']['mean']),n(v['ttft_ms']['p95']),n(v['ttft_ms']['p99'])] for x in results for c,v in x['cohorts'].items()]),
        p('语义重复 50% 是输入分组，不等于 50% 命中。C32 staged 只有 54/1140 次回放，约 4.74% 全请求、9.47% REPEAT；大部分 REPEAT 最终仍需回源，先付查询成本。Mock 输出包含问法片段与节点 ID，无法据此验证事实答案质量；low_margin 等安全拒绝不能直接定为算法缺陷。'),
        '<h2>2. staged 当前仍会为 candidates 等待完整查询</h2>',
        table(['组','最慢 1% N','类型','stage1 决策','最终理由','派发前均值 ms','派发前最大 ms','查询均值 ms'],[[x['arm'],str(x['tail']['n']),esc(json.dumps(x['tail']['cohorts'],ensure_ascii=False)),esc(json.dumps(x['tail']['verdicts'],ensure_ascii=False)),esc(json.dumps(x['tail']['reasons'],ensure_ascii=False)),n(x['tail']['before_dispatch_ms']['mean']),n(x['tail']['before_dispatch_ms']['max']),n(x['tail']['query_ms']['mean'])] for x in results if 'tail' in x]),
        p('C32 staged 最慢 12 条全部为 REPEAT、全部得到 candidates；上游开始前已等待约 404–953ms。代码 awaitStagedDispatch 在 overlap_upstream=false 的 candidates 分支等待 e.done；只有 definite_miss/escalate 才提前派发。因此该配置的 staged 是条件协调，不是每条请求都与上游并行。'),
        p('这是已观测到的直接阻塞机制。staged 查询 P95 为254ms、legacy为129ms，但两组是单次非同时观测；没有完整依赖 gate/队列/计算分解，不能断言 staged 算法必然使重排翻倍，也不能把686ms派发前等待全部称作CPU推理。'),
        '<h2>3. C128 主要靠后端负载重新分配降低拥塞</h2>',
        table(['组','快节点占回源比例','快节点平均 queue ms','慢节点平均 queue ms','全请求 TPOT','回源 TPOT'],[[x['arm'],n(100*x['fast_origin_share'])+'%',n(x['fast_queue_ms']['mean']),n(x['slow_queue_ms']['mean']),n(x['full_tpot_ms']['mean']),n(x['origin_tpot_ms']['mean'])] for x in results]),
        p('C128 慢节点平均排队从1348ms降到串行533ms、staged567ms；快节点承担更多回源请求，同时自身排队也增加。整体排队重分配的收益覆盖了部分L3成本，最终P99仍改善21.20%/27.71%。C32各组后端queue为0，缺少同量级的拥塞可消除，L3等待更容易成为尾部主项。上述是机制证据与整体结果一致，不以不同组均值相减冒充逐请求因果分摊。'),
        '<h2>4. 另有已核实的路由观测口径耦合</h2>',
        p('server.go:496 在 handler 入口开始计时；该 start 被传入 pipeStream。server.go:3023 以首正文时刻减 handler start 生成 firstTokenMS，包含L3前置等待；server.go:2455/1820 将其传至 Instance.OnRequestEnd，registry.go:816/827 写入后端 EWMATTFTMS；scheduler.go:4013/4259 又用它计算选路成本。'),
        p('<strong>后果：缓存慢可能被记到选中后端的速度上，继而影响后续路由。</strong>此代码路径已确认；对本轮P99的贡献比例尚无修复前后A/B证据，不把全部退化归于它。客户端端到端TTFT应继续保留；路由使用的后端延迟应从所选上游实际派发起，独立计到首正文，不靠减平均L3时间修补。'),
        '<h2>5. 共同输入前缀复核</h2>',
        table(['组','共同输入 N','平均 TTFT ms','P95 ms','P99 ms'],[[x['arm'],str(x['n']),n(x['ttft_ms']['mean']),n(x['ttft_ms']['p95']),n(x['ttft_ms']['p99'])] for x in common]),
        p('共同前缀来自各组完整交集，作为事后组成检查；不删除主测异常值，不覆盖主结果，不将不同到达时间和负载环境声称为配对实验。'),
        '<h2>处理顺序（未实施）</h2>',
        '<ol><li>拆开客户端TTFT与后端速度样本；保持现有对外指标，用真实派发时刻为路由反馈另建锚点，覆盖重试、HIT、取消和不同执行核心。</li><li>用相同全开配置，仅切换staged的overlap_upstream=false/true；同时验收P99、成功RPS、取消上游和实际生成工作，不能只看客户端更快。</li><li>为L3设置明确的前台等待预算；到期安全回源，禁止把未完成校验当HIT。先利用确定性MISS预筛、减少无收益重排，再讨论4→8并发。</li><li>为全开模式补 dependency caller/gate/shared/work 分段，并把后台画像/索引刷新与前台分开；结合ABBA重复判断reranker长尾和模式差异。</li><li>保持score=.92、margin=.08及版本/租户/上下文围栏；用独立真实答案GT复验同义可复用性。不得降门槛追命中。</li></ol>',
        p('<a href="cause-analysis.json">完整原因统计</a> · <a href="cause-requests.csv">逐请求关联证据</a> · <a href="report.html">原始全开对照报告</a>。未修改生产代码，未重跑压测。'),'</html>']
    (R/'cause-analysis.html').write_text('\n'.join(document),encoding='utf-8')
    save('cause-analysis-verification.json',dict(status='PASS_READ_ONLY_CAUSAL_AUDIT',joined_requests=len(joined),
        original_measurement_summary_sha256=sha(R/'summary.json'),source_sha256=proof['source_sha256'],
        artifacts={name:sha(R/name) for name in ['cause-analysis.json','cause-analysis.html','cause-requests.csv']},
        production_changes=False,new_benchmark=False))
    print(json.dumps(dict(joined_requests=len(joined),common_prefix=common),ensure_ascii=False),flush=True)

if __name__=='__main__':main()
