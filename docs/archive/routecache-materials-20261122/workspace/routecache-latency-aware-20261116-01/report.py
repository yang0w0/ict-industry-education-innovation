"""Collect retained attempts without rewriting their evidence."""
from pathlib import Path
import json,hashlib,datetime
R=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
items=[]
for p in R.glob('C*/manifest.json'):
    m=read(p); folder=p.parent; result=read(folder/'results.json') if (folder/'results.json').exists() else None
    closed=read(folder/'closed.json') if (folder/'closed.json').exists() else None
    items.append(dict(arm=folder.name,created=m['created_unix'],manifest=m,result=result,closed=closed))
items.sort(key=lambda x:x['created'])
final={x['arm']:x for x in items if x['arm'] in ('C256C-v3','C64C-v3','C256Q-v4','C64Q-v4')}
summary=dict(scope='Fixed truth Mock, native AIPerf 0.13.0, 60-second windows; no formal performance acceptance',runs=[])
lines=['# C256 预测选路实现与验证','',
'默认关闭。完整功能回归以 functional-v4 为最终结果；前面的启动、环境及测试前提配置失败全部保留。',
'性能仅为短测筛选。C*-v3 使用局部负载模型；v4 另修复旧代次迟到样本清理和普通排队追加等待，两项均有先失败后通过的回归。',
'比较对照是本轮现有网关全开、预测关闭的 C*-v3；不是直连基线，也不与历史长测拼接。','',
'## 全部尝试','',
'| 窗口 | 请求 | TTFT P50 | P95 | P99 | TPOT均值 | TPOT P99 | RPS | 正确命中率 | 错误 | 完成/策略 |',
'|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|']
for x in items:
    arm=x['arm'];d=x['result'];c=x['closed'];m=x['manifest']
    entry=dict(arm=arm,source_files_sha256=hashlib.sha256(json.dumps(m['source_files'],sort_keys=True,separators=(',',':')).encode()).hexdigest(),
        gateway_sha256=m['gateway_sha256'],mock_sha256=m['mock_sha256'],variant=m['variant'],closed=c)
    if d:
        t=d['raw_wire_ttft_ms'];p=d['all']['tpot_ms']; pol=d.get('policy_observation',{})
        entry.update(requests=d['requests'],errors=d['errors'],ttft=t,tpot=p,rps=d['native_request_rps'],correct_hits=d['correct_hits'],
            correct_hit_rate=d['correct_hit_rate'],repeat_hit_rate=d['correct_repeat_hit_rate'],policy=pol,smoke_pass=d.get('smoke_pass'),policy_active_pass=d.get('policy_active_pass'))
        lines.append(f"| [{arm}]({arm}/results.json) | {d['requests']} | {t['p50']:.2f} | {t['p95']:.2f} | {t['p99']:.2f} | {p['mean']:.4f} | {p['p99']:.4f} | {d['native_request_rps']:.4f} | {100*d['correct_hit_rate']:.3f}% | {d['errors']} | {c.get('complete') if c else 'running'} / {pol.get('supported','not counted')} samples |")
    else:
        lines.append(f'| [{arm}]({arm}/) | — | — | — | — | — | — | — | — | 查看 failure/native-errors | 未取得可用汇总 |')
    summary['runs'].append(entry)
