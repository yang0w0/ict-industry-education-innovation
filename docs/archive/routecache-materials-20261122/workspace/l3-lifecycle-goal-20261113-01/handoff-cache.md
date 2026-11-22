# 缓存侧阶段交接（任务持续进行）

当前采用仍为 G0；所有新增淘汰和查询 memo 默认关闭。未交付最优 D/L/权重，不能把以下阶段结果写成最终性能达标。

## 可复现版本和已通过证据

- 历史基线二进制 SHA256：`49bb5caf3d7fe4afe635c0b5bcc23d6123014581c1d77333057a9f2b9d49c16f`。封存源码为 `../l3-tail-fix-20261113-01/tested-source-49bb5caf.zip`；其 SHA 和 803 文件绑定见 `archive-audit.json`。
- `qualified/v1/`：二进制 SHA256 `933d8bfbc1680971cd339cf62da015087dd2f2c9866edc189e73d79c35142b73`，原生源码/二进制均保留。启用原有全开 L3、关闭新增 eviction/query_memo，已完成 `service/warm-preflight-02` 两个独立完整原池 C32/60s 臂：TTFT P99 为 421.562748 / 418.329830 ms；无 HTTP 错误、错复用、NEW 复用；各一次完整 33000 向量预热成功、零预热错误；worker 正常 join。全量测试/构建/结构检查为 `checks-05`，定向 race 为 `race-lifecycle-01.json`。
- 这只证明该工作负载下的预热/兼容路径。可供路由侧在新功能关闭状态集成并重建核验；不是“启用淘汰已验证”，也不是未测组合的性能结论。精简源码及补丁在 `handoff/v1-repro-03/`，818 文件 ZIP SHA256 `caf4f4b9edff8f005ca840f45fd7fb77e557945bf099ea1d876d475a9e891de7`。补丁已在封存基线上应用并按提供的换行恢复规则复原全部 SHA；使用 ZIP 可直接保留原字节。
- `qualified/v3-heat-repair/`：二进制 SHA256 `a0be5f62ac402d1a484c53ed6bbf4cd940caec6946df58cc4437f945ae34f05e`，源码 ZIP SHA256 `d244add1729782ecc7659d73f0dde1d7af5da0063237f56d7a797ebfbf29a080`。`checks-07` 和 `race-lifecycle-03.json` 均通过；启用淘汰后的实际服务健康仍失败，不能集成为启用淘汰的默认方案。
- `qualified/v4-admission-budget/`：二进制 SHA256 `329433675da18979a82a0a62eb99dc2c0629dc6bf1de89fe3231666d6e1e20c9`；精简源码/补丁为 `handoff/v4-admission-budget-repro-03/`，820 文件 ZIP SHA256 `4ac14946b47c1a0254d97f2a52d5123ddbf4fb0fd8b3576d4d6e641961cfdc5b`。`checks-08`、`race-lifecycle-04.json` 通过，`screen-retention-03` 的 G0/C 两臂正确性/运行健康均通过。该轮只用于诊断，非反转顺序或独立重复验收；参数有明显观测代价，仍不采用启用淘汰的默认方案。

预热采用有界分页和现有后台刷新窗口，前台 QueryBudget、score=0.7、margin=0.06 和路由均保留。回退使用封存基线源码/二进制；关闭新功能使用 `cache.l3.eviction.enabled=false`、`cache.l3.query_memo.enabled=false`。各阶段有效完整配置在服务臂 `manifest.json` / `gateway/instance/config.json`，不可只复制少量开关冒充完整配置绑定。

## v6：答案守卫隔离与有界检索等待（回归通过，服务待验）

v6阶段源码已封存为 `qualified/v6-publication-wait/`，二进制 SHA256 `534fa31ff75323ee9143863e8572dae464a090a6f3979f7fdb9d0b2b1ea3531a`。完整精简源码 `handoff/v6-publication-wait/source.zip` 为 828 文件，SHA256 `dde713a4cfbee00f3fa7884b2cf64ab85d6d0efbfd59dcf7bac97c37dca9f20b`；changes.patch SHA256 `78852e77191529db8f43efb0e145eafbb2bb689f2632fc6a745d63d577745fdb`。补丁及显式换行恢复已复现全部源码 SHA。请使用封存件，不读取活动树推断历史受测版本。

