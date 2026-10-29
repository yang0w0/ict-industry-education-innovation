# L3 语义缓存命中率修复（2026-10-29）

本文记录本轮「L3 语义缓存实际命中率偏低」的定位、修复与复测。结论先行：**命中率低的
主因不是相似度阈值太严，而是**同一道题在缓存里被存成了多条互不相干的记录，于是
top-1/top-2 的 margin 门把正确答案判成竞争失败**；其次是依赖预算在高并发下被耗尽。

- 修复前的证据目录：`tail-fixed-20261029-134959/preheat`（本轮之前的一分钟消融）
- 本轮证据目录：`tail-l3-ablation-20261029b/`（带时间戳，含原始 CSV、协议、诊断、审计）
- 生成的统计结果：[l3-hitrate-fix-20261029.results.md](l3-hitrate-fix-20261029.results.md)
- 机器可读汇总：[l3-hitrate-fix-20261029.summary.json](l3-hitrate-fix-20261029.summary.json)

---

## 一、定位：逐请求的未命中原因

### 1.1 口径先说清楚

「50% 重复请求」**不等于**「应有 50% 命中率」。本轮把正式窗口的每一条请求按下列口径
重新分类（脚本：`tests/tail-opt/classify_requests.py`、
`tests/tail-opt/analyze_self_population.py`）：

| 类别 | 数量（preheat 组） | 说明 |
|---|---:|---|
| 全新请求 | 2609 | 主题不同，本来就不该命中 |
| 重复·此前已有同一问题的答案 | 2482 | **可命中**：更早的正式请求已经回源并写入 |
| 重复·仅被预热/预热轨迹覆盖 | 54 | 可命中 |
| 重复·此前无任何答案 | 74 | 首次出现，当时确实没有缓存 |

另有一个结构性事实：正式轨迹的**全部**重复流量集中在 **64 个热点意图**上（其余 3072
个意图只贡献「全新请求」），每个意图有长/短两种输入类别，因此重复流量的**规范问题**
只有 128 个。2482 条「可命中重复」都落在这 128 个规范问题上。

### 1.2 逐请求原因（来自网关访问日志的 `semantic_reason`）

修复前 preheat 组：正式请求 5219 条，成功 5219 条，失败 0 条，命中 218 条。
按 `request_id` 把访问日志里的 `semantic_reason` 与请求类别一一对齐（5219/5219 全部对上）：

| 原因 | 次数 | 落在全新请求 | 落在重复请求 | 判定 |
|---|---:|---:|---:|---|
| `missing_slot` | 2336 | 2336 | 0 | **正确**：新问题被槽位硬门拦下 |
| `low_margin` | 1251 | 0 | 1251 | **误拒**（本轮修复对象） |
| `timeout` | 927 | 0 | 927 | 依赖预算耗尽，failure-open 回源 |
| `slot_conflict` | 487 | 273 | 214 | 大部分正确；214 条落在重复请求上 |
| `stage1_no_fence_entries` | 56 | 56 | 0 | 正确：该围栏下还没有任何记录 |
| `accepted`（命中） | 218 | 0 | 218 | — |

所以：**重复请求的 2600 条里，只有 218 条命中；1251 条死在 margin 门，927 条死在预算，
214 条死在槽位冲突。**「50% 重复」对应的真实命中上限是 ~2482+54 条，而不是 2610 条。

### 1.3 根因：存储身份与判定身份不一致

L3 的判定链路**每一步**用的都是「规范身份」（canonical model question，由
`internal/cache/semantic_summary_request.go` 的 `semanticSummaryRequest` 归一）：

- embedding 的 singleflight 键：`semanticEmbeddingFlightKey` → `semanticModelQuestion`
- rerank 的记忆键：`semanticRerankMemoKey` → `semanticRerankQuery` → `semanticModelQuestion`
- 槽位与安全问句：`semanticSafetyQuestion`
- 命中后的目标一致性复核：topic / count / ordinal / maximum 四元组

**唯独存储身份用的是原文加答案字节**（`semanticID`）：

```go
h.Write([]byte(... + e.Question + e.Evidence))
h.Write(e.Value)          // 答案字节也参与身份
```

后果是同一道题的不同改写被存成互不相干的多条记录，每条自带一份答案字节。1000 并发下
同一道题的多个改写同时 MISS、同时写入，事后这些记录在候选集里**分数完全相同**（因为
检索身份是规范的），却在 margin 门上被当作「两个不同的答案在竞争」——margin ≈ 0，
于是判 `low_margin` 回源。

