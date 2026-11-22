# A-M13 完成解码时序候选

日期：2026-11-14。范围：私有 M13 shared-gpu 及对应接口文档；未提交、推送或修改生产源码。契约：团队 CONTRACT-01 与 CONTRACT-02-TIMING。状态：离线实现已交付，动态正确性与性能 UNKNOWN。

当前 shared-gpu 原响应只有 usage/mock_simulation，没有完成时序 wire。候选使用显式 `-diagnostic-timings`（默认 false），复用既有 `decodeStarted`、`finished` 和 `generated`。开始点在首次 decode iteration 的 Wait 前；结束点在最后实际 step 完成后。同一后端 Clock 的墙钟窗口包含首步及开始后的共卡轮转/抢占重算等待，排除此前 queue/prefill，不使用客户端 TPOT、日志回读或画像常数。

只有 terminal、无错误、正工作量且 generated 等于请求输出数、有效正时间窗口才输出既有五字段 `mock_decode_v1`；单位为 `mock_output_work_unit`，分母 N 与同一响应 usage 相同。普通 JSON 加在顶层，SSE 加在原最终 usage 帧，仍保留原 stop 和 DONE 框架。取消、错误、不完整与无效窗口不补造样本。最后一步的 commit 与 Cancel 以既有互斥锁线性化；先 commit 的本地成功结果不可变，但 HTTP 观察到取消仍不添加诊断。M11 必须继续独立验证完整 origin SSE、usage/count、DONE 和取消状态，后端完成标志不能代替成功传输。

仅在开启时提取一次短锁标量快照，解锁后检查和编码；锁内不做 JSON、HTTP、通道等待。关闭路径无新 Clock.Now 或诊断锁。engine.go 除启动前冻结的 bool 字段外与前镜像逐字一致，调度/等待/容量/计数实现未改。新分支及开启时的快照、检查和编码成本均未测量，需要独立资格验证。

`CHANGES.json` 记录七个源码/文档文件前后 SHA256（新文件 before 为 null）及补丁 SHA。`preimage/` 保留原文件，`delivery.patch` 可由协调者审查与应用。`prepare-delivery.py` 只做普通文件级校验和导出；`offline-check.json` 不是 Go 编译/测试回执。补丁已通过对 preimage 的 `git apply --check`，没有应用或变动前镜像。

八个 `TestDiagnostic*` 草案覆盖：关闭开关的 JSON/SSE 字节金样（仅归一原 created 时间）、成功 N=1/128 与最终 usage 放置、同钟首步/共卡等待、取消与最终 commit 的两种次序、取消/错误/不完整和缺失非正边界、已提交最终 step 后取消或 HTTP 写失败、真实引擎错误响应、并发快照发布。草案均未运行，不能据此给出兼容性或 race PASS。

最窄待执行检查（仅在协调者下发有效归属工单后，从 source 根目录执行）：

```powershell
gofmt -d services/mock-backend/shared-gpu/diagnostic.go services/mock-backend/shared-gpu/diagnostic_test.go
go test ./services/mock-backend/shared-gpu -run '^TestDiagnostic' -count=1
go test -race ./services/mock-backend/shared-gpu -run '^TestDiagnostic(SnapshotConcurrentPublication|CancelFinalStepLinearization|HTTPIncompleteDeliveryHasNoCompletion)$' -count=1
```

其后是否运行既有 M13 回归、独立关闭字节对照与开启开销资格，由协调者另发工单。当前不启动服务、不发 HTTP、不占用原 R07 测试窗；真实 GPU 与性能收益均 NOT_RUN，其他模块及 general-N 方案不阻塞此补丁审查。
