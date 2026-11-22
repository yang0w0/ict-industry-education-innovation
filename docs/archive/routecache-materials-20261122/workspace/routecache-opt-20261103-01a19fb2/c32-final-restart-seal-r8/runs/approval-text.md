# R8 正式封存组：待用户审批原文

计划 SHA256：`f1313b5f870e1fc13dd3128b8a9c3e824f79b7e20f0ddd2982ce7f3df9a2dad4`

请回复以下问题（仅需一次实际批准；本条不是批准）：

> 是否批准 R8 正式封存组（计划 SHA256 `f1313b5f870e1fc13dd3128b8a9c3e824f79b7e20f0ddd2982ce7f3df9a2dad4`，seal SHA256 `3e10f11191107200d8c75ced700830d573ba30ea8805e930990e9a6d92b87dee`，nonce `503051fed1fed846827517e1aa4e8ecf`）：仅从保护余额新增转拨 **470 秒**（保护 11623→11153、未预留 8165→8635），并授权使用新封存组进行一次正式验收，包含一次建卷尝试；建卷取得 exit 0、两份 18 卷清单一致并通过权威校验后，才按门串行进入 diag01 及后续八个阶段；无自动重试。完整计划上限 **9635 秒**；建卷失败时该阶段只收 **230 秒**并停止，不进入任何业务阶段；若全部消费，累计 **75247 秒**、未预留 0、保护 **11153 秒**、C64 0。原四项批准继承；已发生的 2787/230 秒转拨保留，不重复。执行前须重验旧请求前置拒绝、互斥、空间、稳定内存和账本；失败不退款、不补臂。你本条只请求这项新增执行授权。

唯一入口（批准后才会带 `--execute` 调用）：

```
workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe
  -E -S -B workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r8\executor\restart_entry.py
  --index workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r8\runs\pending-entry-index.json
  --approved-index-sha256 2dc4874ed0ff773d247ff9e878470963d561165e86857328c9c7ca65eebdb5ea
  --approved-script-sha256 fc57fac6a4aaac0523738ff9af52f6aff317f41759861d602ce346c9d702c0d9
  --approved-user-decision-sha256 <实际批准后生成的 grant 文件 SHA>
  --execute
```

说明：当前 `runs/PENDING-APPROVAL-GRANT.json` 是模板，`is_template=true`、`test_only=true`，任何 `--execute` 都会在收费、互斥和 marker 之前被拒绝。真实批准到来后必须生成实际 grant、更新 packet/index 并重新计算本计划 SHA；这些材料列在 `MATERIALS-AFTER-APPROVAL.json`。
