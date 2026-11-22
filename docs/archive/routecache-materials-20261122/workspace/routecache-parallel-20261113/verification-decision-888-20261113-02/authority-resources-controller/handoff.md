# 最终888 authority、资源与控制器交接

本轮完成了真实来源图、33根资源方案、未签发nonce方案、新控制器绑定与精确独占只读票申请。**未获得或执行真实机器票、未建立新authority/卷/正式controller、未发HTTP/Go/native负载。正式仍NO_GO。** 旧07包及R13/R14/ledger保持原字节。

## 真实来源与可绑定身份

| 工件 | 已做实的内容 | 权限边界 |
|---|---|---|
| `AUTHORIZATION-SOURCE-GRAPH.json` | 37个来源/引用记录，所有绑定SHA匹配；实际R13批准、原reply、继承与关闭来源 | R13批准只属于旧封包/旧组；R14是模板 |
| `CONSUMPTION-REGISTER-READ.json` | 30份精确本地登记文件、5个真实invocation marker；记录包范围和SHA | 不是全局签发登记；查无碰撞不等于预留 |
| `NONCE-PROPOSAL.json` | `db7851d3c67f48a7822631d409d26ac4`；所有新目标当时不存在 | 仅`UNISSUED_PROPOSAL`，official_nonce/grant/issuer均null；未签发、消费、预留 |
| `CONTROLLER-IDENTITY-BINDING.json` | 实际R13的17模块原字节副本+888关闭适配器，当前原件及副本SHA逐一核对 | 文件身份已绑定；新正式PID/创建FILETIME/SID/实际grant仍null |
| `DESIGNATED-INTERPRETER-BINDING.json` | 原finance-packet指定venv Python、pyvenv.cfg、psutil源码/原生扩展路径与SHA | 观察者Python314不是正式controller；保留指定解释器`-E -S -B`，不能以去掉`-S`解决问题 |
| `OS-IDENTITY-POINT.json` | 实际观察者PID/创建时间/映像SHA/SID、ACL、卷/分区及进程点值 | ACL/SID/管理员owner/目录存在均不签发authority；不是restricted token证明 |
| `RETAINED-PROTECTED-MANIFEST.json` | R12保护manifest真实文件，SHA `1fd12a9d2777ba0a70c7213b3706f369fbc77b031911abb6ccfe26e9d8961c3f`；旧nonce `ecd6962d0b13dac97d287eca1341df65`，18卷 | 旧`MOUNTED_NOT_ACCEPTED`内容不是当前挂载或新888许可 |
| `RETAINED-VHD-IDENTITY-COMPARISON.json` | 18个R12 backing的当前fileID、EOF和512B footer全部与保护manifest相同 | 没有重hash整VHD，不宣称整盘内容相同或已准入 |
| `RETAINED-VOLUME-PRESENCE-POINT.json` | 18个旧GUID及旧mount与当前只读provider逐项比较：均未列出匹配 | 仅provider点查，不据此断言物理detach；不复用旧卷 |

普通用户实测SID与原计划SID相同：`S-1-5-21-579795416-3976474933-1047004540-1001`。R12旧authority由Administrators拥有；R13 authority不存在；这些观察不授予本组任何新权利。

新目标均是可审阅的**未创建提案**：

```text
execution workspace/routecache-opt-20261103-01a19fb2\final888-execution-20261113-02-db7851d3c67f
backing   上述execution\disks
mount     local-input/20261113-02-db7851d3c67f
authority 上述mount\authority
probe     local-input/RouteCacheWriteProbe-db7851d3c67f48a7822631d409d26ac4
```

真实owning决定须确认这些精确根或给精确替换。新目录普通读写权和父目录owner不能替代authority或probe隔离资格。

## 新绑定包

`controller-review/`保留实际17模块和原关闭适配器字节，9个PREP_ONLY绑定已改为新提案nonce、新C挂载路径和新33根scanner来源；实际inspect为`VALID_REVIEW_ARTIFACTS_NOT_ADMITTED`。首次C32 G失败的实际HostController离线回放已保留，无后续替补/重试，模拟不是实物运行。

G仍唯一原字节 `e657f10fe57edbad276153b60684f8d4793944360a0ff9935617de2730e85fe7`。cee94168源ZIP、d055 gateway、28ea Mock及既有48k来源重新核SHA。D直连同19001/19002；G单18090到同双Mock；DeepSeek33BV3/同曲线和seed。三对C32按DG/GD/DG、各600秒、逐对TTFT P99下降40%/全请求平均TPOT下降30%，冲刺50%/40%；C64原义务和保护1030秒独立，不充C32配对。

`legacy-volume-tools/`为16个旧工具原字节副本，`PROPOSED-VOLUME-BINDING.json`列18个完整新目标和原geometry。旧restart_entry/restart_authorization/scope及finance/admit仍具有R13硬编码约束；**本包没有伪称它们能以新身份正式执行**。拥有者须在真实决定后落实新组派生：新nonce/根、历史消费链、33根及absence政策、财务具体金额/初始ledger、quota、工具表、seal/plan/index/bindings和真实controller组成重新封存，且保留旧失败门与`-E -S -B`。review入口的execute继续硬拒绝。

## 已完成资源事实与剩余票