`publication-wait-validation-01`、`checks-11`、`race-lifecycle-06.json` 均通过。守卫专用单位语法移入只读副本，原检索语法文件恢复 v4 字节；定向用例验证前后普通检索结果不变。新增可选 `cache.l3.eviction.publication_wait=true`：发生维护互斥时，等待槽最多为原 `max_concurrent_queries`，沿原 QueryBudget/请求取消退出，无额外协程；默认 false。维护未恢复就绪时不发布无法 pin 的 HIT。Reset/version/TTL/上下文、score=.7/margin=.06、8秒停止预算保留。仅本进程 gate，不是多副本锁。

所有新增功能默认仍关闭。启用答案守卫为 `answer_guard: {enabled: true, max_answer_bytes: 4096}`；等待只配合显式独占集合的 eviction/query_memo。先用同一 v6 二进制做 G0、guard-only、guard+旧淘汰、guard+等待淘汰四臂隔离。v6 真实 C32 诊断已执行，见 `v6-service-stage/REPORT.md`/`RECEIPT.json`。四种配置分别完整运行，但健康门导致分三批保留：G0 queue109失败、旧淘汰 queue341失败；guard-only 和 guard+等待淘汰健康通过。后者删除1696组、REPEAT正确L3=68.1983%、P99=411.499037ms，服务CPU215.99–219.33ms/成功请求；guard-only 为68.2367%、410.819324ms、177.05–180.11ms。等待恢复命中，但额外CPU代价尚未解决；单轮诊断不能证明可重复幅度，仍不采用。

## v6 guard-only 的可用集成边界与完整配置绑定

可使用 `handoff/v6-publication-wait/source.zip`（828文件，SHA256 `dde713a4cfbee00f3fa7884b2cf64ab85d6d0efbfd59dcf7bac97c37dca9f20b`）重建 guard-only 模式，eviction/query_memo 关闭。它通过完整原池派生工程流 C32/60秒单臂、HTTP/SSE/GT/NEW/accounting、零维护/预热错误和零队列停止门；这允许下一步联合验证，不等于已采用最优参数、独立重复验收或通用事实正确性证明。

健康通过臂：`service/guard-publication-wait-02/01-guard/manifest.json`，SHA256 `349d9e24e741da104b597b8bd9ee249b0331130f2ac5095a74f8971ec01aa2d3`；其实际完整配置为同目录 `gateway/instance/config.json`，SHA256 `f9b585375a87499bee877afe0e639039f25ddaa26ccba686e958f4652abd70bf`。机器可读绑定为 `v6-service-stage/integration-bindings.json`。包含所有原配置及 answer_guard enabled=true/max_answer_bytes=4096，不以少量开关代替完整绑定；环境/依赖/数据副本和受测二进制见该臂 manifest/protocol/started 收据。

本 Goal 采用的严格停止门为：worker_joined=true、active_work_after_join=0、pending_semantic_tasks=0、forced_cancel=false、elapsed_ms<=8000，并核对所有原生服务正常退出。原接口允许 quiesce 后留有未持久化的排队任务，故 pending>0 可记“旧接口停止门通过”，不能写为当前 Goal 的零队列/完整后台排空通过。queued_tasks_at_request 与最终 pending 同时保留。所有检查都不把无强制取消等同于任务已持久化。

v7的H到L/整数格式修复已通过原生回归并封存（见v7节）；最新M16探针前提修正仍未测，请勿读取活动树与封存版本混绑。v6 ZIP/二进制及其单轮服务证据不受后续编辑影响。联合改动需新源码/二进制 SHA 与同构建对照，不继承 v6 性能结论。

## v7 已封存：H→L状态、整数输出格式与P1探针修正

可复现 native 版本为 `qualified/v7-waterline/`；包含最终测试脚本的 `qualified/v7-functional-gate/` 使用完全相同的Go/go.mod/go.sum和二进制。二进制SHA256 `a5fe0bc09ae6a2456d6fb9dba8425e332b7c4288ae23e7ad925d154e80c5673b`。精简完整源码 `handoff/v7-functional-gate-repro-02/source.zip`，829文件，SHA256 `3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`；同目录补丁SHA256 `56df17a86144323c0f255dbd0dc6e17d3d5d85c513f996498b263a8e954579a2`。补丁严格绑定旧803源码：先运行 prepare-baseline-newlines.py，再git apply，最后restore-newlines.py；全部829文件SHA已复现。结构支持仍使用 `handoff/v6-structure-support-01/` 的46项真实封存文件，不覆盖native源码。

