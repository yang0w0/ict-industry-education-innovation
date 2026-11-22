# R11 正式封存组：待用户审批原文

计划 SHA256：`d3eb66976e87c68219c0e4c7ba0af853dd7110011483635c0405a4b808664a50`

请回复以下问题（仅需一次实际批准；本条不是批准）：

> 是否批准 R11 正式封存组（计划 SHA256 `d3eb66976e87c68219c0e4c7ba0af853dd7110011483635c0405a4b808664a50`，seal SHA256 `a6bae2fe289f85486ea8319755b751d0e2aa1d364640c147af20f8d00a0b580e`，nonce `95374a6d24730ce438f0fdb2ef919d84`）：仅从保护余额新增转拨 **230 秒到未预留**（保护 10988→10758、未预留 8540→8770；**C64 专项 1030 不转**），并授权使用新封存组进行一次正式验收，包含一次建卷尝试；建卷取得 exit 0、两份 18 卷清单一致并通过权威校验后，才按门串行进入 diag01 及后续八个阶段（6×C32 臂、2×C64 臂，直连对照 vs 网关全开）；无自动重试。完整计划上限仍为 **9800 秒**（建卷 230＋diag01 650＋6×1315＋2×515）；建卷失败时该阶段只收 **230 秒**并停止，不进入任何业务阶段；若全部消费，累计 **75642 秒**、未预留 0、保护 **10758 秒**、C64 0。本组使用**新的未占用执行根与挂载根**（workspace/routecache-opt-20261103-01a19fb2\c32-final-execution-r11-20261108 与 local-input/20261108），R10 的 VHD、marker 与失败证据全部原地保留且被绑定校验；容量预检按当次完整库存（含保留 VHD）加 3,990,953,984 字节增长对照 26 GiB 门。原四项批准继承；已发生的 2787/230/635 秒转拨保留，不重复；R8 已撤回授权、R10 已消费授权均不可重放。执行前须重验旧请求前置拒绝、互斥、空间、稳定内存和账本；失败不退款、不补臂。你本条只请求这项新增执行授权。

唯一入口（批准后才会带 `--execute` 调用）：

```
workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe
  -E -S -B workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r11\executor\restart_entry.py
  --index workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r11\runs\pending-entry-index.json
  --approved-index-sha256 243ed75f9063cb8f1a3b78d2b6b3905072ec965a415fd42891075ce9a641d8cd
  --approved-script-sha256 77d74d5a048b4a5151365c43a27d97470a1e4366507e5a419183e6c622c04ae4
  --approved-user-decision-sha256 <实际批准后生成的 grant 文件 SHA>
  --execute
```

说明：当前 `runs/PENDING-APPROVAL-GRANT.json` 是模板，`is_template=true`、`test_only=true`，任何 `--execute` 都会在收费、互斥和 marker 之前被拒绝。真实批准到来后必须生成实际 grant、更新 packet/index 并重新计算本计划 SHA；这些材料列在 `MATERIALS-AFTER-APPROVAL.json`。
