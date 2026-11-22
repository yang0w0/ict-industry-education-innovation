"""Render the measured evidence and a concrete, unimplemented repair proposal."""
import csv, html, json, math, time
from datetime import datetime,timezone,timedelta
from pathlib import Path
from prepare import R, save
from analyze import improvements, stats

def esc(x):return html.escape(str(x))
def num(x,d=3):return '未观测' if x is None else f'{x:,.{d}f}' if isinstance(x,(int,float)) else esc(x)
def pct(x):return '—' if x is None else f'{x:+.2f}%'
def table(headers,rows):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+str(x)+'</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table></div>'
def p(text):return '<p>'+text+'</p>'
def bullets(items):return '<ol>'+''.join('<li>'+x+'</li>' for x in items)+'</ol>'
def source(path,line):return f'<a href="../routecache-stage-delivery-20261106/ch15-main/{path}#L{line}">{esc(path)}:{line}</a>'

MODULES = [
('M0','配置契约','固定必要基础','加载配置、模型、凭据及校验规则不能关闭；不单独归因请求性能。','增加向后兼容的隔离开关；bool 指针区分未配置与显式 false；缺省保持现有行为；配置校验拒绝互相矛盾的组合。'),
('M1','结构化日志','主组 M1','仅打开 info 与 access_log；其余优化关闭。','若更高压力下证明日志成为热点，再给写入器增加有界异步队列、批量刷盘、满载策略与排空计数；先保留完整审计日志，不用隐式丢样本换指标。'),
('M2','指标口径','主组 M2','打开指标注册和 StatsCollector；测量窗口内不主动抓取 /metrics。','分别记录 Observe、聚合和 scrape 的成本；复用有界缓冲，后台聚合；保持名称、标签和分母不变；高基数输入不得成为标签。'),
('M3','上游适配','固定必要基础','HTTP/SSE 转发、连接池及取消传播始终存在；B0 与 D0 仅能衡量基础网关整体差异。','增加同接口的纯转发基准包装与独立 httptest fixture；对连接等待、首响应头、首正文分别记时，不变更现有超时和 SSE 边界。'),
('M4','注册与熔断','M7 的必要依赖','动态调度内必须有实例状态；本轮不注入错误，未考验熔断。','为熔断策略增加独立开关，实例注册和并发账本保留；故障注入后单独验收状态迁移、恢复探测与客户端取消不误计失败。'),
('M5','负载采集','M7 的必要依赖','round_robin 不装配，dynamic 才启动健康和指标抓取；不能把现有 M7 结果称为仅调度算法的净开销。','增加 collector.enabled 与健康/指标分别开关；关闭时保留静态实例和请求内本地计数，信号可用性明确标记，禁止将缺测写成零负载。'),
('M6','上下文估算','固定必要基础','请求校验和调度估算的共同基础，没有独立运行期关闭入口。','增加离线固定输入的估算耗时基准；与真实 tokenizer 的误差另验收；若提供旁路，只允许实验注入冻结的估算结果，不删除生产上下文安全校验。'),
('M7','动态调度','主组 M7（含必要注册/采集）','cache/prefix/rate/retry/metrics/日志均关闭；只启用 dynamic。','优先定位快慢节点分流、排队和解码负载；在相同输入上比较代价模型，而非按单次 P99 试权重；增加独立子功能开关后再拆队列、准入、池化和 decode guard。'),
('M8','多级缓存','M8_exact、M8_semantic','L1/L2/SingleFlight 共用开关；本轮全体输入逐字唯一，精确层是负对照。L3 使用真实 CPU embedding/reranker 与独立 Qdrant。','先补 L1/L2/SingleFlight 独立开关及关闭语义；再按查询准入、embedding、检索、重排、终态验证、写回和排空分别归因，所有安全围栏和质量门保持。'),
('M9','前缀亲和','M9_dependency，条件对照','原代码仅在 dynamic 分支装配，必须相对 M7 比较；单轮无 system/历史消息，且 Mock prefix cache=0，本负载不具备物理前缀收益。','新增独立亲和装配入口；准备冻结的共享 system/对话历史正例与无前缀负例；物理前缀缓存只在一整对对照中同时启用；同时核对命中 token 和实例拥塞，不能只报目录命中。'),
('M10','限流','主组 M10','QPS 与并发额度均为 1,000,000，避免通过拒绝请求伪造低延迟；只测放行路径。','单独补突发、持续超额与多租户对照；成功 RPS、429 比例、等待、释放配对同时验收；证明确有锁争用后才按租户分片。'),
('M11','接入层/重试','主组 M11_retry；接入主干固定','仅切换 retry.enabled；零故障条件下测预算账本成本，不代表重试恢复能力。','保持每次请求的重试预算与单次失败分类；另做 429/503/transport、首字前断开、首字后断开和取消矩阵，已发正文不重试。'),
('M12','进程装配','固定必要基础','负责组合所有功能，不能在同一网关中关闭装配本身。','把已声明开关实际接到构造分支；启动时输出不含凭据的 effective-feature manifest，并用启动检查验证禁用功能没有 goroutine/RPC/存储写入。'),
('M13','Mock 后端','四节点固定环境','两快两慢，所有主组曲线、seed、输出长度、队列、batch 默认参数完全一致。','保留输出工作单位、SSE 事件、真实模型 token 三种单位边界；后续测真实目标模型须另建对照，不能沿用本次百分比。'),
('M14','压测工具','AIPerf 固定测量设备','AIPerf 0.13.0，C32，60 秒发压，最多 120 秒排空；顺序运行。','保留完整 raw/native/HTTP trace 和实际命令；报告客户端初始化、发压、排空与导出分别耗时；分位数从原始逐请求数据统一重算。'),
('M15','部署运行','固定环境','本轮通过自有原生进程启动，不运行容器或修改已有服务。','仅关闭本次创建的 PID，校验端口释放；复测复用同样 CPU 预算、依赖版本与二进制哈希。'),
('M16','测试验证','本次脚本与审计','请求/原生指标/后端阶段关联、输入前缀、50/50 与 C32 均校验。','完整保留失败和缺测；没有 request ID 的直连代理只报告可验证量，不按时间猜测关联。'),
('M17/M18','验收管理/桌面客户端','本轮未启动','这些独立服务不在本轮请求链路，不能用网关压测给其性能结论。','若需测管理台，另建 UI/控制链任务；不混入推理请求的单模块 RPS。')]