**这条机制有直接实测证据。** 本轮用 `MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS=1` 在本机重放
真实轨迹（脚本 `tests/tail-opt/diagnose_l3_match.py`），同一主题的三档改写
（light / medium / heavy）拿到的诊断是：

```
i=91   rewrite_medium  top1_semantic=1  top1_rerank_raw=10.165569305419922  margin=0.99996
i=101  rewrite_heavy   top1_semantic=1  top1_rerank_raw=10.165569305419922  margin=0.99996
i=219  rewrite_light   top1_semantic=1  top1_rerank_raw=10.165569305419922  margin=0.99996
```

三档改写的原文完全不同，却拿到**逐字节相同**的 dense 分（1.0）和 rerank logit
（10.165569305419922）——证明检索侧看到的是同一个规范问题；而存储侧把它们写成了三条
独立记录。另外单独探测了依赖服务本身（`tests/tail-opt/probe_embedding_service.py`、
`probe_rerank_service.py`）：embedding 对不同问题给出 0.95 / 0.85 / 0.70 的不同余弦，
reranker 对不同 query 给出 +10.0 / +6.6 / +4.5 的不同 logit，**依赖本身没有问题**。

### 1.4 预热覆盖：不是主要损失

独立训练语料与正式轨迹的文本严格不重叠（`eval_text` 排除），预热规则保持「历史频次
≥ min_repeats 才进入」。实测：训练历史里有 115 个 (意图, 输入类别) 可用样本，覆盖
64 个热点意图中的 62 个；预热轨迹 + 预热语料合计覆盖 54 个规范问题（正式重复流量的
规范问题共 128 个）。也就是说**预热能覆盖的部分已经被覆盖了**，它最多影响每道题的第一
次出现（128/2610 ≈ 4.9%），不是命中率低的主因。本轮仍然修了它的**选取顺序**：预热语料
现在按历史频次降序排列，使 `cache.l3.miss_conversion.max_preheat` 的上限截断时保留的是
真正热的意图，而不是文件顺序里的任意一批。

### 1.5 预算：927 条超时是独立问题

`semantic_query_ms` 的分布（修复前 preheat 组）：

| 原因 | n | 均值 ms | P50 | P95 | 超过 45ms 预算 |
|---|---:|---:|---:|---:|---:|
| `timeout` | 927 | 56.92 | 45.00 | 92.70 | 328 |
| `low_margin` | 1251 | 7.74 | 5.00 | 27.50 | 0 |
| `accepted` | 218 | 8.26 | 2.00 | 38.00 | 0 |

能跑完的查询中位数只有 2–8 ms；超时的那批 P50 恰好等于 45 ms 的查询预算。本机实测
一次 Qdrant 往返的固定成本约 10–12 ms（`tests/tail-opt/bench_qdrant.py`），在 1000
并发、单核（GOMAXPROCS=1）下必然排队。**这属于依赖容量与旁路策略问题，本轮按要求
保留 20 ms 同步总预算与超时旁路，没有靠放宽它来换命中率。**

---

## 二、修复

### 2.1 改了什么

`internal/cache/semantic.go` 新增 `semanticRecordKey`，并让 `semanticID` 使用它：

```go
func semanticRecordKey(e semanticEntry) string {
	key := semanticModelQuestion(e.Question)
	if summary, ok := semanticSummaryRequest(e.Question); ok && summary.maximum {
		key += "\x00maximum"
	}
	return key
}
```

- 身份 = 围栏 + **规范问题** + 证据分片；**答案字节不再参与身份**。同一道题的两次回答
  不是两个答案，是同一个答案被写了两次。
- `maximum`（「控制在三条以内」）留在身份里：它与「要三个要点」不是同一个主张，目标
  一致性复核会把二者判为不匹配；不区分会让一条「以内」记录覆盖一条普通记录，把后来的
  普通请求全部打成 `target_mismatch`。

这让**存储身份与判定身份对齐**：同一道题只留一条记录 → 不再出现分数相同却互相竞争的
候选 → margin 门回到它本来要防的东西（**不同问题**的不同答案在竞争）。

### 2.2 明确没有做的事

