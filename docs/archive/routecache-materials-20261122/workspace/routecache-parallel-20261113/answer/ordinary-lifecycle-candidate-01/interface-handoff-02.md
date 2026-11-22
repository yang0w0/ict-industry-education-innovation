# Ordinary lifecycle candidate：已实现接口交接 02

状态：WORKING_SOURCE_NOT_FROZEN / NOT_COMPILED / NOT_RUN。此版替代 handoff01 的“接口尚拟定”和模块范围缺口；不能据此签票或宣布 fixture ready。

## 已授权、已实现的边界

本线在隔离 `source/` 同时担任必要 M3 能力提供者和 M11 调用者，产品文件仍只有本线写；AGENTS 原件不改。M3 仅 `internal/backend/adapter.go` 与 `docs/interfaces/backend.md`；M11 仅 `internal/api/server.go`、新增 `internal/api/ordinary_stream.go` 与 `docs/interfaces/api.md`。M4/M7/M0、live、891 公共源及资格线不改。所有测试保持基线字节，产品作者不写新测试。

## M3：实际完成与 abort

已实现签名（`source/internal/backend/adapter.go`）：

```go
func (r *Response) Abort()
func (r *Response) CleanupDone() <-chan struct{}
type StreamCleanupNotifier interface { StreamCleanupDone() <-chan struct{} }
```

- `CleanupDone` 由真实 drain owner 最外层 defer 关闭，晚于 body 有效 Close、已触发 timer callback 的结束及 lifecycle 清理；不因 Close API 返回或 closeOnce 取得而发。支持 nil Response、nil Stream 和手工 Response 字面量的惰性初始化。首次使用后不得复制 Response 或替换 Stream。
- `Abort` 非 drain，和 drain/timer 共用 Response 级 `bodyCloseOnce`；不自行标记整体 cleanup 完成。timer.Stop 为 false 时 drain 等 `timerDone`，防止漏掉已在跑的 callback。
- **fixture fake transport 若 Close 异步返回，须实现 `StreamCleanupNotifier`**。M3 唯一 body-close owner 在 raw Close 返回后仍等待其真实资源 owner 的 `StreamCleanupDone`。该 channel 必须非 nil、独立于 API call/return，由实际 fake cleanup worker 结束并释放自有资源后关闭。这样 fake 可让 Close API 早返回、cleanup 真实 HOLD；不能仅增加一个名为 Done 的测试 bool。
- 普通 net/http body 沿同步 Close 契约；本能力只证明本地 M3 所有 cleanup 工作结束，不声称远端停止或内部 transport 全局 goroutine SLA。
- 原 Close/CloseWithReader 同步含义保留；若 CloseInBackground 先取得 once，随后 Close 仍不等待。现在由调用方显式等 CleanupDone。默认60s/实际 adapter headerTimeout、pre 1MiB + 底层1MiB 及全部池/超时配置未改。

## M11：真实入口、ID 与门

入口仍为 `api.New(...).EnableScheduler(...); Handler().ServeHTTP(...)` 或已存在同包 handler，不更换实际 adapter.Do。完整两例应经过真实 handler/adapter 入口；直接测 pump 不足以覆盖真实 Do/账户登记。

普通源 SSE 在 `pipeStream` 创建 `ordinarySSEPump`；唯一 reader 指针 `p.reader`，Response ID `p.resp`，pump ID `p`。handler 不再访问普通路径 reader 的 Read/Peek/Buffered；pump 独占读取并将独立 line、已缓冲 separator 和 ready 快照通过**无缓冲** `p.parts` 交付。正常 DONE 停在协议终态等待 handler 的停止选择，不提前读 HTTP tail。

同包 fixture 注入：

```go
ctx = context.WithValue(ctx, ordinaryLifecycleHooksKey{}, &ordinaryLifecycleHooks{
    Event: func(e ordinaryLifecycleEvent) { /* 非阻塞、独立状态快照 */ },
    BeforePumpExit: func(p *ordinarySSEPump) { /* 实际退出前唯一 HOLD */ },
})
```

`ordinaryLifecycleEvent` 字段为 `Kind string`、`Pump *ordinarySSEPump`、`Reader *bufio.Reader`、`Response *backend.Response`、`Instance *registry.Instance`、`Work *registry.WorkTicket`、`Guard *inflightTicket`、`Lease *routing.Lease`。未适用字段为 nil，不得伪造非空覆盖。

