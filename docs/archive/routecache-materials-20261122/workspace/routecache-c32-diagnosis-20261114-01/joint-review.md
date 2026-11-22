# 本轮 C32 联合找茬结论

参与：本对话、研讨一（数据和可比性）、研讨二（反证和结构归因）。结论：原始诊断可保留，归因范围必须收紧；没有新的优化收益或正式达标结论。本轮未修改生产代码或重跑服务。

## 原始结果复核

研讨一独立从1830条原始SSE记录复算，三臂实际峰值均32、质量错误0；二进制、画像、输入前缀、初库回执及关闭记录核对通过。Mock完整回放及严格标签校验不代表真实模型语义质量。

| 指标 | D0直连 | G0观测关闭 | G1观测开启 |
|---|---:|---:|---:|
| 业务请求数 | 480 | 675 | 675 |
| TTFT P99 / ms | 316.044 | 380.575 | 306.846 |
| 等请求平均TPOT / ms | 32.378 | 22.015 | 21.899 |

## 找到的问题及证据边界

1. **慢命中确实卡在lookup，但内部依赖未定位。** G0尾部5条正确HIT的lookup为385.935–519.650ms。该臂关闭依赖观测，不能说是embedding或rerank慢。这5条在首发后4.400–4.601秒派发，不能因为sequence>32就称为稳态慢请求。
2. **慢拒绝卡在M8本地候选检查包络，M11选择门进一步使它控制正文转发。** G1序号101/441/443的local_filter为235.739/281.275/267.161ms，均未进入rerank。源码逐候选执行槽位、任务关系和安全条件检查，存在重复派生query事实的结构；本轮没有CPU/block证据，不能把整个包络归给重复解析，更不能复活已经未过筛的queryfacts候选。M11的lookupPriority等待最终lookup选择后再转发正文；尚未测得上游body-ready时点，不能直接把不同计时起点的两个duration相减作可省时间。
3. **首波回源主要慢在冻结Mock调度模型。** G1四条尾请求lookup只有0.557–4.259ms，Mock内部首正文为324.269–372.040ms。独立D0同钟首波账本显示，每GPU16个prefill、18个总迭代，351.460/368.425ms窗口中计划等待占96.6%/97.2%，期间没有后续业务到达。源码每action至多prefill一个sequence，同GPU两replica轮转串行。这能解释冻结模拟器的首波累积等待；不能外推真实GPU，也不能修改Mock后算作网关优化。

## 必须修正的报告口径

- G0→G1 P99降低19.373%只是一次固定顺序的观测差异。两臂命中总数同为227，但序号5/9/13/69的命中路径不同；顺序、启动状态、主机扰动与观测影响无法分离。不得计入优化收益。
- 原派生分析中dependencies的`*_ns`字段实际已转换为毫秒。这是本次分析脚本的单位标签错误；`analysis-v2.json`及三个`*-request-phases-v2.json`已修正为`*_ms`。两位审查者独立确认数值及原始纳秒观测字段未变，旧文件保留。后续使用v2。
- G1首32条的normal-HIT仅2条；210条speculative caller耗时代表应用等待，不是服务eval。嵌套或重叠阶段不可相加；关闭后失败的亲和快照不能证明CPU争用。
- 60秒诊断不能替代600秒正式验收；首批全部保留，不剔除尾部样本，不更改画像、并发、预算或正确性约束。

## 最小后续取证

优先补慢accepted normal-HIT的同请求、同RPC owner完成与build/Do/headers/read/decode边界，区分new与speculative；服务queue/eval无直接证据仍记UNKNOWN。现有R07只承担这类观测资格，当前build-validation.json为FAILED_RETAINED（targeted-race失败、窗口已归还），不能启动性能测试或将其数据拼入本轮。由主协调安排原owner修复并重新过审；M8 CPU热点若需定量，再单独采用现有受保护pprof取证。所有原安全证明、预算、候选及Mock调度保持原实验条件。

## 审查证据

- [研讨一独立复算及找茬](review-critical/result.json)
- [研讨二反证及结构审查](review-adversarial/result.json)
- [本对话时序与命中路径复核](review-own/arrival-and-outcome-audit.json)
- Mock首波同钟账本（原始记录路径 `workspace/routecache-c32-diagnosis-20261114-01/review-own/M13-first-wave-timeline.json`）
- [单位修正后的分析](analysis-v2.json)
- [原始运行与清理结果](result.json)