| 没做 | 原因 |
|---|---|
| 放宽相似度/余弦/重排阈值 | 阈值不是根因；放宽会直接放大误命中 |
| 改 margin 门让它忽略「同题不同答案」 | 现有单测把它当作正确性不变量；改为从**存储端**消除重复记录，而不是削弱判定端 |
| 放宽 20 ms 同步总预算或超时旁路 | 按要求保留；超时旁路是 failure-open 的安全网 |
| 改租户 / 模型版本 / 生成参数 / 知识版本 / Extra / 系统提示的围栏 | 隔离维度一个都没动 |
| 改正式输入分布、缩小新请求集合、提前缓存全部测试请求 | 正式轨迹、随机种子、50/50 比例原样；预热只来自独立历史且按既有上限截断 |
| 预热读取正式测试答案 | 预热语料与正式轨迹文本严格不重叠（`eval_text` 排除） |

### 2.3 针对性测试

新增 `internal/cache/semantic_record_identity_test.go`，13 条：

| 测试 | 锁住的性质 |
|---|---|
| `TestSemanticRecordIdentityCollapsesRewritesOfOneQuestion` | 三档改写共享一条记录 |
| `TestSemanticRecordIdentityKeepsDifferentQuestionsApart` | 题号/主题/条数/主张范围不同 → 不同记录 |
| `TestSemanticConcurrentVariantsCollapseToOneRecord` | 并发写三种改写后只剩一条记录 |
| `TestSemanticMissWriteThenSameRequestHits` | MISS → 写入 → 下一次命中，回放的就是写入的答案 |
| `TestSemanticRewriteReusesStoredAnswer` | 语义改写复用已存答案 |
| `TestSemanticNumberChangeIsNotReused` | 数字变化不得复用 |
| `TestSemanticEntityChangeIsNotReused` | 实体变化不得复用 |
| `TestSemanticNegationChangeIsNotReused` | 否定变化不得复用 |
| `TestSemanticTenantIsolationHolds` | 跨租户不得复用 |
| `TestSemanticRevisionIsolationHolds` | 不同模型版本不得复用 |
| `TestSemanticParameterIsolationHolds` | 不同生成参数不得复用 |
| `TestSemanticMaximumScopeIsNotReplayedForPlainQuestion` | 更窄主张不得回放给普通问题 |
| `TestSemanticTimeoutBypassesToOrigin` | 超时必须回源，不得记成命中 |

`go test ./internal/cache/...` 全绿；`go build ./...` 通过。

---

## 三、复测方法

- 入口：现有压测脚本 `tests/tail-opt/verify_fixes.py`（同一套冻结轨迹、同一个种子、
  同样的 Mock 参数与指标口径），新增 `--binaries` 以便修复前后各自使用**对应的**二进制。
- 三组**串行**执行（同机并行会让时延数字失去意义）：
  1. `l3_off`：L3 关闭（`first_off` 组）。
  2. `l3_on_pre`：L3 开启，修复前的 gateway 二进制（SHA-256 `0ff45d96…`）。
  3. `l3_on_post`：L3 开启，修复后的 gateway 二进制（SHA-256 `1cce0f8b…`）。
- 协议：四节点快/慢/快/慢，基础速度目标 100 **单位/秒**（不是 100 请求/秒），
  输出 512 单位，1000 并发闭环，正式发送 60 秒，预热与排空单列，每组从**空的 Qdrant
  集合**开始（`fixed_<arm>`），Mock 与 loadgen 两组共用同一份二进制，只有 gateway 不同。
- L3 组统一使用 20 ms 同步总预算（`cache.l3.sync_budget_ms=20`）与既有超时旁路。

修复前/后同源对照的快速复算（同一段真实轨迹切片、同一并发度，见
`tests/tail-opt/l3_hitrate_replay.py`）：

| 指标 | 修复前 | 修复后 |
|---|---:|---:|
| 重复请求命中率（light） | 43.12% | **62.84%** |
| 重复请求命中率（medium） | 49.51% | **67.16%** |
| 重复请求命中率（heavy） | 57.87% | **78.09%** |
| `low_margin` 未命中 | 124 | **0** |
| 全新请求错误命中 | 0 | 0 |

---

## 四、结果与剩余限制

完整报告见 [l3-hitrate-fix-20261029.results.md](l3-hitrate-fix-20261029.results.md)（由
`tests/tail-opt/build_l3_report.py` 从原始 CSV、访问日志与独立审计重新计算），机器可读汇总见
[l3-hitrate-fix-20261029.summary.json](l3-hitrate-fix-20261029.summary.json)。以下数字全部来自
该次正式复测。

### 4.1 三组身份

