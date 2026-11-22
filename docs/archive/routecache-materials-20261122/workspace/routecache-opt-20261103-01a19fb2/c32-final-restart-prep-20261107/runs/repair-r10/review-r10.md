# R10 封包评审（REVIEW-R10）

日期：2026-11-08（UTC 04:44–05:0x）。接手断点：VERIFY-TRANSFER-R10.json（03:33 passed=true）之后，上次会话在执行器回归中途退出，无 stdout/退出码，记为 **UNKNOWN**；本轮从缺回执的 T5–T7 重新执行并全部取得回执。

## 一、断点核对

- 原任务进程：无存活的 R10 测试或 AIPerf 进程（仅无关的 headroom 代理与 src.main）。
- T4（临时账本五场景）：03:33 已 passed=true，真实账本全程 d1c48b65…/135735 B。该验证中的 2774 文件 seal 为测试夹具，最终封包本轮重建。
- 上次会话 03:34–04:23 另行修改了 10 个文件（restart_authorization.py 与 9 个测试文件），本轮未重演其过程，直接以当前盘面重跑全套回归取回执。

## 二、T5–T6 回归（SUMMARY-T56.json：26/26 通过）

- T5 受控时钟：test_native_memory_clock 4/4 PASS。
- T6：executor 17、volume 3、plans 5（含 validate_plans 收据 passed=true、default_transfer=635、projected_total=75412、9 阶段）。每组均有独立日志（命令、起止 UTC、stdout、stderr、退出码）：`test-runs-r10/`。
- 历史样本、历史 fixture 原值保留；未按目录更新时间推断任务状态。

## 三、清理与封包（T8/T9）

- 本机 Python 子进程删除不可靠（verify_transfer_r10.py 已注明），两轮 Python unlink 均为幻删；改用清单+PowerShell 删除。工作区由 16292 恢复为 **2774 成员整集**（missing=0、extra=0），相对 03:33 夹具 seal 的 SHA 差异恰为已声明的 10 个文件。
- 最终 seal：`c32-final-restart-seal-r10\runs\package-seal.json`
  - SHA256 **6bf9a088d93a0fad1fcebc35d53769dcb4016d4c3d8780e336cb123cb7de953a**，2774 文件，changed_vs_r8=42（全部 ⊆ restart_authorization.CHANGED），added=volume/storage_inventory_v5.py（原 64KiB 连续分页扫描器，SHA 96d97a8f… 核对一致）。
- build_bindings：9/9 相位信封 + binding-index。
- 材料组：NEW-NONCE、NINE-PHASE-TEMPLATE、CONDITIONAL-BUDGET、UNBOUND-mounted-manifest、PENDING-APPROVAL-GRANT、pending-finance-packet、pending-entry-index、PLAN（SHA **ab0aebd5…81e31776b**）、APPROVAL-TEXT、MATERIALS-AFTER-APPROVAL、SOURCE-DIFF。
- 预算口径：635=605(未预留)+30(C64)；保护 11623→10988；上限 9800=230+650+6×1315+2×515；全消费 75412；守恒式 65612+9800+10988=86400、75412+10988=86400、8770+1030=9800。

## 四、T7 只读入口验证（ENTRY-VERIFY-R10.json passed=true）

在 packet 绑定解释器 `-E -S -B` 下：load_index 只读通过（index SHA b2fee30b…）；指定 venv psutil 通过、外来解释器被拒；validate_approval(635) 通过；**模板 grant 被现场验证拒绝**；restart_authorization 结构门全量通过（含 8afe 旧组 FAIL 闭组、122044/探针尾迹、R8 APPROVAL-WITHDRAWN 绑定两段历史）；old_request_guard 通过；账本未动、marker 未消费。

## 五、T10 唯一一次 60 秒只读预检（PREFLIGHT-60S.json passed=true）

- 原扫描器、17 根、64KiB 连续分页至 ERROR_NO_MORE_FILES：**58.656 s 完成 ≤60 s**，complete，83019 文件，errors=0。
- 建卷前门：gate_bytes 23,079,968,608 + 增长 3,990,953,984 = 27,070,922,592 ≤ 26 GiB（余量 846,364,832 B；旧参考 886,519,752 仅为历史报告值）。
- 稳定 RAM：58.6 s 采样、最低 15,436,713,984 ≥ 13.5 GiB；账本前后 SHA 不变；正式 marker 未消费。建卷后增长预留仍为 184,549,376 B。

## 六、已知偏差（透明记录）

HOST-CONTROLLER.md/README.md/DECISIONS.md 与 r8 字节一致：SPEC §3 的“文档描述同步”未执行，因为**已封存并通过全量测试的 restart_authorization.CHANGED 不接纳文档改动**——改文档将使 changed 超出声明范围、正式执行时 validate() 拒绝。文档中 9635/1300/500 等数字因此冻结为 r8 轮历史描述；r10 生效数字以代码、计划与材料为准（均已验证）。活跃 .py/json 源无 9635/470/11153/8635/qdrant-original200/startup180/shared-prearm45 残留；grep 命中仅在历史夹具、冻结源（host-final-sources 等）、历史记录与上述冻结文档内。

## 七、当前状态

- 真实账本：135735 B / d1c48b65…（未动）。正式转拨、RunAs、建卷、AIPerf：**均未启动**。
- formal_performance：NOT_RUN。
- 待办：一次正式执行批准（绑定本封包），批准后按 建卷→diag01→6×C32→2×C64 串行执行并核验 C32 门（TTFT P99 ≥40% 降低、平均 TPOT ≥30% 降低，直连 vs 网关全开对照）。