`waterline-validation-03` / `checks-12` / `race-lifecycle-07.json` 通过：跨周期从H到L、到L后不立即重启、保护期和Reset；整数格式拒绝非答案/回显/说明，合法整数仍可准入、仅记schema_only，不冒充任意算术事实证明；原始反例与HTTP/SSE合法回源→命中链保持。P1修正只改客户端请求头和60次BYPASS断言及M16契约，另过结构和PowerShell解析，native Go与v7逐文件相同。最初新增Reset测试替身未配置Store而panic，以及整数格式与旧格式解析冲突的失败均保留 waterline-validation-01/02；修正后03通过，没有降低测试条件。

`repository-e2e-03` 已完整结束，除P1外均通过，详细结果见 `v7-stage/FUNCTIONAL-AND-SEARCH.json`。P1的60次BYPASS通过，但固定低流量A的严格下降判据失败；活动树已有未测的高流量节点选择修正，仅两个M16文件改变，native Go/二进制仍与v7相同。v7尚无真实C32/真实低水位/新留出，不能将封存等同于全套功能通过或性能采用。v7新整数约束会改变不合格来源的学习，须在同一版本上重新隔离guard-only/淘汰/memo效果。旧水位算法的元数据排名不沿用，新的540粗筛及联合细化另目录执行。新增功能仍默认关闭，单实例/显式独占集合限制保持；分库双实例和共享集合能力仍未验证。

## ① 错误复用：实测仍未关闭

### v5：原始错误链的定向修复通过，真实配对待验

仅 v5 集成暂缓（已由 v6 取代）：v5 曾把新增单位句语法放入共享检索解析器。v6 已将其隔离到守卫私有、只读语法副本并验证普通检索结果不变；v5 原件仅保留历史证据。v6 guard-only 可按上节完整配置用于独立重建和联合验证，不以本段误判为 v6 禁用。

`qualified/v5-answer-guard/gateway.exe` SHA256 为 `daeb2408e9dc37f23822ab9b1b48c54802cda368d3cf779e640e039c06877adf`。精简完整源码 `handoff/v5-answer-guard/source.zip` 含 826 文件，SHA256 `f17a09ea15efbe2f85a2460a3bc09a453ae67672bcbfb89abfe4bd1b370c9801`；同目录 changes.patch SHA256 `beb708d5a9fedced33c6f211d014df2c6f9436d60c89b4a4da0786818b2779bc`。补丁应用与显式换行恢复已逐文件复现源码 SHA；含原始反例 testdata，不依赖实验目录运行单测。

启用 `cache.l3.answer_guard: {enabled: true, max_answer_bytes: 4096}`，保留 `mode: enforce`、`singleflight.delivery_mode: complete_replay`、score=.7/margin=.06。独立比较先关闭 eviction/query_memo；回退为 answer_guard.enabled=false，或直接使用封存版本。默认仍关闭，不能把待验方案设成已采用。

`answer-guard-checks-05` / `checks-10` / `race-lifecycle-05.json` 证明：原始坏链在关闭守卫时可复现；开启后原始非答案与同义措辞被拒绝；合法回源仍完整写入并随后正确命中；相似不同数值、单位/目标、上下文、矛盾单位、未知附加条件和字节上限有回归。HTTP 与 SSE 两条真实 handler 路径验证源响应原样返回、不合格内容不入缓存/Complete 回放，合法源随后可在精确层命中。全量测试、构建、结构与 cache/API 定向 race 均通过。

该守卫复用完整原题 AST 和原输出合同，不按 Mock 前缀、ID、GT 或固定答案特判。明确能力边界：完整响应/显式格式检查不等于通用事实证明；当前数值事实证明仅覆盖完全解析、无未证明上下文的矩形面积/周长/对角线平方，计入 math_verified，其它通过项为 schema_only。未证明来源的任意通用模型幻觉没有被证明消除。原池同构建 G0/guard 真实配对、留出和更广泛化尚未执行，①不能整体关闭。

`service/screen-retention-01/FAILURE-ANALYSIS.json` 保存原始链：REPEAT-00774 因 `lifecycle_mutation` 回源，完整写入 Mock 返回；REPEAT-00954 随后从 L3 回放完全相同的返回，违反该样本 GT。该轮删除为 0，不能归因于删除改变 margin。请求等价不能证明上游答案正确，不能靠 Mock 前缀、题号或 GT 做线上特判。

