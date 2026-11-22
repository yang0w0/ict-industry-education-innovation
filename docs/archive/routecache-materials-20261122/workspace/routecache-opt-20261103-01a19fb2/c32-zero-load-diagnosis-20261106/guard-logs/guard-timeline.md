# Guard 长测时间线与回退条件（零负载）

## 结论

停止改派是**启动期样本停止更新后被原定 60 秒年龄门淘汰**，并非 evaluation 阶段未进入或请求不再产生反馈。冻结实现只接受启动后前 10 秒完成的 fit 样本，及第 10–20 秒内选中并完成的 calibration 样本；20 秒后所有完成反馈均被拒绝。实际最后有效拟合/校准更新分别发生在 09:56:13.1282126 和 09:56:23.0799804。慢节点唯一达到 fit/cal 最小样本数的 occupancy-band 3，在 09:57:04.2161002 后超过 fit-oldest+60 秒。下一次决策 09:57:04.2234955 触发年龄不支持，从此余下 14,659 次 MISS 全部回到 S1 原选择。

这是冻结设计的长期适应能力缺口，加上正确执行的过期保护；并不是年龄门故障。是否违背既定短窗契约，见 `../guard-source/SOURCE-ANALYSIS.md`。本报告给出全量日志与确定性代码重放证据，不把 submitted 当成 accepted。

证据等级：决策状态/节点原因/时间戳/最终节点为原日志**直接观测**；accepted/rejected 和 cell 键为冻结代码分支的**源码推导**。推导所得每个 evaluation 决策的两节点 fit/cal 样本数、oldest/latest 共四时间戳均与日志一致，**0 mismatch**。没有在线 accepted 返回值日志，但已有代码和全量快照足以收敛，不能将“缺 accepted 日志”继续列为根因 UNKNOWN。

## 输入与分母

仅使用 `l32fx/a02/batches/c032-gateway` 的已有产物：`artifacts/profile_export.jsonl` 将全部 20,028 个原生 client UUID/input ID 对应到网关 request ID，`native/gateway.stdout.log.gz` 对应决策与反馈，`native/gateway-config-redacted.json` 对应本次配置。四条初始化请求只用于解释初始化拒绝，单独记账，不进入性能或 MISS 分母。原始压缩文件按魔数读取，未改原文件。

- 全测量请求 20,028：HIT 3,746，MISS 16,282。
- 首个原生 credit：2026-11-06 09:56:03.1287801+08:00。
- guard anchor：09:56:03.1359592，晚 7.1791 ms；anchor 不是进程启动或首初始化时间。
- 冻结配置：fit 10,000 ms、calibration-end 20,000 ms、max-age 60,000 ms；fit/cal 最小各 8；occupancy-band 宽 4。
- 所有测量 MISS 都是 prompt-band 0（prompt<128）、expected-output-band 2、ExpectedOutput=512；mock-a 的身份代数全程固定为 1，mock-b 全程固定为 2，**不是同一节点本轮发生身份更换或重启**。此轮的缺覆盖来自占用分档，而不是请求长度分档突然变化。cell 键本身用 node ID，没有另加 generation 键。

完整日志保留 4 条 `metrics_scrape_failed` 采集警告，全部发生于 **09:55:35.9858643**（日志第 4–7 行），早于初始化请求及测量起点；它们不是请求错误，也不是第 61 秒停止改派时出现的采集故障。其余观察到的警告/日志计数同样保存在 `guard-summary.json`，没有删去不符合结论的记录。

输入 SHA、字节数见 `input-sha256.json`。真实构建源码/二进制绑定由总诊断身份索引及 guard-source 交付证明；这里仅重放已由该绑定核对的 routing/API guard 实现。

## 按实际时间排序的阶段和有效性

下表为 Asia/Shanghai，秒偏移相对 guard anchor。阶段切换“精确阈值”为源码推导，“首观测”为实际第一条相应决策；不能把两者合写。

| 时间 | anchor 偏移 | 事实 | 等级 |
|---|---:|---|---|
| 09:56:03.1359592 | 0 | 首测量 guard；fit 阶段，建立 anchor | 观测 |
| 09:56:03.6791136 | 0.5431544 s | 首 accepted fit 完成反馈 | 完成时间观测、接受推导 |
| 09:56:13.1282126 | 9.9922534 s | 最后 accepted fit；总计 253 | 同上 |
| 09:56:13.1359592 | 10 s | fit 接受窗口关闭，calibration 开始 | 源码阈值 |
| 09:56:13.1379385 | 10.0019793 s | 首 calibration 决策 | 观测 |
| 09:56:13.7178188 | 10.5818596 s | 首 accepted calibration | 完成时间观测、接受推导 |
| 09:56:23.0799804 | 19.9440212 s | 最后 accepted calibration；总计 231 | 同上 |
| 09:56:23.1359592 | 20 s | 更新分支永久关闭，后续完成不再更新当前 cells | 源码阈值 |
| 09:56:23.1614887 | 20.0255295 s | 首 evaluation 决策，双节点 supported | 观测 |
| 09:56:23.3540988 | 20.2181396 s | 首 evaluation unsupported：缺 cell + fit 样本不足 | 观测 |
| 09:57:04.2070626 | 61.0711034 s | 最后一次有效改派，mock-b→mock-a，仍双 supported | 观测 |
| 09:57:04.2161002 | 61.0801410 s | mock-b 唯一充分覆盖 cell 的 fit-oldest+60s；等于此刻仍允许，严格大于才过期 | 源码阈值 |
| 09:57:04.2234955 | 61.0875363 s | 首年龄失败，也是持续 unsupported 开始 | 观测 |
| 10:06:03.0715963 | 599.9356371 s | 最后一条测量 guard，仍 evaluation、年龄回退 | 观测 |

