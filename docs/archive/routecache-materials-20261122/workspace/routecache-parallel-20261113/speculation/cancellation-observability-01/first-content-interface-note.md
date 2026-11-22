# 首正文、DoReturn 与 lookup-held 的只读接口核对

结论：已有可读取的 dispatch / WroteRequest / first-visible 记录，但没有“lookup 仲裁尚未结束时，独立观测节点首正文并回馈 M4/M7”的现成接口。不能直接把现有 `visible()` 当成纯节点服务 TTFT。本文件只是离线接口建议；未修改五个被核对源文件、封存源或路由算法。

2026-11-13 逐字节核对当前 `routecache-origin-routing-goal-20261113-01/integration-v7-source` 与本线基线副本一致：

|路径|SHA256|
|---|---|
|internal/api/server.go|99035c3b8c7a5695163aa24047de40034e21adab6433cb95e07d09d2a85a0f00|
|internal/api/scalar_observation.go|be08f66d4b6f8bc6e8d1e222b82e7892d37bb28c4604e4dad0b95ad62c6c3b4e|
|internal/backend/adapter.go|b1c308cf15076f5fe6e633e2a31438108cf4b910ab2c7198d4ce157deae5c1be|
|internal/registry/registry.go|3e639424cdba1e24f350ca86dc86d06b4fc62c6d02e74e37f9cd430c2712b1dd|
|internal/api/request_execution.go|b71cf74db58150b36bd641b17cd69b2f1f3d341cc0cf90b5cfa24a604bcb03c1|

下面行号对应上述已验 SHA 的集成源（本线 `source` 中这五个文件也一致）。

1. `internal/api/scalar_observation.go:75` 的 `prepareAttempt` 已建立每次实际 adapter callback 的 dispatch 记录及 `httptrace.WroteRequest` 回调；没有首响应正文事件。`:108 visible` 仅在 request-local mutex 下存第一次时间，不更新 Registry 或 M7。
2. `internal/api/server.go:1391` 一带记录唯一 Do 的进入/开始；`:1420` 一带记录 DoReturn；`internal/backend/adapter.go:302` 的流式 Do 在收到 SSE response headers 后返回 `resp.Body`，不提前读取 SSE 正文。非流式 Do 则 `io.ReadAll` 后才返回，不能把相同 DoReturn 口径当首 Token。
3. `internal/api/server.go:1448` 调 `upstreamReturned()`，`:1451` 在进入正文路径之前调用 `finishPendingSemantic()`。`internal/api/request_execution.go:239` 仅在 `!lookupPriority` 时按 headers 选择上游；staged+overlap 的 `lookupPriority=true` 保留完整 lookup 机会，因此这里可能等到 lookup 收口。
4. 实际 `pipeStream` 入口在 `internal/api/server.go:2389`，SSE reader 在 `:2439` 创建，首次 `ReadBytes` 在 `:2990` 一带。`:2967 observeVisibleLine` / `:2978 observation.visible(at)` 是开始消费正文后才发生。节点已把正文放到 socket 缓冲区但 lookup 尚未决定的时间，会被计入当前 visible/dispatch→visible 观测。不能简单减去整段 lookup 耗时，因为两者是重叠关系。
5. 现有 `first_visible_ttft_ns` 从完整请求 start 起算，含前置接入/决策/排队/可能的 lookup-held，不能直接作为纯节点 TTFT。dispatch→visible 虽去掉了派发前成本，仍可能含 lookup-held 和延迟消费。
6. `internal/registry/registry.go:782 OnRequestEnd` 同时减少在途并更新 TTFT EWMA，`:810/:821` 用结束时的 `time.Now()` 更新 `LastSampleAt`。所以不能在首正文回调直接提前调用它，那会提前释放在途、影响仲裁和结束配对。
7. 还存在一个额外新鲜度写入口：`registry.go:870 OnRequestDecode` 在 `:892`（TPOT 样本）和 `:911`（输出长度样本）也写 `LastSampleAt`；`:940 OnRequestDecodeUnit` 在 `:948` 委托它。`LastSampleAt` 是综合业务样本时刻，不能单独证明“TTFT 首正文样本刚采得”。这补充并收窄了“只有 OnRequestEnd 更新”的说法。

最小可行方向：先增加独立、不可变的 origin-first-content 观测合同，带 request/attempt/backend 身份、实际观测时刻、相对该次实际 dispatch 的持续时间、流/非流类型、lookup-held/censored 标记和终态资格；样本观测时刻与提交时刻分开。M4 的新观测入口只处理样本，不释放并发、不结算错误率；终态仍由原来的 owner 配对释放，避免一次请求 TTFT 被首正文和 OnRequestEnd 重复采样。取消/失败/被 HIT 丢弃的投机请求不能混成成功节点样本。

在没有提前读取正文前，可先明确记录/排除 `lookupPriority && lookup_finished > do_return` 的受遮蔽样本；这只是诊断和资格分流，不能恢复未知真实节点首正文时间。若要早于仲裁取得正文，需要 adapter 的单 reader、有界预读/事件解析，再把缓存的原字节交还原消费路径；这是新传输行为，必须独立验证内存上限、取消、Close、失败回退、重复结束、无第二次 Do，不能以装一个 `visible()` 回调冒充完成。

可复制的下一步提示：在新的私有路由源码中先实现/评审 origin-first-content 观测合同与样本时间分离，不提前调用 OnRequestEnd，不改 M7 权重；受 lookup-held 遮蔽的样本明确标记，不用事后时间减法猜出节点 TTFT。若需要预读，先给出单 reader 和有界字节所有权方案，再按唯一窗口队列跑 R0 对照、身份互换、饱和、HIT 取消和失败回退回归。该建议不授权启动新压测，也不改变本线取消计量优先级。