| 组 | 含义 | gateway.exe SHA-256 | 证据目录 |
|---|---|---|---|
| `l3_off` | L3 关闭 | `1cce0f8be10f3d36…` | `tail-l3-ablation-20261029b/tail-fixed-20261029-154550` |
| `l3_on_pre` | L3 开启，**修复前**二进制 | `0ff45d9668be064b…` | `tail-l3-ablation-20261029b/tail-fixed-20261029-154726` |
| `l3_on_post` | L3 开启，**修复后**二进制 | `1cce0f8be10f3d36…` | `tail-l3-ablation-20261029b/tail-fixed-20261029-154923` |

三组的正式轨迹 SHA-256（`07b74070…`）、独立训练语料（`f7cd7e60…`）、预热轨迹（`b2968ebf…`）
完全相同；mock 与 loadgen 两组共用同一份二进制（`0051fa2b…` / `608f4d07…`），只有 gateway 不同。

**「修复前后只差本次修复」是可核对的**：用 `tests/tail-opt/reconstruct_prefix_source.py` 反向
应用本次补丁还原出修复前的 `internal/cache/semantic.go`，重新构建后与实测用的修复前二进制
**逐符号（名称 + 字节大小）比对差异为 0**（共 30464 个符号；修复后多出
`semanticRecordKey`，`semanticID` 由 1024 变为 1120 字节）。两者字节哈希仍不同，只是因为 Go
工具链会把构建时的 git 版本戳写进二进制（`vcs.revision` 分别是 `04a4be0e…` 与 `6b985fc…`）。
完整记录见 `tail-l3-ablation-20261029b/source-version.json`。

### 4.2 命中率（全窗口与同前缀两套口径）

全窗口（60 秒正式发送，各组实际发出的请求数不同）：

| 组 | 正式请求 | 成功 | 失败 | 命中 | 全部请求命中率 | 重复请求命中率 | 可命中重复命中率 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `l3_off` | 5001 | 5001 | 0 | 0 | 0.00% | 0.00% | 0.00%（n=2405） |
| `l3_on_pre` | 5182 | 5182 | 0 | 182 | 3.51% | 7.02% | 7.23%（n=2518） |
| `l3_on_post` | 7658 | 7658 | 0 | 2657 | 34.70% | 69.39% | 70.76%（n=3755） |

**同前缀公平对比**（三组都截到前 5001 条请求；三组 `trace_index` 均为连续的 1..5001，
覆盖的是同一批请求）——这才是能直接回答「修复带来了多少」的比较：

| 组 | 前缀内请求 | 命中 | 全部命中率 | 重复请求 | 重复命中率 | 可命中重复命中率 | 上游请求 | NEW 错误命中 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `l3_off` | 5001 | 0 | 0.00% | 2501 | 0.00% | 0.00%（n=2405） | 5001 | 0 |
| `l3_on_pre` | 5001 | 182 | 3.64% | 2501 | 7.28% | 7.49%（n=2429） | 4819 | 0 |
| `l3_on_post` | 5001 | 1343 | 26.85% | 2501 | 53.70% | 53.48%（n=2429） | 3658 | 0 |

修复前 → 修复后（同前缀、同口径）：

- 全部请求命中率：3.6393% → 26.8546%，相对 **+637.91%**（公式：(26.8546-3.6393)/3.6393）
- 重复请求命中率：7.2771% → 53.6985%，相对 **+637.91%**（公式：(53.6985-7.2771)/7.2771）
- 可命中重复请求命中率：7.4928% → 53.4788%，相对 **+613.74%**（公式：(53.4788-7.4928)/7.4928）
- 上游请求：4819 → 3658，减少 **24.09%**（公式：(基线-新)/基线），少回源 1161 次
- 完成吞吐：86.37 → 127.63 请求/秒，相对 **+47.78%**（公式：(127.63-86.37)/86.37）
- NEW 错误命中：0 → 0

### 4.3 未命中原因（逐请求，来自网关访问日志的 `semantic_reason`）

| 原因 | 修复前 | 修复后 | 说明 |
|---|---:|---:|---|
| `low_margin` | 1184 | **0** | **本轮修复对象**，全部落在重复请求上的误拒 |
| `missing_slot` | 2319 | 1083 | 正确：新问题被槽位硬门拦下（重复请求上 0 条） |
| `slot_conflict` | 505 | 2965 | 保守方向；修复后新增的主要落在全新请求上 |
| `timeout` | 992 | 953 | 依赖预算耗尽，failure-open 回源（**未修复**，见 4.6） |
| `no_fence_entries` | 56 | 56 | 正确：该围栏下还没有任何记录 |
| `accepted`（命中） | 182 | 2657 | — |