lines += ['', '时间均为 ms；TPOT 为 ms/Mock 输出工作单位，包含缓存回放零值。客户端首正文 TTFT、最近秩分位数；RPS 为 AIPerf 原生全窗口吞吐。四次语义预热不计入主测。', '',
'## 最终候选比较','', '| 并发 | P99下降 | 平均TPOT下降 | TPOT P99下降 | RPS变化 |', '|---|---:|---:|---:|---:|']
summary['comparisons']={}
for concurrency in (256,64):
    a=final.get(f'C{concurrency}C-v3',{}).get('result');b=final.get(f'C{concurrency}Q-v4',{}).get('result')
    if not a or not b: continue
    change=dict(ttft_p99_reduction_pct=100*(1-b['raw_wire_ttft_ms']['p99']/a['raw_wire_ttft_ms']['p99']),
        tpot_mean_reduction_pct=100*(1-b['all']['tpot_ms']['mean']/a['all']['tpot_ms']['mean']),
        tpot_p99_reduction_pct=100*(1-b['all']['tpot_ms']['p99']/a['all']['tpot_ms']['p99']),
        rps_change_pct=100*(b['native_request_rps']/a['native_request_rps']-1))
    summary['comparisons'][str(concurrency)]=change
    lines.append(f"| {concurrency} | {change['ttft_p99_reduction_pct']:.3f}% | {change['tpot_mean_reduction_pct']:.3f}% | {change['tpot_p99_reduction_pct']:.3f}% | {change['rps_change_pct']:+.3f}% |")
lines += ['',
'## 条件与边界','',
'- 50% 语义 REPEAT、50% 唯一 NEW；不可循环的相同轨迹前缀，真值 fixture、oracle、输入哈希见各 manifest。全部主测不裁剪冷启动，不只选末段。',
'- 四后端：快节点 base=120ms/TPOT=8ms，慢节点 260ms/14ms；128 输出单位；queue-threshold=16、slope=40ms、max-delay=1500ms、max-inflight=200；prefix-cache-capacity=0；固定 seed。生成始终为 Mock，CUDA 仅用于既有 embedding/rerank。',
'- C=旧全开（配置0在装配后实际每节点64），T=仅设网关上限200，P=T+预测，Q=P+收益等待和既有队列；R/W保留上限64。Mock上限与全部后端参数从未改变。200仅是本次Mock的显式上限，不是生产建议。',
'- v1预测要求纯后端timings，固定Mock不提供该格式，因此没有有效训练。保留初版数据，但不能将其当成预测生效证据。v2改用独立可见交付窗口，v3按相近负载局部拟合。',
'- C256C 原始尝试4083请求、1次503；失败不与后续零错误窗口合并掩盖。C256C-v2 原59秒最末派发门槛失败，原结果保留，duration-review.json说明配置60秒并不要求最后一次发起恰在59秒以后。',
'- C256P-v2 原策略计数器连接了客户端UUID而非网关响应request_id，原失败不覆盖；policy-review.json使用实际审计请求ID重算。v5 harness修正此连接。',
'- functional 起始失败为未设置的示例L3变量；functional-v2为不可写默认Temp/Go缓存、缺SDK和未配置可信测试代理；functional-v3 9/10，限流测试运行于限流关闭配置。functional-v4使用独立Temp/缓存、已有OpenAI SDK 3.16.2、仅本地可信代理和limit-demo QPS=3/burst=2；普通功能Mock输出范围1..64，使短请求能测试配额。上述均不属于固定性能负载。',
'- functional-v4: run-all.ps1全部10/10通过，SDK13/13；go vet、全部Go测试、结构检查通过。go build -p=4 ./...通过。CGO=0，未运行race；未验证真实生成模型或物理共享GPU容量。',
'- 有收益等待的正路径由回归证明；短测若voluntary_waits=0，不将队列开关收益归因于主动等待。多轮配对、同到达率和稳定性验证尚未完成。',
'', '## 证据入口','',
'- [最终源码清单](source-final.json) / [源码覆盖快照](source-v4.zip)；以base commit加覆盖快照复原，原工作区改动全部保留。',
'- [最终功能回归](functional-v4/result.json) / [进程收口](functional-v4/closed.json)。每个压力窗口另有原生AIPerf导出、requests-audited.json、过程日志、manifest与closed收据。',
'- [汇总数据](summary.json)。该汇总不覆盖任何原窗口结果。','']
(R/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(R/'report.md').write_text('\n'.join(lines),encoding='utf-8')
print(json.dumps({'arms':len(items),'comparisons':summary['comparisons']},ensure_ascii=False))
