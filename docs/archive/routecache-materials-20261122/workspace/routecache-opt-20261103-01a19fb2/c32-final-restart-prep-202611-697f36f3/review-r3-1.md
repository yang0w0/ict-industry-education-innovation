# R2 零业务探针包 v2：放行前截止复查

状态：`READY_FOR_ONE_ZERO_BUSINESS_PROBE_DECISION_NOT_EXECUTED`。当前消息仅完成离线修订；没有真实 RunAs、建卷、转拨或 AIPerf，账本未写入。旧探针 FAIL、两次建卷失败、B24、WIP 和 R2 离线副本执行保护均保留。

## 1. 本次修订

在 `probe_chain_live.py` 的 **SELF/PAIR 公共放行点**，紧贴 `helper-release.json` 写入之前，重新检查原 wall 和 monotonic 截止：

- 任一到期：返回 `TIMEOUT`，`helper_exit={'attested':False,'exit_code':None,'reason':'ORIGINAL_DEADLINE_EXPIRED_BEFORE_RELEASE'}`，关闭自有句柄，保留 `selected`、`parent_chain`、`snapshot` 等已取得观测，并记录 `pre_release_observation.release_skipped=true`；不写 release。
- 未到期：才设置 `chain_verified` 并写 release，随后等待 helper 独立退出。
- SELF 的 launcher 句柄不属于 observer，仍由 parent 管理；PAIR 的 child 句柄会被关闭。

新增回归 `test_parent_query_late_before_release_is_timeout`：快照按时完成，`parent_pid` 最后一次查询返回后时钟跨过原截止。旧 live 代码返回 `CHAIN_VERIFIED_EXIT_UNKNOWN` 且写 release（红色，`PRE-RELEASE-RED.log`）；修订后返回 `TIMEOUT`、release 不存在、helper exit UNKNOWN（绿色，`PRE-RELEASE-GREEN.log`）。

## 2. 新计划与绑定

- 计划：`PROBE-PLAN.json`，7965 字节，SHA `84f941a773c3a7fd2929a8c437189905715467bf0e1dd26abc215ccfba65338a`
- 旧计划 `cedf6071...` 已归档为 `PROBE-PLAN.pre-release-deadline-fix.json`，标记 `SUSPENDED_NOT_EXECUTED_ARCHIVED`；不再被唯一入口接受。
- 唯一入口：`probe_parent.py`，SHA `02a0618abdef2b3be84e3f3b126f097036e02d2dc9d6017bdcfac0fea377035a`
- live observer：`probe_chain_live.py`，SHA `9f890576560a10e38c8f621e2d68ac73966f7cab02988bfd2c015f194ceec594`
- 其余绑定文件 SHA 见 `PROBE-PLAN.json` 和 `PACKAGE-RECEIPT-v2.json`；受信解释器、`volume` 工作目录、账本 `d2c3bc...` 未变。

## 3. 离线结果

| 命令 | 结果 |
|---|---|
| 旧 live 代码 + 新回归 | **FAIL**（`CHAIN_VERIFIED_EXIT_UNKNOWN` != `TIMEOUT`） |
| 修订 live 代码 + 新回归 | **OK** |
| 包内全部测试（R2 27 + live 13 + 完整入口 4） | **44/44 OK** |
| 唯一入口 dry run | `DRY_PREPARED_NOT_APPROVED`，RunAs=0、WinDLL=0、ledger=0 |
| 审批 dry run | `DRY_NO_PROBE_APPROVAL_CREATED`，RunAs=0、ledger=0 |

日志：`ALL-OFFLINE-TESTS-v2.log`、`PRE-RELEASE-RED.log`、`PRE-RELEASE-GREEN.log`、`DRY-ENTRY-v2.log`、`DRY-APPROVAL-v2.log`。输出根和审批目录仍不存在。

## 4. 精确命令

审批 dry run（已执行）：

```powershell
cd 'workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-prep-20261107\runs\launch-diagnosis-20261107\probe-package-r2-8a4b4143e68e039a7c4edbb4f684b8ca'
python -X utf8 -B record_probe_approval.py --plan PROBE-PLAN.json --approved-plan-sha256 84f941a773c3a7fd2929a8c437189905715467bf0e1dd26abc215ccfba65338a
```

唯一入口 dry run（已执行）：

```powershell
python -X utf8 -B probe_parent.py --plan PROBE-PLAN.json --approved-plan-sha256 84f941a773c3a7fd2929a8c437189905715467bf0e1dd26abc215ccfba65338a
```

未来实际执行（仅在用户明确回复后；本轮未运行）：

```powershell
python -X utf8 -B record_probe_approval.py --plan PROBE-PLAN.json --approved-plan-sha256 84f941a773c3a7fd2929a8c437189905715467bf0e1dd26abc215ccfba65338a --reply <actual-reply.json> --approved-reply-sha256 <actual-reply-sha> --record-actual-reply
python -X utf8 -B probe_parent.py --plan PROBE-PLAN.json --approved-plan-sha256 84f941a773c3a7fd2929a8c437189905715467bf0e1dd26abc215ccfba65338a --approval actual-probe-approval-8a4b4143e68e039a7c4edbb4f684b8ca/actual-user-decision.json --approved-approval-sha256 <approval-sha> --approved-script-sha256 02a0618abdef2b3be84e3f3b126f097036e02d2dc9d6017bdcfac0fea377035a --execute
```

实际回复必须来自用户的新消息，内容为 `执行一次该零业务探针`；`ACTUAL-REPLY-TEMPLATE-v2.json` 是形状模板，`PENDING-APPROVAL-TEMPLATE-v2.json` 是 `is_template=true`，都不能作为批准。

## 5. 时间与费用

- 60 秒封顶；work 40、observe 50、account 60；无转拨。
- 当前累计 65432、未预留 8345、保护 11623、C64 专项 1000。
- 单次收费后：累计 **65492**、未预留 **8285**、保护 11623、C64 专项 1000、活跃预留 0。
- 无建卷、无业务、无 AIPerf；旧 FAIL 和 R2 离线保护保留。

## 6. 待决事项

包已可审阅。请只在下一步决定：**执行一次该零业务探针**。收到新明确回复前，不记录实际批准、不激活唯一入口、不写账本、不执行 RunAs。