因此“第 3 分钟起零改派”只是分钟统计的粗粒度表现。实际自首 credit 后 **61.0947154 秒**开始持续回退，已经在第 2 分钟初段。第 1/2 分钟改派 711/22，后 8 分钟均 0。

完整按时间排序记录为 `guard-timeline.csv`：decision-snapshot 事件与 request-completed-feedback 事件分别列行，不将反馈后的目标写入更早决策。`observations.csv` 明确将 post-completion T/D 标为训练目标。ObservedAt 有 287 个重复时间戳值，内部锁获得顺序没有直接观测；fit/cal 接受窗口互不重叠且 calibration 时 fit 已冻结，此粒度差异不改变这里的接受数或静态 evaluation 快照。未利用相同时戳的序列号制造先验可见性。

## submitted、accepted、模型存在、supported 和改派分别统计

16,282 条测量 MISS 全部产生且提交反馈，之后有以下不同结果：

| 反馈结果 | 数量 | 证据 |
|---|---:|---|
| accepted fit | 253 | 冻结 ObserveDecodeGuard 分支重放；与 snapshot 一致 |
| accepted calibration | 231 | 同上 |
| fit 时选中，完成跨过 fit-end，未落入 calibration 接受分支 | 30 | selected/observed 时间观测、拒绝推导 |
| observed-at >= calibration-end，被关闭的更新窗口拒绝 | 15,768 | 同上 |
| 合计测量 submitted | 16,282 | 日志 submitted=true |
| 初始化 submitted 后拒绝 | 4 | warmup 排除，单列不进测量分母 |

全部 484 个 accepted 样本分布在 10 个已建立 cells；只有 mock-a 占用 band 3/4 和 mock-b band 3 共 3 个 cells 达到 fit/cal 各 8。没有滚动容量淘汰，也没有向这些静态 cells 追加后段数据。后段仍在产生反馈，接入层却忽略 ObserveDecodeGuard 的 bool 返回并无条件写 submitted=true，因此该字段不能证明模型仍被更新。

| evaluation 能力层次 | 请求数 | 分母 |
|---|---:|---:|
| 进入 evaluation | 15,736 | MISS 16,282 |
| 两节点均存在非空 fit 模型 | 15,546 | evaluation 15,736 |
| 两节点 fit/cal 样本数都达到最小值（未检查年龄） | 15,328 | evaluation 15,736 |
| 两节点预测及校准均 supported | 740 | evaluation 15,736 |
| 满足改派条件 | 733 | 双 supported 740 |
| 最终实际改到不同节点 | 733 | 条件通过 733 |
| 双 supported 但原节点预测解码不更慢，保留原选择 | 7 | 双 supported 740 |
| atomic-reservation fallback | 0 | evaluation 15,736 |

evaluation 内仅一个节点 supported 为 165，零节点 supported 为 14,831。它们都不满足“两节点都支持”的前置要求；聚合原因的英文字符串不能解读为“两个节点都完全没模型”。

## 全 MISS 回退与节点级细分

| 决策原因 | MISS 数 | 占全部 16,282 MISS |
|---|---:|---:|
| fit_or_calibration_preserve_S1 | 546 | 3.3534% |
| original_not_predicted_decode_slower | 7 | 0.0430% |
| one_supported_error_exceeding_redirect | 733 | 4.5019% |
| both_node_T_D_and_calibration_not_supported | 14,996 | 92.1017% |

14,996 条聚合 unsupported 的**不相交**细分：

| 两节点各自实际原因 | MISS |
|---|---:|
| 缺 node/occupancy/length cell + 另一节点 fit 样本不足 | 190 |
| fit 样本不足 + 另一节点 supported | 147 |
| fit 样本不足 + 另一节点年龄超限 | 71 |
| 年龄超限 + 另一节点 supported | 18 |
| 两节点均年龄超限 | 14,570 |
| 合计 | 14,996 |

