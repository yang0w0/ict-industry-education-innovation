# 最终工程断言与证据映射

日期：2026-11-07（Asia/Shanghai）。只审查实际测试断言、复用已有结果；未改封存的REQUIREMENTS/audit。未启动外部服务或性能负载，新增计费0秒。

`source-test.log`实际为**16包ok、2包无测试文件**。包级PASS不能证明每项条件测试都执行；真实Redis测试在不可连接时会skip，而此非verbose日志不显示逐测试skip，因此Redis实际互操作状态不能写PASS。

| 项目 | 已核对的断言/实际结果 | 适用边界与剩余缺口 |
|---|---|---|
| F01-core 核心协议/鉴权/模型<br>`internal/api/server_test.go:38` `TestRewriteModelPreservesOtherFields`<br>`internal/api/server_test.go:101` `TestAuthorize`<br>`internal/api/server_test.go:148` `TestErrorHTTPStatusMapping`<br>`internal/api/server_test.go:169` `TestWriteErrorShape`<br>`internal/api/admin_model_readback_test.go:14` `TestAdminModelReadbackPreservesBackendAndCacheRevision`<br>`internal/api/admin_auth_test.go:42` `TestAdminRequiresSeparateKey` | model改写保留未知字段与数字；合法/非法key；401/404/400/502/500与OpenAI错误shape；真实管理handler写读模型/backend/cache_revision/endpoint；业务key拒绝admin<br>**工程断言已存在且所属包PASS** | helper/httptest handler级，部分使用fake adapter；不等于已启动最终六服务 |
| F01-origin 非流式/重试/回源次数<br>`internal/api/retry_test.go:285` `TestRetryRecoversFromFailedNode`<br>`internal/api/retry_test.go:391` `TestNoRetryAfterStreamingStarts`<br>`internal/api/queue_test.go:161` `TestNoHedgingSingleUpstreamCall` | a=503后b成功、失败票存在、两节点inflight归零；开始流式后b调用0且partial保留；重试调用区间不重叠<br>**工程断言已存在且所属包PASS** | 受控adapter，禁止把无真实后端的调用次数当生产流量证明 |
| F02-SSE SSE结束与回放完整性<br>`internal/api/terminal_sse_test.go:56` `TestCompleteReplayMissTerminalSSEUsesCompleteLFAndCRLFFraming`<br>`internal/api/terminal_sse_test.go:83` `TestCompleteReplayStoredHitTerminalSSEHasOneDelimitedDone`<br>`internal/api/terminal_sse_test.go:105` `TestCompleteReplayMergeWaiterTerminalSSEHasOneDelimitedDone`<br>`internal/api/live_stream_test.go:404` `TestLiveFanoutProductionHandlerSharesOneGenerationAndLateJoinPrefix`<br>`internal/api/audit_observability_test.go:97` `TestReplayAsStreamPropagatesWriteError` | MISS/HIT/MERGE正文末尾恰一个完整DONE，LF/CRLF分隔；缓存第二次上游总调用仍1；live_fanout leader/waiter前缀尾部一致且generation1；write error不得宣称成功首字<br>**工程断言已存在且所属包PASS** | complete_replay/live_fanout是分别显式配置的工程路径；全开真实语义依赖尚未集成验收 |
| F02-cancel 取消、关闭、错误及连接复用<br>`internal/api/request_execution_test.go:148` `TestRequestExecutionHandlerClientCancelDrains`<br>`internal/api/request_execution_test.go:225` `TestRequestExecutionHandlerStreamTerminalPaths`<br>`internal/api/semantic_overlap_test.go:477` `TestSemanticOverlapClientCancelResponseClosesBeforeInflightRelease`<br>`internal/backend/stream_context_test.go:15` `TestHTTPAdapterTerminalCancellationKeepsReusableConnection`<br>`internal/backend/stream_context_test.go:67` `TestStreamContextCancellationBeforeTerminalIsPreserved`<br>`internal/registry/cancel_test.go:23` `TestClientCancelDoesNotTripBreaker`<br>`internal/registry/cancel_test.go:59` `TestClientCancelKeepsInFlightBalanced` | 模块core显式开启后取消终态client_canceled且work0；部分流broken记录502；取消响应先关闭后归还在途；真实loopback HTTP终态后取消仍复用连接；终态前deadline/cancel保留；取消不加breaker失败/EWMA并清零<br>**工程断言已存在且所属包PASS；进程停止不由这些断言替代** | request_execution modular/semantic_overlap为显式开关分支；真实外部Qdrant进程停止时延仍NOT_RUN |
| F03-isolation 缓存隔离围栏<br>`internal/cache/key_test.go:42` `TestKeyTenantIsolation`<br>`internal/cache/key_test.go:59` `TestKeyModelIsolation`<br>`internal/cache/key_test.go:75` `TestKeyRevisionIsolation`<br>`internal/cache/key_test.go:92` `TestKeyParameterIsolation`<br>`internal/cache/cache_test.go:704` `TestOrchestratorTenantIsolation`<br>`internal/cache/semantic_record_identity_test.go:223` `TestSemanticTenantIsolationHolds`<br>`internal/cache/semantic_record_identity_test.go:234` `TestSemanticRevisionIsolationHolds`<br>`internal/cache/semantic_record_identity_test.go:245` `TestSemanticParameterIsolationHolds` | tenant/model/revision/11项参数变化改变key；tenant namespace不同；真实orchestrator跨租户MISS；L3 profile写入后其他租户/修订/温度均不得复用<br>**工程隔离断言已存在且所属包PASS** | L3用stage1FakeStore与受控HTTP语义服务；未证明真实Qdrant持久层互操作或普遍语义正确 |
| F03-origin 合并计算与旧版本写入<br>`internal/cache/cache_test.go:415` `TestSingleFlightMergesConcurrent`<br>`internal/cache/cache_test.go:721` `TestOrchestratorGetOrCompute`<br>`internal/api/cache_version_test.go:31` `TestTopologyVersionChangeFencesOldRequestCacheWrite` | 100并发同key=1leader/1compute；orchestrator50并发=1compute且后续HIT；升级及回滚晚到旧写各拒绝一次<br>**工程断言已存在且所属包PASS** | 有限受控并发；不是跨机Redis原子语义证明 |
| F04-guard 冻结guard严格保护与交接<br>`internal/routing/decode_guard_test.go:116` `TestDecodeGuardThresholdStrictErrorAndClosedLoss`<br>`internal/routing/decode_guard_test.go:136` `TestDecodeGuardTimeSplitUnitDedupAndFrozenFuture`<br>`internal/routing/decode_guard_test.go:183` `TestDecodeGuardConcurrentReserveAnd1024RealLifecycles`<br>`internal/routing/decode_guard_test.go:229` `TestDecodeGuardSnapshotCannotSeeHalfCommit` | 误差和22.2边界严格；fit/cal切点、后期/混单位/重复排除；1024有限真实计数交接；阻塞半提交时下一Pick不能读双计窗口<br>**工程断言已存在且所属包PASS** | 受控状态测试，不证明600秒持续学习；frozen在20秒后不再训练仍为设计边界 |
| F04-near-multi 近同速、三节点份额及回退<br>`internal/routing/final_acceptance_test.go:102` `TestFinalAcceptanceNearEqualAndThreeNodeFallback` | 新测试按最终JSON读取S1权重/归一化/上限/guard启用；120/121/122ms与8/8.05/8.1受控观测；双/三节点各16×48选择，evaluation始终保留S1；三节点逐条明确not_exactly_two_known_eligible_candidates；每节点有限份额[15%,70%]且每批状态清零<br>**新增定向run01 PASS：双节点386/382；三节点256/255/257** | 选择器工程夹具；无HTTP/排队等待，不声称真实节点速度差收益或永久无饥饿SLA；guard未训练保护回退 |
| F04-concurrency 三节点并发取消/提交/清账<br>`internal/routing/final_acceptance_test.go:150` `TestFinalAcceptanceConcurrentThreeNodeDrain`<br>`internal/routing/lease_context_test.go:174` `TestConcurrentPickNeverExceedsLimit` | 新测试24goroutine×20选择，交错取消及CommitRegistered；重复Cancel无害、重复登记回调不执行；最终reserved/concurrency/tokens/activeDecode全0；既有100goroutine三节点容量上限8不突破且清零<br>**新增定向run01 PASS；原容量测试所属包PASS** | 普通并发PASS不自动等于race PASS；race最终状态由单独回执确认 |
| F04-stale 陈旧与有限饥饿保护<br>`internal/routing/staleness_test.go:139` `TestStaleNodeDoesNotLookFaster`<br>`internal/routing/staleness_test.go:200` `TestExplorationPreventsStarvation`<br>`internal/routing/concurrency_scale_test.go:156` `TestConcurrencyScaleKeepsMissingAndStaleSignalsUnknown`<br>`internal/routing/tiebreak_test.go:16` `TestTieBreakDistributionMatchesCost` | 陈旧节点200次占比≤75%且工作节点非0；500次有限探索被冷落节点非0；缺失外部指标保持unknown=.5、旧速度回退；2万次等成本47%-53%、epsilon/2差异63%-70%<br>**工程断言已存在且所属包PASS** | 有限合成轨迹和概率区间，不是通用公平保证；新测试补足最终配置的3节点路径 |
| F04-overhead 节点数与调度开销<br>`internal/routing/concurrency_scale_benchmark_test.go:12` `BenchmarkConcurrencyScalePick` | 仅一次bench，每档100ms，2/8/32/128节点，保存实际ns/op、B/op、allocs/op；完整详细decision保留<br>**bench run01 PASS，非性能验收** | 该既有benchmark为S1(DefaultConfig)且guard关闭，不能冒充全DG22+P HTTP开销/端到端性能/跨机证明；无预设速度通过门，原始测量用于披露 |
| F04-final-overhead 最终参数DG22选择/完成反馈微基准<br>`internal/routing/final_acceptance_test.go:197` `BenchmarkFinalAcceptanceDG22PickFinish` | 同最终配置S1权重/归一化/guard启用，2/3节点各100ms一次；Pick、CommitRegistered、真实计数完成和冻结evaluation反馈；反馈必须不接纳、最终全部计数清零<br>**最终微基准run01 PASS：2节点9938ns/op，3节点16583ns/op** | 没有HTTP/真实生成/语义依赖；只有冻结guard后窗未训练模型的选择与完成路径，不代表fit/cal/受支持改派各分支开销，不用作吞吐/40%/30%验收 |

