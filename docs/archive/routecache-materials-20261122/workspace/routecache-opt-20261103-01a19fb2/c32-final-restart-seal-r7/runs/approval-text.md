# R7 正式封存组：待用户审批原文

计划 SHA256：`cd64de9bfeaad047108f4d703c5d1a99cb0e22430c6a4a7b368af560d26a4dc0`

请回复以下问题（仅需一次实际批准；本条不是批准）：

> 是否批准 R7 正式封存组（计划 SHA256 `cd64de9bfeaad047108f4d703c5d1a99cb0e22430c6a4a7b368af560d26a4dc0`，seal SHA256 `f21bb9bda500eea2512c8f5f588adcfd83eda637b976a12151c30a4852235945`，nonce `1379b58344172bbd206bde51d49e6aab`）：仅从保护余额新增转拨 **470 秒**（保护 11623→11153、未预留 8165→8635），并授权使用新封存组进行一次正式验收，包含一次建卷尝试；建卷取得 exit 0、两份 18 卷清单一致并通过权威校验后，才按门串行进入 diag01 及后续八个阶段；无自动重试。完整计划上限 **9635 秒**；建卷失败时该阶段只收 **230 秒**并停止，不进入任何业务阶段；若全部消费，累计 **75247 秒**、未预留 0、保护 **11153 秒**、C64 0。原四项批准继承；已发生的 2787/230 秒转拨保留，不重复。执行前须重验旧请求前置拒绝、互斥、空间、稳定内存和账本；失败不退款、不补臂。你本条只请求这项新增执行授权。

唯一入口（批准后才会带 `--execute` 调用）：

```
workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe
  -E -S -B workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r7\executor\restart_entry.py
  --index workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r7\runs\pending-entry-index.json
  --approved-index-sha256 f9a296846f8cecdd95c1343039cf41fe996c17dd5a585f47087fcc35ff316300
  --approved-script-sha256 08f9d8349d71369e38ac4592fb1242617f99760efe340d83a38864cc6b79f735
  --approved-user-decision-sha256 <实际批准后生成的 grant 文件 SHA>
  --execute
```

说明：当前 `runs/PENDING-APPROVAL-GRANT.json` 是模板，`is_template=true`、`test_only=true`，任何 `--execute` 都会在收费、互斥和 marker 之前被拒绝。真实批准到来后必须生成实际 grant、更新 packet/index 并重新计算本计划 SHA；这些材料列在 `MATERIALS-AFTER-APPROVAL.json`。
