# R13 正式封存组：唯一一次实际批准请求

计划 SHA256：`c0b51136d82e93159d9560cc580886a02f947a37089bf1d5b064d0dfacd2e2a9`
封包 seal SHA256：`4588ccf10c9b5c2226d9b476e0fefdb9e4d5da5cae75cde877a9bbd524249181`
入口 index SHA256：`cd5dab203bbda4e098e8dda1f1407877ccd8e4d233d0799e7bc5ac744d6ecc3f`
session nonce：`b7e4c0a95d31f2687ac40e1b93d5f726`

**本条不是批准**，而是向用户请求**唯一一次实际批准**。在批准到达前不转拨、不建卷、不跑性能、不发布、不写真实账本。

## 一、请求批准的两项内容

1. **新增转拨 230 秒：保护余额 → 未预留**（保护 **10758 → 10528**、未预留 **8540 → 8770**；**C64 专项 1030 不转**、活跃预留 0）。预算**从当前账本派生**：真实账本 **144277 字节 / `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`**，累计消费 **66072 秒**。完整计划上限仍为 **9800 秒**（建卷 230 ＋ diag01 650 ＋ 6×1315 ＋ 2×515）。若全部消费，累计 **75872 秒**、未预留 0、保护 **10528 秒**、C64 0（守恒 `75872+10528=86400`）。
2. **本组工程配额 26 → 30 GiB**（27,917,287,424 → **32,212,254,720** 字节）。这是本组单独、明确的新增批准项；**历史 26 GiB 授权继续按原语义验证，不改写、不扩权**。依据：本组实际 **17 个根**的一次只读完整库存（17 行 / 15 唯一根，complete 与 integrity 均通过，耗时 31.844 秒）得 `gate_bytes = 27,689,459,176`（R10 与 R12 留存 VHD 都在被扫描的项目根内，**只计一次、不重复累加**），再加冻结增长 **3,990,953,984 字节**（18 卷几何不变）共需 **31,680,413,160 字节**；26 GiB 缺口 **-3,763,125,736 字节**，30 GiB **实测余量 531,841,560 字节**。**30 GiB 在本次明确批准前只是拟议值。**

## 二、批准后才会执行的一次正式验收（本轮不执行）

取得本封包的实际批准后，才通过该封包执行**一次**建卷、diag01、6×C32 与 2×C64 原生 AIPerf：

- **D** = 不开网关直连；**G** = DG22 ＋ P 完整缓存。
- 逐对报告 **TTFT P99**、**全请求平均 TPOT**、**成功 RPS** 及完整指标。
- C32 目标：**P99 降低至少 40%**、**平均 TPOT 降低至少 30%**。
- 按冻结规则**失败即停**；无自动重试、不退款、不补臂。建卷失败只收 230 秒并停止，不进入任何业务阶段。
- 正式运行使用**已验证的长任务宿主方案**（WMI `Win32_Process.Create` 脱离任务树），并以**可恢复日志 + 进程身份跟踪**判据（外层任务结束后心跳仍持续写入）。
- 全部验收通过后，才按既有发布要求同步 `yang0w0/ict-industry-education-innovation` 的 `noooow` 分支和 `ch15-55/ai-semantic-cache-gateway` 的 `main` 分支。

## 三、执行前必须重验的既有前置

旧请求前置拒绝（a867 UNKNOWN、R10 terminal）、互斥、**在一次性 marker 被消费之前核验本组明确批准的 30 GiB**（缺字段／填 26 GiB／仅批准转拨一律拒绝）、最新完整库存与 60 秒窗口＋30 秒稳定内存、30 GiB 配额预检、真实账本不变、新执行根与挂载根未占用（`workspace/routecache-opt-20261103-01a19fb2\c32-final-execution-r13-20261108` / `local-input/20261108`）、R10 与 R12 的 VHD/marker/失败证据与 B24 回退基线全部原地保留。原四项批准继承；已发生的 2787/230/635 秒转拨不重复；R8 已撤回授权、R10 已消费授权、R11 与 R12 已消费的一次性 marker 与授权均不可重放。

## 四、唯一入口（批准后才会带 `--execute` 调用）

```
workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe
  -E -S -B workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r13\executor\restart_entry.py
  --index workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-seal-r13\runs\pending-entry-index.json
  --approved-index-sha256 cd5dab203bbda4e098e8dda1f1407877ccd8e4d233d0799e7bc5ac744d6ecc3f
  --approved-script-sha256 851c640c6cf479ad5219c1351545435ec8500664c3f13d03f314106139edc564
  --approved-user-decision-sha256 <实际批准后生成的 grant 文件 SHA>
  --execute
```

## 五、当前状态

`runs/PENDING-APPROVAL-GRANT.json` 仍是**模板**（`is_template=true`、`test_only=true`），任何 `--execute` 都会在收费、互斥和 marker 之前被拒绝；模拟批准只存在于隔离夹具内，不能成为真实用户批准。真实批准到达后必须生成实际 grant、更新 packet/index 并重新计算本计划 SHA；清单见 `MATERIALS-AFTER-APPROVAL.json`。正式性能当前 **NOT_RUN**。

请回复「批准本项」并明确同意上述**两项**内容（230 秒转拨 ＋ 26→30 GiB 配额变化）；这是本组唯一的一次实际批准请求。