v3 修复了热度持久化占用查询 gate 和热度失败饿死删除；`service/screen-retention-02` 的该候选臂无错复用，但这不是对完整信任边界的证明。还须重放原始链、同义新措辞、相似不同答案硬负例及合法回源后可再命中的正例，并保留通用幻觉能力边界。

## ⑤ 淘汰失效：实际清理已触发，长稳态待验

- v2 / `screen-retention-01`：热度写回错误 37 次、实际删除 0、错复用 1；批次提前停止，不能排名权重。
- v3 / `screen-retention-02`：实际删除 1776 个组，first_eligible/first_delete 与恢复保护时间戳均已记录；候选臂前台和 GT 检查通过，但维护错误 8 次，退出时 pending_semantic_tasks=326。worker 已 join、无强制取消，不等于队列已排空。
- 维护尾批被整个发起窗口截断可能产生已提交但客户端超时的 DELETE。v4 改为发起窗口到期停止新批次，已准入批次沿原 RPC 超时结束，owned 上限 WorkBudget+QueryBudget，进程总停止预算仍为 8 秒。`repair-validation-02` / `screen-retention-03` 实测删除 3920 组、维护错误 0、仅一次预热且错误 0；退出 pending=0、active=0、worker_joined=true、forced_cancel=false，排空耗时 0.5021 ms。此子问题已实测修复，完整生命周期/重试/长稳态仍待更广验证。
- v4 保留型 D=.05/L=.79、权重 .8/0/.2，H=.8/容量35000/batch16/memo关闭。C 的原生 P99=418.519156 ms、ITL均值=8.355423 ms、RPS=24.634688、REPEAT正确L3=55.5118%；同期 G0 为 414.216740 ms、7.652230 ms、26.804020、68.1928%。服务 CPU/成功请求区间为 C 195.18–196.79 ms、G0 182.82–185.99 ms（采样边界区间，非统计置信区间）。仅一组诊断，不据此宣称可重复幅度；已有观测代价足以不采用该参数。
- 首次删除前已有部分命中损失，不能全归因于删除；同 session 前缀中，删除前 G0 命中而 C 未命中 38 次，删除后 60 次。原反例源 REPEAT-00774 在 v4 正确命中，REPEAT-00954 因 lifecycle_mutation 回源，故这并未证明所有信任边界已关闭。末次占用 30182/35000，尚未达到 L=.79；当前 D 配额多受维护窗口约束，不能声称比例已最优。
- 私有 API 探针 `probes/heat-batch-probe-01/RESULT.json` 证明带 owner/ID 的删除未删 foreign-owner 点；同时保留每组批量 API 的服务器耗时。该版 client_ms 包含每次新建 Python client 的开销，不能直接与 Go RPC 预算比较；下一版探针须复用连接。原件不改写。

## 保留原搜索和验收

`search/coarse-03` 覆盖 540 个加权组合及 4 个对照、8 个生命周期场景；`search/refine-02` 有 1446 个加权细化点；`search/fine-03` 有 3044 个进一步细化/边界点，另各含对照。均仅为元数据仿真。真实 G0/保留型/中间型/小占用型、Gref、memo-only/组合、局部实测细化、两轮平台、敏感性、独立重复及最终留出尚未完成。

## 新增任务⑥、⑦

- ⑥ 多副本：当前仅显式独占集合/单维护 worker；owner 标签不是锁。共享集合的热度归并、唯一维护者、失权 fencing、并发命中/删除、崩溃接管均未证明。继续单实例修复，并独立实现/实测双实例方案；若先交付分库部署，共享集合必须单列未完成，不关闭独占检查冒充支持。
- ⑦ 泛化：`canonical-split-audit-01.json` 已确认现有 intent_id 哈希划分有泄漏：996个规范问题组中377组/762条记录跨两侧，期望答案文本无冲突；规范身份保留完整规则输入/作用域，并规范矩形维度互换和集合次序。该审计不声称输出合同、角色或模板独立，原文件保留。须按原题/规范任务及模板族审计，冻结不泄露的新留出和 GT；覆盖角色、数值/单位、否定、上下文、未覆盖措辞，报告各类分母、正确/错误复用、保守回源及相对 G0 的损失。已暴露集合不能继续充当新终测集。