## 新增工程覆盖

`internal/routing/final_acceptance_test.go`只增加测试，无生产改动。最终配置读取以测试文件位置定位项目根，无本机盘符依赖；仅将冻结选择器参数装入M7夹具，不替代M0校验或M12启动。near-equal测得双节点386/382；三节点256/255/257，共各768次；24goroutine×20次交错提交/取消清账通过。首版run01为0.048秒；为复用最终参数微基准，将helper改testing.TB后定向回归run02为0.046秒，两轮均PASS，原文均保留。

命令：`go test ./internal/routing -run '^TestFinalAcceptance' -count=1 -v`。有限[15%,70%]份额门在实现前写入测试；工程修改触发回归，不由结果挑门或为选成绩重跑。

## S1调度微基准（一次，非端到端性能）

命令：`go test ./internal/routing -run '^$' -bench '^BenchmarkConcurrencyScalePick$' -benchtime=100ms -count=1 -benchmem`。四档计时窗口各100ms，包报告0.515秒；包含编译/启动的命令墙钟1.772秒。Windows/amd64，i7-14700HX，GOMAXPROCS=28。

| 节点数 | 次数 | ns/op | B/op | allocs/op |
|---:|---:|---:|---:|---:|
| 2 | 16021 | 7267 | 23689 | 43 |
| 8 | 5260 | 24031 | 89769 | 123 |
| 32 | 1212 | 99774 | 359852 | 442 |
| 128 | 313 | 391148 | 1432171 | 1695 |

