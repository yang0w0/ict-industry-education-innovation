# Stage1 proof only 模式提案

状态：HOLD，仅供根协调冻结范围。日期：2026-11-15。

`proof_only` 只允许依据完整且覆盖可见写入的本地索引，提前返回能够证明的 MISS；其余请求继续原完整 stage2。当前 `profileGate` 与代号检查尚不足以保证写入覆盖，因此不能直接启用，也没有实现、gate 修改、测试源码或 native 授权。

model-slot C32 未晋级；doc-split 仅通过有限 bank 计算等价，双 doc 中位耗时未改善。两个结果都不构成本模式的性能证据。本轮 A 与根协调的 R2-21 主线优先。

## 可证的必要条件

只有以下条件同时成立，才允许作 definite MISS 判定：

1. 索引来自完整 metadata Load，未截断、未超过条目容量，`ready=true`，处于既有 `IndexRefresh` 窗口内，并与当前 Reset、索引提取规则和写入发布代号一致。局部 add 不能把冷或截断快照变成 ready，也不能刷新完整快照的时间。
2. 索引覆盖该命名空间全部已可见写入；没有结果未决的写入、未覆盖的 mutation 或外部 writer。`ready` 与时间新鲜度本身不能证明这一点。
3. 在完整 fence 条目全集上，或者不存在同 fence 条目，或者每个条目都被现有必要硬槽规则排除。仅采用现有 `oneSided`、`oneSidedQuery`、否定等必要条件，不增加解析、归一化、阈值或打分规则。

不得把 NEW 标签、词面无交集、低预测分数，或词面缩集之后的 slot-reject 理由当成全集证明。`no_key_overlap` 一律 ESCALATE；阶段2仍可能保留没有字面交集的高 dense 候选。

## 可选模式与原路径

拟由 M0 冻结可选 `cache.l3.stage1.mode=proof_only`。缺省保留原模式；`enabled=false` 仍总关闭，只有 `enabled=true` 且选择该模式才进入上述证明路径。

该模式的 plan 只能返回安全 MISS 或 ESCALATE。`CandidateIDs`、`RerankDocument` 始终为空，初次 lookup、refresh 和 retry 重规划均遵守同一规则。未证明 MISS 时继续原完整检索与 rerank，保留原竞争集合、margin、threshold、最终 proof 和错误处理，不启动候选预测。

合法 definite MISS 省去的是该次 embedding、vector、rerank 工作，不能记作 rerank 调用本身变快。

## 当前 profile 无法保证的条件

| 必要条件 | 当前事实与缺口 |
| --- | --- |
| 有可用的完整索引 | 当前完整 M8 profile 显式关闭 stage1；既有 C32/C128 主测的索引未 ready、definite-miss 计数为 0，没有该单机制主测证据。 |
| Put 可见到索引发布连续受保护 | 当前 `profileGate` 在 Put 之后先释放，随后才执行 `index.add`。此缝隙内 TryLock 可以成功，但索引仍可能落后。 |
| 较早 refresh 不能覆盖较新本地写入 | Load 已在 I/O 前取得 index epoch，发布时也检查 epoch；但当前 `index.add` 不推进该 epoch。若 Load 与本地写重叠，现检查不足以拒绝较早快照；单 worker 排程不能替代发布协议。 |
| 现有其他代号能够补足覆盖 | `profileGeneration` 主要围绕 Reset；`reuseGeneration` 的部分写路径受 lifecycle 条件限制。它们不能直接证明 Put 到 index 发布之间的覆盖。 |
| 失败或超时写入没有后续影响 | Put 返回错误不证明存储未提交，也不证明后台不会稍后提交；当前没有可据此确认覆盖已恢复的屏障。 |
| 外部写入与删除可见性受控 | 当前 profile 没有命名空间级全 writer 版本或排他证明。主机独占窗口及新鲜度窗口不能代替存储写可见性契约；未覆盖的 eviction、删除或外部 writer 同样不能启用证明。 |

