# RouteCache 组长交接

2026-11-14 第 11 至 20 轮的路由资格、服务观测容差、400 ms 验证顺序及正式逐对验收，以[第二轮三方裁定](ttft-p99-cc7b2f97.md)为准。SHA-256 `3708e781ac6ff8cb6d09dfa7d993688cbe3ecdc34030e3eae0c61e7d3e0b9f0a`。

2026-11-13 19:22 起生效。总协调为置顶对话「分析近期数据并指导当前工作」，ID 01a1d26f-bfb4-7330-a17d-5cbcddcda329。九个工作对话各有一位直接组长。普通进展在组内处理，跨组取舍、独占窗口和正式准入由总协调负责。

| 组长对话 | 组长 ID | 直属成员 |
|---|---|---|
| 缓存与正确性组长 | 01a1d4a5-9e7a-7651-a8ba-7e789db65f89 | 查明 TTFTP99 恶化原因（01a1d1f8-f6c1-7b43-888b-d54d3aba4a66）、答案写入与复用正确性（01a1d356-90d7-7372-b6f4-9f0db82ef61d）、查询记忆与资源开销（01a1d356-96c4-7391-b186-323efaafefe2）、双实例缓存归属与故障恢复（01a1d356-94ce-7d83-a6e0-75562d688688） |
| 路由与性能组长 | 01a1d4a5-a05f-7281-9ba3-529f05da748f | 优化 RouteCache 回源路由（01a1d27a-5d9d-7303-9ee8-a0c26b83976a）、投机回源开销与取消（01a1d356-98b8-7c51-b720-c7a844826d25） |
| 验证与验收组长 | 01a1d4a5-a285-7a91-ba62-c3b0d6c07853 | 端到端回归与发布检查（01a1d356-9a61-7e83-856d-6fbbf3f7fe90）、独立留出与语义泛化（01a1d356-92d1-73a1-8ba1-1f6913b38eda）、正式验收准入与指标复算（01a1d356-9c11-77a0-9a3b-4a2cebde4bcd） |

## 当前交接点

- 缓存与正确性组按 v12 关停、v11 答案、memo、分库的真实版本和证据收口，准备真实参数对照。已完成的答案专项按原收据复用。
- 路由与性能组接续取消计量 V2、C500 和并发上限 16 的工程复测。两组反序配对使用相同的新网关和 Mock，分别给出严格健康、P99、两种 TPOT 与是否采用。
- 验证与验收组接续正在运行的最终 888 文件公共 E2E。待真实归还后，总协调清场并签泛化原生 YAML-v4 的单次票，由组长转发给同一执行人；新封存的 792 条盲测集单独保留。正式准入线离线核对真实控制器和账本。

## 交接和上报

最终 888 源 ZIP SHA256 为 cee94168d49b1dbe9afa262c215d87419668d36e92fde8a52116f36513cbef51。合格网关 d05564b1…、Mock 28ea7e89…，依据 routecache-origin-routing-goal-20261113-01/handoff/qualified-final-v12-01/QUALIFIED.json。E2E 单次票在 l3-lifecycle-goal-20261113-01/analysis/window-e2e-final-v12-01.json。后续窗口以实际租约及归还回执为准。

成员给本组长单线回报，组长负责复核、转交已签票和唤醒成员。仅阶段验证完成或候选被拒、需要/归还窗口、出现跨组阻塞时向总协调汇报：给出版本、分母、证据路径和待决定事项。既有票保持有效，组件和历史版本各自保留。不重复 E2E，不把工程四 Mock 基线 B 当成正式直连 D。

2026-11-13 19:27 交接回执：三位组长分别确认成员、首个目标和签票边界。验证组已完成第一次正式上报：最终 888 公共 E2E 10 套件、SDK 13 项和 4 个关停信号场景通过，退出码 0，已实际归还。总协调消费旧票，将 `analysis/window-holdout-native-v7-yaml-02.json`（SHA256 8a282ec9bf746ed66edc0bbf8cbb772aad583be4b776df3efdde8516e27dd294）交由验证组长转给原泛化执行人。该票只用于旧 v7/v3 原生诊断。

