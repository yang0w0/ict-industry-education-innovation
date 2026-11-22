# 原池 QueryMemo 可辨识性与最小原生隔离方案

当前原池存在完全重复，但不能直接据此预期 memo 节省 RPC。原池从第 4002 行才第一次重复，所有相邻同身份重访固定相隔 4000 行；现有 memo 的 HIT/MISS TTL 分别为 500/100 ms，且先经过 L1/L2、策略和生命周期门。需要实际发送时序及 memo probe/失效数据才能判断有多少机会。

## 封存版本与统计口径

- 原池：65,536 条、22,367,228 字节，SHA256 `62af4a2b35902adcaa381db9625706380421c1c4853c93ed8140a1d5b440bb98`。本轮只读取这份已公开原始 inputs，没有读取 labels、GT、私有盲测、生成器。
- 新最小组合：883 文件 ZIP `19aa363e39ae6f3fe3fc8e27f64799022147b7590a0979b9d2974776810680b4`，Gateway `0f3556c2c24f1bcafff311b8a7f4971e8dd419fa230cde2e4acde09fa49ebeaa`，Mock `0d31b83b006b2830c8631bc0b60654cec58813d03de655ce23cbaacc59309490`。逐文件核对路由 `qualified-minimal-v11-01` 的图；再核对最终 E2E `FINAL-RECEIPT.json` 的同 ZIP、退出0及运行后源码/二进制未变。旧 qualification 的 E2E pending 是历史状态，最终回执另绑定在 `native-plan-v11-03/BINDINGS.json`。
- `original-pool-analysis-v11-02/SUMMARY.json` 是当前统计，01保留但其“全键均准入LRU是实际上界”的措辞已更正。原池全部只有 model/messages/temperature/max_tokens/stream，统一 model、温度0、max_tokens128、stream=true；消息均为 role/content 文本，保守空白规范化未改变任何正文。
- 完整身份统计是假设同租户、model revision、Extra 的等价类，不是假造 Go 指纹字节。数据集 session_id 不在 payload 中，不能作为请求键。当前可见字段的规范化身份组数与原始 payload 字节/结构组数相同。

| 口径 | 数量/比例 |
|---|---:|
| 全池唯一完整 payload/身份 | 34,768 |
| 超过每组第一次的重复记录 | 30,768 / 65,536 = 46.948242% |
| 属于重复组的所有记录（含首次） | 32,768 / 65,536 = 50% |
| NEW | 32,768 条，全部唯一 |
| REPEAT | 32,768 条，仅 2,000 个完整身份；每个出现16或17次 |
| 首次完全重复 | 0基索引4001，即第4002行 |
| 每次相邻同身份重访距离 | 全部4000行 |
| 前1024/2048条重复数 | 都是0 |
| 前4096条重复余量 | 48条，1.171875% |

REPEAT 是既有工作负载标签，不是“本次 memo 可命中”的标签。与库中题目语义相同但原始措辞、历史、角色或生成参数不同，会形成不同完整身份，仍需经过 L3 检索证明；v11 的整数 task-view 不把 QueryMemo 的原始完整消息 SHA 改成语义键。全池46.95%重复余量也不代表60秒臂真的发送了这些重复。

## 哪些请求才可能有收益

1. 精确层已经持有合法响应时，`LookupSemantic` 的 exactGate 在 memo 之前按 L1/L2 返回，不产生 memo 机会。当前冻结控制的 L1 TTL=30秒、TinyLFU门槛2，L2内存TTL=1800秒；首次未提升L1不代表绕过L2，因为 Store 先写L2。M8自身的L3查找不等于调用方一定晋升精确层，各交付路径需以实际 cache_layer/Store/精确回填结果确认，不能假定每个L3结果都跳过或都填充L2。
2. 在精确层尚无结果、已有同身份 L3 决策完成的短窗口内，再次到达的请求可能读取 memo。若首个请求仍在 L3 中，memo尚无完成条目；已有 embedding/rerank/search 在途合并和 complete_replay 又可能先消除重复工作，不能重复计算收益。
3. 稳定的可缓存 L3 MISS（no_candidates/no_fence_entries/slot_conflict/low_score/low_margin/target_mismatch）在相同请求再次到达且精确层仍未写入时，可能省下原路径实际执行的检索。成功合法回源通常会写精确层并触发画像发布；上游失败、不完整/被守卫拒绝、明确不持久写入等状态下，才可能持续没有精确结果。是否允许语义读取仍由原策略决定，不能把 BYPASS 请求算作候选。
4. 合法 L3 HIT 若没有精确晋升，或精确写入失败/容量淘汰，在自身有效期内可能复用正 memo。只读静态库是契约支持的一种场景，但原池主对照保持原来的 read_only=false，不以换模式制造收益。
5. memo hit 并不保证省一次 embedding、rerank、Qdrant。某些原决策本已本地完成，两个模型也已有独立有界 memo；此前4次查询夹具中模型调用数不降，仅 vector_search 4→1。原生收益必须取实际前后台 RPC 差值与服务 CPU。

容量1024小于原池2000个 REPEAT 身份。若假设每条原始身份都准入，重用距离为3999；若只准入全部 REPEAT，为1999。这两个都是假设情景，真实 memo 只选择部分结果，又有精确层过滤，不能据此断言真实 LRU 必然零命中。TTL同样必须使用实际时间，而不是把4000行当成4000毫秒。

## 失效频度与观测

