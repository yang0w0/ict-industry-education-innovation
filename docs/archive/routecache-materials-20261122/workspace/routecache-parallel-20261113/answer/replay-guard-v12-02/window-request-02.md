# 完整回放守卫 · 最小 Go 窗口申请（未获票、不得执行）

仅提交缓存与正确性组长 `01a1d4a5-9e7a-7651-a8ba-7e789db65f89`，由组长合并向总协调申请。本文不是授权票，不沿用旧票，不创建新对话。

## 旧票结果与新候选边界

01 已归还：缓存 19 顶层/53 叶，46 叶通过、7 叶失败、0 skip；API 未执行。旧首失败、完整 JSON、原 NEEDS_CLEANUP 与后验清理校正全部保留。零 StoredAt 导致默认 TTL 过期的源码演绎见 CAUSE-01.json；运行因果对照仍待本新票，不冒称已实测确认。

02 相对 01 只修改 internal/cache/complete_replay_test.go：现有时间字段有效化、Set 后 Get 命中、坏旧答案触达 replayRejected 断言、独立零时间过期对照。产品/TTL/guard/其他890文件不变。本申请是新 run_id answer-replay-guard-v12-02；绝不重用 01 票。

## 输入绑定

- 工作目录：`workspace/routecache-parallel-20261113\answer\replay-guard-v12-02\source`。
- 冻结父包：888 文件，source.zip SHA256 `cee94168d49b1dbe9afa262c215d87419668d36e92fde8a52116f36513cbef51`。
- 当前候选：891 文件，source.zip SHA256 `2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0`。
- 当前候选逐文件表 SHA256 `22b43cc257cc39c14a9785208b31b004f1df2e03e2ab2f6a5cab4bde2a222528`。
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
3. 只运行下面两条 test，各一遍；完整 stdout/stderr/JSON、退出码、实际选择的顶层和叶用例数保留。新用例计划 10 个顶层、54 个叶用例，实际分母以 Go JSON 为准。

```powershell
& $Go test -json -count=1 -p=1 -parallel=1 -vet=off -timeout=90s ./internal/cache -run '^(TestCompleteReplay.*|TestSemanticAnswerGuardExactReadAndVersionFence|TestVersionFence.*|TestRetiredModelRejectsLookupAndStore|TestJoinHandleCompleteFailAreMutuallyExclusive|TestJoinWaiter.*|TestJoinLiveUsesOneGenerationAndCommitRecheck|TestConcurrentJoinDuringCommitNeverCreatesSecondLeader|TestLiveSubscriberLimitFallsBackToCompleteReplayAndIsObservable|TestCompleteUncacheableFinishesLiveSubscribersWithoutStoring|TestLeaderDisconnectDoesNotCancelWaiterGeneration)$'
& $Go test -json -count=1 -p=1 -parallel=1 -vet=off -timeout=120s ./internal/api -run '^(TestCompleteReplay.*|TestAnswerClosure.*)$'
```

`$Go` 仅绑定上述已核 SHA 的绝对 go.exe；这段是待批准命令模板，当前未执行。

4. 任一失败、超时、超限或异常外联即停止剩余步骤；保留原始失败，不自动重跑、不换题、不扩大范围。格式或测试后的实际源码 map 再次封存；停止且确认本树进程/监听已退出，记录峰值、实际用量、退出身份与真实归还。
5. 只报直属组长；未获进一步授权不合并、不替换冻结二进制。全包 Go/vet、race 和集成验收由组长/总协调另定，普通定向通过不冒充这些结论。

## 复制给组长的执行提示词

请审核本候选的 9 文件补丁与静态回环证据，并合并申请 WINDOW-REQUEST-02 所列唯一 300 秒 Go 窗口。只有总协调签发匹配候选/资源/loopback 范围的新票后才执行其中序列；保留规范化后新 SHA、全部定向 Go JSON、失败与资源峰值，完成真实归还后仅报缓存与正确性组长。未获票维持离线候选，不重跑旧开发探针或留出，不修改冻结 888 或任何外部缓存。

## 必要执行器与审计预检

执行器为 execute_ticket.py，Python 语法静态检查通过，未在02执行。所有 JSON 显式 UTF-8；参数必须给新票绝对路径和实际 SHA，run_id、owner、源包、map、request、receipt、stage、工具链及 peer RELEASED 状态全部匹配才消费。已签01的 run_id 无法通过02预检。

沿用01资源边界与两条原命令，不扩范围。Windows Job 原始 NEW/EXIT/ABNORMAL 常量使用6/7/8，单一完成端口消费者；PID重用形成新的instance_id，创建身份缺失明记UNKNOWN。旧证据不改。采样RSS只报observed，不作为严格全树峰值证明；Job/kernel归属、硬内存/亲和限制、ActiveProcesses终态0单独记录，执行器实际退出和监听清零后才归还。预检无法约束预算则不启动。首个Go命令非零即不执行API、不修产品、不重跑。

旧归还：../replay-guard-v12-01/window-01/WINDOW-RETURN.json，SHA a58e398afda74246f5a257761b57f9aae29e80ed23b71b926b2845b22e60abf2。

## 签前门禁修订（纯Python，未消费新票）

旧02材料的原字节完整保存于 history/pre-gate-revision-01，HISTORY-SHA256.json 固定原执行器、申请、receipt及bundle。修订只涉及执行门禁与证据元数据；891源码、5项交付产物、两个精确regex、7文件gofmt列表和全部资源scope均不变。

新票必须明确签入独立项目内 stage_package_path 和 stage_package_sha256。执行器不再写死PACKAGE-01：先核真实文件SHA，再解析组包对02 source/map/receipt、结构化GO请求及runner摘要的绑定；GO请求、票、当前文件逐项一致。旧父包、另一源码/请求/runner均拒绝。组包最终SHA仅由随后签发的票提供，本申请不写未来组包的实际SHA，也不形成自引用。组长据冻结后的本申请另生成下一版组包。

GO-REQUEST-02.json 的 lease_inventory 固定相关原生拥有者的已登记路径；已存在路径不能被省略。peer_states只能列外部相关租约并要求实际读取的当前state为RELEASED；自有GRANTED租约必须由票列入own_lease_paths，逐个核owner_thread/owner/recipient一致且run_id为本02。自有GRANTED不作为外部RELEASED，旧run/他人owner仍拒绝。可选自有路径仅允许本候选及answer父目录，不允许借可选清单排除活跃外部租约。

LEASE-SNAPSHOT-01.json保留早先ACTIVE观察与稍后RELEASED账本快照；账本状态不是启动许可。必须由协调重新核查真实归还并签发新的有效02原票；不能以排队、旧票或删peer绕过。Job/kernel、进程与预算预检继续保留。

纯Python绑定验证已20/20通过，原件 gate-validation/RESULT.json、validation.stdout.log 及逐例合成JSON保留；测试不派生进程、不运行Go/gofmt/HTTP fixture、不接触网络，不构成协调授权。执行控制器仍未运行。