2026-11-13 19:29 验证组已确认泛化执行人消费上述票并启动 native-v7-yaml-02。其真实归还后，下一个工程窗口排给路由与性能组的取消计量 native-02：一次、最多 240 秒、私有 Mock 39190、四种场景各三次。请求位于 speculation/cancellation-observability-01/WINDOW-REQUEST-02.md，SHA256 8652d29991fd87162c5c95ed490b3c9382c8bca2397df14fb0a48a51e1a448d7。当前仅登记顺序；总协调核查进程和端口后签新票。路由八臂与正式六臂使用各自独立的后续决定。


## 小目标完成后统一汇报

- 九个执行对话只向直属组长发送进度、阻塞、申请和实际归还。本轮已逐一发送通知，通知免回执。
- 三位组长各自消化组内消息，小目标终结时合并发送一次结论、分母、证据和所需决定。确需总协调签发下一窗口或作跨组裁决时，合并成一次决策请求。单次开工、单个文件、单臂进度和普通故障在组内处理。
- 缓存组交付完整回放守卫、公开开发漏斗及最终 888 缓存/memo 的最小实验矩阵。路由组的取消计量以全部 12 例、时钟判定及真实归还为一个小目标，工程八臂及其归还为下一个小目标。验证组合并提交正式控制器可审阅包与公开回归规格。
- 旧 v7 泛化两臂各 576 次查询、合资格非精确 0/180，窗口已实际归还。取消 V2 的 native-02 在执行 Go 之前启动准备失败，0/12，已归还。路由 05 首个 R0 原生采样完成，后处理重复字段失败，有效配对 0，10 个进程和 10 个端口清场已核。上述结果均已记账，后续工程窗口只由总协调签发。

源码走查与验证优先级见 [网关优化审查](888-6b43f703.md)。

## 900 文件联合候选

原 M8/M11 整合作者在独立目录合入 893 的 L3 诊断、C07 实测后的 897 文件容量观测和 892 的普通 SSE 清理。总协调以 891-04 为基点复算四棵源树。联合路径 900 个，其中 898 个可直接按原字节验证，871 个与 891 基点相同。两边同时修改了 `internal/api/server.go` 和 `docs/interfaces/api.md`。处理器的补丁行区间各异，但都经过普通回源派发。接口文档的两份补丁在同一位置追加变更记录。路由组和缓存组按实际请求链共同复核；原 E2E 负责人独立绑定合并源码、两份 P06 测试覆盖层及完整运行配置，负责构建、公共回归和适用的定向竞态验证。891 基点（原始记录路径 `<workspace/routecache-parallel-20261113/e2e/versions/final-replay-guard-v12-891-04/FILES-SHA256.json>`）、893 清单（原始记录路径 `<workspace/l3-lifecycle-goal-20261113-01/development-v13-891-observability-01/delivery/FILES-SHA256.json>`）、C07 实测清单（原始记录路径 `<workspace/routecache-parallel-20261113/routing-capacity-observer-891-01/collector-evidence-c07/routing-capacity-collector-c07-a3ea885d36/tested-source-after.json>`）、SSE 清单（原始记录路径 `<workspace/routecache-parallel-20261113/answer/ordinary-lifecycle-candidate-01/SOURCE-MAP.json>`）

隔离源树已组成 900 项，总协调逐文件确认 898 项与唯一来源一致。处理器 `server.go`（5,149 行）的两组补丁都保留了。其 SHA-256 为 `b8bdc21f6f3ee2acbdde779e9f69c92f0dca2d57cb50fefc2fdfa5ea6c202372`。接口文档保留了两条变更记录，并补了一段联合候选说明。完整 DEFAULT、HANDLER 和容量开关功能配置沿用 891 公共回归基点。对比用的 R0 工程配置有 8 个端点、6 项权重、队列权重 0.15；公共功能配置有 3 个端点、10 项权重、队列权重 0.10。各组已按用途单独标定。合并操作（原始记录路径 `<workspace/routecache-parallel-20261113/answer/joint-candidate-891-893-892-c07-01/MERGE-OPERATIONS.json>`）、配置来源（原始记录路径 `<workspace/routecache-parallel-20261113/answer/joint-candidate-891-893-892-c07-01/configs/LINEAGE-CORRECTION.json>`）