## Coverage UNKNOWN 的回退

| 情况 | 必须行为 |
| --- | --- |
| `profileGate.TryLock` 失败 | 立即 ESCALATE，回原 stage2；不新增 busy、skip 或等待捷径。 |
| 索引冷、过期、截断、容量或本地预算不足 | ESCALATE，不根据局部信息返回 definite MISS。 |
| Put 可见与 index 发布是否连续受保护不明 | Coverage 为 UNKNOWN，ESCALATE；TryLock 成功也不能清除此状态。 |
| Put 失败、超时或提交结果未决 | 保持 UNKNOWN；未证明未决写已结束并完成可信重新同步前，持续 ESCALATE。不能仅凭一次 fresh Load 自动恢复证明。 |
| 外部 writer、写后读可见性或 mutation 门覆盖不明 | 不启用 proof 判定，继续原 stage2。 |
| 条件齐全但必要硬门仍有兼容条目 | ESCALATE；不注入候选 ID 或预测文档。 |

UNKNOWN 不代表查询失败；它只表示不能省去原查询。未决写的可靠恢复条件当前仍未冻结，不能在实现时自行假设。

## 后续最小改动清单

以下仅是需要另行授权的改动范围，当前均不实施。

1. **配置与接口契约**：M0 冻结模式字段、缺省兼容性及与 `enabled` 的关系；同步 M0/M8 接口文档，不改模型、预算、容量或评分参数。
2. **索引证明分支**：复用现有索引与必要槽信息，在词面筛选前完成 fence 全集证明；其他情况统一 ESCALATE。不给任何调用方候选 ID 或预测文档，不新增倒排、语法缓存或观测框架。
3. **写发布与代号**：仅在该模式下，让现 `profileGate` 覆盖 Put 结果处理到 index 发布或 coverage 失效；成功 add 与失效推进既有 index generation，使旧 Load 沿既有 token 检查拒绝覆盖。Reset 保留原门与代号边界；未决写不得通过普通刷新清除 UNKNOWN。
4. **读侧证明门**：非阻塞 TryLock 失败即回原路径；成功后仍核全部覆盖条件，并把门持有到证明决策完成。读侧不在该门内执行网络或模型工作。
5. **最窄资格前置**：若根另行授权，先验证 Put 到发布缝隙、旧 refresh、写入结果未决、Reset、冷/截断索引以及无字面交集但允许 dense 候选的反例，再考虑同工况主测。披露 definite-MISS 理由与计数、索引完整性与 age、fallback/RPC、HIT 质量及全部原始样本。

当前无法保证的 coverage 条件未解决前，提案保持 HOLD；不启动服务、不扫描参数、不修改生产或测试源码。文档交付后停候。

## 证据位置

路径相对于本成员目录，指向已核对的只读快照与既有回执。

- [semantic.go](../../../../../../../../../internal/cache/semantic.go)：1283–1291 的 Load token；1367–1418 的 Put、解锁和 add；1574–1581 的 early MISS；1639、1673 的预测和候选注入。
- [semantic_stage1.go](../../../../../../../../../internal/cache/semantic_stage1.go)：275–283 的 add；474–485 的完整性与发布；534–653 的现有判定路径。
- [原 C32 报告](../../../../../routecache-module-ablation-c32-20261115-01/report.html) 与 [原 C128 报告](../../../../../routecache-module-ablation-c128-20261114-01/report.html)：legacy/staged M8 主测均关闭 stage1。
- model-slot C32 回执（原始记录路径 `native-runs/L3-MODEL-SLOT-C32-20261115-01/pair-review.json`） 与 doc-split 有限等价回执（原始记录路径 `native-runs/RERANK-DOC-SPLIT-EQ-20261115-01/equivalence-review.json`）：均不提供 proof-only 性能晋级依据。