## 性能和协调边界

缓存侧相对 G0 的比较用于工程选型；保留全请求原生 TTFT、含回放零值的 ITL、Mock 工作单位 TPOT、观测窗口 RPS 和实际 RPC/服务 CPU。正式最低目标由同一最终配置的同期直连 D/G 联合验证：P99 至少降低 40%、全请求平均 TPOT 至少降低 30%，争取 50%/40% 或更高。尚未执行 D/G，不将历史代理 B 冒充直连 D。路由冻结；慢节点 NEW 由路由负责人独立诊断。

同机窗口只读状态为 `performance-window.json`；交接必须核对进程和明确消息，不能仅按 ETA 启动。源码和失败原始记录保留在本目录及当前实验树，不推送、不发布。

## 原归档功能回归与 v7 活动树状态

`repository-e2e-02/RESULT.json`：v6归档源码/二进制的原始 `tests/run-all.ps1` 退出1；vet、Go测试、冒烟、亲和、防击穿通过，结构/P1/P2/P4/SDK失败。不能将v6定向/full/race/单臂服务健康通过写为全套端到端验收通过。3 Mock和Gateway均正常停止。

结构门的25项问题来自原803/精简828归档不含既有文档/agent支持文件；从封存v1完整1219文件中恢复真实46项支持文件，含传递链接，保存在 `handoff/v6-structure-support-01/`，其中无Go/go.mod/go.sum且与原828文件不重叠。原v6 ZIP不改写；支持归档尚未跑结构重检。P2/P4身份头需按已有可信代理契约配置隔离测试，原dev collector还要求model_name=mock；首轮Mock指标标签未满足该条件。SDK依赖另需隔离准备。上述准备不等于重测通过，不改生产身份规则。

历史待测状态（已由上方v7封存/回归结果更新；服务验证仍待执行）：H触发后跨周期清理至L，并保持命中/新项/TTL/pin/Reset/预算；守卫识别句尾明确整数输出格式，但schema_only不等于数值事实证明。后续通过检查和新封存后才供集成。旧元数据搜索仅作历史证据，不能沿用排名到新状态算法。详细SHA/下一步命令在 `E2E-AND-V7-PENDING.json`。

## v7 新模型与功能回归结果

`v7-stage/REPORT.md` 和 `FUNCTIONAL-AND-SEARCH.json` 绑定新语义 coarse-04/refine-03/fine-04：540/1596/2479个加权配置，另各4对照；新动作轨迹及Pareto详见表。这些只是八场景11304事件的元数据回放，不是实测性能、实际平台收敛或最终留出。旧模型原件保留，不混用排名。高复用代表含容量写拒绝1571，边界/代价均不得隐藏；没有采用参数。

隔离SDK：`e2e-dependencies-03/sdk-packages.zip` / `FILES-SHA256.json` / `FROZEN.json`，CPython3.12 win_amd64、17包、1357个非生成文件；只读复制后在独立runtime逐文件校验，PYTHONDONTWRITEBYTECODE=1。首次缺pip、第二次异常CPU解析器中断、第三次uv成功均留档，未改共享Python环境。

下一空窗验证新的M16探针并再跑原始run-all；然后必须继续Gref/至少三种可区分实测候选、真实生命周期、独立配对/两轮平台、辅助敏感性、memo隔离、新独立留出和可运行分库双实例，不能用当前模型回执替代这些缺失项。

## 完整工程对照配置（非终测提名）

`control-profiles-v7/FROZEN.json` 绑定G0、guard-only、Gref及三个模型方向的完整有效配置/源代码/二进制/初始库/原池SHA；未运行，不采用。Gref明确为idle/(1+decayed_frequency)、D=.30/L=.65/H=.8；共同guard和publication-wait，query_memo关闭。该完整配置可供memo线另行绑定私有端口；不得把Gref命名为G0或把它当最终候选。

## 答案交付接入与当前窗口

`qualified/v8-answer/QUALIFIED.json` 已独立核对答案线 delivery/source.zip 的831文件、全量/构建/结构/race源码图与二进制。源码ZIP `63f4d5ae6d031f31d88277a79cbb0b8d1c86aa18b01222749ac07e366b20b3d9`；二进制 `0b2c6ea297845cd0e48ae37d0667e507bbbc62933183ced98cf973aab22d892e`。原v7淘汰/生命周期/模型搜索源文件SHA一致，后续单实例专项使用该确切二进制；未覆盖当前工程源树，未启动服务。