验证组已修正测试结果读取逻辑，允许没有子例的顶层 Go 测试本身是叶子。重放 893 的真实日志时，18 个顶层、63 个叶子和 16 个必达名称全部匹配，21 项反控覆盖缺叶、父节点伪装等情况。联合执行另行记录。验证器检查（原始记录路径 `<workspace/routecache-parallel-20261113/e2e/versions/joint-candidate-unbound-20261114-01/OFFLINE-CONTROLS.json>`）

唯一作者已封存实际联合源包。总协调再次逐项核对 ZIP、900 项映射、源码树及外层 970 项索引，全部一致。源码 ZIP 的 SHA-256 为 `3e875e4084101fbd877124882425898c8a2f115b3935e27da1796cc9bf96de4f`，源图为 `a7795759ad72a2b90750b8b5b1cd10c8e89ed493acee33585b19bfe5ced57e64`。验证组已收到这份终稿，可先以 W1 的实际依赖准备构建和公共回归。各专项继续准备相应覆盖层。[最终交付](answer/joint-candidate-891-893-892-c07-01/final-candidate-receipt.json)、[独立配置与资源准备](verification-joint-candidate-20261114-01/preparation-independent-review-01.json)

W1 首轮同源编译产出网关 `9e0eafd2d05f7e123b0a7506833bd56cc682d389a97722ce72bb2d9b25196b6b` 与 Mock `28ea7e8989df5a69216199d68466ab87065b913eb5fc9ffb084a9d7ed676681a`。结构检查与 vet 完成，完整 Go 测试中路由守卫的低尾延迟用例失败。该用例用 `Sleep(1ms)` 生成间隔，实际尾样本 22.750ms，高于 10ms 基线乘 0.85 的门槛，在途 8 也高于拐点 6。网关与三个 Mock 在失败后强制收尾，Job 归零，原控制器和归还进程均已退出。本次公共资格为 FAIL。修复由联合作者在独立修订版用可确定的采样值检验原守卫条件。失败原始日志（原始记录路径 `<workspace/routecache-parallel-20261113/e2e/versions/joint-public-w1-20261114-01/runs/public-run-all-01/logs/original-run-all.stdout.log:27>`）、实际归还（原始记录路径 `<workspace/l3-lifecycle-goal-20261113-01/analysis/window-e2e-joint-w1-01-return.json>`）

900-02 保留 899 份原文件，只修正路由测试的造样方式。测试仍调用真实 WorkTicket 记账，在交给控制器的局部快照里分别设置 1ms 和 12ms 尾延迟，再检查控制器实际读数及原守卫断言。四份完整功能配置保持原字节。新源码包 SHA-256 为 `724d72ab934febe7a2ec2c73d1b0faf4f4082e240cfc1c156cd663454f997985`，516 个 Go 文件和模块文件计入本版验证。先检查 4 个守卫测试的 6 个叶用例，随后运行同源构建与完整公共回归。[修订封存回执](answer/joint-candidate-891-893-892-c07-02/final-candidate-receipt.json)、[修订独立复核](verification-joint-candidate-20261114-01/revision02-intake-independent-review-01.json)

