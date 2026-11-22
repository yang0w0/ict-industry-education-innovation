# M7 DG22 发压前失败记录

这些失败发生于源码/测试准备阶段，没有启动服务或发送业务请求。原始输出保留在本chat的工具转录；下列为转录摘要，**不是伪装成原始stdout/stderr的补造日志**。

1. 首次定向测试编译失败：测试把 `FinishWork` 按 `(instanceID, work, lane)` 调用；实际契约为 `(work, instanceID, OutputClass)`。修复两处测试调用，生产生命周期未作妥协。
2. 新增panic交接检查时一次编辑多出右大括号，gofmt报 `decode_guard.go:253:2 expected declaration, found s` 及 `:345:2 expected declaration, found 'for'`。立即修复语法后重新编译；无服务启动。
3. 首次可运行9项定向测试中4项通过、5项失败（含父/子测试计数）：训练fixture把第一条fit后立刻送cal，但冻结门要求同cell先有8条fit。把fixture顺序改为先完整fit，再cal；没有降低样本门或改业务判定。

修订后 `go test ./internal/routing -run '^TestDecodeGuard' -count=1` 9项通过，随后 `go test ./internal/routing -count=1` 456项通过。另一个已冻结离线guard脚本10项测试通过；它们不替代真实请求链路或race。race环境错误由root/M11单独保存，不记通过。
