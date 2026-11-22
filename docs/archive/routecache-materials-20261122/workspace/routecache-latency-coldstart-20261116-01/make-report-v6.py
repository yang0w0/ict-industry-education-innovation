import json, math, statistics, hashlib
from pathlib import Path

R = Path(__file__).resolve().parent
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def arm(tag): return read(R/tag/'results.json')
def quant(values,p): return sorted(values)[math.ceil(len(values)*p)-1]
def flat(tag):
    d=arm(tag)
    return dict(name=tag,n=d['requests'],p50=d['raw_wire_ttft_ms']['p50'],p95=d['raw_wire_ttft_ms']['p95'],p99=d['raw_wire_ttft_ms']['p99'],mean=d['all']['tpot_ms']['mean'],tp99=d['all']['tpot_ms']['p99'],rps=d['native_request_rps'],hit=d['correct_hit_rate']*100,repeat=d['correct_repeat_hit_rate']*100,errors=d['errors'])
tags=['C256F-v6','C256F-v6-repeat']
rows=[]
for tag in tags: rows.extend(read(R/tag/'runs'/tag/'requests-audited.json'))
parts=[flat(tag) for tag in tags]
final=dict(name='C256 final pooled',n=len(rows),p50=quant([x['raw_ttft_ms'] for x in rows],.5),p95=quant([x['raw_ttft_ms'] for x in rows],.95),p99=quant([x['raw_ttft_ms'] for x in rows],.99),mean=statistics.mean(x['tpot_ms'] for x in rows),tp99=quant([x['tpot_ms'] for x in rows],.99),rps=len(rows)/sum(x['n']/x['rps'] for x in parts),hit=100*sum(x['cached'] and x['truth_correct'] for x in rows)/len(rows),repeat=100*sum(x['cached'] and x['truth_correct'] for x in rows)/sum(x['cohort']=='REPEAT' for x in rows),errors=sum(not x['success'] for x in rows))
old=flat('C256Q-v2'); original=flat('C256C-v2'); low=flat('C64F-v6'); lowref=flat('C64C-v4')
def gains(a,b):return {'ttft_p99_reduction':100*(1-a['p99']/b['p99']),'mean_tpot_reduction':100*(1-a['mean']/b['mean']),'tpot_p99_reduction':100*(1-a['tp99']/b['tp99']),'rps_increase':100*(a['rps']/b['rps']-1)}
all_results=[read(p) for p in R.glob('C*/results.json')]
all_closed=[read(p) for p in R.glob('C*/closed.json')]
manifests=[read(R/t/'manifest.json') for t in tags+['C64F-v6']]
assert len({m['gateway_sha256'] for m in manifests})==1
assert len({m['fixture_sha256'] for m in manifests})==1
assert all(x['smoke_pass'] and x['errors']==0 and x['audit']['new_reused']==0 and x['audit']['truth_wrong_reuse']==0 for x in all_results)
assert all(x['complete'] and not x['remaining_owned_processes'] and x['global_lease_released'] for x in all_closed)
policy=arm('C64F-v6')['policy_observation']
assert policy['observe_only']+policy.get('coverage',0)==policy['decisions'] and policy['voluntary_waits']==0
data=dict(final_c256=final,individual_c256=parts,versus_previous_policy=gains(final,old),versus_original_full=gains(final,original),final_c64=low,c64_reference=lowref,c64_changes=gains(low,lowref),all_requests=sum(x['requests'] for x in all_results),all_arms=len(all_results),final_requests=final['n']+low['n'],gateway_sha256=manifests[0]['gateway_sha256'],quality_pass=True,resources_closed=True,over_2200_ms=sum(x['raw_ttft_ms']>=2200 for x in rows),miss_mean_tpot=statistics.mean(x['tpot_ms'] for x in rows if not x['cached']))
(R/'final-comparison.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
table=['| 配置 | 请求数 | TTFT P50 | P95 | P99 | 平均 TPOT | TPOT P99 | RPS | 总命中率 | REPEAT 命中率 |', '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for name,x in [('C256 原全开',original),('C256 上一版策略',old),('C256 最终候选两轮合并',final),('C64 原全开',lowref),('C64 最终候选',low)]:
    table.append(f"| {name} | {x['n']} | {x['p50']:.2f} | {x['p95']:.2f} | {x['p99']:.2f} | {x['mean']:.2f} | {x['tp99']:.2f} | {x['rps']:.2f} | {x['hit']:.2f}% | {x['repeat']:.2f}% |")
g=data['versus_previous_policy']; o=data['versus_original_full']; lg=data['c64_changes']
report=f'''# 提前反馈、低负载参考与高负载门槛

2026-11-16；状态：IMPLEMENTED_DEFAULT_OFF。新策略默认关闭，实验配置显式开启。

## 改动

- M11 在首正文实际写出后提供可撤销 TTFT，完整结束只确认一次并补齐交付 TPOT；取消、截断、失败和 panic 撤销暂存，不改缓存或 HTTP 契约。
- M7 独立保留有界的低负载完成参考。派发负载和既有解码负载暴露 P95 都必须合格；缺失/32+ 溢出不冒充低负载。按实例代次、输入范围和输出档隔离，逐候选比较 TTFT 与 TPOT。
- 未获得低负载参考的节点不能仅凭忙时完成样本数解除限额；有效联合预测证明当前收益时可放开。原子预留、后备候选和原队列统一执行约束，实际等待计入 TTFT。
- 可选覆盖选择先用真实流式请求覆盖没有参考的空闲候选，不生成探测流量、不改请求；首次标定后 min_cluster_inflight 以下只观测，保留原选路，不新增主动等待。门槛包括当前请求、全部模型实例在途和未交接预留，包含已满实例。测试值为 96，默认值 0 保留旧启用条件；功能开关仍默认 false。

源码边界为 M0 配置、M7 调度、M11 接入；M12 复用已有配置装配。M3/M4/M8 与 Mock 实现、本轮工作负载和答案真值未改。

## 冻结测试条件

原生 AIPerf 0.13.0；每臂派发 60 秒、排空后记账；50% REPEAT / 50% NEW 交替，新缓存、原有 4 条种子预热。
完整窗口包含冷启动和网关等待，不裁掉前 20 秒。原输入、标签、答案 fixture、oracle、runner 与配置均有 SHA-256。
生成端为固定真值 Mock；embedding/rerank 使用既有真实 GPU 服务，不代表真实生成模型成绩。

四个 Mock：两个 base=120ms、TPOT=8ms；两个 base=260ms、TPOT=14ms；输出固定 128 单位；
queue-threshold=16、queue-slope=40ms、max-queue-delay=1500ms、max-inflight=200、prefix-capacity=0；
legacy batch threshold=6、slope=0.08、max-multiple=4。未修改这些参数以改善成绩。

原全开 C 臂保留既有配置（有效单实例上限 64）。上一版 Q 臂为容量 200、原 latency_aware + wait、队列开启。
最终 F 臂在 Q 上增加 early_feedback_enabled、cold_start_enabled、min_cluster_inflight=96；
cold_coverage_enabled=true、probe=16、cold minimum=1、prompt ratio=2、slower ratio=1.25、cold TTL=300000ms；均为显式配置或 M0 默认。
这是一条可调的探索策略，单条低负载参考不是统计置信保证；长期过期重学习和真实硬件需要另外验证。

## 成绩

耗时单位 ms。TPOT 是 ms/Mock 输出单位，包含 HIT 回放零值；TTFT 指首个非空正文。
分位数为 nearest-rank；合并分位数从逐请求数据重算，不平均 P99。合并 RPS 使用总请求数/各臂接收窗口总时长。

{chr(10).join(table)}

最终 C256 相对上一版网关策略：P99 降低 {g['ttft_p99_reduction']:.2f}%，平均 TPOT 降低 {g['mean_tpot_reduction']:.2f}%，
TPOT P99 降低 {g['tpot_p99_reduction']:.2f}%，RPS 增加 {g['rps_increase']:.2f}%。
相对原全开网关：分别为 {o['ttft_p99_reduction']:.2f}%、{o['mean_tpot_reduction']:.2f}%、{o['tpot_p99_reduction']:.2f}%、{o['rps_increase']:.2f}%。
这些对照都是网关版本/策略对照；本轮没有重测直连基线，不能写成新的基线 40/30 验收。

两轮最终 C256 分别为：
{chr(10).join(f"- {x['name']}：N={x['n']}，P99={x['p99']:.2f}，平均 TPOT={x['mean']:.2f}，RPS={x['rps']:.2f}。" for x in parts)}

最终 C64 的 {policy['decisions']} 次回源决策中，observe-only={policy['observe_only']}，覆盖选择={policy.get('coverage',0)}，改选={policy['redirected']}，主动等待={policy['voluntary_waits']}。
相对原全开，P99 变化 {-lg['ttft_p99_reduction']:+.2f}%，平均 TPOT 变化 {-lg['mean_tpot_reduction']:+.2f}%，RPS 变化 {lg['rps_increase']:+.2f}%。
C64 对照为 v4 的原全开；最终 v6 增加显式空闲节点覆盖，其余低负载门槛与回退路径保持。

## 保留的失败与消融

- v1：P99 仍 2214.56ms，低负载参考被忙时样本覆盖，且混合负载比较失真，未采用。
- v2：单轮 C256 P99 1947.80ms，但 C64 吞吐回退 4.26%、平均 TPOT 增加 2.34%，未全量启用。
- 仅 early feedback 的 E 臂 P99 2236.13ms；提前反馈本身不足以解决尾延迟。
- v3：加入负载门槛后 C256 P99 2232.82ms。派发时空闲不代表解码期间空闲；修正参考的解码暴露校验及逐候选双指标比较。
- v4：首轮 P99 1967.41ms，重复轮 2215.66ms；发现无低负载参考的节点因忙时样本数足够而过早解除限额，不能只报首轮好成绩。
- v5：去掉无依据的解除条件后，首轮 P99 2287.07ms、复测 2091.23ms；首轮原 4 个预热全落在慢节点，启动参考仍不完整。
- v6：显式用真实流式请求优先覆盖未观测的空闲节点，仍只有原 4 条预热，未增加请求或改变输入。最终两轮及 C64 回归见表；全部旧结果保留。

## 验证与证据

本目录外的证据包名为 `routecache-latency-coldstart-20261116-01`；原始大文件和二进制不入 Git。
共 {data['all_arms']} 个诊断臂、{data['all_requests']} 个主测请求；最终候选 {data['final_requests']} 个请求。
所有诊断臂 HTTP/SSE 错误、错误答案/复用和 NEW 复用均为 0，所有运行在原 50/50 输入前缀上完成审计。
最终三臂生成二进制一致：`{data['gateway_sha256']}`。

关键文件：`final-comparison.json`、`comparison.json`、`source-v6.zip`、各臂 manifest/results/closed.json、
逐请求 requests-audited.json、原生 AIPerf 输出、revision-v2 至 v6 的修订记录及所有 targeted 日志。
最终配置见 `C256F-v6/configs/C256F-v6.json`，同配置复测为 `C256F-v6-repeat`；C64 为 `C64F-v6`。
资源闭环由各臂 closed.json 和最终功能回归的 closed.json 核对，不停止其他应用或复用他人运行窗口。

短测只支持当前固定 Mock 的诊断结论，不代表跨轮正式验收、10 分钟稳定性、真实生成模型性能或全并发档位收益。
默认开关保持关闭，保留可单独消融的提前反馈、冷启动和负载门槛。
'''
(R/'implementation-report.md').write_text(report,encoding='utf-8')
print(json.dumps(data,ensure_ascii=False,indent=2))
