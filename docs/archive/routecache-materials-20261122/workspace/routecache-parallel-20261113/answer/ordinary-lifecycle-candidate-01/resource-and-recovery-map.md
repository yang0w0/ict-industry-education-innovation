# 普通 SSE 候选：资源与回收路径

范围：隔离 M3/M11 实现，源检查结论，NOT_COMPILED / NOT_RUN。源码挂点、字节SHA和与891的对应见 `RESOURCE-AND-RECOVERY-MAP.json`、`SOURCE-MAP.json`、`SOURCE-DELTA.json`。

| 资源/账户 | 建立、ID与实际动作 | 回收与独立证据 |
|---|---|---|
| Response/transport body | 实际 adapter.Do 返回同一 Response；Stream 为唯一源 body | Abort/drain/timer 共享 Response.bodyCloseOnce；异步 Close body 用 StreamCleanupNotifier 真实退出通知。Response.CleanupDone 晚于 drain、body、timer callback、lifecycle 清理，不等于 Close API 返回。 |
| pooled buffered reader | pipeStream 普通分支创建；ID=p.reader；所有转发 Read/Peek 仅 p.run | 停读后唯一 M3 drainer 取得同 reader；handler 等 cleanup/pump/watcher 后 actual ReleaseSSEReader。两个创建点按 ordinary/live 分支互斥，未新增第二 reader。 |
| forwarding pump | 一个 p.run；unbuffered parts，无 buffered queue；每个 ReadBytes 返回独立 slice | p.stop 唤醒 rendezvous/终态等待，Abort 解 Read；pump等真实 cleanup，再经过 BeforePumpExit，最外层 defer close(p.done)。不调用自己的 close/join。 |
| cancel watcher | 一个 request-context watcher；ID=p.watcherDone | stop 或 ctx取消退出；已 MarkComplete 后保留正常 HTTP tail 清理，不以客户端结束读取中断。handler 在池归还前 join watcher；任意 writer 不支持中断时仍无全局退出时限。 |
| inflightTicket/真实并发 | guard.start→Instance.OnRequestStart；Instance/guard 指针ID；dispatch_registered 后需真实 Concurrency>0 | releaseSchedulerSlot 先等普通 close，再 guard.doneMark 与 finishRequest→实际 OnRequestEnd。doneMark 只防重复封账，非 decrement。panic fallback 的 guard.release 在 pipeStream cleanup defer 之后由外层执行。 |
| WorkTicket | 同一次登记 BeginWork，Work指针及正 outstanding；Advance 是进度扣减 | 普通 close 后共享 releaseCurrentWork→releaseWork→M4.Finish/M7.FinishWork，外层变量置nil以避免再次有效结算。实际tokens/Outstanding/ActiveDecode与容量通知分别观察。 |
| M7 capacity notification | 调用现有 Scheduler.FinishWork；不修改 M7 | 依公开契约 Finish 后再发布释放通知；fixture若要动态断言，绑定实际 QueueStats.ReleaseEvents/适用队列行为。work_finish_returned 不是队列实际收到的替代证据；无队列需源证N/A。 |
| lease/reservation | M7 selection产生lease；Do前 Commit/CommitRegistered 将预留移交给已登记 in-flight/work | 已提交lease的defer Cancel为no-op，不虚构终态第二次release。若fixture产生未提交lease，必须逐个列真实held状态/回收路径，不能用nil/零值表示已覆盖。M4/M7源码不变。 |
| semantic lookup | 只有装配并启用语义overlap时才创建requestExecution worker | 原requestExecution.close等待其done；logAccess调用，与pump独立。两例若不EnableCache，则按公开接口缓存整体跳过，源证lookup N/A。 |

```mermaid
flowchart TD
  H[handler: DONE或错误] --> S[stop通知]
  H -->|错误/取消| A[M3 Abort: 非drain共用body close]
  S --> P[唯一pump停止转发读取]
  A -->|解除Read| P
  P --> B[M3 CloseInBackground: 同reader唯一drain]
  B --> C[body真实完成 + timer callback join + lifecycle]
  C --> D[Response.CleanupDone]
  D --> G[BeforePumpExit实际门]
  G --> J[真实pump退出 p.done]
  D --> W[handler等待]
  J --> W
  W --> K[watcher join]
  K --> R[actual ReleaseSSEReader]
  R --> L[guard封账 + 真实并发/WorkTicket终态归还]
  L --> Q[原logAccess与独立lookupJoin]
```

M3不等pump，pump不执行账户归还或等待自身join。BeforeRead只位于真实pump的下一主循环读取之前，可响应p.stop；Event不阻塞。真实cleanup→pump退出的因果关系允许两个HOLD窗口：cleanup仍持有，以及cleanup完成但pump退出门仍持有；不要求本候选不可能的反向窗口。

fixture的StreamCleanupDone不得依赖Response.CleanupDone、pumpJoin或账户归还，否则产生自等。Stream自身Close必须解除Read；同步标准body仅保证本地关闭，自定义异步body须提供真实资源通知，不声明远端停止或连接复用。Body.Close错误仍沿原void清理API处理，完成通知不代表交付成功或新训练资格。

控制正常DONE或读错误后的既有线端字节、终态分支与缓存逻辑；本修复没有在写失败/取消分支追加DONE，没有新增派发，也没有将截断响应晋升为整答。891原本缺DONE EOF/读错误分支的既有协议终态保留，仍不能作为源完整性的证明。

失败teardown由fixture负责解除所有BeforeRead/BeforePumpExit/transport/read/writer门，Abort，join真实cleanup/pump/watcher和fixture任务，再核池和适用账户。门未到达、账户不为正、writer未接受的字节被计入、无实际Raw Read阻塞或任一任务无法回收均为fixture无效/失败，不能PASS。所有全局内存、任意Write/Join/cleanup、远端停止时限仍UNKNOWN。
