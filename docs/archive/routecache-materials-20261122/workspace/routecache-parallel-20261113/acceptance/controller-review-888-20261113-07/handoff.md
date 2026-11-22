# 致验证与验收组长：最终888正式控制器审阅包

已落地一个可执行审阅包：**原控制器/worker/一次性入口等17模块的字节副本、单一完整G候选、九阶段绑定与六臂正式计划、实际CLI干运行、失败策略验证、888排空日志适配器及实耗来源索引**。正式仍NO_GO；本包未产生批准、未启动Go/服务/HTTP/负载、未写原控制器/ledger/票。

**最终包：** `review-1794571421138540600/`。原准备版本与一次真实日志回放失败的审阅件均保留；仅本包为本次最终交付。总清单见根目录 `DELIVERY-SHA256.json`，最终ZIP见 `controller-review-final888.zip`。

```powershell
& 'workspace/routecache-parallel-20261113\acceptance\controller-review-888-20261113-07\REVIEW.ps1'
```

默认只检查现成审阅工件。`-Action simulate -Scenario 'worker:c32-p1-g'` 可重放首错即停策略。脚本不暴露真实执行选项；直接调用审阅控制器的 `execute` 也会在任何后端构造前返回拒绝、退出2。

## 核心工件和SHA

| 工件 | 内容/SHA256 |
|---|---|
| `BUNDLE.json` | 静态审阅源、配置、绑定与新增来源的身份表；`108cbe9da65f2aa8d960d7b5ae5a9a490cdcdff99446272c44056028a08093ab` |
| `PLAN.json` | 真正的串行阶段、时钟、角色、计量和失败规则；`99e6df8a3b423d680f13b07e1f6297d1430590f974a2a5ae2b81a6cdb0406390` |
| `review_controller.py` | 审阅入口及888关闭证据适配器；`8f4d7dafd9ce43b9c0ea7dcdc043c8dee1cf7e62f6dfe2efb38dcabccabf8a7e` |
| `config/G-full.proposed.json` | **唯一完整G候选**；`e657f10fe57edbad276153b60684f8d4793944360a0ff9935617de2730e85fe7` |
| `legacy/executor/` | 原R13普通host、worker、profiles、admit、财务、provision、一次性入口等17个原字节模块，来源及SHA逐一在BUNDLE列明 |
| `bindings/` | diag、6个C32、2个C64的完整PREP_ONLY绑定；新888双binary、角色argv、4个prime、资产/数据目标、日志上限及deferred运行证据 |
| `PROFILE-RESOLUTION.json` | 已实际解析8条原生命令：六C32固定32/600/120/4workers/2RP/48000；保留C64原注册形状。无AIPerf执行 |
| `ACTUAL-LEGACY-CLI-DRY-RESULTS.json` | 原样worker CLI的diag/D/G三次实际DRY_RUN_ONLY，均无service/HTTP/token/volume调用 |
| `LEGACY-WORKER-DRY-RECEIPT.json` | 九个原worker绑定/操作表干检 |
| `CONTROLLER-SIMULATION.json` | 实际复制的HostController驱动离线后端，九阶段串行完成 |
| `CONTROLLER-FIRST-FAILURE-SIMULATION.json` | 在首对G失败后，后续臂NOT_RUN、一次end_session、一次finance_close、无替补/退款的离线轨迹 |
| `DRAIN-ADAPTER-ACTUAL-LOG-REPLAY.json` | 4份已关闭的同888真实signal日志重放：3个负控拒绝、成功控接受24.3272ms/零pending |
| `RUNTIME-PROOF-REQUIREMENTS.json` | 真实库存、稳定RAM、连续界限、volume/token、业务/停止、财务及实际授权的精确未绑定槽位 |
| `OWNER-INTEGRATION-REQUEST.json` | 可直接审阅的代码组合方式与最小拥有者决定，不生成批准材料 |
| `REAL-METRIC-MANIFEST.template.json` | 六臂真实结果映射模板；实际invocation/fileSHA仍null，不能拿模拟结果填为真实成绩；复用既有独立指标复算器 |
| `SOURCE-INDEX.json` / `NEW-WORK-DELTA-CAP16-05.json` | 新源码审查、1670次新失败批次实耗及原始回执的来源/SHA |