点查107个明确根/已知backing，不是递归库存。RAM可用24008634368 B；E盘free39523360768 B；原始时间见POINT-METADATA。OS点查时间2026-11-13 20:31:19北京时间，当时11个相关进程，包括正在运行的cap16-screen-02、gateway、4 Mock与AIPerf。未干预或重新刷新它们，未执行稳定RAM门或完整盘点。

33根方案保留旧根，补路由/cache/parallel、历史execution/mount和新目标。原16行中的重复不丢历史记录；scanner对实际文件ID去重。`venv/tiktoken-cache/uv-cache`排除保持原样。必需base根缺失即FAIL；历史/提案动态根缺失须前后最近已存父handle witness一致，存在就扫描，不静默漏根。新政策必须在票内明认，产生的是资源事实，不是正式准入或连续上界。

`RESOURCE-WINDOW-REQUEST.json`最新SHA：

```text
b5f53e988cae5a7a767a6bd67065b900da0a07fdabf7cb038d5cdd3a27184a9d
```

`ROOT-SET.proposed.json` SHA `3c81dbb22a142830e9073a77a7b3ed3be789150750a36a1dd5c616539f239d69`；`MACHINE-TICKET.schema.json` SHA `9d10afad51748fbc7dc5bf7fa5c9b13b678e14decc8e5985fbd2ab71822c5319`；wrapper SHA `6048de4433d6d5b0dd885c4fc5b9a19c979894ff0ac505adffd860d1c0dafee2`。原v1请求及预审修正说明保留，v1不得执行。

只申请**一次60秒独占只读资源事实窗口**：单scanner45秒，RAM≥13.5GiB/30秒/31点，gap与last-age≤2秒，同一60秒；55秒开始自有child截止收口，余5秒回收；无重试。必须先由其他性能线正常归还，不能由本成员停止/暂停它们。

签票者锁总协调`01a1d26f-bfb4-7330-a17d-5cbcddcda329`，recipient锁本执行成员`01a1d356-9c11-77a0-9a3b-4a2cebde4bcd`。票须绑定request/code/scope/schema、33根/absence/exclusions明认、一次/60秒/有效期≤5分钟、确切独占时段、所有其他线正常归还和实际decision source。

实际decision source必须来自该总协调真实消息的规范化封套，source=`actual_codex_coordinator_message`、source_thread_id、recipient_thread_id、message_id、ticket_id、request_sha256、decision=`ISSUE_EXCLUSIVE_READ_WINDOW`、raw_tool_export={path,sha256}。必须保留真实read_thread工具原件，并由可信路由提供**out-of-band票SHA**。本地JSON字段校验只是字节与路由绑定，不能证明任意自己写的文件有授权；本组未生成这类真实封套或批准。

所有落盘文件有固定包络：inventory64MiB；独立原始异常JSON256KiB；stderr JSON256KiB；RETURN1MiB；run CLAIM16KiB；私有replay claim16KiB；**最坏合计68714496 B**，小于128MiB。异常和stderr最多各保留64KiB原始prefix，保留原总长度/完整SHA和truncated标记；无无界stderr文件。子异常不依赖丢弃stdout；库存缺失/错误不能替成空成功。归还要求子进程真实退出、stderr reader无inflight；forced自有截止或超时保留为FAIL。

精确CLI（仅拿到真实票及可信外部SHA后才可用；下列不是授权）：

```powershell
& 'local-input/python.exe' -B `
 'workspace/routecache-parallel-20261113\verification-decision-888-20261113-02\authority-resources-controller\resource_window.py' `
 --execute --ticket '<总协调真实票绝对路径>' --ticket-sha '<可信路由提供的票SHA256>' `
 --out 'workspace/routecache-parallel-20261113\verification-decision-888-20261113-02\authority-resources-controller\read-window-01'
```

默认`python -B resource_window.py`只inspect，未带票的parent/内部child都拒绝。任何未获准的真实运行不在本任务范围。

18个新固定VHD实际geometry合计**3806340096 B**。旧3990953984B growth只为旧R13参考；新host输出/authority/其他线增长未冻结，完整新growth上界UNKNOWN。非原子scan、点值与初始门都不能冒称持续边界；需未来实际volume bitmap、增长上界及原生前/中资源门。旧26GiB及只属于R13的30GiB都不能自动成为新组quota。本票不申请增quota或执行正式负载。

## 验证与下一决定

16项新离线边界测试通过：错issuer、错recipient、任意本地文件假authority、R14模板、错误外部SHA、无票parent/child、旧根/新9绑定、17模块、未签发nonce、旧manifest不转移authority、stderr截断与全摘要、真实异常有界原件、所有输出聚合上限。`BOUNDARY-TESTS-FINAL.log`及显式OFFLINE_FIXTURE错误件保留。真实资源scanner调用0，稳定RAM采样0。

`DECISION-BOUNDARIES.json`把尚需拥有者决定绑定到具体根、controller/解释器文件、实际nonce、票、费用/费率原件和quota。全核账交finance成员；本线只交真实来源，不另做核账。原币金额、费率、计费规则、当前实际余额/新缺口仍待其原件；60秒wall、名义issue、模拟9800均不收费。旧C64保护1030秒不能挪给C32。

只向验证与验收组长交票申请和最终材料，由其向唯一总协调申请；本线不直接跨组沟通。下一提示词见NEXT-EXECUTION-PROMPT.txt。