40/30 的候选在各自隔离目录准备。已复核的三个 R0 工程臂有 5,012 个请求，每臂的完整消息都各不相同。正式公开池的 48,000 条规范化消息与完整 QueryMemo 键也全部唯一，按原顺序和每臂独立空表，任一派发前缀内都没有完全重访。缓存组转测一个现有配置，把语义同步预算从 1,000ms 改为 400ms。旧三臂有 16 个已证超时，全在各臂首批 32 个并发内，另有两次正确命中在 400ms 之后才完成。路由组实现默认关闭的容量选择候选，只对同代、足够新鲜、有容量和延迟证据的节点提出改派。两项分别测量客户端 P99 与全请求等权 TPOT，候选收益尚待实测。48K 完整键核对（原始记录路径 `<workspace/routecache-parallel-20261113/memo/native-plan-v14-joint900-querymemo-01/48K-KEY-OPPORTUNITY.json>`）、[缓存候选分母与风险](../l3-lifecycle-goal-20261113-01/sync-budget-candidate-20261114-01/evidence/summary.json)、路由候选源码（原始记录路径 `<workspace/routecache-parallel-20261113/routing-capacity-observer-891-01/trusted-fast-capacity-01/source/internal/routing/trusted_fast_capacity.go>`）

900-02 的修复已通过真实定向与公共回归。4 个顶层守卫测试、6 个叶用例实际执行，7 个具名 run/pass 事件各出现一次。随后 fresh build 得到网关 `9e0eafd2d05f7e123b0a7506833bd56cc682d389a97722ce72bb2d9b25196b6b`。公共 10/10、SDK 13/13、17 个有测试的 Go 包、vet 和四项嵌入信号均通过；网关及三个 Mock 正常退出，Job 自然归零。原控制器运行 560.52 秒，到外部实际归还 626.83 秒。首轮 900-01 的四项嵌入信号也实际执行且符合预期，失败的是完整 Go 套件中的路由测试，后续公共套件未运行。专项交叉/竞态以及正式 D/G 按各自实测报告。[修订版完整回归](e2e/versions/joint-public-w1r2-20261114-02/runs/public-run-all-01/result.json)、归还及独立复算（原始记录路径 `<workspace/l3-lifecycle-goal-20261113-01/analysis/window-e2e-joint-w1r2-01-return.json>`）、首轮信号复核（原始记录路径 `<workspace/routecache-parallel-20261113/verification-joint-candidate-20261114-01/W1-SIGNAL-COVERAGE-CORRECTION-01.json>`）

900-02 的 QueryMemo 保存完整的语义查询判定。命中 memo 时会跳过内部 `s.lookup` 和 `evaluateReuse` 的重新计算，返回前仍检查取消状态、最终复用条件和交付绑定。请求带诊断或观察器时绕过 memo。48K 的零重访是给定顺序、每条只派发一次和空表前提下的机会数，实际执行命中次数尚未测量。运行路径（原始记录路径 `<workspace/routecache-parallel-20261113/answer/joint-candidate-891-893-892-c07-02/source/internal/cache/semantic_lifecycle.go:344>`）、[完整键独立复核](cache-lead/joint-integration-01/memo48k-exclusion-audit-01.json)

## 891 联合候选的验证交接

- 验证与验收组长统一收口。「端到端回归与发布检查」对话 `01a1d356-9a61-7e83-856d-6fbbf3f7fe90` 是完整 Go/vet、公共端到端回归以及后续定向竞态验证的唯一控制器负责人和执行人。测试失败涉及产品代码时，由总协调交回缓存组。
- 缓存与正确性组的「答案写入与复用正确性」对话 `01a1d356-90d7-7372-b6f4-9f0db82ef61d` 继续维护 M8/M11 的生产实现及对外契约。交接版本为 891 文件，源包 `2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0`。已通过缓存 55 和接入层 56 个定向叶用例。[整合包清单](answer/replay-guard-v12-02/integration-intake-01/intake-manifest.json)
- 验证组先冻结并提交 900 秒公共回归控制器，按源包实际构建网关和 Mock，原始 run-all 一次覆盖完整 Go 和 vet。600 秒真实 CGO/GCC 竞态检查单独申请窗口。两项都按实测记录退出、跳过与清场。控制器和新二进制摘要按实际产物补齐，整合到默认版本另作决定。[执行计划](answer/replay-guard-v12-02/integration-intake-01/validation-plan-01.json)