根任务现仅推进单实例H→L、删后再访问/重启、持久化故障与参数收敛。`run_partitioned_lifecycle.py --single-instance` 已准备，尚未派发/执行；双实例可选路径也尚未执行，专线可复用三个夹具脚本，不能写成已派批次。replicas线负责双实例，共享集合未实现。e2e线负责公共run-all，新组合版本门禁不由根任务重复运行。memo线可复用`control-profiles-v7/FROZEN.json`完整Gref/guard对照，再绑定新来源/私有端口形成新SHA；Gref不是G0。

`analysis/window-return-06.json` 已将单次约12分钟组合窗口交回路由线：答案合并门禁后四臂G-R0/G-WC08；根任务仅轻量准备。所有已排专线继续等待明确交接，跨阶段仍占有，实际返还后接回。

## v8完整工程对照（未实跑）

`control-profiles-v8/FROZEN.json` 将六份原完整配置逐字节绑定答案交付v8的831文件和已测二进制；每份配置SHA与v7相同，未改变安全门、TTL、上下文、score/margin、D/L/权重、预算或原池。新SSE修复不等于已修复泛化误拒；完整配置仍仅供工程分解，不是终测提名。memo线可引用该完整guard-only/Gref，再另冻自己的有效端口及功能配置。

## 下一窗口队列与独立开发探针

`analysis/parallel-window-queue-v8.json` 是排队计划，不授予启动权限。路由组合仍占有；其首个发压前控制器预热等待失败原件保留，已只准一次有界延长/新四臂批次。真实交回后根任务先跑单实例专项，随后按各请求逐次授予专线窗口，不能自行并发。

新组合E2E摄入指针在`handoff/single-instance-prepared-v8-02/E2E-INTAKE.json`，这里只读取封存元数据，E2E仍须自行核验。`development-guard-v8/semantic_answer_integer_development_test.go` 是四个独立新编物理任务的准入开发探针，带含单位正对照、合法整数、错误数值和格式负例；尚未编译运行，未由此认定48/60误拒原因。未读取盲测题/GT/生成器，不按此公开留出集开发或复考。

## 已封存M16自适应P1差异（仅解析通过）

`handoff/m16-adaptive-probe-v8-01/EXPORT.json` 与两文件 `source.zip`/before/after 原始字节/changes.patch，基于路由881文件组合包的确切M16 SHA。仅改 tests/p1-routing.ps1、docs/interfaces/tests.md；Go/module零差异，PowerShell解析0错误，真实P1仍NOT_RUN，交E2E专线统一执行。它不是完整源码归档，也不是公共run-all通过声明。

## v8单实例原生专项通过；双实例窗口已单独授予

`v8-native-lifecycle-stage/RECEIPT.json`/REPORT.md 绑定普通/故障原件：10→6实际删除4、删后重学7、重启L3、外来/无标签保留、正常排空通过。两次注入后台错误有独立记录，不写成错误为零。首次配置校验失败保留。根原双实例夹具从未派发，不冒称双实例已测。

`routecache-parallel-20261113/replicas/WINDOW-GRANT.json` 现授予单次native-replicas功能补充；根仅编辑独立整数误拒修复，不编译/开服务。memo/e2e/holdout-native继续按队列等待。开发探针baseline-01四个合法整数叶失败，四个带单位正对照/12负例通过；不能据此解释全部盲测48个误拒。

## v9整数合法准入最小修复已过工程门禁

`handoff/v9-integer-guard/EXPORT.json`、完整832文件source.zip及仅3文件changes.patch可供路由在v8答案交付上集成。独立开发4个合法整数由拒绝变为数值证明放行，4带单位正对照与21负例通过；全Go/build/structure通过，真实Windows race通过。门禁01的race日志命名碰撞发生于race启动前，原件保留；02只复用同SHA全量与构建、补跑真实race。

`v9-integer-guard-stage/ACTIVE-INTEGRATION.json` 已将答案v8与本M8修复精确集成到原活动源码，Go/module与已测832文件完全匹配，保留两项已封存M16自适应探针及原配置；所有新功能仍默认关、淘汰参数未采用。新的整数完整HTTP/缓存写后命中仍待专项；v8不变的生命周期/原unitful分支复用已实测普通与故障证据，不重跑相同批次。此修复不改变共享检索语法，也不声称0/180泛化或48/60误拒已全部解决。

