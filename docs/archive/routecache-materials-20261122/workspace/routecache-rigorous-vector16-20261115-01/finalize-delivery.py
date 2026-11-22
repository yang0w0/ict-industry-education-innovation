"""Read-only final audit of primary/diagnostic evidence; make one delivery index."""
import collections,csv,hashlib,html,json,re,time
from pathlib import Path
import psutil
from bs4 import BeautifulSoup
from prepare import R,read,sha,save
from analyze import stats,finite

def f(x):return '未观测' if x is None else f'{x:.3f}'
def main():
    m=read(R/'manifest.json');s=read(R/'summary.json');p=read(R/'paired-analysis.json');D=R/'diagnostics-v2';dm=read(D/'manifest.json');ds=read(D/'summary.json');closed=read(D/'closed.json')
    assert read(R/'verification.json')['status']=='PASS' and closed['all_ports_free'] and closed['completed']==4
    assert sha(R/'summary.json')==read(R/'supplement-receipt.json')['source_summary_sha256']
    assert sha(R/'expand_report.py')==read(R/'supplement-receipt.json')['script_sha256']
    assert sha(D/'run_diagnostics.py')==dm['runner_sha256']
    assert all(sha(R/n)==h for n,h in m['harness_sha256'].items())
    assert all(sha(D/'configs'/(a['name']+'.json'))==dm['config_sha256'][a['name']] for a in ds['arms'])
    allarms=[(R,a) for a in s['arms']]+[(D,a) for a in ds['arms']]
    mock_checks=0;rerank_checks=0;diag_requests=0;diag_errors=0;diag_new_reuse=0
    for root,a in allarms:
        folder=root/'runs'/a['name'];procs=read(folder/'processes.json');closures=read(folder/'closures.json')
        assert {q['pid'] for q in procs}<={q['pid'] for q in closures}
        for q in procs:
            args=q['args']
            def arg(k):return args[args.index(k)+1]
            if q['name'].startswith('mock-'):
                i=int(q['name'].split('-')[1]);fast=i<=2
                expected={'-base-latency-ms':120 if fast else 260,'-tpot-ms':8 if fast else 14,'-tokens-min':128,'-tokens-max':128,
                    '-queue-threshold':16,'-queue-slope-ms':40,'-max-queue-delay-ms':1500,'-max-inflight':200,'-prefix-cache-capacity':0,'-rng-seed':20261113+i}
                assert all(int(arg(k))==v for k,v in expected.items()),(a['name'],q['name'])
                assert '-deterministic-request-seed' in args;mock_checks+=1
            if q['name']=='reranker':
                assert arg('-t')==arg('-tb')==arg('-np')=='16' and arg('-c')=='4096'
                text=(folder/'reranker.log').read_text(encoding='utf-8',errors='replace')
                assert 'n_threads = 16' in text and 'n_slots = 16' in text and 'n_ctx_slot = 256' in text
                rerank_checks+=1
        if root==D:
            rr=read(folder/'requests-audited.json');diag_requests+=len(rr);diag_errors+=sum(not x['success'] for x in rr);diag_new_reuse+=sum(x['cohort']=='NEW' and x['cached'] for x in rr)
            assert len(read(folder/'phases-audited.json'))==len(rr)==a['requests']==a['native_request_count']
            assert read(folder/'receipt.json')['state']=='complete' and a['status']=='PASS'
    assert diag_requests==5208 and diag_errors==diag_new_reuse==0
    failed=read(R/'diagnostics/runs/DIAG_C32_DIRECT/receipt.json')
    assert failed['state']=='failed' and 'aiperf_command' not in failed
    assert all(q['name']!='aiperf' for q in read(R/'diagnostics/runs/DIAG_C32_DIRECT/processes.json'))
    markers={str(R/'temp'),str(R/'diagnostics/temp'),str(D/'temp')};orphans=[];unknown=[]
    for proc in psutil.process_iter(['pid','name']):
        if proc.info['name'].lower() not in ['python.exe','pythonw.exe','aiperf.exe','gateway.exe','baseline.exe','mock-backend.exe','llama-server.exe','qdrant.exe']:continue
        try:
            env=proc.environ()
            if env.get('TEMP') in markers:orphans.append(proc.info)
        except (psutil.NoSuchProcess,psutil.AccessDenied):unknown.append(proc.info)
    assert not orphans
    components=[];reason_rows=[];phase_rows=[]
    for a in ds['arms']:
        for name,v in a.get('gateway_phases',{}).items():phase_rows.append(dict(window=a['name'],phase=name,**v))
        for cohort in ['NEW','REPEAT']:
            semantic=read(D/'runs'/a['name']/'semantic-components-audited.json')
            cc=[x for x in semantic if x['cohort']==cohort]
            reasons=collections.Counter(x['reason'] if x['reason'] is not None else 'UNOBSERVED' for x in cc)
            for reason,n in reasons.items():reason_rows.append(dict(window=a['name'],cohort=cohort,reason=reason,n=n))
        groups=collections.defaultdict(list)
        for x in semantic:
            for dep in ['admission','embedding','vector','rerank']:
                obs=x['observation'].get(dep,{})
                if not isinstance(obs,dict):continue
                for key,value in obs.items():
                    if key.endswith('_ns') and finite(value):groups[(dep,obs.get('mode',''),obs.get('status',''),key)].append(value/1e6)
        for (dep,mode,status,key),vv in groups.items():components.append(dict(window=a['name'],component=dep,mode=mode,status=status,metric=key.replace('_ns','_ms'),**stats(vv)))
    def csv_out(name,rows):
        if not rows:return
        fields=list(dict.fromkeys(k for a in rows for k in a))
        with (R/name).open('w',encoding='utf-8-sig',newline='') as file:
            w=csv.DictWriter(file,fields);w.writeheader();w.writerows(rows)
    csv_out('diagnostic-gateway-phases.csv',phase_rows);csv_out('diagnostic-semantic-components.csv',components);csv_out('diagnostic-reasons.csv',reason_rows)
    whole=[c for c in p['cells'] if c['scenario']=='OVERALL'];cache=[c for c in p['cells'] if c['scenario']!='OVERALL']
    v=read(R/'verification.json');finish=read(R/'finished.json')
    lines=['# 严格分块压测交付索引','',f'完成 **72 个主比较窗口 + 4 个独立诊断窗口**。主比较业务请求 **{v["requests"]}**，补充诊断 **{diag_requests}**，合计 **{v["requests"]+diag_requests}**；均无业务错误、无 NEW 缓存复用。',
        '', '**结论：完整网关相对直连轮询基线，两档并发均获得四对窗口支持的性能改善；缓存本身没有在全部场景达到整体稳定收益。**',
        '', '生成后端为固定 Mock，两快两慢；L3 使用本机真实 Qdrant 与 CPU 模型。并发 32/128，每个发压窗口 60 秒，输入设计 50% 语义 REPEAT / 50% NEW，4 次种子预热排除。真实生成模型/GPU性能 NOT_RUN，业务语义答案正确性 UNKNOWN；NEW 复用为零不等于全部 REPEAT 答案正确。',
        '', '## 整体：直连轮询基线 → 网关全开','', '以下为合并原始请求重算的 nearest-rank TTFT，TPOT 单位为 ms/Mock 输出工作单元，含单帧缓存回放零值。基线是既有四后端轮询代理，不是单个后端。',
        '', '| 并发 | N 基线 / 全开 | TTFT P99 ms | TTFT P95 ms | TTFT P55 ms | 平均 TPOT | RPS |','|---|---:|---:|---:|---:|---:|---:|']
    for c in whole:
        a,b=c['pooled']['A'],c['pooled']['B'];lines.append(f'| {c["concurrency"]} | {a["requests"]} / {b["requests"]} | {a["ttft_ms"]["p99"]:.3f} → {b["ttft_ms"]["p99"]:.3f} | {a["ttft_ms"]["p95"]:.3f} → {b["ttft_ms"]["p95"]:.3f} | {a["ttft_ms"]["p55"]:.3f} → {b["ttft_ms"]["p55"]:.3f} | {a["tpot_all"]:.3f} → {b["tpot_all"]:.3f} | {a["rps"]:.3f} → {b["rps"]:.3f} |')
    lines+=['','| 并发 | P99 提升率均值 [95%区间] | TPOT 提升率均值 [95%区间] | RPS 提升率均值 [95%区间] |','|---|---:|---:|---:|']
    for c in whole:
        cells=[]
        for key in ['ttft_p99','tpot_all','rps']:
            x=c['metrics'][key];cells.append(f'{x["mean_gain_percent"]:.3f}% [{x["ci95_percent"][0]:.3f}, {x["ci95_percent"][1]:.3f}]')
        lines.append(f'| {c["concurrency"]} | '+' | '.join(cells)+' |')
    lines+=['','上述提升率按四对独立窗口计算，不能与合并分布的提升百分比混称。ABBA+BAAB 控制顺序，n=4、df=3 的 t 区间样本小且六场景未作多重比较校正，只支持本次固定 Mock 的探索性判断。',
        '', '## 缓存：关闭 → 开启（其他模块固定）','', '| 并发 / 场景 | P99 ms | 平均 TPOT | RPS | HIT / REPEAT | 整体稳定收益 |','|---|---:|---:|---:|---:|---|']
    for c in cache:
        a,b=c['pooled']['A'],c['pooled']['B'];lines.append(f'| {c["concurrency"]} / {c["scenario"]} | {a["ttft_ms"]["p99"]:.3f} → {b["ttft_ms"]["p99"]:.3f} | {a["tpot_all"]:.3f} → {b["tpot_all"]:.3f} | {a["rps"]:.3f} → {b["rps"]:.3f} | {b["repeat_hits"]}/{b["repeat"]} | {c["overall_status"]} |')
    lines+=['','ISO_CACHE 是其他可选模块关闭、RR；FULL_CACHE 是其他主模块固定开启、weighted_cost。32 并发 ISO 的 P99 提升未稳定；128 并发 FULL_CACHE 合并 P99 增加 129.781ms，配对提升率均值为 -11.979%、区间 [-33.384%, +9.426%]，不能宣称稳定改善，也不足以宣称已证明确定退化。',
        '', '各模块独测与相对基线的全部主口径提升见 [模块提升 CSV](module-improvements-primary.csv) 和 [完整主报告](report.html)。单窗口消融仅作描述，M9 是依赖 M7 的对照，不能将各模块差值直接相加为网关总收益。',
        '', '## 当前主要耗时与解决方向','',
        '1. 128 并发全开缓存对照中，同一批最慢约 1% 请求的后端排队均值为关闭时约 960ms、开启时约 1260ms。尾部主要落在后端排队；是否由取消后的在途工作、调度反馈或其他负载状态变化造成，仍需单变量诊断，不凭阶段归属直接断言根因。',
        '2. 补充观察窗口中的已观测鉴权、JSON解析为百分之几毫秒量级；这不等于后端 Prefill。固定 Mock 的 120/260ms 预填充设定不能验证真实模型的输入计算优化。',
        '3. 向量查询服务 P95 仍是几毫秒；全开高并发重排 P95 接近 100ms 总预算，且存在超时和大量分差不足拒绝。优先核对重排完成/超时、已有结果缓存复用、重复候选是否挤占前两名；保持 0.92/0.08 安全校验，不靠放宽门槛换命中。具体证据及分步方案见 [耗时归因与方案](conclusions.md)。',
        '', '## 补充分段与观测边界','',
        '直连代理阶段头预检失败，尚未启动 AIPerf；失败及4次预热均保留，主比较数据不受影响。原直连内部时钟无法补回，继续标为未观测。补充4窗口使用网关全关RR观察基线 / 全开观察窗口；打开阶段观察和访问/调度日志，不加入 Mock 阶段头，避免额外路由校准，性能结果不混入主表。',
        '', '[4窗口完整阶段表](diagnostics-v2/report.md) · [网关阶段CSV](diagnostic-gateway-phases.csv) · [语义查询内部计时CSV](diagnostic-semantic-components.csv) · [请求级拒绝原因CSV](diagnostic-reasons.csv)',
        '', '阶段有嵌套和并行，不能简单求和；语义内部 work 包含连接、远端排队、读体和计算，不等于 CPU 纯计算。按完成/取消/超时状态分组，未观测为 null 或样本数0，不填成零耗时。',
        '', '## 每一部分的耗时与运行配置','',f'主72窗口执行及原始分析：**{finish["elapsed_seconds"]:.3f} 秒**；补充4窗口：**{closed["elapsed_seconds"]:.3f} 秒**。配置发压共 76 分钟；进程启动注册、预热、排空、清理另计。失败预检耗时 {read(R/"diagnostics/failure.json")["elapsed_seconds"]:.3f} 秒、发压0。准备及阶段间人工核查未统一计时，不冒充精确总用时。',
        '', '[72组无重复计时CSV](timing-accounting.csv) · [原始逐组计时CSV](phase-times.csv) · [补充窗口原始计时](diagnostics-v2/summary.json) · [主报告分阶段累计](conclusions.md)',
        '', '运行参数：向量请求池16、L3模型准入16、重排16槽/CPU16线程/批处理16线程；重排总上下文4096、每槽256。Embedding保持4线程/8槽，Qdrant服务检索工作线程上限8。Mock两快两慢参数、种子、输入和输出工作单位数均已逐进程复核。',
        '', '## 验证与交付边界','', f'主原始数据 1,239 项检查 PASS、216 个原始分位数核验 PASS；额外复核 {mock_checks} 个 Mock 进程参数及 {rerank_checks} 个重排服务的实际线程/槽位初始化。补充 {diag_requests} 个请求全部阶段关联成功，零错误、零 NEW 复用。',
        '', '没有遗留的任务环境标记进程，测试端口已释放；未操作其他应用进程。四个缓存场景尚未全部支持整体稳定收益，保持缓存门槛，不进入后续 Prefill/新调度优化。',
        '', '[主协议](protocol.json) · [主哈希清单](manifest.json) · [原始主验收](verification.json) · [补充协议与恢复映射](diagnostics-v2/manifest.json) · [最终复核](delivery-verification.json)']
    text='\n'.join(lines)+'\n';(R/'INDEX.md').write_text(text,encoding='utf-8')
    blocks=[];inside=False;row=0
    def inline(t):
        t=html.escape(t);t=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',r'<a href="\2">\1</a>',t)
        return re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',t)
    for line in lines:
        if line.startswith('|'):
            if re.fullmatch(r'[| :\-]+',line):continue
            if not inside:blocks.append('<table>');inside=True;row=0
            tag='th' if row==0 else 'td';blocks.append('<tr>'+''.join(f'<{tag}>{inline(c.strip())}</{tag}>' for c in line.strip('|').split('|'))+'</tr>');row+=1
        else:
            if inside:blocks.append('</table>');inside=False
            if line.startswith('#'):
                n=len(line)-len(line.lstrip('#'));blocks.append(f'<h{n}>{inline(line[n:].strip())}</h{n}>')
            elif line:blocks.append('<p>'+inline(line)+'</p>')
    if inside:blocks.append('</table>')
    (R/'INDEX.html').write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>严格分块压测交付</title><style>body{font:16px system-ui;max-width:1500px;margin:2em auto;padding:0 1em}table{border-collapse:collapse;display:block;overflow:auto}th,td{padding:.5em;border-bottom:1px solid #aaa;text-align:right}th:first-child,td:first-child{text-align:left}p{line-height:1.6}</style>'+'\n'.join(blocks)+'</html>',encoding='utf-8')
    save('delivery-verification.json',dict(status='PASS',primary_windows=72,diagnostic_windows=4,primary_requests=v['requests'],diagnostic_requests=diag_requests,
        errors=0,new_reuse=0,primary_integrity_checks=1239,mock_process_parameter_checks=mock_checks,rerank_actual_configuration_checks=rerank_checks,
        failed_zero_dispatch_preflight_retained=True,primary_summary_unchanged=True,frozen_harness_unchanged=True,owned_orphans=orphans,unreadable_candidate_processes=unknown,
        semantic_correctness='UNKNOWN',real_model_gpu='NOT_RUN',browser_render='NOT_RUN',producer_sha256=sha(Path(__file__)),
        outputs_sha256={n:sha(R/n) for n in ['INDEX.md','INDEX.html','diagnostic-gateway-phases.csv','diagnostic-semantic-components.csv','diagnostic-reasons.csv']},created_unix=time.time()))
    for name in ['INDEX.html','conclusions.html','report.html']:
        soup=BeautifulSoup((R/name).read_text(encoding='utf-8'),'html.parser')
        for a in soup.find_all('a',href=True):
            target=a['href']
            assert '://' in target or target.startswith('#') or (R/target).exists(),(name,target)
        for t in soup.find_all('table'):
            counts=[len(x.find_all(['td','th'],recursive=False)) for x in t.find_all('tr')];assert len(set(counts))==1
    print(json.dumps(dict(status='DELIVERY_PASS',primary_requests=v['requests'],diagnostic_requests=diag_requests,combined_requests=v['requests']+diag_requests,
        completed_windows=76,mock_parameter_checks=mock_checks,rerank_runtime_checks=rerank_checks,owned_orphans=len(orphans),unreadable_candidates=len(unknown),phase_rows=len(phase_rows),semantic_component_rows=len(components)),ensure_ascii=False))

if __name__=='__main__':main()