11 月 14 日，03 版两个独占窗口均已归还，整轮结果各为 FAIL。公共回归通过 10/10 套件、13/13 SDK 检查及四项信号检查；退出时 Windows 复用 PID，控制器错绑旧编译进程的创建时间，网关最后由 Job 强制关闭。真实竞态测试中缓存与 API 各通过 56/56 个叶用例，控制器在第一次查询到 Job 仍有活动进程时立即调用强制终止。两次归还时 Job 活动进程均为零。04 版由验证组分别修复根进程身份绑定和正常退出后的有界等待，再按原口径验证。[公共回归结果](e2e/versions/final-replay-guard-v12-891-03/runs/public-run-all-01/result.json)、[定向竞态结果](e2e/versions/final-replay-guard-v12-891-03/race600/runs/targeted-race-01/result.json)

验收组已独立核对竞态测试的两份原始 Go JSON、两个测试程序的哈希与进程身份。03 未记录强制终止前的活动成员名单，无法从最终退出事件确定具体进程。[竞态终结复核](verification-decision-888-20261113-02/qualification891-revision03-race-actual-review.json)

11 月 14 日，04 版使用相同 891 份源码完成两个独立实机窗口，两轮均通过并已归还。公共回归 10/10、SDK 13/13、四项信号符合预期，网关和三个 Mock 全部正常退出。真实 CGO/GCC 定向竞态测试中缓存和 API 各通过 56/56 个叶用例，零失败、零跳过。两轮 Windows Job 均自然归零。总协调已接纳 891 作为下一轮工程性能对照的基线，缓存组负责重新绑定 G0/候选、QueryMemo 关闭与开启的版本与配置。正式 D/G 三对及真实模型性能仍待验证。[04 公共回归结果](verification-decision-888-20261113-02/joint-qualification891-20261114-01/evidence/public04/result.json)、[04 定向竞态结果](verification-decision-888-20261113-02/joint-qualification891-20261114-01/evidence/race04/result.json)

首轮 TTFT P99 三方审议已完成。原 M4 负责人核对派发前可见的容量信号与同一次实际回源的排队，原 L3 性能负责人结合 M8/M11 核对 161 个慢节点重复未命中请求的首个可证拒绝步骤。两组复用同一个 891 基线，分别向直属组长交付。总协调收齐两组关键结果后，将结论回传讨论发起人。[首轮三方裁定与证据](ttft-p99-f811aaba.md)

三方已确认实施。路由组获准在独立 891 候选中扩展现有请求观测，接入注册表、采集器、调度与实际回源入口，并提供默认关闭的开关、定向测试和观察开关反序对照。缓存组获准在另一独立候选补齐影响 161 条归因的最小缺口，实施公开反控。源码和普通离线工作可并行，Go 与服务试验按机器窗口串行安排。[路由实际范围](routing-capacity-shadow-01/review-addendum-04/capacity-scope-zh-cn.txt)、[缓存范围复核](cache-lead/scope891-review-audit-01.json)

容量观测候选的 `do_started` 统计实际进入上游适配器 `Do` 的次数。同一次进入收到两次记录通知，共享计数应为 1；同一后端实际收到两次 `Do`，共享计数应为 2，每次保留独立的 HTTP 跟踪上下文。旧草稿在重复通知时多加一次，会影响下一次请求计算采样后的派发数。原作者已在隔离源码中加入按次去重和对应测试。配置层与注册表可先单独验证，API 的实际回源、重复通知和跨请求计数由 API 定向测试验证。Go 的 `WroteRequest` 记录请求写出完成，可随传输重试多次触发。去重入口（原始记录路径 `<workspace/routecache-parallel-20261113/routing-capacity-observer-891-01/source/internal/api/scalar_observation.go:85>`）、API 定向用例（原始记录路径 `<workspace/routecache-parallel-20261113/routing-capacity-observer-891-01/source/internal/api/capacity_observer_test.go:59>`）