该既有基准使用S1的DefaultConfig、guard关闭及详细decision日志数据；没有HTTP或解码。不得写成最终全开DG22+P的端到端延迟、QPS、跨机证据或40%/30%验收。逐项原始输出见`final-routing-benchmark-run01.log`。

## 最终参数DG22微基准（另一次，不替代上表）

命令：`go test ./internal/routing -run '^$' -bench '^BenchmarkFinalAcceptanceDG22PickFinish$' -benchtime=100ms -count=1 -benchmem`。两个100ms窗口；包报告0.284秒、命令墙钟1.482秒；同主机GOMAXPROCS=28。

| 节点数 | 次数 | ns/op | B/op | allocs/op |
|---:|---:|---:|---:|---:|
| 2 | 12400 | 9938 | 24736 | 47 |
| 3 | 8452 | 16583 | 36888 | 62 |

最终DG22基准包含Pick→CommitRegistered→计数完成/工作归还→冻结后窗反馈；反馈必须不被训练，终态计数全部0。只覆盖evaluation无模型回退分支，未测fit/cal/支持预测改派全部分支。无HTTP/解码/真实模型/语义依赖，不解释为整机吞吐或40%/30%性能验收。原文`final-dg22-benchmark-run01.log`。

## 尚未完成

最终race须另以成功原始回执确认；真实数据库动态库存/同刻容量及真实进程停止仍缺验收；全六服务默认部署、真实依赖集成、C32独立长测及C64未在本映射中被追认。历史固定Mock的有效成绩保持原边界。工程断言覆盖不能把这些阻断变成PASS。

所有函数起始行、函数内容SHA、所读源文件SHA、配置及原日志SHA见`FINAL-TEST-MAP.json`。