def diagnose(a,by):
    name=a['name'];st=a['all']['ttft_ms'];tp=a['all']['tpot_ms'];paths=a['cache_paths'];delta=a.get('cache_delta') or {}
    measured=f"实测 {a['requests']:,} 请求，错误 {a['errors']}；TTFT P99/P95/P55 = {num(st['p99'])}/{num(st['p95'])}/{num(st['p55'])} ms；全请求平均 TPOT {num(tp['mean'])} ms/工作单位；RPS {num(a['success_rps'])}。"
    if name=='M1':
        evidence='实现为每条日志分配 map、JSON 序列化，再在同一互斥锁内同步 Write：'+source('internal/accesslog/accesslog.go',89)+'。这是可扩展性风险；单次几乎不变的结果不能证明已发生写锁瓶颈。'
        solution=['先把日志组相对 B0 的变化与 B1 漂移幅度并列；不把亚毫秒差异称为优化收益。','若更高压力下 CPU/阻塞 profile 指向序列化或 writer，采用有界批量写入；定义阻塞或丢弃策略并公开 dropped/queue_depth/flush_latency。','完成时排空队列，校验有效请求数与日志条数；不改变错误、取消和 cache 状态的审计语义。']
    elif name=='M2':
        evidence='开启指标会注册指标并启动后台 StatsCollector：'+source('cmd/gateway/main.go',282)+'。此组包含该模块的后台聚合成本；不包含额外高频 Prometheus scrape。'
        solution=['将请求路径 Observe、周期快照和实际 scrape 分别量测，先判断成本落在哪一步。','只在证明有压力时调整采集频率或缓冲复用；保持累计计数、标签、取消分母和时序一致。','为高频 scrape 单独建立额外一组 60 秒对照；本次没有该证据，不宣称 scrape 开销为零。']
    elif name=='M7':
        base=by['B0'];fast=sum(v for k,v in a['origin_backend_counts'].items() if k in ['mock-1','mock-2'])
        evidence='冻结权重 GPU=.25、并发=.25、EWMA TTFT=.20、queue=.15、context=.15；TPOT/decode_queue 权重为 0。成本相加见 '+source('internal/routing/scheduler.go',4259)+'。快节点承接 '+str(fast)+'/'+str(a['requests'])+'（'+num(100*fast/a['requests'],2)+'%）；TTFT P50 从 '+num(base['all']['ttft_ms']['p50'])+' ms 变为 '+num(st['p50'])+' ms。按节点分布和独立阶段判断机制，不把任一单项改善等同于全面提升。'
        solution=['先用本组逐请求 backend 分布、Mock queue/prefill/decode 和诊断组 gateway dispatch 确定尾部在网关选点还是上游。','冻结服务曲线训练口径，显式使用可用的已完成生成 TPOT 与 decode 占用；缺失/陈旧信号保守回退，不当成 0。','将预计首字收益与解码拥塞成本拆开，增加软份额与恢复探测约束，避免两台快节点被压到更高 batch 放大。','配置字段、默认值和接口先冻结；采用成对重放或 ABBA、多轮独立 60 秒组复验，再决定权重、归一化量级和默认策略。']
    elif name=='M8_exact':
        evidence='所有 65,536 个输入 payload 唯一，只有语义重复，没有逐字重复；因此 L1/L2/SF 无复用收益是工作负载与键语义不匹配。Lookup 仍做完整 key/policy/version 检查和逐层查询：'+source('internal/cache/orchestrator.go',574)+'；构造时直接创建 L1/L2：'+source('internal/cache/orchestrator.go',214)+'。'
        solution=['在 M0 增加 cache.l1.enabled、cache.l2.enabled、cache.singleflight.enabled，缺省保持开启；不能把容量 0 当成关闭，因为现有语义会回落默认值。','M8 关闭层时不读、不写、不晋升、不启动该层维护；SF 关闭时不创建 flight。保留版本/租户/生成参数等安全检查。','M12 逐字段装配并提供有效开关快照；用有复用和无复用两种冻结轨迹分别验证 RPC、层命中和条目数。','本次只有语义重复，不用改成逐字重复追命中；若要测 L1/L2 的正向容量收益，另开显式精确重复对照。']
    elif name in ['M8_semantic','M8_serial']:
        sem=a.get('cache_after',{}).get('semantic_l3',{});sd=a.get('cache_delta',{}).get('semantic_l3',{})
        evidence='路径计数：'+esc(json.dumps(paths,ensure_ascii=False))+'。有效执行核心 <code>'+esc(a.get('semantic_execution_core'))+'</code>；overlap_upstream=false，phase observer/memo/stage1 关闭；4 个语义并发槽、2ms acquire timeout、1000ms 查询预算、threshold=.92、margin=.08。命中后仍发起上游 '+str(a['audit'].get('cache_upstream_started',0))+' 次，状态 '+esc(json.dumps(a.get('cached_upstream_statuses',{}),ensure_ascii=False))+'。'+source('docs/interfaces/api.md',99)+' 明确 staged 的 escalate 可以提前派发，因此单独关闭 overlap_upstream 不等于串行。'+p('实际累计计数增量：busy='+str(sd.get('skips',{}).get('busy'))+'；rejections='+esc(json.dumps(sd.get('rejections',{}),ensure_ascii=False))+'；查询 P95 快照='+num(sem.get('query_p95_ms'))+' ms；rerank P95 快照='+num(sem.get('stage',{}).get('rerank_p95_ms'))+' ms。P95 是结束快照，不做前后相减。')+p('Mock 输出带问题前 40 字和节点 ID，不回答这些事实；同义问法的返回文本也可能不同。本次不能作为语义答案正确性的验收，也不能将所有安全拒绝都判成算法缺陷。')
        solution=['按 cache_delta、查询跳过原因、实际 slot/队列、RPC 和独立阶段诊断，先区分安全拒绝、预算超时、准入争用和模型服务耗时；缺测项列为待采集，不能用总 TTFT 倒推。','为查询准入、embedding、向量搜索、rerank、终态复核与后台画像分别增加有界计时和错误计数；不把后台 CPU 时间混成前台等待。','在不改变原问题、完整上下文、版本围栏和质量阈值的前提下，研究已证明必 miss 的本地短路，以及有界并发、总预算和允许的后台画像调度。','若评估 memo，必须保留完整输入指纹、库发布代、容量/字节/TTL 上限与 Reset/写入失效；不得把 Unknown、取消或预算失败缓存成确定 miss。','用能产生真实正确答案的后端建立独立 GT；先验证 NEW 不误复用、异义不串用、同义正确，再评估高命中带来的收益。不得降 threshold/margin 或让 Mock 裁决替代安全证明来追指标。']
    elif name=='M9_dependency':
        evidence='前缀提取明确排除最后一条 user；单轮且无 system 时返回空：'+source('docs/interfaces/prefix.md',62)+'。当前装配仅在 dynamic 分支启用亲和：'+source('docs/interfaces/gateway.md',132)+'。此组相对 M7 才能作条件比较；不满足“其他模块全部关闭”的严格单模块要求。'
        solution=['先新增与路由成本无关的亲和装配入口，或提供显式中性选点适配器；保持普通调度与前缀目录互不隐式开启。','独立冻结共享 system/历史上下文轨迹，仍保持 50% 语义重复/50% 新请求；成对基线与亲和组同时启用相同的后端物理 prefix cache。','统计 eligible_prefix、目录命中、真实命中 token、节省 prefill 和新增 decode/queue；超载时允许破亲和。','完成独立基线后再声称 M9 单模块收益。本轮零覆盖不代表亲和算法无效，也不把两轮噪声当成亲和收益。']
    elif name=='M10':
        evidence='Acquire 在全局互斥锁内完成租户查找、QPS 和并发检查：'+source('internal/ratelimit/limiter.go',177)+'。本组额度远高于负载，只能说明放行路径成本；没有过载保护/公平性证据。'
        solution=['若 profiler 指向同锁争用，按租户分片维护窗口，全局额度用独立轻量同步；先保持现有限额精确语义。','验证请求结束/取消/panic 均释放一次；回收仅作用于空闲且无在途租户。','另冻结配额与突发计划，把成功 RPS、拒绝率、总尝试 RPS、P99 和租户份额同时报告，防止用快速 429 伪造吞吐提升。']
    elif name=='M11_retry':
        evidence='重试预算在每次请求进入时加令牌并持有互斥锁：'+source('internal/api/retry.go',60)+'。Mock 故障率为零，因此没有实际失败恢复样本。'
        solution=['先确认未发生重试；把预算维护成本与失败路径的额外延迟分开。','新增独立故障矩阵：429、503、transport、超时、首字前/后中断与客户端取消；固定 seed 和注入时间线。','首正文后不重试；取消不记后端失败；预算耗尽及时返回原始错误；记录 attempts 与成功请求唯一分母，避免重试放大造成 RPS 误解。']
    else:
        evidence='基线用于比较基础转发成本与运行期漂移，不给某一个不可拆基础模块单独分摊开销。'
        solution=['保持同一二进制、相同四节点参数、预热和客户端配置。','D0 未透传 request ID，因此其 Mock 阶段不能逐请求关联；保留该缺测，不猜测配对。']
    if name in ['M8_semantic','M8_serial']:
        solution.insert(0,'明确 legacy 串行、staged 规划协调、显式 staged overlap 三种执行策略；展示有效执行核心，不能仅显示 overlap_upstream 布尔值。本轮已补同参数 legacy 串行对照。')
        solution.insert(3,'优先按独立子组评估现有 stage1 本地确定性 MISS 预筛与 query_memo，而非重复造优化；每次只开一项，legacy 串行和质量门保持。并发槽、acquire timeout、画像工作和 rerank 容量按实际服务速率配合，不能只增加槽数把排队转移到 CPU 模型。')
    if name=='M7':
        evidence+=p(node_mechanism(by['B0'],a))
        solution.insert(1,'优先复用仓库已有的 TPOT/decode_queue 权重、完成请求服务曲线与 decode_guard 配置，分别建立 M7 内部单因素对照；当前基本路由组这些项均关闭。先用诊断得到的量级校准归一化，再冻结参数；不声称启用现有功能就一定达到目标。')
    return p(esc(measured))+'<div>'+evidence+'</div><h4>解决方案（尚未实施）</h4>'+bullets(solution)