容量观察第一轮定向 Go 检查已完成。v3 票未启动即归还。v4 在 897 文件的独立测试副本格式化 14 个 Go 文件，`^TestCapacityObserver` 在 `internal/config` 和 `internal/registry` 两包均通过。外部观察用时 55.99 秒，原 Python 正常退出，自有 Job 自然归零，机器窗口已归还。日志为包级输出，API handler、采集、路由和性能结果仍待对应验证。路由组接续准备实际 `Do` 调用和跨请求计数的 API 定向测试。原始 Go 输出（原始记录路径 `<workspace/routecache-parallel-20261113/routing-capacity-observer-891-01/stage1-evidence-04/routing-capacity-stage1a-04-a44c15155e/targeted_config_registry.log>`）、收尾回执（原始记录路径 `<workspace/routecache-parallel-20261113/routing-capacity-observer-891-01/stage1-evidence-04/routing-capacity-stage1a-04-a44c15155e/WINDOW-RETURN.json>`）

随后 v05 在同一版生产 Go 代码上通过 API 定向验证。默认开关、重复通知、独立回源、跨请求累计值和写请求回调等 5 个根测试、合计 9 个指定 run/pass 事件均各出现一次。真实 handler 调用进程内假适配器，HTTP 跟踪事件由测试注入。外部观察用时 55.41 秒，原 Python 正常退出，Job 自然归零并已归还。M5 采集、M7 路由及观察开销另测。原始 Go JSON（原始记录路径 `<workspace/routecache-parallel-20261113/routing-capacity-observer-891-01/stage1-evidence-05/routing-capacity-api-05-84b43968fc/targeted_api.log>`）、机器归还（原始记录路径 `<workspace/l3-lifecycle-goal-20261113-01/analysis/window-routing-capacity-api-05-return.json>`）

v06 在相同 897 份源码上执行了采集器和路由测试。3 项路由测试通过。采集器成功用例的指标缺少默认过滤要求的 `model_name="backend"` 标签，首次采集得到 `scrape_failed`，测试在执行 503 用例前失败。Go 和原控制器均以 1 退出，20.34 秒内自然清场。原始 Go 结果（原始记录路径 `<workspace/routecache-parallel-20261113/routing-capacity-observer-891-01/stage1-evidence-06/routing-capacity-rc-06-bbae1d67b9/targeted_rc.log>`）、[组长独立复核](routing-performance-lead/capacity-observer-891-review-01/rc-v06-independent-audit-01.json)

C07 仅修改采集器的一份测试文件。正确模型的成功样本读到运行数 2、有效队列长度 0。紧接着返回 503 时，采集器将样本标记为失效。缺标签与错标签两项均拒收。2 个顶层测试和 2 个子用例均实际通过。外部观察用时 16.14 秒，原 Python 退出码 0，Job 自然归零。Go 原始事件（原始记录路径 `<workspace/routecache-parallel-20261113/routing-capacity-observer-891-01/collector-evidence-c07/routing-capacity-collector-c07-a3ea885d36/targeted_collector.log>`）、机器归还（原始记录路径 `<workspace/l3-lifecycle-goal-20261113-01/analysis/window-routing-capacity-collector-c07-return.json>`）

08 组件基准在两组都使用原有逐请求标量观测的条件下，测量开启容量观测的增量。开关各运行 3 次，每组取中位数。关闭时每次操作 1.581 微秒，开启时 7.835 微秒。内存分配从 1,281 增至 5,585 字节，分配次数从 13 增至 20，序列化输出从 376 增至 1,822 字节。整条请求路径的开销仍待配对测量。路由组按诊断采样率和保留臂数核算预计日志量。六行原始数据（原始记录路径 `<workspace/routecache-parallel-20261113/routing-capacity-observer-891-01/stage1-evidence-08/routing-capacity-bench-08-11b0e16e80/component_bench.log>`）、机器归还与复算（原始记录路径 `<workspace/l3-lifecycle-goal-20261113-01/analysis/window-routing-capacity-bench-08-return.json>`）

