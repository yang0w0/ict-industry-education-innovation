# Ordinary lifecycle：真实 before-read 门，接口交接 03

状态：已实现源码，WORKING_NOT_FROZEN / NOT_COMPILED / NOT_RUN。在02的 M3 API、事件/资源ID、fixture独占边界、六个旧测试名单之外，本版新增一个明确的产品任务内测试门，修正02对严格调度顺序的不足。之前无缓冲交接只能证明联合持有状态可达，**不能单凭交接证明 writerEntered 严格先于下一 Read.enter**。

实际签名（`source/internal/api/ordinary_stream.go`）：

```go
type ordinaryLifecycleHooks struct {
    Event          func(ordinaryLifecycleEvent) // 非阻塞观察，绝不是门
    BeforeRead     func(*ordinarySSEPump, uint64)
    BeforePumpExit func(*ordinarySSEPump)
}
```

`BeforeRead(p, readSeq)` 由**真实 p.run goroutine**在每次主循环 `p.reader.ReadBytes('\n')` 的紧前方调用。`p`、`p.reader`、`p.resp` 是实际资源ID；readSeq 从1递增，表示主循环 ReadBytes 调用，不是底层 Read 次数、不是 M4 attempt_seq。消费已有完整缓冲 separator 的非阻塞 ReadBytes 不另编号。回调后产品再次检查 stop，取消后不强行进入新 Read。

ORD02 可用真实顺序：fixture 让首个实际读取只交出目标可写片段/已缓冲 separator；下一 BeforeRead 在真实 pump 内等待 writerEntered（或 p.stop/fixture teardown）。handler 确认进入实际 body Write 并 HOLD 后，门才返回，然后由**同一个 pump**调用下一 ReadBytes；fixture底层 reader 在实际 Read.enter 时立即记录并进入 readBlocked，再释放 writer 返回冻结的 n/err。门前必须确认本次 buffered reader 无足够数据会绕过底层 Read；如果没有真正进入底层阻塞 Read，则本次 fixture INVALID，不得晚记 enter 或另起 wrapper reader伪造顺序。

fixture按冻结 payload确定所需readSeq，不把“下一次必是2”写成通用假设。BeforeRead 与 BeforePumpExit 是两种明确允许的有意 HOLD；Event 一律非阻塞。门只为受控测试安排调度，nil hook 的生产路径没有 writerEntered→下一 Read 的先后承诺。两个门及所有 fake transport/writer/read 门都必须由 teardown 解除，BeforeRead 应响应 p.stop；只观察 p.done/p.watcherDone，不由fixture关闭。

M3接口保持02：Response.Abort/CleanupDone，异步fake体 StreamCleanupNotifier.StreamCleanupDone。真实依赖仍为：停转发读→M3独占同 reader cleanup→实际CleanupDone→BeforePumpExit→真实p.done→handler join watcher→actual reader return→各终态账户归还。M3不等待pump，不自等。

fixture已登记私有 stage overlay 文件：`internal/api/ordinary_lifecycle_fixture_support_test.go` 与 `internal/api/ordinary_lifecycle_fixture_test.go`。只写 fixture 私有stage，绝不写公共产品source；产品本线不另写测试。配套JSON提供本时点5个产品文件SHA；最终冻结图仍需另绑。