当前 `semantic_query_memo.go` 与 `semanticWritebackFingerprint` 保持全身份、实例本地全局发布代。`profile` 对每个进入 Put 的画像 point 在 Put 前后各 clear 一次，即原始计数增加2；同一写 gate 内不能插入新查询，因此这是一个发布区间的两次计数，不是两段独立复用窗口。不同租户的画像发布也清空整个本地 memo。每个维护 DELETE 批次尝试（包括提交状态不明的错误）再 clear 一次，Reset/recovery 也会 clear；普通热度持久化不清空。TTL与LRU是条目级失效。模型版本由完整身份和最终围栏限制，不能把版本拒绝误记成正缓存复用。

真实频度当前 UNKNOWN。原生臂须同时保存 `memo_invalidations`、`memo_hits/misses/positive_hits/negative_hits`、stores、后台RPC、deleted_groups、readiness/recovery/first_delete 时间及1秒标量采样。报告 raw clear/s 和实际 Put/Delete 暴露；不能简单把 clear 次数乘每次假设RPC成本，亦不能把 HTTP vector_put 次数无条件等同于 profile 进入Put次数（可能存在本地拒绝/错误）。

## 最小可执行原池计划

预备包是 `native-plan-v11-03`，现在只能离线验证。所有配置保留原池、学习、L1/L2、singleflight、门槛/预算/TTL、路由及模型；每臂独立原始库副本和新网关。Gref采用缓存负责人已冻结的 idle_ratio、D=.30/L=.65/H=.8，作为参考而非已采用最优策略；若组合改为后续已选候选，必须接收其完整冻结配置另出SHA，不能现场搜索。

| 臂 | full cfg SHA256 | 对照意义 |
|---|---|---|
| guard-only | `91a5d4773356583b3afd25de3d278fe2c536875df388dbbcb40c5e6c4c3d300c` | eviction/memo关闭，guard开 |
| memo-only | `53dc1ed25e7e9dd303c51d3f28444ec249e87817c483dbe6bf9038a0ec27b2c7` | 只开memo |
| Gref | `29a0d0f7caed5ec9b3686707636201de698e5d751b87aee78092a57b79a0c52e` | guard/publication-wait/旧淘汰参考开，memo关 |
| Gref-memo | `0800a9182ddb5ed60dc9b308a6f72e475aba822a28f390703f3d6a55ad45fddc` | 相对Gref只开memo |

首个 `pilot4` 依次 guard-only、memo-only、Gref、Gref-memo，每臂原池顺序发送 C32/60秒。最少4分钟发压，完整窗口预留约15–20分钟处理私有库、依赖预热和实际清理；必须另签 `memo-native-v11-pilot4-01`，当前队列和本方案都不是票。它只提供每类一对诊断，不作为三对验收。确认阶段另票 `confirm8`，反转再正转补8臂，连同原pilot形成每类3对；最少8分钟发压，预留约25–35分钟。相同源码/配置/原始库和仪表必须保持，否则重新归为新批次。

```text
# 仅校验封存绑定，不启动任何服务（已执行）
python -B native-plan-v11-03/execute.py
# 只有新独占票后才可执行，当前未执行
python -B native-plan-v11-03/execute.py --execute --ticket <absolute-native-ticket.json> --phase pilot4 --name v11-pilot4-01
# 已关闭臂的离线复算
python -B analyze_v11_native_plan.py native/v11-pilot4-01
```

执行器只认19aa/0f355及同包Mock，逐文件检查完整配置/支持代码和E2E/原池绑定，拒绝使用旧f26；每个新臂前复核票据期限。完整配置已静态核对同对仅 memo.enabled 不同，新二进制的原生配置检查/服务运行仍属于未来独占票。支持脚本对warm要求ready且无错误，并在发压前/网关关闭前记录仍存活的CPU计数，连同0.5秒采样的读取区间给出保守窗口边界；没有 PID/区间覆盖时记 UNKNOWN。仅补充测量，不改变网关或模型预算。

## 判断与不足

- 先核对实际发送的session/index/时间与原始完整身份，统计重访及是否处于500/100ms内；观察L1/L2/L3分层、实际memo probe、失效与RPC差值。若实际只覆盖前4000条且没有额外重发，完整身份没有任何重访；这个臂不能证明正向复用收益。即使发出更多，也不能把原始重复率替代运行期可复用率。
- 四臂全部保留每成功业务请求的服务进程CPU（gateway/Qdrant/embedding/reranker/judge）、RPC lookup/background、完整TTFT P99、回放零值TPOT、内存驻留/角色RSS及停止证据。服务CPU窗口包括该窗口的后台工作；远端CPU不可按RPC比例拆前后台，未归属部分UNKNOWN。CPU profile另诊断票；关闭后的尾部CPU不从发压窗口估算。
- 诊断/Observer请求会绕过memo，所以主性能流不启用它们；使用现有标量、原生请求日志和进程计数，不把“强观测下未命中”当功能失效。
- Gref若没有在HTTP负载内实际维护/删除暴露，则只记录该冷启动配置结果，不宣称已验证删后稳态组合；更长生命周期暴露另行排期。
- 任何错复用/NEW复用、HTTP/SSE不完整、预热/维护错误、严格pending=0/active=0/joined/无强制取消/8秒停止失败都保留并停止。只有新的三对正确性/健康/实际资源及尾延迟证据齐全后才讨论启用。当前静态分析和既有功能/E2E都不证明CPU/P99或正式40/30，memo保持默认关闭。