## 已固定的方案

- 同888源码 `cee94168d49b1dbe9afa262c215d87419668d36e92fde8a52116f36513cbef51`、gateway `d05564b1e59aecfb18ee092b2a735d7c5897767816e6ca5d6efeb563a885e996`、Mock `28ea7e8989df5a69216199d68466ab87065b913eb5fc9ffb084a9d7ed676681a`。
- 原48k requests/labels SHA重核；不复制或改写原请求，不打开新的792盲测集。D直连19001/19002，G单网关18090，G上游就是同两个Mock；各Mock曲线、seed及argv在D/G逐项相同。主模型的直接请求及G backend_model均对齐DeepSeek33BV3。
- 正式C32为D/G、G/D、D/G，六臂各600秒发出、120秒grace、4个prime单列，逐臂独立进程和私有数据；不用在线Reset建立干净基线。工程B不映射为D。
- 原框架还包含provision、diag及两个C64，审阅中保留该注册契约与独立C64专款，未私自删阶段或挪用1030。正式三对成绩只来自六个C32臂；本包不使C64或其他阶段变成已获准任务。若拥有者改变旧阶段义务，必须明确改契约/预算并重封。
- 每对同时原生全流量TTFT P99降≥40%、全请求等权平均TPOT降≥30%；冲刺50%/40%。回放零值保留、合池不能覆盖单对失败。回源TPOT、回放比例、P50/P95、错误/取消/错误复用、各节点队列及资源另报。
- 完整G基于888中既有formal配置，冻结为唯一提案：L1/L2(memory)/L3 enforce；score/margin提高到0.7/0.06、guard4096开启、complete_replay及有界资源显式固定、memo/eviction关闭。原配置安全边界保留；未启用live_fanout或投机。这是**待拥有者确认的单一完整提案**，并非已采用或原生配置/完整L3资格PASS。

## 控制器与关闭门已经做到哪一步

实际使用复制的 `HostController` 类执行审阅，没有另写一套简化阶段循环。其现有RPC序号、九阶段串行、首次错误锁存、一次结束及财务关闭逻辑均经过可运行的离线后端。离线后端只产生明确标记的synthetic attestation/PID/时钟和legacy费用计数；`PASS_EXECUTION_ONLY`只属于这份模拟，**不证明物理Windows、计费、资源或真实性能通过**。

新增 `ClosedEvidenceAdapter` 是纯关闭后读取扩展：未来拥有者可将它包在其实际已准入的NativeBackend外，不构造或启动后端。它按绑定的关闭stdout读取888结构化事件，要求恰好一次drain request/成功ack、HTTP已排空、worker已join、pending/active/新增profile失败均0、非forced、总预算≤8秒；缺失/重复/失败/未知值均拒绝。真实启动文本允许保留；损坏JSON或关闭事件文本不能被跳过。

首次实际日志重放误把启动横幅当损坏JSON而拒成功控，失败审阅件 `review-1794571231748211300/REVIEW-ATTEMPT-FAILURE.json` 及原代码保留；修正后四份原始已闭合signal日志全部得到预期结果。没有重跑signal或放宽零队列/失败差值/8秒要求。

旧R14“批准后再派生入口”的记录只约束其旧正式包。本次按当前明确任务在隔离审阅副本落实代码、绑定和干运行，不改R13/R14正式源，不冒用旧nonce，不把该规则当作留下空白工件的理由。实际官方组/nonce/保护根/执行封存及准入仍须拥有者落实。

## 离线验证

`OFFLINE-TESTS-FINAL.log`：**16项通过**，0.512秒；覆盖实际旧控制器顺序、六臂新状态/prime分母、失败不重试/替补/退款、prearm拒绝、进程退出0但pending非0拒绝、RPC错序不重发、实际worker拒绝PREP执行、时钟不重给、D/G拓扑/Mock同构建、配置篡改、8个CLI解析、review执行拒绝、8秒/失败差值/缺失/重复事件以及4份真实关闭日志重放。