修复后 `repeat_self_populated`（重复·已有答案）分类里，`accepted` 2611 条、`timeout` 886 条、
`slot_conflict` 204 条，**不再有 `low_margin`**；修复前该分类里 `low_margin` 有 1137 条。

### 4.4 时延

| 组 | 集合 | n | TTFT 均值 ms | TTFT P99 ms | 交付 TPOT 均值 ms/单位 | 交付 TPOT P99 ms/单位 |
|---|---|---:|---:|---:|---:|---:|
| `l3_off` | 全部 | 5001 | 3462.10 | 4781.71 | 19.2814 | 19.8174 |
| `l3_off` | HIT | 0 | n/a | n/a | n/a | n/a |
| `l3_off` | MISS | 5001 | 3462.10 | 4781.71 | 19.2814 | 19.8174 |
| `l3_on_pre` | 全部 | 5182 | 3439.70 | 5218.91 | 18.6455 | 20.1495 |
| `l3_on_pre` | HIT | 182 | 15.72 | 178.35 | **0** | **0** |
| `l3_on_pre` | MISS | 5000 | 3564.33 | 5219.70 | 19.3242 | 20.1680 |
| `l3_on_post` | 全部 | 7658 | 2318.02 | 5106.14 | 12.6088 | 20.0717 |
| `l3_on_post` | HIT | 2657 | 8.03 | 68.51 | **0** | **0** |
| `l3_on_post` | MISS | 5001 | 3545.30 | 5125.17 | 19.3078 | 20.0926 |

- **HIT 的交付 TPOT = 0 是缓存回放的口径**（单个内容事件交付），**不代表模型解码变快**；
  三组之间真正可比的是 MISS 路径的 TPOT：19.2814 / 19.3242 / 19.3078 ms/单位，差异 ≤ +0.22%。
- 「全部请求平均交付 TPOT」的 −34.61%（19.2814 → 12.6088）里包含了 HIT 的 0 值，
  是**口径效应**而非解码加速。

**同前缀口径**（三组都截到前 5001 条同一批请求；只有 MISS 口径可比）：

| 组 | 集合 | n | TTFT 均值 ms | TTFT P99 ms | 交付 TPOT 均值 | 交付 TPOT P99 |
|---|---|---:|---:|---:|---:|---:|
| `l3_off` | MISS | 5001 | 3462.10 | 4781.71 | 19.2814 | 19.8174 |
| `l3_on_pre` | MISS | 4819 | 3570.07 | 5219.55 | 19.3357 | 20.1694 |
| `l3_on_pre` | HIT | 182 | 15.72 | 178.35 | 0 | 0 |
| `l3_on_post` | MISS | 3658 | 3616.66 | 5128.32 | 19.3458 | 20.1024 |
| `l3_on_post` | HIT | 1343 | 10.53 | 111.72 | 0 | 0 |

**结论（与直觉相反，必须照实说）：P99 TTFT 与 TPOT 在本轮基本没有改善。**

- MISS 路径 TTFT 均值（L3 关 → 修复前 → 修复后）：3462.10 → 3570.07 → 3616.66 ms，
  相对 L3 关 **+3.12% / +4.46%**。
- MISS 路径 TTFT P99（L3 关 → 修复前 → 修复后）：4781.71 → 5219.55 → 5128.32 ms，
  相对 L3 关 **+9.16% / +7.25%**。
- MISS 路径交付 TPOT 均值：19.2814 → 19.3357 → 19.3458 ms/单位，相对 L3 关
  **+0.28% / +0.33%**；TPOT P99：19.8174 → 20.1694 → 20.1024，相对 **+1.78% / +1.44%**。
- 修复前 → 修复后：MISS TTFT P99 5219.55 → 5128.32 ms（−1.75%），MISS TPOT 均值
  19.3357 → 19.3458 ms/单位（+0.05%）。

**归因**（「全新请求」必然回源，隔离出上游路径；L3 查询成本取自网关日志 `semantic_query_ms`）：

| 组 | 全新请求 n | 全新请求 TTFT 均值 ms | 全新请求 TTFT P99 ms | L3 查询均值 ms | 查询 P50 / P95 ms |
|---|---:|---:|---:|---:|---:|
| `l3_off` | 2500 | 3480.81 | 4780.64 | 0.00 | 0 / 0 |
| `l3_on_pre` | 2591 | 3568.62 | 5219.78 | 6.41 | 1 / 21 |
| `l3_on_post` | 3829 | 3489.87 | 5116.12 | 4.16 | 0 / 20 |

