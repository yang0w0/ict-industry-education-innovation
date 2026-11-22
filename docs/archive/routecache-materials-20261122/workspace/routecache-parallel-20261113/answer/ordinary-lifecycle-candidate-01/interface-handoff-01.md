# Ordinary lifecycle candidate：接口交接 01

状态：891 精确副本已建立，产品实现尚未落地；0 Go/test/build/fixture 执行。此文件区分真实基线与待定接口，不能用于签票或报告 PASS。

## 已存在且已核对

- `source/` 是 canonical891 ZIP `2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0` 的完整891文件副本，逐文件基线见 `BASELINE-891-MAP.json`。
- M11 入口 `source/internal/api/server.go`：HTTP handler 实际 adapter.Do（1355–1405），pipeStream（2387）；唯一 pooled buffered reader 创建/归还（2437–2438），当前循环同步 ReadBytes→Write（2993–3016），目前没有独立 pump。
- 当前 `releaseSchedulerSlot`（2520–2531）依次 guard.doneMark、finishRequest→OnRequestEnd、releaseWork→WorkTicket.Finish/容量通知；异常分支会早于外层 Close。这是本次要改的产品路径，不是已修状态。
- `inflightTicket.start/doneMark/release`（2253–2288）；start 实际增加并发，doneMark 只封账，release fallback 调 OnRequestEndCanceled。`releaseCurrentWork`（1265–1275）与 pipeStream 共用同一 WorkTicket。
- lease 在 Do 前 Commit/CommitRegistered（1344–1355）是预留移交；已经提交后 defer Cancel 不产生终态归还。M11 不改 M4/M7 实现。lookupJoin 是 request_execution.close 的真实 done 等待，由 logAccess 调用，与 pump 不同。
- M3 公开契约 `source/docs/interfaces/backend.md:109–124`：CloseWithReader 同步 drain 同 reader；但若先启动 CloseInBackground，后续 Close 不等待，且**无后台完成通知**。M11 生产代码未调用 CloseInBackground，但不能因此伪造独立 transportDone。

## 待定、尚未实现：对接轮廓

- 产品拟新增 `source/internal/api/ordinary_stream.go`，只在 `!streamCache.liveMode` 选择真实单读取 pump；live 原循环保持原实现。一个 pump 独占同一 buffered reader，向 handler 交付独立 line/已缓冲 separator，handler 不再 Peek/Read 该 reader。
- pump 的停止与取消分开：正常 DONE 停读取并由唯一 owner 同 reader drain；异常由非 drain abort 解除实际 Read，再移交同 reader 清理。队列采用无缓冲交接，只允许受控的一个在途片段，不新增可调容量默认值。
- 拟提供同包、按 request context 注入的 `ordinaryLifecycleHooks`；fixture 可观察真实 reader/pump/account ID、归还入口及 mutation 前后。`BeforePumpExit` 仅作为实际读取任务最外层退出前的可控门；join 必须等待真实任务退出，不能由 fixture 设置 done bool。最终字段/签名以后续 handoff 为准，不宜现在编码绑定。
- 实际资源完成能力仍缺口：需要 M3 提供可等待的同步/异步 cleanup owner 完成通知，以及不 drain、能打断阻塞 Read 的 abort 能力。Close API 返回不得代替该完成通知；不把任意 raw io.Closer 的返回推广成远端停止。

## 模块边界需协调者明确

适用 `source/AGENTS.md` 铁律4/5：能力不在对方契约时在对方接口登记需求，由对方实现；需要改别的模块要停手报告。当前任务的明确唯一产品作者是本线，但尚未明确授权越过 M11 修改 M3。请 lead 确认是否将**该隔离副本内的 M3 cleanup/abort 完成接口与必要实现**纳入本线唯一作者范围；不涉及 canonical891 或默认参数。确认前不读取/修改 M3 实现，不让 fixture 猜一个 Done 名字。

## Fixture 独占边界

路由组 fixture/runner 只写 `speculation/cancellation-observability-01/ordinary-lifecycle-fixtures-01`。它将来复制冻结产品到私有 stage，再 overlay `internal/api/ordinary_lifecycle_fixture_test.go`（同包 api）及自身 runner/config；不写本候选 `source/`，产品作者不另写测试。源冻结后提供完整 map/hash，fixture 最终文件名由负责人登记。

ORD02 必须真实到达：pump 交出业务片段→writerEntered HOLD→同一 pump 进入下一 ReadBlocked→writer 返回冻结错误→abort 解 Read→独立 transport cleanup HOLD→真实 pump exit HOLD。实际门、正账户与所有权需确认非空，spy 自己不得阻止提前归还；teardown 释放全部门、abort、join 全部真实任务。