## memo观测六文件已审核暂存，等待新组合验证

`handoff/v10-memo-overlay/EXPORT.json` 与 source-delta.zip 是根M8单一写入收口后的确切6文件：四生产文件仅新增计数与固定pprof lane wrapper，1个合同测试、cache.md三方合并保留v9整数合同。memo原882文件源码图与普通/真实race收据一致，初次Unicode临时路径失败保留；实际返回/无进程与端口已复核。查询memo仍关闭，4次查询vector_search4→1只是功能夹具，原生CPU/P99未知。新组合尚未构建/完整验收；应在E2E之前一次性纳入，避免再测试即将过时的源。


## v11 整数任务检索证明闭环

旧 v10 原生24请求原件保留：正确答案已存4条、重启索引ready，跨表述L3为0/4 missing_slot。v11按answer_guard实例能力独立重建完整矩形事实/明确物理单位/整数输出合同；不开启守卫时沿旧规则，持久化槽位不能授予能力，同答案不同事实不合并。不改变围栏、完整上下文、TTL/version/Reset/cancel、0.7/0.06、查询和8秒预算。

handoff/v11-integer-reuse/EXPORT.json 绑定完整Go/build/structure、真实race和同脚本/config/24消息原生复测：L3为4/4，坏复用0，8次exact与4负例正确，6服务退出、两gateway exit0正常排空。qualified/v11-integer-reuse保留实际835文件/native binary；交接source.zip仅覆盖已封存M16两脚本，生产Go/module不变。六M8文件已精确集成活动源；未采用淘汰/memo参数，不外推泛化/性能。最终最小组合将只加2 M7_test及46非Go结构支持，原始run-all/新独立留出与真实参数收敛仍待执行。


## 最小v11组合已绑定；公共原始run-all进行中

路由qualified-minimal-v11-01完整883源/19aa与BUILD/结构/cache-api-routing真实race源码图逐项复核；重建binary等于原生24例受测0f355，生产Go/module不变，故不重复该原生负载。根qualified/v11-combined-functional留绑定。独立E2E旧新配对25/25通过，最终私有源inal-minimal-v11-05同图，仅JSON序列化manifestSHA不同。当前原始run-all第一次实际调用已启动，fullGo/vet/SDK/所有接口套件尚待实际结果/四服务关闭，不冒称公共门通过。

M8确切补丁handoff/v11-integer-reuse/changes-exact.patch20,823字节，PATCH-REPLAY.json证明在六文件基线上以git -c core.autocrlf=false apply重放后SHA全等受测；初版文档换行扩大patch及默认Windows autocrlf重放失败仍保留。未改变源码或新触发测试。


## v12排空新证据与私有修复（未集成）

历史13个臂join后pending2–153不为0，v11空队列专项及真实公共E2E保留原范围，未覆盖积压。根只接drain-audit B，不叠A，私有 development-drain-v12/candidate-01/source 基于19aa：accepted pending计数覆盖pop→track/Quiesce覆盖空隙；profile-only失败总数及首尾差值拒绝伪成功；8秒内的requested事件支持确定性失败注入。首轮新回归实际复现Reset前队列回写1PUT；accept代号/处理与Put前复核及独立publication gate修复排队和embedding中Reset。旧Quiesce停机语义保持。

candidate-check-01失败保留，02/03定向通过；race-check-01真实Windows race通过新drain/旧Quiesce/Reset/整数证明/querymemo。活动源v11未动；E2E仅在自己目录写严格三个signal测试文件，覆盖真实12PUT、共享8秒超时、embedding503、Put503及真实退出，尚未交接运行；新组合将另绑，不以窄回归替代signal或泛化/性能。

answer followup旧v7单次Go0/304开发观测已归还，未知槽位与review原因只对自有样本成立。holdout首批qdrant.json配置未加载，业务0、已清场，候选结果NOT_RUN；yaml-v4支持仅离线封存。取消计量功能12场景过，但do_start别名覆盖12/12使严格时间分析失败，原件保留；v2修复等新票。replicas旧v8 .yaml补充产出PASS，等待根核验实际归还；共享集合不宣称支持。Root真实D/L/weights/独立重复与新终测仍保留，未采用任何优化配置。