| 已实现事件/挂点 | 真实含义与独立 oracle |
|---|---|
| `lease_transfer_enter` / `dispatch_registered` | Do 前真实 lease 预留移交前/后，后者已调用 guard.start→OnRequestStart、BeginWork 和 Commit。检查 Instance/Work/Lease 的实际公开状态，不把移交当终态归还。此处尚未有 pump，指针为 nil。 |
| `pump_started` | 真实读取 goroutine 已进入；底层 Read enter/block/return 由 fixture transport 自身观察。 |
| `abort_call` / `abort_api_return` | 真实 M3.Abort 调用及返回；不是 cleanup 或 join 替身。 |
| `cleanup_call` / `cleanup_api_return` / `cleanup_joined` | pump 已结束转发读取，真实 M3.CloseInBackground 调用/返回，随后等待真正 Response.CleanupDone。fixture 另盯 raw Close/真实 StreamCleanupDone，不能只信这些事件。 |
| `BeforePumpExit(p)` | 实际 pump 在 cleanup 完成后、最外层 done defer 之前 HOLD。`p.done` 是真实最外层退出通知；`p.watcherDone` 是请求取消 watcher 退出通知。fixture 只观察，绝不 close 这些产品 channel。 |
| `pump_joined` | handler 已收到真实 p.done；随后仍 join watcher，再到池归还。 |
| `reader_return_enter` / `reader_returned` | 紧贴 actual backend.ReleaseSSEReader；入口立即检查两个屏障，不能由 Event 自行阻塞阻止早归还。 |
| `guard_mark_enter/returned` | actual guard.doneMark 的前后；只封账不代表实例减计数。 |
| `inflight_end_enter/returned` | actual finishRequest→OnRequestEnd 的前后，用真实 Instance.Snapshot().Signals.Concurrency 的正值和减值校核。 |
| `work_finish_enter/returned` | actual releaseCurrentWork→releaseWork→WorkTicket.Finish/FinishWork 的前后，校核真实 Work.Outstanding/Instance tokens 与适用容量通知。进度 Advance 不能冒充终态 Finish。 |

回收依赖：

```text
writer error / request cancel -> stop + M3.Abort -> blocking Read returns
normal DONE -> stop (no abort)
             -> forwarding reader stops
             -> M3.CloseInBackground(same reader) -> actual drain/body close/timer join
             -> Response.CleanupDone
             -> BeforePumpExit HOLD -> actual p.done
handler      -> wait CleanupDone + p.done + watcherDone
             -> actual ReleaseSSEReader
             -> guard mark + actual OnRequestEnd + actual WorkTicket.Finish/capacity notice
             -> logAccess -> independent lookupJoin if a worker exists
```

M3 不等 pump，pump 不归还 reader、不释放账户，也不等待自身 join。cleanup→pump exit 是产品真实因果依赖，不是 fixture 代排。在 cleanup HOLD 时 Close API 可已返回、pump 未退出；在 exit HOLD 时 cleanup 已完成但 pump 未退出；所有终态归还都必须为零。不要要求不可能的“pump 已退出而 cleanup 未完成”作为本候选必测状态。

ORD02：pump 先交出一个片段，writer 在 writerEntered 暂停；同一 pump 在下一真实底层 ReadBlocked；之后 writer 返回冻结 n/err。fake 必须通过 Close 唤醒此 Read，并单独 HOLD cleanup 资源退出。stop 会唤醒 rendezvous，不增加第二 reader。`n<len,err=nil` 的非法 writer 行为暂仍沿891语义，此候选没有修改短写判定，需独立 byte spy 揭示覆盖边界。

lookup：基线 `server.go` 只有启用语义 overlap 才创建 requestExecution/lookup worker。两例若不 EnableCache，按公开 API 缓存整体跳过，lookupJoin 源证 N/A；不要关闭一个假 lookupDone 充覆盖。若装配语义路径，应另外绑定真实 requestExecution.done/close，不能拿它代 pump。

## Fixture 写边界与仍待提供

唯一 fixture 写根仍为 `speculation/cancellation-observability-01/ordinary-lifecycle-fixtures-01`。只在其私有 stage overlay 同包 `internal/api/ordinary_lifecycle_fixture_test.go`，不写产品公共 source。当前产品还未最终冻结；此版签名可开始对接，最终 fixture 必须对最终 source-map/SHA。

待 fixture 提供：原始 payload/expected wire bytes/hash/status/terminal、正的真实账户和 lease 适用表、全部独立门的 entered/held 证据、writer 实际接受 p[:n] 的 spy、解除所有门/abort/join 所有真实任务的 teardown、实际 config/headerTimeout 快照、runner SHA/命令；watchdog 只判 fixture 失败，不是 SLA。没有 fixture/签票就没有执行资格。

## 六个既有无 HTTP 测试：保留原字节、仅供申请

| 文件与根项 | 此候选应保留的兼容含义 |
|---|---|
| `internal/backend/cleanup_test.go` TestResponseCleanupClosesNormalEOFOnlyOnce | 正常 EOF cleanup 有效 body Close 一次 |
| 同文件 TestResponseBackgroundReaderDrainHasCleanupDeadline | BG 同 reader drain 受既有 deadline 约束，timer 解除 Read |
| 同文件 TestResponseCloseWithReaderNilUsesCloseSemantics | nil pre 沿 Close 路径 |
| `internal/backend/reuse_test.go` TestResponseCloseDrainsRemainingBody | 原有剩余字节 drain |
| 同文件 TestResponseCloseIsSafeOnNil | nil Response/Stream 安全 |
| `internal/backend/transport_test.go` TestCloseInBackgroundDoesNotWaitForTrailer | BG 及其后的 Close 均保持原非等待含义；新能力单独等待 |

以上仅静态定位，全部 NOT_RUN。未来 exactregex 见配套 JSON；不纳入会起 httptest 的两个 HTTPAdapter 清理/复用例。六项加 ORD 两例也不替代跨模块完整 build/test/structure、竞态、真实网络或正式资格验证。