独立组件 09A 的三类基准各完成开关各三次，共 18 个计时值。每次操作的 ON 与 OFF 中位数差，整段为 11.843 微秒，采集至快照为 2.467 微秒，单独编码固定快照为 7.679 微秒。采集阶段多分配 2,640 字节和 7 次，编码阶段多分配 1,408 字节，分配次数持平。固定开启样本编码为 1,755 字节，整段开启样本中位数为 1,818 字节，因此各段的差不能相加当作整段归因。R0 的开关反序试验按预先约定的容差比较，记录实际产生和丢失的条数、落盘字节、GC 和客户端指标。18 行原始输出（原始记录路径 `<workspace/routecache-parallel-20261113/routing-capacity-observer-891-01/stage1-evidence-09a/routing-capacity-split-09a-6b9eac7549/split_bench.log>`）、归还与独立复算（原始记录路径 `<workspace/l3-lifecycle-goal-20261113-01/analysis/window-routing-capacity-split-09a-return.json>`）

891 的检索归因须区分两条源码路径。满足强制复用条件时，查询在第一阶段调用 `evaluateReuse` 并直接返回。普通路径的 Qdrant 候选记录只能解释实际走到该处的请求。历史 161 条均已核对输入、预期答案及查询起止记录，当次完整作用域和符合条件的向量点集仍未知。强制复用入口（原始记录路径 `<workspace/routecache-parallel-20261113/e2e/versions/final-replay-guard-v12-891-04/source/internal/cache/semantic.go:1524>`）、[161 条主表核对](../l3-lifecycle-goal-20261113-01/parameter-study-v13-891-01/table-crosscheck.json)

L3 v13 候选由原 L3 负责人封存，原 M11/API 负责人独立复核两条执行路径，缓存组长合并交置顶 1。导出器按实际分支和已知终点标记覆盖情况，候选 A 被拒、候选 B 通过时保留请求最终 HIT。16 项导出检查通过。私有控制器分别核对总登记和其他任务占用，16 项原契约与 11 项登记检查均通过。分支覆盖契约（原始记录路径 `<workspace/l3-lifecycle-goal-20261113-01/development-v13-891-observability-01/EXPORTER-COVERAGE-CONTRACT.json>`）、[登记反控](../l3-lifecycle-goal-20261113-01/development-v13-891-observability-01/controller-kernel/test-registration-offline.py)

893 份源码的定向 Go 验证已完成。18 个顶层用例、63 个叶子全部通过，包含 16 个指定新增叶子。新构建的网关 SHA-256 为 `3b0c65ec2d657c715fc9382ab0689b2b198d187183201e968b58d193e0f8ef6e`。原控制器用时 207.52 秒，外部归还登记约 232.54 秒，原控制器和最终归还进程均已退出，Job 自然归零。缓存组用同一网关准备正常 HTTP 入口的诊断开关对照，分别观察查询命中与实际交付，随后测量观测开销。历史 161 条仍缺当次运行候选记录。Go 原始事件（原始记录路径 `<workspace/l3-lifecycle-goal-20261113-01/development-v13-891-observability-01/runs/cache-v13-observation-go-01/public-controls.stdout.log>`）、机器归还（原始记录路径 `<workspace/l3-lifecycle-goal-20261113-01/analysis/window-l3-v13-observation-go-01-return.json>`）、历史请求（原始记录路径 `<workspace/l3-lifecycle-goal-20261113-01/parameter-study-v13-891-01/attribution-161-03/REQUESTS.jsonl>`）

QueryMemo 试验控制器已通过离线复核。总时限到期、创建进程后发生异常，以及等待多个任务退出时，控制器均按剩余预算处理并保留清理结果。46 个文件哈希与封存清单一致，30 项模拟检查通过。两组配置各自只改 `cache.l3.query_memo.enabled`。默认关闭，待新 L3 源码、接口和网关二进制完成绑定与相应验证，再安排第一组同构建开关对照。每臂 C32、派发 60 秒。11 月 14 日 02:10 的可用磁盘为 22.32 GiB，两臂预算 21.23 GiB，四臂全留存预算 32.47 GiB。开跑前复核实际余量。QueryMemo 性能收益仍待实测。[控制器独立审查](cache-lead/memo891-controller-review-02.json)、配置配对（原始记录路径 `<workspace/routecache-parallel-20261113/memo/native-plan-v13-891-01/PAIR-MATRIX.json>`）、磁盘预算（原始记录路径 `<workspace/routecache-parallel-20261113/memo/native-plan-v13-891-01/DISK-BUDGET.json>`）