另有三次原worker CLI干运行、一次实际review执行拒绝(exit2)、原17模块字节来源核对。没有Go、服务、HTTP、普通token或volume API；真实ledger/旧标记/待批R14资料前后SHA相同，见 `OWNER-READONLY-PROOF.json`。

## 实耗归属与当前资源边界

`WORK-AND-GATE-REGISTER.json`与新supplement已经分列：

- 最终888 E2E：原RESULT已PASS，251.89秒是脚本wall，**费用UNKNOWN**，不自动收费/退款。
- 旧v7 native留出：两臂各60 seeds+576 queries，共**1272**业务请求；真实return已释放，安全/健康过、效用失败，旧a5fe/3abe版本，不能当888证明；费用仍待核销。
- 新888 cap16-05首R0：原AIPerf退出0、export完成，**1670**请求/60秒；批次在后处理duplicate `invalid_delta_role_packets`失败，候选0、有效配对0，已归还。原FAILED/COMPLETE/receipt/aggregate及恢复索引已列SHA；不是“没有发负载”。
- 旧本地表仍36尝试/35完成/2100秒，未包含该新R0。可证明的两份来源合计名义发出2160秒，但它不是收费额或完整七线总量；不得重复计数。共享依赖、prime、失败、清理及其他真实工作仍由拥有者核销。

真实owner ledger仍为144277B/SHA760975…、累计66072，旧余额8540/保护10758/C641030/活跃预留0。**当前准确费用、可用余额与新预算缺口UNKNOWN**。审阅保留的9800（230+650+7890+1030）仅旧有限计划参考；模拟计数9800不是实际收费或新批准，不据旧230秒申请转拨。

20:03:44快照：E盘free40014073856 B，旧free门38350692352 B，点值余1663381504 B；RAM单点25859354624 B。它们不构成当前完整库存、30秒稳定RAM或连续界限PASS。`FULLSCOPE-PROPOSAL.json`保留原根并新增缓存/路由/整个并行目录；真实保护authority/probe/运行根、冻结增长、scanner精确scope和大模型/依赖SHA重核仍需未来独占资源窗口。未做全库扫描或新上机申请。

源码审查 `网关优化审查-最终888.md` SHA `b2dd1cfeb825f0a235f86a6874276b8d35fbe547e1a88f64334c13eca6abbde6` 已复制并加入SOURCE-INDEX。表24口径已纳入PLAN报告项；表23/25/26就绪、Reset在途写回、保真文本键只登记后续回归，没有扩大为本次修复或运行。

## 给拥有者的最小精确缺项

1. **确认单一G配置SHA e657…及这套双Mock曲线/统一模型别名**，或交一份完整替换文件；完成其原生typed配置及真实完整L3资格验证。本线已有文件，不再等待抽象“给个配置”。
2. **决定实际官方组/未消费nonce、执行/保护挂载/authority根及controller身份**，据17模块副本+新增关闭适配器构成可审阅官方包，补真实volume/token/业务/停止及组合证据。审阅nonce和普通E盘提案路径不是这些身份。
3. **核销所有真实工作，固定当前有限费用和funding**；旧R13已消费，R14仍旧源待批模板，不升级为批准。是否保持旧C64阶段义务/专款须明确，不自行挪用。
4. **给出未来独占资源实证窗口及完整根/增长/连续界限**。不以工程/E2E/holdout票代正式票，也不由组长身份推定授权。
5. 在上述实际可执行包和具体数额可审阅后，才对确需的新一次性真实批准/转拨/配额提交最终决定。此刻不向用户凭空申请确认；不启动正式D/G或PPU。

真实PPU/Qwen范围不变、仍未测。下一步可复制提示词见 `NEXT-EXECUTION-PROMPT.txt`，组内仅交验证与验收组长。
