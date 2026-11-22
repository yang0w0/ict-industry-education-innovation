# R10 任务清单（已按用户修正更新；勾选以实际回执核对）

- [x] T1 revise_r10.py 编写与执行（SPEC §3 全部替换，assert 次数，失败即停；统一用 P=workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe -B）——revise_r10.py 0:41 完成；后续 03:34–04:23 会话另修 10 个已声明范围文件（退出原因 UNKNOWN）
- [x] T2 残留核查：活跃源无 9635/470/11153/8635/'qdrant-original200'/'startup180'/'shared-prearm45'（历史 fixture/冻结源/冻结文档除外，见 REVIEW-R10 §六）；886,519,752 仅存在于报告性文件；3,990,953,984 建卷前门常量核对（PREFLIGHT-60S.json）
- [x] T3 计划 JSON 一致性验证（validate_plans 收据 passed=true；守恒式 65612+9800+10988=86400、75412+10988=86400、8770+1030=9800；无重复加 9800 公式）
- [x] T4 临时账本：VERIFY-TRANSFER-R10.json passed=true（03:33）；真实账本前后未动
- [x] T5 受控时钟：两次扫描各 60s、截止前后、失败结账——test_native_memory_clock 4/4（test-runs-r10/SUMMARY-T56.json）
- [x] T6 测试套件（executor+volume+plans）全绿：26/26 模块 exit=0，独立日志（命令/起止/stdout/stderr/退出码）
- [x] T7 只读入口验证：P -E -S -B（entry-verify-r10/ENTRY-VERIFY-R10.json passed=true）：load_index 用新封包实际 index SHA；模板 grant 被拒；结构门全量通过；old_request_guard 通过
- [x] T8 seal 表重建（2774 文件）+ build_bindings（9/9）——seal SHA 6bf9a088d93a0fad1fcebc35d53769dcb4016d4c3d8780e336cb123cb7de953a
- [x] T9 材料组+审批原文+单向派生规则+SHA（APPROVAL-WITHDRAWN 绑定与两段历史校验在 T7 结构门内通过；SOURCE-DIFF.json 已生成）
- [x] T10 新包建卷前预检一次只读验证（PREFLIGHT-60S.json：58.656s ≤60s、complete、83019 文件、headroom 846,364,832 B、RAM 稳定、marker 未消费）
- [x] T11 交付：REVIEW-R10.md/RESULT-R10.json + 正式批准文字（runs/APPROVAL-TEXT.md 与本报告内）；等待用户一次批准

依赖：T1→T2→T3→(T4∥T5∥T6)→T7→T8→T9→T10→T11。（实际执行顺序：T4(03:33)→清理→T5/T6→T8→T9→T7→T10→T11；T7 在材料生成后按用户指令用实际 index+SHA 复验。）