## 首段正文的跨组评审

路由组的回源路由负责人审 M4 的实例身份、时钟和样本资格，投机取消负责人审流式读取、取消与背压。缓存组的答案负责人审 M11 的普通回源、完整回放和实时订阅语义。三方使用相同的 9 项冻结材料，20 个拟议场景仍待验证。路由组与缓存组各在小目标完成时汇报一次，由总协调汇总合同后决定定向验证。[共同证据索引](routing-performance-lead/first-content-contract-v01/evidence-index.json)

v02 独立审查已接纳。普通 SSE 的正常结束和写失败两例进入隔离实现。缓存组答案负责人独写产品候选 `answer/ordinary-lifecycle-candidate-01/source`，路由组投机取消负责人独写两例测试和运行脚本。两位组长直接对接实际源挂点、清理完成与读取协程退出的观察方式，由缓存组长合并提交一次定向 Go 验证申请。[独立审查回执](cache-lead/m11-v02-review-audit-01.json)

P06 已在隔离 892 候选完成，九项顶层 Go 测试全部通过。正常 DONE 逐字节交付 142 字节。写失败例中，同一读取协程阻塞于下一次上游读取，下游接收 1 字节并返回错误。额外的无错误短写反控先接收 1 字节，随后另收到换行，共 2 字节，测试端按交付不完整记录。三次处理器尝试均在传输清理完成、读取协程与取消观察协程退出后才归还读取器和适用账户。判定逻辑的 17 项自检均检出预置违例。运行用时 121.503 秒，从启动到外部完成归还复核共 195.428 秒。Go 和 Python 均以退出码 0 结束，Job 活动进程为 0，全程未强制清场。真实 HTTP 断连与连接复用仍待验证。[独立验收](cache-lead/ordinary-p06-result-audit-01.json)、运行回执（原始记录路径 `<workspace/routecache-parallel-20261113/speculation/cancellation-observability-01/ordinary-lifecycle-fixtures-01/evidence/p06-ordinary-01/RECEIPT.json>`）、机器归还记录（原始记录路径 `<workspace/l3-lifecycle-goal-20261113-01/analysis/window-ordinary-lifecycle-p06-01-return.json>`）


## 正式验收准备的三项分工

2026-11-13 采用资源组提交的类型化挂载与子路径缺失判定契约（SHA-256 `afbf6803f4b53675458c0932747ddc263d0012f3b4c38e67ad674670c82d1828`）作为离线实现和评审依据。原 33 根盘点的完整占用仍为空。验证组长负责一次性汇总下列三项的各自结果。

- 资源与控制器成员 `01a1d356-9c11-77a0-9a3b-4a2cebde4bcd` 负责盘点器，核对挂载身份、命名空间、物理 backing 去重、计数守恒和动态缺失路径。现阶段用封存或合成输入做验证。资源契约（原始记录路径 `<workspace/routecache-parallel-20261113/verification-decision-888-20261113-02/authority-resources-controller/read-window-01-analysis/COLLECTOR-CONTRACT.proposed.json>`）
- 原核账成员 `01a1d356-92d1-73a1-8ba1-1f6913b38eda` 负责配额证据及拟核销表，组长复核。34 个决策键中有 29 个列出缺件，其余为总账和 4 个账面桶。历史已记 66,072 配额秒。货币金额、可用新额度和缺口需有现行来源；真实财务授权由用户决定。[核账决定表](verification-decision-888-20261113-02/finance/final-decision-table.json)
- E2E 成员 `01a1d356-9a61-7e83-856d-6fbbf3f7fe90` 继续独立准备 891 的完整回归与竞态检查。工程回归与正式 D/G 财务准入分别推进。[891 摄入复核](verification-decision-888-20261113-02/qualification891-intake-review.json)