def node_mechanism(before,after):
    def mean(a,nodes,section,key):
        values=[(v['n'],v[section][key]['mean'] if section=='stage_times' else v[section]['mean']) for k,v in a.get('per_backend',{}).items() if k in nodes]
        return sum(n*v for n,v in values if v is not None)/sum(n for n,v in values if v is not None)
    fast=['mock-1','mock-2'];slow=['mock-3','mock-4']
    return '节点机制证据：快节点平均 queue '+num(mean(before,fast,'stage_times','queue_wall_ms'))+' → '+num(mean(after,fast,'stage_times','queue_wall_ms'))+' ms；平均 TPOT '+num(mean(before,fast,'tpot_ms',''))+' → '+num(mean(after,fast,'tpot_ms',''))+'。慢节点平均 queue '+num(mean(before,slow,'stage_times','queue_wall_ms'))+' → '+num(mean(after,slow,'stage_times','queue_wall_ms'))+' ms；平均 TPOT '+num(mean(before,slow,'tpot_ms',''))+' → '+num(mean(after,slow,'tpot_ms',''))+'。这些数据描述本轮负载分配与 batch 代价，不能替代重复验证。'

def concurrency_comparison(arms):
    previous=json.loads((R/'c128-reference-summary.json').read_text('utf-8'))
    old={a['name']:a for a in previous['arms']};rows=[];export=[]
    for a in arms:
        b=old[a['name']];ai=a.get('improvements',{});bi=b.get('improvements',{})
        row=dict(arm=a['name'],reference=a['reference'],c32_requests=a['requests'],c128_requests=b['requests'],
            c32_ttft_p99_ms=a['all']['ttft_ms']['p99'],c128_ttft_p99_ms=b['all']['ttft_ms']['p99'],
            c32_tpot_mean_ms=a['all']['tpot_ms']['mean'],c128_tpot_mean_ms=b['all']['tpot_ms']['mean'],
            c32_rps=a['success_rps'],c128_rps=b['success_rps'])
        for k in ['ttft_p99_ms','ttft_p95_ms','ttft_p55_ms','tpot_mean_ms','success_rps']:
            av=ai.get(k,{}).get('percent');bv=bi.get(k,{}).get('percent')
            row['c32_'+k+'_module_improvement_pct']=av;row['c128_'+k+'_module_improvement_pct']=bv
            row[k+'_effect_difference_percentage_points']=av-bv if av is not None and bv is not None else None
        rows.append([a['name'],esc(a['reference'] or '—'),num(row['c32_ttft_p99_ms']),num(row['c128_ttft_p99_ms']),
            pct(ai.get('ttft_p99_ms',{}).get('percent')),pct(bi.get('ttft_p99_ms',{}).get('percent')),
            num(row['c32_tpot_mean_ms']),num(row['c128_tpot_mean_ms']),num(row['c32_rps']),num(row['c128_rps'])])
        export.append(row)
    with (R/'c32-vs-c128.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,list(export[0]));writer.writeheader();writer.writerows(export)
    return '<h2>9. 与 C128 的同协议对照</h2>'+p('沿用同一发布源码、二进制、输入、Mock 曲线、seed 和每组 60 秒窗口；改变客户端并发。不同并发在不同时间运行，消费输入长度也不同，不能视为并发配对或正式因果估计。模块改善均先相对各自并发的参照计算；不以 C128 数值替代 C32 基线。')+table(['组','参照','C32 P99 ms','C128 P99 ms','C32 模块 P99 改善','C128 模块 P99 改善','C32 TPOT','C128 TPOT','C32 RPS','C128 RPS'],rows)+p('<a href="c32-vs-c128.csv">完整跨并发对照 CSV</a> 另含 P95/P55、TPOT、RPS 的模块效果差异（百分点）。')

def c32_problem_analysis(by):
    if not all(k in by for k in ['B0','M7','M8_serial']):return ''
    base=by['B0'];route=by['M7'];cache=by['M8_serial'];tail=route['slowest_one_percent']
    slow=sum(n for k,n in route['origin_backend_counts'].items() if k in ['mock-3','mock-4'])
    cfg=json.loads((R/'configs/M7.json').read_text('utf-8'))['routing']
    views=json.loads((R/'runs/M7/instances-after.json').read_text('utf-8'))['body']['instances']
    speeds={v['id']:v['signals'] for v in views}
    fast_ewma=sum(speeds[k]['ewma_ttft_ms'] for k in ['mock-1','mock-2'])/2
    slow_ewma=sum(speeds[k]['ewma_ttft_ms'] for k in ['mock-3','mock-4'])/2
    term=(slow_ewma-fast_ewma)*cfg['weights']['ewma_ttft']/cfg['ttft_normalize_ms']
    hits=sum(n for k,n in cache['cache_paths'].items() if k=='HIT/L3')
    sem=cache['cache_after']['semantic_l3'];delta=cache['cache_delta']['semantic_l3']
    out='<h2>6A. C32 的具体症结与执行方案</h2>'
    out+='<h3>调度：慢节点仍决定 P99，P55 有分布边界效应</h3>'
    out+=p('基线 '+str(base['requests'])+' 条回源请求的 queue 平均/P99/最大值为 '+num(base['stage_times']['queue_wall_ms']['mean'])+'/'+num(base['stage_times']['queue_wall_ms']['p99'])+'/'+num(base['stage_times']['queue_wall_ms']['max'])+' ms。M7 仍有 '+str(slow)+'/'+str(route['requests'])+'（'+num(100*slow/route['requests'],2)+'%）请求落到慢节点；最慢 1% 共 '+str(tail['n'])+' 条，节点分布 '+esc(json.dumps(tail['backends'],ensure_ascii=False))+'。')
    out+=p('这批尾部请求在 Mock 自身时钟内，平均 prefill '+num(tail['stage_times']['prefill_wall_ms']['mean'])+' ms，首正文前解码等待 '+num(tail['stage_times']['first_content_decode_wait_ms']['mean'])+' ms，queue '+num(tail['stage_times']['queue_wall_ms']['mean'])+' ms。尾部主要保留了慢节点的服务时间；增加网关排队容量没有对应的瓶颈证据。')
    out+=p('P55 从 '+num(base['all']['ttft_ms']['p55'])+' 变为 '+num(route['all']['ttft_ms']['p55'])+' ms，与快节点占比跨过 55% 的分布边界有关；不能解读成同一个请求都快了一半。P50/P95/P99 仍须分别评估。')
    out+=p('评分分辨率的待验证线索：结束快/慢节点 EWMA TTFT 均值 '+num(fast_ewma)+' / '+num(slow_ewma)+' ms，仅 TTFT 分量的成本差约 '+num(term,6)+'，tie_epsilon='+num(cfg['tie_epsilon'],3)+'；权重为 '+num(cfg['weights']['ewma_ttft'],2)+'、归一化上界 '+num(cfg['ttft_normalize_ms'],0)+' ms。这只说明该分量的区分度，其他成本分量和最终随机打散须结合独立决策日志，不能单凭此式给所有选点归因。')
    route_path=R/'routing-decision-audit.json'
    if route_path.exists():
        audit=json.loads(route_path.read_text('utf-8'))
        out+=p('独立 P_M7 决策日志已直接复核 '+str(audit['n'])+' 个业务请求，策略计数 '+esc(json.dumps(audit['strategies'],ensure_ascii=False))+'。慢节点被选 '+str(audit['slow_selected'])+' 次，其中 '+str(audit['slow_selected_when_fast_had_lower_cost_inside_epsilon'])+' 次满足“快节点最优成本更低、差值仍在 epsilon 内、最终按 tie_break_weighted_random 选择慢节点”。这是完整候选分数的直接证据，不再仅依赖单分量估算；它说明当前随机打散会消化部分成本差，不证明改参数后所有指标都改善。')
        out+=table(['候选节点','平均 GPU 成本','平均并发成本','平均 TTFT 成本','平均上下文成本','TPOT 成本'],[[k,num(v.get('gpu',{}).get('mean'),6),num(v.get('concurrency',{}).get('mean'),6),num(v.get('ewma_ttft',{}).get('mean'),6),num(v.get('context',{}).get('mean'),6),num(v.get('ewma_tpot',{}).get('mean'),6)] for k,v in audit['candidate_contributions'].items()])
        out+=p('<a href="routing-decisions.csv">逐请求候选成本对照</a>；<a href="routing-decision-audit.json">完整评分审计</a>。这些数据来自单独打开决策日志的诊断组，不替代主组性能数值。')
    out+=bullets(['保持输入、Mock 曲线和其他模块关闭，先用 M7 现有 first_token 策略与当前 weighted_cost 作独立 60 秒对照；P99 目标同时受 TPOT、成功 RPS、P50 与快节点负载约束，不直接删除慢节点。',
        '若需要保留 weighted_cost，按当前服务时间尺度校准 ttft_normalize_ms 与 tie_epsilon；一次只改变一个参数，先冻结候选，再按相同顺序复测。不能根据这次结果反复试分数挑最好一组。',
        '先确认观测有效再试 TPOT/decode_guard。当前四台实例的 EWMA/backend TPOT 均不可用，Mock 未启用 diagnostic-timings；已有 instant_tpot 是另一种口径，不得冒充每工作单位的后端生成速度。后续成对试验应统一启用合法完成生成计时，再验证样本数、单位、年龄和门控。'])
    out+='<h3>串行 L3：固定查询开销在低基线下更突出</h3>'
    out+=p('回放命中 '+str(hits)+'/'+str(cache['requests'])+'（'+num(100*hits/cache['requests'],2)+'%；占 REPEAT '+num(100*hits/cache['cohort_counts']['REPEAT'],2)+'%）；busy 跳过 '+str(delta['skips']['busy'])+'（'+num(100*delta['skips']['busy']/cache['requests'],2)+'%）。结束快照查询 P95='+num(sem['query_p95_ms'])+' ms、rerank P95='+num(sem['stage']['rerank_p95_ms'])+' ms；两个分位数样本不同，不相加。主要拒绝计数为 '+esc(json.dumps(delta['rejections'],ensure_ascii=False))+'。')
    out+=p('相对 B0 的 P99 改善为 '+pct(cache['improvements']['ttft_p99_ms']['percent'])+'。在无后端排队的条件下，串行等待会直接进入首正文路径。busy 只是其中一类分支；不能把本轮问题全部归因于并发槽不足，也不能把低命中都当作安全规则缺陷。')
    out+=bullets(['优先用已有 stage1 本地确定性预筛建立独立对照，减少已能证明不匹配的请求进入 embedding/vector/rerank；stage1 冷启动或无法证明时沿原保守回退，保留全部七围栏和质量门。',
        '按阶段诊断中的 caller/gate_wait/shared_wait/work 分清等待与计算；预算依据业务允许增加的 TTFT 冻结，预算耗尽只 failure-open 回源，不把不完整判定当 HIT。先减少无收益 RPC，再考虑并发槽和模型服务容量。',
        '保留 legacy 串行和 staged 两组。staged 的提前回源/取消单独计入后台负担，不能仅用客户端 P99 宣称没有查询成本；不把 overlap_upstream=false 解释成所有核心都串行。',
        'Mock 当前输出包含问法片段与节点 ID，不能验证事实答案正确性。要评估安全拒绝是否可改善，先用有正确答案的独立 GT 和真实输出；保持 .92/.08 门槛，不用降低阈值或编造答案追命中率。'])
    out+='<h3>精确缓存和亲和：本负载是零覆盖对照</h3>'+p('完整 payload 没有逐字重复，且没有 system/历史共享前缀。亲和目录实际 lookups/hits 为零；这一组即使数字比 M7 更好，也不能把变化归因于前缀复用。应增加单独冻结的正向覆盖轨迹，成对启用相同物理前缀缓存后再判断。当前用户指定的语义 50/50 结果照实保留，不改成逐字重复来追指标。')
    out+=p('上述方案尚未修改生产实现。基础模块及 M7/M9 装配依赖、L1/L2/SF 开关限制继续单列；没有将不可拆依赖伪报为纯模块收益。')
    return out

def main():
    started=time.perf_counter();summary=json.loads((R/'summary.json').read_text('utf-8'));manifest=summary['manifest'];arms=summary['arms'];by={a['name']:a for a in arms}
    parts=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
        '<title>RouteCache C32 模块消融压测</title><style>body{font:15px/1.7 system-ui,Segoe UI,sans-serif;color:#1e293b;background:#f1f5f9;margin:0}main{max-width:1440px;margin:auto;padding:30px 32px;background:white}h1{font-size:30px}h2{margin-top:38px;border-bottom:2px solid #cbd5e1;padding-bottom:8px}h3{margin-top:28px}h4{margin-bottom:8px}a{color:#0369a1}table{border-collapse:collapse;width:100%;font-size:13px;margin:15px 0}th,td{border:1px solid #cbd5e1;padding:8px 10px;text-align:right;vertical-align:top}th{background:#e2e8f0;white-space:nowrap}td:first-child,th:first-child{text-align:left}tr:nth-child(even){background:#f8fafc}.scroll{overflow:auto}.note{background:#eff6ff;border-left:4px solid #0284c7;padding:14px 18px}.warn{background:#fff7ed;border-left:4px solid #ea580c;padding:14px 18px}code{font-family:Consolas,monospace;font-size:.9em}li{margin:8px 0}.muted{color:#64748b}@media print{body{background:white}main{padding:0}table{font-size:9px}h2,h3{break-after:avoid}.scroll{overflow:visible}}</style><main>',
        '<h1>RouteCache 模块消融压测与解决方案</h1>',
        p('日期：2026-11-15（Asia/Shanghai） · 发布源码 <code>'+esc(manifest['source_commit'])+'</code> · AIPerf <code>'+esc(manifest['aiperf_version'])+'</code>'),
        '<div class="warn">'+p(f"主压测已完成 {summary['completed']}/{summary['planned']} 组。所有提升只来自主组；独立阶段诊断的数值另列。当前源码缺少部分独立开关：M7 需要注册/采集，M9 需要动态调度，L1/L2/SingleFlight 不能逐层关闭。因此，严格意义的“所有代码模块独立开启、其他模块全关闭”仍未全部实现；不能把依赖组伪报为纯单模块结果。")+'</div>',
        '<h2>1. 冻结条件与指标口径</h2>',
        table(['项目','实际条件'],[
            ['并发/发压','32 闭环并发；每组新请求发压 60 秒；最多 120 秒等待在途完成'],
            ['四个 Mock','快×2：base 120ms / TPOT 8ms；慢×2：base 260ms / TPOT 14ms'],
            ['相同物理参数','输出固定 128 工作单位；queue threshold=16，slope=40ms，queue cap=1500ms，max inflight=200；prefix cache=0'],
            ['batch 曲线','沿用 Mock legacy 默认曲线；每组节点状态与命令均保留，不在组间调参'],
            ['输入','65,536 条冻结序列，NEW/REPEAT 交替，各 32,768；所有完整 payload 均不同，语义重复不等于逐字重复'],
            ['预热','每组 4 个相同的语义 seed 请求；不计入压测；重启 Mock 和网关，状态不跨组继承'],
            ['L3 依赖','仅语义缓存相关组启动自有 Qdrant + CPU bge embedding/reranker；未运行目标 LLM/GPU'],
            ['TTFT','AIPerf 每请求首个非空正文延迟；从 wire raw 独立复核；不是首响应头或空 role 事件'],
            ['分位数','统一 nearest-rank：排序后取 ceil(N×p)，报告 P55/P95/P99；原生 AIPerf 汇总分位数另存 summary.json，插值方法差异不混算'],
            ['TPOT','表中全请求值取 AIPerf inter_token_latency 的每请求算术均值；回源值排除 HIT/MERGED；单位 ms/Mock 输出工作单位'],
            ['RPS','主表使用 AIPerf 原生 request_throughput；所有请求成功时即成功 RPS。另保留 N/60、N/接收跨度、N/原生 benchmark_duration'],
            ['提升公式','延迟：(参照−本组)/参照；吞吐：(本组−参照)/参照；负数表示退化，不截断'],
            ['统计边界','单轮、顺序、60 秒闭环；各组读取同一序列的不同长度前缀，不是逐请求严格配对，也没有置信区间'],
            ['硬件环境',f"{manifest['cpu_physical']} 核 / {manifest['cpu_logical']} 逻辑 CPU；RAM {manifest['memory_total_bytes']/2**30:.2f} GiB；{esc(manifest['platform'])}；Go 服务 GOMAXPROCS=4；AIPerf 4 workers / 2 record processors"]]),
        p('Mock SSE 每个正文事件可携带多个工作单位，所以事件间隔与每工作单位 TPOT 不等价；缓存回放的低 TPOT 是交付加速，不能称为 decode 加速。Mock 输出为问题片段与固定词表拼接；本次没有验证事实答案或真实模型质量。'),
        p('官方工具口径参考：<a href="https://github.com/ai-dynamo/aiperf/blob/main/docs/tutorials/time-based-benchmarking.md">AIPerf 时间窗口与排空</a>；<a href="https://github.com/ai-dynamo/aiperf/blob/main/docs/metrics-reference.md">AIPerf 指标定义</a>。实际执行以本机 0.13.0 命令与原始导出为准。'),
        '<h2>2. 主压测结果（全部成功请求）</h2>']
    if all(k in by for k in ['B0','M7','M8_serial']):
        route=by['M7'];serial=by['M8_serial'];ri=route['improvements'];si=serial['improvements']
        findings='<div class="note"><strong>主要发现</strong>'+bullets([
            '动态调度：P99 改善 '+pct(ri['ttft_p99_ms']['percent'])+'、P95 '+pct(ri['ttft_p95_ms']['percent'])+'、P55 '+pct(ri['ttft_p55_ms']['percent'])+'，平均 TPOT 改善 '+pct(ri['tpot_mean_ms']['percent'])+'，RPS '+pct(ri['success_rps']['percent'])+'；P50 改善 '+pct(ri['ttft_p50_ms']['percent'])+'。',
            '显式串行 L3：P99 改善为 '+pct(si['ttft_p99_ms']['percent'])+'；'+str(sum(v for k,v in serial['cache_paths'].items() if k.startswith('HIT/')))+' 次回放命中，复用收益和查询等待须结合本轮阶段数据判断。staged 组的 HIT 还伴随提前启动再取消的上游工作。',
            '精确缓存没有逐字重复输入；前缀组没有可复用的 system/历史前缀，后端物理 prefix cache 也关闭。两者是本负载的机制覆盖限制，不能当成通用无效结论。',
            '全部方案尚未改入生产源码；源码、输入和二进制冻结，原始记录及完整运行耗时随报告交付。'])+'</div>'
        parts.insert(6,findings)
    result=[]
    for a in arms:
        t=a['all']['ttft_ms'];tp=a['all']['tpot_ms'];imp=a.get('improvements',{})
        result.append([esc(a['name']),esc(a['title']),str(a['requests']),f"{a['cohort_counts'].get('NEW',0)}/{a['cohort_counts'].get('REPEAT',0)}",num(t['p99']),num(t['p95']),num(t['p55']),num(tp['mean']),num(a['origin']['tpot_ms']['mean']),num(a['success_rps']),str(a['errors']),esc(a['reference'] or '—'),pct((imp.get('ttft_p99_ms') or {}).get('percent')),pct((imp.get('tpot_mean_ms') or {}).get('percent')),pct((imp.get('success_rps') or {}).get('percent'))])
    parts.append(table(['组','开启功能','N','NEW/语义重复','TTFT P99 ms','P95 ms','P55 ms','平均 TPOT','回源平均 TPOT','AIPerf RPS','错误','参照','P99 提升','TPOT 提升','RPS 提升'],result))
    parts.append(p('M9_dependency 的提升参照是 M7，保留动态调度必要依赖；其他功能组参照 B0。M8_semantic 同时保留 M8_exact 的必要精确层，其逐字命中为负对照；下面另给 L3 的增量比较。限流不触发拒绝，重试不注入故障，这两组仅评价放行路径与预算维护成本。'))
    parts.append('<h3>全部核心指标的改善幅度</h3>'+table(['组','参照','TTFT P99','TTFT P95','TTFT P55','TTFT P50','TTFT 平均','全请求 TPOT','回源 TPOT','E2E P99','E2E 平均','RPS','工作单位/s'],[[a['name'],esc(a['reference'] or '—')]+[pct((a.get('improvements',{}).get(k) or {}).get('percent')) for k in ['ttft_p99_ms','ttft_p95_ms','ttft_p55_ms','ttft_p50_ms','ttft_mean_ms','tpot_mean_ms','origin_tpot_mean_ms','latency_p99_ms','latency_mean_ms','success_rps','output_work_units_per_second']] for a in arms]))
    if 'M8_semantic' in by and 'M8_exact' in by:
        inc=improvements(by['M8_semantic'],by['M8_exact'])
        parts.append('<h3>L3 相对 M8_exact 的条件增量</h3>'+table(['指标','绝对改善','相对改善'],[[esc(k),num(v['absolute']),pct(v['percent'])] for k,v in inc.items()]))
    if 'M8_serial' in by and 'M8_semantic' in by:
        inc=improvements(by['M8_serial'],by['M8_semantic'])
        parts.append('<h3>显式串行相对 staged 的执行核心对照</h3>'+p('只将 execution_core 从 staged 改为 legacy；其他负载、曲线、依赖和质量门保持。本轮已提前冻结串行→staged 的顺序；实际起止时间完整保留，不伪称同时或逐请求配对。')+table(['指标','绝对改善','相对改善'],[[esc(k),num(v['absolute']),pct(v['percent'])] for k,v in inc.items()]))
    if 'B0' in by and 'B1' in by:
        endname='B2' if 'B2' in by else 'B1';drift=improvements(by[endname],by['B0'])
        parts.append('<div class="note">'+p('结束基线 '+endname+' 相对 B0：TTFT P99 改善 '+pct(drift['ttft_p99_ms']['percent'])+'，TPOT 改善 '+pct(drift['tpot_mean_ms']['percent'])+'，RPS 改善 '+pct(drift['success_rps']['percent'])+'。幅度相近的小变化优先视为本轮波动，不能据此认定优化或回归。')+'</div>')
    parts.append('<h3>补充延迟与吞吐</h3>'+table(['组','TTFT 平均 ms','TTFT P50','TTFT 最小/最大','TPOT P95/P99','E2E 平均/P99 ms','工作单位/s','N/60 发压 RPS','原生统计跨度 s'],[[a['name'],num(a['all']['ttft_ms']['mean']),num(a['all']['ttft_ms']['p50']),num(a['all']['ttft_ms']['min'])+' / '+num(a['all']['ttft_ms']['max']),num(a['all']['tpot_ms']['p95'])+' / '+num(a['all']['tpot_ms']['p99']),num(a['all']['latency_ms']['mean'])+' / '+num(a['all']['latency_ms']['p99']),num(a['output_work_units_per_second']),num(a['dispatch_rps']),num(a['native_benchmark_seconds'])] for a in arms]))
    parts.append('<h2>3. NEW 与语义重复分别统计</h2>'+table(['组','类型','N','TTFT P99 ms','P95 ms','P55 ms','平均 TTFT ms','平均 TPOT'],[[a['name'],c,str(v['n']),num(v['ttft_ms']['p99']),num(v['ttft_ms']['p95']),num(v['ttft_ms']['p55']),num(v['ttft_ms']['mean']),num(v['tpot_ms']['mean'])] for a in arms for c,v in a['cohorts'].items()]))
    parts.append('<h2>4. 后端分段与尾部归因</h2>'+p('以下 queue、prefill、decode 都来自同一个 Mock 请求的本地单调时钟。缺失记为未观测；不以“客户端 TTFT − 后端时间”虚构网关开销。D0 代理未透传关联 ID，不能逐请求 join 后端阶段。'))
    parts.append(table(['组','回源数','快/慢节点分布','queue 平均/P99 ms','prefill 平均/P99 ms','首正文前解码等待 平均/P99 ms','完整 decode 平均/P99 ms','最慢 1% 的节点'],[[a['name'],str(a['origin']['n']),esc(json.dumps(a['origin_backend_counts'],ensure_ascii=False)),num(a['stage_times']['queue_wall_ms']['mean'])+' / '+num(a['stage_times']['queue_wall_ms']['p99']),num(a['stage_times']['prefill_wall_ms']['mean'])+' / '+num(a['stage_times']['prefill_wall_ms']['p99']),num(a['stage_times']['first_content_decode_wait_ms']['mean'])+' / '+num(a['stage_times']['first_content_decode_wait_ms']['p99']),num(a['stage_times']['decode_wall_ms']['mean'])+' / '+num(a['stage_times']['decode_wall_ms']['p99']),esc(json.dumps(a['slowest_one_percent']['backends'],ensure_ascii=False))] for a in arms]))
    parts.append(p('首正文前解码等待 = 同一个 Mock 请求内 first_content_elapsed_ms − prefill_end_elapsed_ms；这是首个正文块输出前实际经历的生成/Flush 等待。它与完整 decode 窗口有包含关系，不能把两项相加。不得通过改变 SSE 聚合规则来伪造网关 TTFT 改善。'))
    parts.append('<h3>每个节点的实际代价</h3>'+table(['组','节点','N','TTFT 平均/P99 ms','TPOT 平均','queue 平均 ms','decode 平均 ms'],[[a['name'],esc(k),str(v['n']),num(v['ttft_ms']['mean'])+' / '+num(v['ttft_ms']['p99']),num(v['tpot_ms']['mean']),num(v['stage_times']['queue_wall_ms']['mean']),num(v['stage_times']['decode_wall_ms']['mean'])] for a in arms for k,v in a.get('per_backend',{}).items()]))
    parts.append('<h3>网关内部阶段的独立诊断</h3>')
    phasepath=R/'diagnostic-summary.json'
    if phasepath.exists():
        diagnostic=json.loads(phasepath.read_text('utf-8'))
        parts.append(p('诊断组仍为 C32、两快两慢、50/50、每组 60 秒；额外启用 phase observer、访问日志与 Mock 阶段头，P_M7 另记录现有路由决策日志。因此它们只回答“耗在哪”，不加入主压测提升百分比。表中是实际单请求阶段耗时；嵌套子段不与父段重复相加。'))
        parts.append(table(['诊断组','顶层阶段','有效 N','平均 ms','P55 ms','P95 ms','P99 ms'],[[a['name'],k,str(v['n']),num(v['mean']),num(v['p55']),num(v['p95']),num(v['p99'])] for a in diagnostic['arms'] for k,v in a['phases'].items()]))
        parts.append(table(['诊断组','上游头内部子段','有效 N','平均 ms','P95 ms','P99 ms'],[[a['name'],k,str(v['n']),num(v['mean']),num(v['p95']),num(v['p99'])] for a in diagnostic['arms'] for k,v in a.get('upstream_subphases',{}).items()]))
        parts.append(table(['诊断组','阶段关联 N','有效覆盖率样本','覆盖率平均','覆盖率最小','网关内 TTFT P99 ms'],[[a['name'],str(a['n']),str(a['coverage_ratio']['n']),num(a['coverage_ratio']['mean'],6),num(a['coverage_ratio']['min'],6),num(a['gateway_ttft_ms']['p99'])] for a in diagnostic['arms']]))
        parts.append(p('串行缓存诊断有 '+str(sum(a.get('coverage_missing_cached',0) for a in diagnostic['arms']))+' 条 HIT 缺少网关侧首正文时间标记，只有鉴权/解析/查询段能统计；覆盖率和网关 TTFT 只计算已观测的回源请求，不用 cache_first_write 或客户端时钟替代缺失标记。客户端 AIPerf TTFT 对这些 HIT 仍完整。'))
        parts.append('<h3>L3 内部组件实际耗时（独立诊断）</h3>'+p('caller 是本次调用者等待，gate_wait 是准入等待，shared_wait 是共享工作等待，work 是实际执行工作时间。后几项是 caller 内部或并发窗口，不可全部相加；memo、跳过或未发生 RPC 时保留缺测及有效样本数。')+table(['诊断组','组件/时间窗口','有效 N','平均 ms','P55 ms','P95 ms','P99 ms'],[[a['name'],k,str(v['n']),num(v['mean'],4),num(v['p55'],4),num(v['p95'],4),num(v['p99'],4)] for a in diagnostic['arms'] for k,v in a.get('semantic_components',{}).items()]))
        parts.append(table(['诊断组','请求类型','语义终态计数'],[[a['name'],c,esc(json.dumps(counts,ensure_ascii=False))] for a in diagnostic['arms'] for c,counts in a.get('semantic_reasons_by_cohort',{}).items() if counts]))
        parts.append(p('batch_wait、prefill_interference 只是网关观测代理量，不能当成上游内部物理耗时。阶段 coverage、完整聚合快照及每请求记录保留在诊断目录。日志写入与后台 CPU 不一定处于 TTFT 顶层段内，不能把其时间填为 0。'))
    else:parts.append(p('独立诊断尚未完成；主组没有打开内部 observer，因此不虚构各网关内部子段。'))
    parts.append('<h2>5. 每组完整耗时</h2>'+p('“一分钟一组”指 AIPerf 发新请求窗口。预热、启动、等待在途完成、导出与退出不计入这 60 秒。下面的细分来自原生时间戳及外部 monotonic 计时；子阶段与总耗时有包含关系，不能逐列重复相加。'))
    parts.append(table(['组','依赖启动','Mock 启动','代理启动','预热','静置','客户端初始化至首请求','发压设定','实际首末派发跨度','60s 后排空','末响应后导出退出','AIPerf 进程总时长','关闭','组总墙钟','分析'],[[a['name']]+[num(a['timings'].get(k),3) for k in ['semantic_dependency_start_seconds','mock_start_seconds','proxy_start_seconds','warmup_seconds','settle_seconds','client_start_to_first_request_seconds','configured_dispatch_seconds','request_dispatch_span_seconds','drain_after_configured_window_seconds','last_response_to_client_exit_seconds','aiperf_process_seconds','teardown_seconds','total_seconds','analysis_seconds']] for a in arms]))
    parts.append(p('准备阶段：输入检查 '+num(manifest['timings']['inputs_validation_seconds'])+' 秒；复用冻结二进制 '+num(manifest['timings']['binary_reuse_seconds'])+' 秒；prepare.py 总计 '+num(manifest['timings']['preparation_seconds'])+' 秒。本轮未重建二进制；源码、输入和 Mock 参数与 C128 相同。人工阅读、编写和思考没有可靠自动计时，不伪造精确耗时。'))
    def local_clock(value):return datetime.fromtimestamp(value,timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')
    starts=[]
    for a in arms:
        receipt=json.loads((R/'runs'/a['name']/'receipt.json').read_text('utf-8'))
        starts.append([a['name'],local_clock(receipt['started_unix']),local_clock(receipt['finished_unix']),num(receipt['timings']['total_seconds'])])
    parts.append('<h3>实际执行顺序（Asia/Shanghai）</h3>'+table(['组','启动时间','关闭完成','总墙钟秒'],starts)+p('<a href="execution.json">execution.json</a> 保留运行、独立诊断、统计、报告与校验脚本的阶段墙钟耗时。'))
    failures=[]
    for folder in ['preflight-port-denied','preflight-admin-auth','preflight-admin-auth-second','setup-qdrant-config-format']:
        path=R/folder/'receipt.json'
        if path.exists():
            item=json.loads(path.read_text('utf-8'));failures.append([esc(folder),num(item['timings'].get('total_seconds')),'未开始 AIPerf 主压测'])
    parts.append('<h3>初始化失败与修复的实际耗时（不纳入性能）</h3>'+table(['尝试','墙钟秒','流量状态'],failures))
    if phasepath.exists():
        parts.append('<h3>独立诊断组运行耗时</h3>'+table(['组','依赖启动','预热','AIPerf 总时长','发压设定','60s 后排空','导出退出','关闭','组总墙钟'],[[a['name']]+[num(a['timings'].get(k)) for k in ['semantic_dependency_start_seconds','warmup_seconds','aiperf_process_seconds','configured_dispatch_seconds','drain_after_configured_window_seconds','last_response_to_client_exit_seconds','teardown_seconds','total_seconds']] for a in diagnostic['arms']]))
    parts.append(c32_problem_analysis(by))
    parts.append('<h2>6. 逐模块症结与详细解决方案</h2>')
    for a in arms:
        if a['name'] in ['D0','B0','B1','B2']:continue
        parts.append('<h3>'+esc(a['name']+' · '+a['title'])+'</h3>'+diagnose(a,by))
    parts.append('<h3>严格隔离的工程修复顺序</h3>'+bullets([
        '先由 M0 冻结显式开关：cache.l1/l2/singleflight、collector、breaker 与 prefix 装配语义。默认保持旧行为，负容量继续报错；关闭与不可用要区分。',
        'M8 实现禁用层的 no-read/no-write/no-maintenance；M12 只做参数装配，M11 保持版本/租户/生成参数和终态校验。',
        'M9 从 dynamic-only 装配中分离；如果选点仍需要基础 selector，把中性 selector 明确作为所有亲和对照的固定基础，而不是隐式开启成本路由。',
        '为每个组生成有效特性快照；检查关闭层零 RPC、零命中、零条目增长，关闭采集无抓取，关闭 prefix 不创建目录。仅 YAML 写 enabled:false 不是充分证据。',
        '隔离门禁通过后，再重新按基线→单模块顺序测 C32/60 秒；性能结论需追加独立重复/ABBA 和真实目标模型测试。',
        '补齐 M11 缓存回放首个非空正文 Write/Flush 的单调标记；将交付 TTFT 与生成 TPOT 训练分开。观测回归必须覆盖 HIT、MERGED、MISS 和取消，缺测时返回 unavailable，不填 0。',
        '本报告只给解决方案；没有修改生产实现、发布或推送。配置修复与额外观测也没有追认成模块性能优化。']))
    parts.append('<h2>7. 全部模块覆盖与未完成项</h2>'+table(['ID','模块','本轮状态','边界/问题','下一步'],[[esc(x) for x in row] for row in MODULES]))
    parts.append('<h2>8. 证据与校验</h2>'+table(['组','审计','原始 I/O 窗口峰值','epoch 窗口峰值','epoch 超 32 累计 ms','输入前缀完整','NEW/REPEAT 差','NEW 复用','输入不符','阶段缺失','直连关联缺测'],[[a['name'],a['status'],str(a['audit'].get('peak_client_inflight')),str(a['audit'].get('metadata_epoch_peak')),num(a['audit'].get('metadata_epoch_over32_total_ms')),str(a['audit'].get('complete_input_prefix')),str(a['audit'].get('cohort_count_difference')),str(a['audit'].get('new_reused',0)),str(a['audit'].get('payload_mismatch',0)),str(a['audit'].get('origin_stage_missing',0)),str(a['audit'].get('direct_stage_not_joinable',0))] for a in arms]))
    parts.append(p('并发设置为 32；使用 raw 中 start_perf_ns 到最后响应 perf_ns 的同机单调 I/O 窗口复核。epoch metadata 的换算可能造成边界重叠，峰值和超过配置并发的累计时长均保留，不据此推定实际多发请求。'))
    parts.append(bullets([
        '<a href="metrics.csv">metrics.csv</a>：主指标与相对改善；<a href="improvements.csv">improvements.csv</a>：全部核心指标的绝对/百分比改善；<a href="phase-times.csv">phase-times.csv</a>：完整运行阶段计时。',
        '<a href="summary.json">summary.json</a>：全量统计、分层、cohort、CPU/RAM、原生 AIPerf 分位数、阶段归因与哈希。',
        '<a href="requests.csv">requests.csv</a>：逐请求原生/复核 TTFT、TPOT、cohort、节点与缓存路径；各组 requests-audited.json 保留嵌套阶段。',
        '<a href="manifest.json">manifest.json</a>：发布提交、输入、源文件/二进制 pin、环境和实际 Mock 曲线；<a href="preflight.json">preflight.json</a>：配置检查。',
        '每组 runs/&lt;组名&gt;/aiperf/ 保留 profile_export_raw.jsonl、profile_export.jsonl、原生汇总和 HTTP trace；receipt.json、processes.json、closures.json 保留实际命令、退出与端口证据。',
        '原始数值未删异常值或重采样，组间输入数量不同照实保留；语义复用的答案正确性、故障恢复、Redis 跨副本和真实 GPU 性能均未由本次证明。']))
    parts.append(concurrency_comparison(arms))
    parts.append('</main></html>')
    (R/'report.html').write_text('\n'.join(parts),encoding='utf-8')
    with (R/'module-status.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['id','module','status','boundary','solution']);w.writerows(MODULES)
    import re
    details=[html.unescape(re.sub('<[^>]+>','',c32_problem_analysis(by).replace('</p>','\n\n').replace('</li>','\n').replace('</h3>','\n')))]
    for a in arms:
        if a['name'] in ['D0','B0','B1','B2']:continue
        text=diagnose(a,by).replace('</p>','\n\n').replace('</li>','\n').replace('</h4>','\n')
        details.append(a['name']+' '+a['title']+'\n'+html.unescape(re.sub('<[^>]+>','',text)))
    (R/'solutions.txt').write_text('详细解决方案（尚未实施）\n\n'+'\n\n'.join(details)+'\n\n全部模块覆盖\n'+'\n\n'.join(' | '.join(row) for row in MODULES),encoding='utf-8')
    save('report-generation.json',dict(seconds=time.perf_counter()-started,primary_groups=len(arms)))
    print('REPORT_RENDERED',len(arms),flush=True)

if __name__=='__main__':main()
