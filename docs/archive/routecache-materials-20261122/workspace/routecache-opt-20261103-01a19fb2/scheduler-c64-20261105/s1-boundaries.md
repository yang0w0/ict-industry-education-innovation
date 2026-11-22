# S1 边界复核：性能风险不混入新候选

本次仅通过外部 Go overlay 注入 `s1_boundary_external_test.go`，没有修改封存的四个源码/契约文件或网关二进制。开始前核对调度所有者已 closed、最近两个首臂均有 PHASE_CLOSED，未发现本诊断或 AIPerf 的活动网关/Mock/Python/Go 进程。没有启动 HTTP 服务或发压。

## 真实并发生命周期

`TestS1BoundaryConcurrentLifecycle` 同时放行 32 个 goroutine，每个执行 32 次选点。1024 次请求路径中，683 次执行 `Pick -> OnRequestStart -> BeginWork -> StartDecode -> Commit -> Advance -> 正常结束/取消 -> FinishWork`，341 次在 Commit 前取消租约。显式穿插 `Gosched` 以及幂等 Commit/Cancel/Finish；硬并发上限为每节点 8。

普通测试通过：未观察到真实在途超限，最后预留、真实在途、Token 工作量、活跃 decode 全部归零。这比原来顺序 reserve 测试覆盖更多交接重叠，但仍不是实际 HTTP/SSE 取消验证，也不证明动态选路稳定性。

## 已复现的三项性能边界

测试为隔离机制，使用已有 fixture 的 concurrency=0.25、TTFT=0.2、TPOT=0.2 三项权重，权重和 0.65，tie=0，探索与迟滞为 0。它们不改运行候选配置，不代表冻结 C64 实验的概率或实际延迟数值。

| 边界 | 测试构造与实际选择 | 判断 |
|---|---|---|
| 低负载放大 | 快节点历史 TTFT/TPOT=120/8ms、在途 1；慢节点 240/16ms、在途 0。共同分母=1，快节点归一化并发=1，成本 0.446154；慢节点成本 0.123077，被选中。 | 相对负载不等于容量或拥塞。选中节点的已观测 TTFT 高 120ms、TPOT 高 8ms；没有真实后端执行，实际端到端代价未知。可能在低负载放弃仍有空余能力的快节点。 |
| 过滤前分母被不可选节点稀释 | 两个合法节点在途 8/0，本应选空闲节点。另加一个已熔断且仍有 1000 在途的节点后，共同分母=1000；该节点被正确过滤，但两个合法节点的成本变成 0.064615/0.123077，选择反转。 | 高占用不可选节点会改变其余节点的负载尺度。未绕过健康/熔断过滤，是性能风险；需要另候选处理，不能混入 S1。 |
| 快照分母与实时分子错位 | Pick 捕获两节点在途均 1 的快照后，在估算器位置暂停；并发增加实际在途至 11/3 再继续。两节点分母仍为 1，归一化值都截顶到 1，成本同为 0.446154。 | 实时分子虽然能看见新增工作，截顶却让其差异消失；原子容量复查仍执行。影响短时间内的排序精度，不足以证明一定发生超卖。 |

以上结果没有触发已测生命周期安全失败，归类为明确的性能风险及适用范围限制。S1 保持原二进制和原控制变量试验，是否保留仍由预注册主指标、退化限值和独立复验决定；不能用这些单测代替压测，也不能因它们通过就宣布稳定。

## 验证记录

- `go test -overlay s1-boundary-overlay.json ./internal/routing -run '^TestS1Boundary' -v -count=1`：4 项通过，详见 `s1-boundary-tests.log`。
- 尝试 `CGO_ENABLED=1 CC=gcc GOMAXPROCS=4 go test -race -overlay ... -run '^TestS1Boundary' -v -count=3`：测试进程在加载阶段退出，`exit status 0xc0000139`，耗时 0.011s，没有执行测试。该环境的 race 验证不可用，不能标记通过，详见 `s1-boundary-race.log`。
- 编译、普通测试与 race 尝试均已退出；之后不在压测期间运行测试或微基准。
- 封存身份复核见 `s1-boundary-identity-verification.json`。