- **均值几乎没动**：全新请求 TTFT 均值 3480.81 → 3489.87 ms（+0.26%），语义缓存路径**没有拖慢**
  回源请求。
- **P99 变差来自更高的在途负载**：全新请求 TTFT P99 4780.64 → 5116.12 ms（+7.02%）；命中释放了
  并发额度，闭环在同样 60 秒里把更多请求推给上游，队列尾部更长。这是**用尾部换吞吐**
  （完成吞吐 83.35 → 127.63 请求/秒），不是缓存路径变慢。
- **修复让每次 MISS 实付的查询成本更低**：6.41 → 4.16 ms（−35.12%），因为不再需要为同题改写跑
  完整的 rerank+margin 才能判 `low_margin`。
- **P99 TTFT 的变化不归功于命中率**：修复前后 MISS 口径 TTFT P99 只从 5219.70 变为 5125.17 ms
  （−1.81%），同期完成吞吐从 86.37 提升到 127.63 请求/秒。

### 4.5 稳定性与正确性

| 组 | 成功率 | 429 | 超时 503 | 客户端 499 | 计量发送量 | 完成吞吐 req/s | 上游请求/请求 | NEW 错误命中 | 答案来源不匹配 | 独立审计 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `l3_off` | 100.000% | 0 | 0 | 0 | 5001 | 83.35 | 1.000 | 0 | 0 | 通过 |
| `l3_on_pre` | 100.000% | 0 | 0 | 0 | 5182 | 86.37 | 0.965 | 0 | 0 | 通过 |
| `l3_on_post` | 100.000% | 0 | 0 | 0 | 7658 | 127.63 | 0.653 | 0 | 0 | 通过 |

三组的正式窗口 MISS 尾部（从客户端正式 CSV 独立选取的最慢 1%）构成一致：**全部是 long 输入**，
最长分别为 7307.34 / 7317.12 / 7308.83 ms。失败、429、缺计时的请求数量为 0，因此没有任何
「低延迟成功请求」被计入改善计算。

### 4.6 剩余限制，如实记录

1. **依赖预算超时没有被本轮修复消除**（在闭环 1000 并发下）：修复前 992 条、修复后 953 条
   `timeout`，来自 Qdrant/重排服务在单核（GOMAXPROCS=1）下的排队，不是匹配规则问题。
   20 ms 同步总预算与超时旁路按要求保留，没有靠放宽它换命中率。
   开环 40 req/s 下超时几乎消失（修复前 8 条、修复后 0 条），说明这是**并发下的容量问题**，
   不是匹配逻辑问题。
2. **P99 TTFT 不会因为命中率提高而下降**——两种负载模型都验证了这一点：
   - 闭环 1000 并发：MISS 口径 P99 4781.71 → 5128.32 ms（相对 L3 关 **+7.25%**）。归因是
     全新请求（必回源）的 TTFT **均值几乎没动**（3480.81 → 3489.87 ms，+0.26%），说明缓存路径
     **没有拖慢**回源请求；变差的是 P99（4780.64 → 5116.12 ms，+7.02%），因为命中释放并发额度后
     闭环把更多请求推给上游（完成吞吐 83.35 → 127.63 请求/秒），队列尾部更长——**用尾部换吞吐**。
   - 开环 40 req/s：MISS 口径 P99 4174.88 → 4173.97 ms（**−0.02%**），负载被钉死，P99 纹丝不动。
   两种模型都不支持「命中率提高必然改善（或必然恶化）P99」的说法。
3. **TPOT 在本轮基本没有改善，这是正确且预期的**：TPOT 量的是解码速度，语义缓存只改变
   「要不要解码」，不改变「解码多快」。开环 MISS 口径 19.1012 → 18.9439 → 19.0368 ms/单位
   （±0.8%）。**不宣称模型解码变快**。
4. **真正随命中率改善的是「全部请求的平均 TTFT」**：开环口径下 3331.28 → 2004.67 → 1795.72 ms
   （修复后 −46.10%），因为命中请求的 TTFT 只有约 2 ms。闭环口径下这笔收益被换成了吞吐
   （完成吞吐 +47.78%），所以平均 TTFT 表面上没动。
5. **HIT 的交付 TPOT=0 是缓存回放口径**（单个内容事件交付），不是模型解码变快；MISS 与 HIT 的
   TPOT 已分开列出。
