# 完整回放守卫 · 最小 Go 窗口申请（未获票、不得执行）

仅提交缓存与正确性组长 `01a1d4a5-9e7a-7651-a8ba-7e789db65f89`，由组长合并向总协调申请。本文不是授权票，不沿用旧票，不创建新对话。

## 输入绑定

- 工作目录：`workspace/routecache-parallel-20261113\answer\replay-guard-v12-01\source`。
- 冻结父包：888 文件，source.zip SHA256 `cee94168d49b1dbe9afa262c215d87419668d36e92fde8a52116f36513cbef51`。
- 当前候选：891 文件，source.zip SHA256 `9d41818daa77d334da04185ad2db5714c79f3b9471e5967c928a82aa3c4ee431`。
- 当前候选逐文件表 SHA256 `5e9797e80fc8ed56f7977dd28d9e1b2d7f7065a036caf34f57ec611c8f0d79c4`。
- 请求仅验证 `delivery/PATCH-MANIFEST.json` 中的 9 个文件。无产品默认值、键格式、外部缓存或冻结父包修改。

## 完整资源边界

- 请求一张独占短票，总墙钟上限 300 秒（含 Go 编译、定向测试和收尾）；单次串行执行，不并发其他工作。
- CPU 上限 2 核（GOMAXPROCS=2，构建 -p=1、测试 -parallel=1）；该执行树峰值 RSS 上限 1536 MiB。
- 新组磁盘增量上限 1536 MiB，日志上限 16 MiB；缓存、临时文件和日志只放本候选 `window-01` 下。
- 明确请求 Go compiler/asm/link/test 子进程和 gofmt；普通测试，CGO_ENABLED=0，无 race、vet、gateway/mock 二进制构建或启动。
- 仅允许测试 fixture 的临时 `127.0.0.1:0` HTTP listener/client；由测试创建并关闭。无持久服务，无 Redis、Qdrant、BGE、外网、真实模型、负载或压力运行。
- 不重复旧 v7 followup、integer24、公开留出或既有 E2E。新用例是公开开发回归，不能提升为独立留出或真实性能验收。

## 冻结工具链

范围限制：按 `网关优化审查-最终888.md`，本票只验证 03 完整回放守卫。25（Reset 前精确请求的晚写回）和 26（现有精确键裁剪有效空白）仅列后续排期，不扩写产品或新增用例；模型版本检查不能宣称解决 Reset 代际，现有 KeyInput 绑定不能宣称解决空白保真。04 公开开发漏斗由组长统一收口。

Go 根：`local-input/contact@example.invalid-amd64`。

- `bin/go.exe` SHA256 `8328d44e29aafb5779e4424c639fa18cbd0a437cf71faa0b0f1ccc7b2c6fb98c`。
- `bin/gofmt.exe` SHA256 `95368e4aafefa20f962a345ab02f53ffc035ed69349612abbf385b52f4fb25c5`。
- 环境：GOTOOLCHAIN=local、GOENV=off、GOWORK=off、CGO_ENABLED=0、GOMAXPROCS=2、GOPROXY=off、GOSUMDB=off、GOFLAGS=-mod=readonly。
- GOCACHE、GOTMPDIR、TMP、TEMP 指向新组目录；现有模块缓存仅作读取。缺依赖直接失败，不联网、不下载、不换工具链。

## 获签后唯一执行序列

1. 核对协调票身份、范围、租约、资源账本和工具链/候选 SHA；记录父进程创建身份、全树监控、磁盘基线与硬截止。票不匹配或预算不足即不启动。
2. gofmt 仅规范以下 7 个 Go 文件：M8 orchestrator.go、complete_replay.go、complete_replay_test.go；M11 server.go、semantic_overlap.go、answer_guard_closure_test.go、complete_replay_test.go。若有格式变化，先用 `prepare_delivery.py` 重封、登记规范化前后 SHA，再编译；出现非格式变化立即停止。基线与其他 882 文件不可动。
3. 只运行下面两条 test，各一遍；完整 stdout/stderr/JSON、退出码、实际选择的顶层和叶用例数保留。新用例计划 9 个顶层、52 个叶用例，实际分母以 Go JSON 为准。

```powershell
& $Go test -json -count=1 -p=1 -parallel=1 -vet=off -timeout=90s ./internal/cache -run '^(TestCompleteReplay.*|TestSemanticAnswerGuardExactReadAndVersionFence|TestVersionFence.*|TestRetiredModelRejectsLookupAndStore|TestJoinHandleCompleteFailAreMutuallyExclusive|TestJoinWaiter.*|TestJoinLiveUsesOneGenerationAndCommitRecheck|TestConcurrentJoinDuringCommitNeverCreatesSecondLeader|TestLiveSubscriberLimitFallsBackToCompleteReplayAndIsObservable|TestCompleteUncacheableFinishesLiveSubscribersWithoutStoring|TestLeaderDisconnectDoesNotCancelWaiterGeneration)$'
& $Go test -json -count=1 -p=1 -parallel=1 -vet=off -timeout=120s ./internal/api -run '^(TestCompleteReplay.*|TestAnswerClosure.*)$'
```

`$Go` 仅绑定上述已核 SHA 的绝对 go.exe；这段是待批准命令模板，当前未执行。

4. 任一失败、超时、超限或异常外联即停止剩余步骤；保留原始失败，不自动重跑、不换题、不扩大范围。格式或测试后的实际源码 map 再次封存；停止且确认本树进程/监听已退出，记录峰值、实际用量、退出身份与真实归还。
5. 只报直属组长；未获进一步授权不合并、不替换冻结二进制。全包 Go/vet、race 和集成验收由组长/总协调另定，普通定向通过不冒充这些结论。

## 复制给组长的执行提示词

请审核本候选的 9 文件补丁与静态回环证据，并合并申请 WINDOW-REQUEST-01 所列唯一 300 秒 Go 窗口。只有总协调签发匹配候选/资源/loopback 范围的新票后才执行其中序列；保留规范化后新 SHA、全部定向 Go JSON、失败与资源峰值，完成真实归还后仅报缓存与正确性组长。未获票维持离线候选，不重跑旧开发探针或留出，不修改冻结 888 或任何外部缓存。
