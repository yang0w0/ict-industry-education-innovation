# candidate11 M14 capacity failure（只读）

观察：`round-004/module-regression-v11.log` 保留 cache/API PASS、loadgen FAIL；唯一报告失败为 `TestAcceptanceShards300BoundActualHTTPIntervals`，重建 active=-1。日志未留每条 row，故不能确认本次具体是哪条零长或逆序区间。

归属：`tools/loadgen/acceptance_capacity_test.go` 与 HEAD 原字节相同，2534B，SHA256 `fbb07f34148391e0b17daf8fe9732a73a7bb52e5d8784e1909945031d34278bc`。该文件未被 TPOT patch 修改。TPOT observer 不写 HTTPStartedAt/TerminalAt；此处默认 token profile 关闭。

确定性缺陷：测试 :66 为每行添加 start(+1)/end(-1)，:70–71 同刻 end 先于 start，:76–79 每个边界都检查 active>=0。单个合法半开 `[t,t)` 因此先得 -1 再回0；这是测试重建算法的错误，不是 HTTP 并发为负。`main.go:2490–2492` 记录 ready.UTC；`trace.go:962–963` 在请求返回后调用 terminal；`control.go:261–264` 记录 time.Now().UTC，明确去掉单调信息；观测时刻相等不能自动判坏，也不能伪造 +1ns。

最小修法（尚未实施）：保留全部601行及其边界/身份断言；明确拒绝 `end.Before(start)`；按同一时间戳归组，累加该组全部 delta 后再检查 active 在0..300，最终必须0。`[t,t)` 净变化0，相接 `[a,b)`/`[b,c)` 同刻换接；同时保留真实重叠超限和逆序拒绝。补确定性的零长、相接、重叠越限、逆序回归，不通过重跑挑绿。

判断：已有确定性 testhelper 缺陷；尚无生产时标错误证据。此失败不能证明300并发超限，也不能宣称 tools 已全绿。修复须经 root 批准，并产生 candidate12 新源码/构建身份，candidate11失败日志继续保留。本审计未改源、未重跑、未启动 native。