6. **预热覆盖受独立历史上限约束**（64 个热点意图中 62 个、115 个 (意图,类别) 样本、
   `max_preheat=128` 的既有上限），不是「把测试请求全缓存一遍」；预热语料只来自独立历史训练
   数据，与正式轨迹文本严格不重叠。
7. **未命中原因里仍有 `slot_conflict` 落在重复请求上**（闭环修复后 204+11 条，开环 92 条
   重复未命中），本轮未改动槽位规则；它属于保守方向（宁可回源），但仍是有价值的召回损失。
8. **「重复·此前无答案」本来就不应该命中**（闭环修复后 74 条），不是损失；「全新请求」全部
   0 命中，说明修复没有引入误命中。

---

## 五、两种负载模型的对照：闭环 1000 并发 vs 开环定速

### 5.1 为什么要做开环对照

上一节的闭环压测里，命中率涨了但 TTFT/TPOT 没动。当时无法判断这是「缓存没用」还是
「负载模型把收益吃掉了」。开环定速能把两者分开：**到达率被钉死时，命中率提升会直接
体现在全部请求的平均 TTFT 上**（这正是 loadgen 自己的注释所写：「开环……适合测『额定负载
下的延迟』，也是对照实验应当采用的方式」）。

### 5.2 开环协议

- 到达速率固定 **40 req/s**（三组完全相同），正式发送 60 秒 → 每组 **2400 条请求**。
- 1000 并发保留为**客户端并发上限**（不是负载来源）。40 req/s 明显低于 mock 排队模型的
  饱和拐点（`queueDelay = min(400ms, 4ms×(并发-16))`，约 52 req/s 起触顶），三组都留在
  排队延迟的线性区，延迟差异不会被上限削平。
- **请求内容一个字节都没改**：只把轨迹里的 `at_ms` 从全 0（背靠背）改成固定间隔。
  实测开环与闭环轨迹的内容 sha256 前缀都是 `b9bdb6985466c68b`，19958 条、
  repeat/new 各 9979 条，逐条相同。
- 其余一切不变：同一条冻结轨迹、同一随机种子、同一份独立历史预热语料、同一 mock 与
  loadgen 二进制、同一套指标口径；修复前后仍各用对应二进制，溯源结论同 4.1。