因此，早段的 337 次 unsupported 是占用覆盖问题，不能统称 TTL。持续回退段的 14,659 次才全部至少含一个年龄超限。节点级原因优先级也会遮蔽后续检查：fit<8 先返回，不能因旧时间戳很老就把日志里的 fit-below 改写为 age。

节点级 evaluation 共 31,472 次检查：age 29,229；fit-below 408；missing-cell 190；supported 1,645。fit/cal 两阶段的 1,092 个节点占位 `supported=false, reason=""` 不表示曾运行完整支持检查。此次没有记录 calibration-below、future-or-simultaneous 等返回原因；它们仍是源码中的合法拒绝分支，不能据本轮零计数删除保护。

## 关键边界的决策时可见状态

这里只列当时 snapshot，后续请求完成目标留在独立 observations 表。

| 边界/request ID | a: projected/band，fit/cal，状态 | b: projected/band，fit/cal，状态 | 动作 |
|---|---|---|---|
| 首 unsupported `req_1793930183354_816_cd667aa9` | 21/5，0/0，missing-cell | 12/2，6/0，fit<8 | S1 保留 |
| 最后改派 `req_1793930224189_2271_3c1e070f` | 20/4，125/137，supported | 13/3，66/73，supported | b→a |
| 持续回退开始 `req_1793930224223_2273_df297b2d` | 20/4，125/137，supported | 13/3，66/73，fit-oldest 年龄超限 | b→b |

最后改派时 a 的预测 T/D=311.356020 ms / 15.635202 ms/work-unit，b=455.815194 / 26.990906；误差 D 合计 1.025423，保守 decode saving=10.330281，first-body loss 上界=0，允许上界=229.332239 ms，条件通过。16.4329 ms 后下一边界请求的 b 旧样本已超过 60 秒，虽然仍有非零 T/D 和 66/73 个样本，也必须不支持。

这两个请求间没有新 cell 生效或身份切换。所有充分覆盖 cells 的 fit/cal oldest/latest 见 `cell-history-source-derived.csv`。mock-b 只有 band3 覆盖充分，故其过期后不存在任何仍能满足“双 supported”的占用组合；不必等快节点最后一个 cell 也过期才能确定 guard 将持续回退。

每个边界前后各两条请求（包括不能支持结论的正常保留和缺覆盖请求）见 `boundary-requests.json`；完整测量 MISS 决策状态见 `guard-decisions.jsonl`。原日志行号保留，可回到同一个 gzip 解压流定位，不改原始日志。

## 回退后实际仍执行的路径

持续回退后的 14,659 次 MISS，**每一条** Chosen==Original，实际 backend_id、route-decision selected_backend 与它一致。mock-a 快节点 9,795（66.819%），mock-b 慢节点 4,864（33.181%）。原有 S1 weighted-cost 路径仍使用实时本地工作账本、既有信号与 tie-break：lowest_cost 4,187；tie_break_weighted_random 10,472。guard 不再改派不等于整个网关停止动态分流。

同一墙钟边界后（以 handler-enter >=该 snapshot 界定）还有 3,101 个 HIT，属于旁路真实回源的缓存交付。HIT 与 MISS 这里使用的边界字段分别是 handler-enter 和 decision-snapshot，刻意写明，未假装它们是同一时刻事件。按原生 credit 的各分钟精确计数见 `minute-counts.csv`。本轮 3–10 分钟每分钟仍有约 1,072–1,110 个快节点 MISS、530–549 个慢节点 MISS，并持续 HIT。后段整体收益至少与**继续存在的缓存回放和 S1 分流**相容，不能归因于已无实际改派的 guard；没有 S1-only 独立控制臂，二者各自因果收益仍 UNKNOWN。

本报告没有把 `decoding_tokens` 当剩余工作量，也没有把客户端 SSE marker、handler finalize 或 callback 返回当成真实远端资源释放。持续回退结论依赖派发前的 guard snapshot，而非请求未来完成时的信息。

## 运行与验证

```powershell
python workspace/routecache-opt-20261103-01a19fb2/c32-zero-load-diagnosis-20261106/guard-logs/analyze_guard.py
```

读取现有日志后重建本目录 JSON/CSV，不连接服务、不启动任何负载。脚本断言测量总数 20,028、MISS 16,282、初始化 4、实际 backend==Chosen，以及所有 evaluation 节点样本数和 oldest/latest 与重建历史逐条一致。源码年龄/阶段边界测试见 guard-source 交付。预算新增 0 秒。

必要 UNKNOWN 仅剩内部锁的亚时间戳顺序和无额外控制臂时的机制因果份额；两者均不阻碍已证实的“启动后无更新→旧样本过期→guard 长期回退”结论。下一步应评审一个有界在线更新与拟合/校准版本更新方案，保持 60 秒年龄门、同 cell 校准和 S1 安全回退，不以延长历史寿命或强迫每分钟改派制造支持率。
