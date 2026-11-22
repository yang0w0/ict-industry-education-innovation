# R10 正式封存组：待用户审批原文

计划 SHA256：`ab0aebd5ebf46e390dc4cbb2b1f46264675c9fe2e64a6015f6b726f81e31776b`

请回复以下问题（仅需一次实际批准；本条不是批准）：

> 是否批准 R10 正式封存组（计划 SHA256 `ab0aebd5ebf46e390dc4cbb2b1f46264675c9fe2e64a6015f6b726f81e31776b`，seal SHA256 `6bf9a088d93a0fad1fcebc35d53769dcb4016d4c3d8780e336cb123cb7de953a`，nonce `36e92178dd61c1e5e6496eb8e6114a57`）：仅从保护余额新增转拨 **635 秒**（保护 11623→10988；其中 605 秒入未预留 8165→8770、30 秒入 C64 专项 1000→1030），并授权使用新封存组进行一次正式验收，包含一次建卷尝试；建卷取得 exit 0、两份 18 卷清单一致并通过权威校验后，才按门串行进入 diag01 及后续八个阶段；无自动重试。完整计划上限 **9800 秒**（建卷 230＋diag01 650＋6×1315＋2×515）；建卷失败时该阶段只收 **230 秒**并停止，不进入任何业务阶段；若全部消费，累计 **75412 秒**、未预留 0、保护 **10988 秒**、C64 0。原四项批准继承；已发生的 2787/230 秒转拨保留，不重复；R8 已撤回授权不再使用。执行前须重验旧请求前置拒绝、互斥、空间、稳定内存和账本；失败不退款、不补臂。你本条只请求这项新增执行授权。

唯一入口（批准后才会带 `--execute` 调用）：

```
workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe
  -E -S -B workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r10\executor\restart_entry.py
  --index workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r10\runs\pending-entry-index.json
  --approved-index-sha256 b2fee30bbe2f332bf6567e06dc59756eb5c76dd0c4e0ec1afbaac977cbafe353
  --approved-script-sha256 a1120cfa55a2db0ede9be64cd2f6a76da9e159676eebc9ff35b97d700698f49b
  --approved-user-decision-sha256 <实际批准后生成的 grant 文件 SHA>
  --execute
```

说明：当前 `runs/PENDING-APPROVAL-GRANT.json` 是模板，`is_template=true`、`test_only=true`，任何 `--execute` 都会在收费、互斥和 marker 之前被拒绝。真实批准到来后必须生成实际 grant、更新 packet/index 并重新计算本计划 SHA；这些材料列在 `MATERIALS-AFTER-APPROVAL.json`。