- 证据目录：`E:\竞赛\tail-l3-openloop-20261029\`
  （`tail-fixed-20261029-163519` L3 关 / `-163657` 修复前 / `-163855` 修复后）。
  完整报告：[l3-hitrate-openloop-20261029.results.md](l3-hitrate-openloop-20261029.results.md)，
  汇总：[l3-hitrate-openloop-20261029.summary.json](l3-hitrate-openloop-20261029.summary.json)。

### 5.3 开环结果（三组发出的是**逐条相同**的 2400 条请求）

| 组 | 命中 | 全部命中率 | 重复命中率 | 可命中重复命中率 | 全部 TTFT 均值 ms | 全部 TTFT P99 ms | MISS TTFT 均值 ms | MISS TPOT 均值 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `l3_off` | 0 | 0.00% | 0.00% | 0.00% | 3331.28 | 4174.88 | 3331.28 | 19.1012 |
| `l3_on_pre` | 954 | 39.75% | 79.50% | 80.78% | 2004.67 | 4176.73 | 3325.88 | 18.9439 |
| `l3_on_post` | 1108 | **46.17%** | **92.33%** | **93.82%** | **1795.72** | 4173.63 | 3333.88 | 19.0368 |

- **全部请求的平均 TTFT 明显改善**：3331.28 → 2004.67（修复前，−39.83%）→ **1795.72**
  （修复后，**−46.10%**）。命中请求的 TTFT 只有 **2.12 ms**（P99 4.94 ms），把它们算进
  平均值就会把均值拉下来——这才是缓存真实的延迟收益，闭环口径下它被换成了吞吐。
- **P99 TTFT 依旧不动**：4174.88 / 4176.73 / 4173.63 ms（±0.08%）。P99 只由 MISS 请求
  决定，而 MISS 的 TTFT 与缓存无关。
- **TPOT 依旧不动**：MISS 路径 19.1012 / 18.9439 / 19.0368 ms/单位（±0.8%）。TPOT 量的是
  解码速度，缓存只改变「要不要解码」，不改变「解码多快」。
- 未命中原因：修复前 `low_margin` 146 / `timeout` 8，修复后 **`low_margin` 0 / `timeout` 0**；
  `slot_conflict` 701 → 760，`missing_slot` 591 → 532。
- 三组均 2400/2400 成功、0 失败、0 429、0 超时；`offered_per_send_second` 精确 40.00，
  `rate_ok=True`；独立审计全通过，NEW 错误命中 0，答案来源不匹配 0。

### 5.4 受控对比：修复前的缺陷是**并发竞态**

同一批前 2400 条请求（逐条内容相同）在两种负载模型下：

| 负载模型 | 修复前命中 | 命中率 | 修复后命中 | 命中率 |
|---|---:|---:|---:|---:|
| 闭环 1000 并发 | 178 | 7.42% | 280 | 11.67% |
| 开环 40 req/s | 954 | 39.75% | 1108 | 46.17% |

同一批请求，闭环比开环少命中 776 条。原因不是输入分布，而是**并发**：

- 1000 并发时，同一道题的多个改写**同时** MISS、**同时**写入存储，而修复前的存储身份是
  「原文 + 答案字节」→ 写成多条互不相干的记录 → 事后在 top-1/top-2 margin 门上互相竞争
  → `low_margin` 误拒（闭环下 1184 条）。
- 40 req/s 时同一道题的两个改写相隔约 1.5 秒到达，写入基本串行，竞态几乎不发生
  （开环下 `low_margin` 只剩 146 条，`timeout` 只剩 8 条）。

**因此修复的价值随并发放大**：高并发场景 +57%（7.42% → 11.67%），常规负载场景 +16.14%
（39.75% → 46.17%）。两种模型下修复都有效，且都没有引入误命中。

---

## 六、复现

```powershell
# 定位与逐请求原因统计
python tests\tail-opt\analyze_miss_reasons.py <evidence>\preheat\measured\requests.csv
python tests\tail-opt\join_semantic_reasons.py --log <evidence>\preheat\gateway.log `
    --csv <evidence>\preheat\measured\requests.csv
python tests\tail-opt\classify_requests.py --trace <evidence>\measured.jsonl `
    --warm <evidence>\warm.jsonl --corpus <evidence>\preheat\independent-corpus.jsonl `
    --csv <evidence>\preheat\measured\requests.csv
python tests\tail-opt\analyze_self_population.py --csv ... --trace ... --warm ... --corpus ...

# 本机诊断重放（带逐请求 L3 决策轨迹）
python tests\tail-opt\diagnose_l3_match.py --trace <measured.jsonl> --intents anchor-0010,anchor-0038 --out <dir>

# 修复前/后同源对照
python tests\tail-opt\l3_hitrate_replay.py --trace <measured.jsonl> --gateway <gateway.exe> --out <dir> `
    --range-start 1 --range-end 1200 --concurrency 64

# 正式一分钟三组对照（闭环）
python tests\tail-opt\run_l3_hitrate_ablation.py --out-root <dir> --seconds 60 `
    --prefix-bin <pre-fix-bin-dir> --postfix-bin <post-fix-bin-dir>

# 正式一分钟三组对照（开环定速）
python tests\tail-opt\run_l3_hitrate_ablation.py --out-root <dir> --seconds 60 --rps 40 `
    --prefix-bin <pre-fix-bin-dir> --postfix-bin <post-fix-bin-dir>

# 时延归因（同前缀 TTFT/TPOT、MISS 拆分、全新请求子集）
python tests\tail-opt\analyze_prefix_latency.py --evidence <dir1> --evidence <dir2> --evidence <dir3> --out <json>
python tests\tail-opt\analyze_miss_attribution.py --evidence <dir1> --evidence <dir2> --evidence <dir3> --out <json>
python tests\tail-opt\analyze_miss_split.py --evidence <dir1> --evidence <dir2> --evidence <dir3> --out <json>

# 统计与报告
python tests\tail-opt\build_l3_report.py --evidence <dir1> --evidence <dir2> --evidence <dir3> --out <report.json>
python tests\tail-opt\render_l3_report.py --report <report.json> --out <results.md>
python tests\tail-opt\build_l3_summary.py --report <report.json> --source-version <source-version.json> --out <summary.json>

# 源码版本溯源：反向还原修复前源码 → 重建 → 与实测二进制逐符号比对
python tests\tail-opt\reconstruct_prefix_source.py --out <semantic.go.prefix> --diff-out <diff> `
    --verify-binary 0ff45d9668be064b362ecf85eb19e9a9727fd0c969a433ecdd79ab2227d691d7
```

单元测试：

```powershell
go build ./...
go test ./internal/cache/...
```
