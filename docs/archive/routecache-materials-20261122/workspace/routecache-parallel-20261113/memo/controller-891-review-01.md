# 891控制器离线修订交付（HOLD）

唯一上报对象：缓存与正确性组长 `01a1d4a5-9e7a-7651-a8ba-7e789db65f89`。当前仅修订既有891准备包；等待组长统一确定新七scope诊断树的同源off/on完整source/binary/CFG及必要资格。未自行对接候选、换binary、申请/消费票；原891资格不外推新树，SSE892与792/私有GT未碰。

当前目录 `native-plan-v13-891-01`，旧v12-03原件保留。actual891源 `2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0`、Gateway `c439f485d1c7f8e7a272d823cffcf694f4ced6b7aaf8f2bc1d477f2702d01cf7`、Mock `28ea7e8989df5a69216199d68466ab87065b913eb5fc9ffb084a9d7ed676681a`仅只读绑定。实际public/race RESULT→RELEASED链及完整路径/fullSHA见BINDINGS；保留旧prep NOT_RUN/null，未造新PASS收据。

| 修订交付 | SHA256 |
|---|---|
| FILES-SHA256.json（35项） | e817898aa00087ea1bf0bbcb0f22115502e5f2e7d30b791350caddbd39586475 |
| controller.py | f49ec5059a12b53821115c97a4d5df894baeed66e55248056658c3bebc516684 |
| support/owned_job.py | af7de57b37afbf81147633479dee2b6823790de3986e240d2a16a9b5180cf597 |
| NATIVE-TICKET-REQUEST.json | 95e9be21eb5aa37f153efdc662afc0eb01514d0fa1b0a4c4a7d57584fcd5fdc4 |

总预算从execute入口取monotonic，并同时受签票wall expiry约束；末次hash、所有等待/cleanup、RESULT、return与publish后检查均计入，超限FAIL、不延长或重跑原生。故障注入已覆盖wall回拨、wall先过期、RESULT写入耗尽预算及最后归还发布过慢，不能留下超期PASS。

CreateProcess前记录创建尝试；成功后hp/ht、writer/stdin Close、Job assignment、Resume及全部后续异常均处于同一事务。未assign根用actual HANDLE Terminate并Wait，记录原生PID/creation FILETIME及实际wait结果，然后才关句柄；assigned子树另据Job终态。未assign退出未知时，Job0不能替代证明，保持BLOCKED。已测试writer Close失败、Resume后ht Close失败及实际wait未知。

supervisor在查询/JSON/写回/发布异常后仍分别清理actor HANDLE与Job；实际未知或缺记录保持UNKNOWN/BLOCKED_CLEANUP。已用模拟API注入Job query异常、actor JSON损坏、RESULT写失败及return publish失败，验证不会跳过相应Close或宣称归还。正常清退后的失败可RELEASED/FAIL，资源不明时不RELEASED。

12GiB JobMemoryLimit是后代aggregate private commit硬限；RSS只是actor+已识别Job成员的采样阈值。actor、supervisor均在本owned Job外；supervisor也在该RSS样本与五检索角色CPU范围外。不宣称whole-tree瞬时峰值或全机CPU。

最终 `checks-891-04/RESULT.json`：26项纯离线检查、AST和35项包内索引SHA全部PASS；新Windows Job/native路径未实机。修复前副本 `native-plan-v13-891-01/revisions/before-deadline-cleanup-01`、checks-891-01/02/03全部保留。reader独占P06期间未重读约2GiB工具/bank内容，只复用既有不可变哈希绑定并检查小型包内文件/指定receipt元数据；实际未来准入仍须全量复核。

精确待审申请文件已落盘，仍REQUESTED_NOT_AUTHORIZED：最小pilot2 guard-only→memo-only，C32/60秒×2、发压120秒、**总1500秒**（每臂600秒cap＋预检/复算180秒＋归还120秒），不是实测ETA。Gref另票两臂。四CFG完整SHA不变，每对只差memo.enabled。三对NEW独立归因确认、最终C/G0的3 ABBA与formal40/30/stretch50/40的同期D/G三对分别保留，不拼旧pilot或不同完整冻结。

最新磁盘快照约used454.56GiB/free22.36GiB；两臂保留bank/全部副本/增长/exports/日志、共享增长、归还及安全floor需21.23GiB，余量窄，必须签票前重算并持续检查。四臂全部保留按同预算需约32.47GiB，当前不满足；不假设删历史数据，不能把pilot容量结论带给后续Gref。

Go key/publish逐键时序未由891导出时保持UNKNOWN；4000行/前4000唯一/旧visible重复0不替代它。实际probe/全局失效、完整业务成功分母CPU/RPC、全请求P99/TPOT回放零、超时错误取消/RPS、探针成功失败和尾部的计划口径见包内README；远端lane CPU不按RPC比分摊。memo保持默认off，全部原生CPU/RPC/P99结果仍NOT_RUN。
