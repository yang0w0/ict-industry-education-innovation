# 最终装配审计：离线通过，真实验收未运行

2026-11-07。`AUDIT-ROOT.md`和`BUDGET-PREARM-AUDIT.md`保留发现时的旧数字/候选分析；当前适用的是本文件、active计划及`ACTIVE-PLAN-BINDING.json`。

| 核对项 | 最终约束与状态 |
|---|---|
| 有限费用 | provision230＋diag605＋C32六臂7800＋C64原预留1000＝9635；64912＋9635＝74547。5848未预留需明确转拨2787；保护14640－2787＝11853，74547＋11853＝86400。尚未转拨、预留或新增计费。 |
| 并行prearm | 每phase唯一完整库存与RAM稳定≥30秒共用45秒绝对截止，RAM持续至库存完成。native八臂占各原startup180，不能再获得180；diag首次额外45，原560保持，因此605。C64仍各500/合1000。 |
| 时钟接口 | proof含`budget_started_unix_ns`、`prearm_completed_unix_ns`、`phase_started_unix_ns`。native phase_start＝budget_start；diag phase_start＝prearm_completed。memory末点在prearm_completed前≤2秒；扫描起止均在同一45秒内。所有后续阶段仍由唯一phase_start推导，不续时。 |
| 空间与18卷 | active provision为9phase18独立卷、3630MiB，绑定原layout及各role目标；诊断256/32MiB与formal每phase合768MiB早停/1GiB硬门不变。admit强制保留完整184549376字节（176MiB）剩余增长量，拒绝自报0；全库存＋剩余增长必须严格小于24GiB，18个已分配backing只计一次。 |
| 管理员收尾 | provision已计费40秒仅作初始化失败或首次后续中止互斥一次的整组deferred收尾，含未用attached卷；不额外收费，不延长各phase原期限。真实退出/卸载仍NOT_RUN。 |
| 两层封存 | prep seal封静态文件并排除runs；派生binding在runs，不回写seal。admit校核实际批准seal、全部封存文件、实际admit/builder/INPUT-IDENTITY，并调用冻结builder纯重算模板。实际manifest/resources随后由proof绑定。 |
| 完整指标 | 声称integrity通过须有全部10指标、5类terminal分母、all_rows/dispatched、600或60秒、实际peak32或64、4primes及native/剩余门/source refs。缺项、非有限数、分母冲突和意外失败均拒绝。C64数值40/30仅披露；C32三pair各40/30才是数值门。缺value保留NOT_RUN，不推断通过。 |
| 防搬运来源链 | 实际hash的host closing与原native-final字节副本相连；两者phase/session一致。报告全部指标/分母逐项等于实际native-final；其每个原source均由业务已closed后、detach前的实际SHA witness覆盖，原顺序/数量≤6，不丢原字段。卷内源绑定detached且保留的同phase/kind VHD及完整一致的before/after FileID、EOF/allocation、fixed footer；卷外源仍核outer实际SHA。 |
| 结果边界 | 空输入及缺臂仍NOT_ACCEPTED；完整性能系列通过也仅PERFORMANCE_SERIES_PASS_ONLY且project_complete=false。所有真实HTTP、卷/token/ACL、调度运行、资源/停止和最终性能仍NOT_RUN；项目未完成。 |

报告纯接口为`report(phase_results, closing_sources, native_sources, source_documents)`，后三项分别为按phase的实际closing/native-final JSON和按path的witness/container JSON。CLI读取并核实际外层SHA，单metadata JSON≤256KiB、总解析≤8MiB；host更严格的外部文件簇/4MiB控制门另保留，未提高。

最小host链：summary的`closing_receipt={path,sha256}`；closing含`phase_id/session_nonce/state=PASS/all_owned_closed/worker_exited/stdio_released/native_summary_receipt/native_source_bindings`。bindings按原source顺序含`inner={path,sha256}`、`witness={path,sha256,index}`与`outer`或`container_binding={kind,path,sha256}`二选一。一个witness bundle保存全部原逐项记录，index必须连续对应；原native-final只保存原字节，不重序列化。所有外层source_refs必须在detach后可读，卷内原refs完整留存在native-final及VHD内，不要求把未挂载路径冒充外层文件。

本轮新离线验证：`root-audit-tests-run06.log`七项root fixture测试通过（含CLI真实fixture文件SHA漂移拒绝）；`root-audit-tests-run07.log`三项计划/预算/18卷正负例通过。此前run01..05及旧稿、一次换行编码恢复失败记录均保留。未重跑旧Go/build/race/clean-copy/benchmark，未重新计算旧原生实验结果，未启动任何真实服务、请求、卷API或清理动作。

root仍须以当前字节完成最终一次静态builder/host接口装配与封存，并连接真实host token/卷/闭合来源；此处新负例采用fake fixtures，不能代替那些真实条件。严格空间/内存和所需用户预算/管理员决定仍独立阻断。

最终账本来源修复：`admit.validate_financial_inputs(proof,phase,nonce)`供admit和host共享，只读一次snapshot buffer核SHA，并要求其bytes等于当前实际`ROOT.parent/load-ledger.jsonl`。proof必须提供`transfer_event_ledger_line_sha256`，指向唯一真实转拨行：`event=PROTECTED_BUDGET_TRANSFER, session_nonce=<本组>, transfer_seconds=2787, from_bucket=protected, protected_before=14640, protected_after=11853, unreserved_before=5848, unreserved_after=8635, total_ceiling=86400`。该行必须先于本phase实际charge；同nonce重复transfer或任意phase重复charge均拒绝。正确proof数值不能替代实际转拨行；此处没有writer，未来finance provider缺真实事件时仍NO_GO。

新增独立finance fake五项通过（`finance-tests-run01.log`），其后只回归受影响的activation单方法（`finance-fixture-tests-run01.log`）：诊断/native临时账本均使用真实两行transfer＋payment，分别patch canonical为各自独占临时文件。其余旧组未重跑，旧fixture与active快照保留`finance-fixture-revision01/`。实际项目账本SHA全程不变，未新增转拨、预留或收费。
