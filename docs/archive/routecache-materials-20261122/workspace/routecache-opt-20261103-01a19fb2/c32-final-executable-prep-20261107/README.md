# 最终验收执行准备包：NO_GO，项目尚未完成

r2活动入口为`runs/final-package-seal-r2.json`、`runs/DELIVERY-RECEIPT-r2.json`、`runs/final-bindings-r2/`和`runs/final-session-review-r2/`。r1 seal及派生文件原位保留，其658份封存内容另有`revision-20261107-finance-quota/prior-r1/`与完整身份映射；不得混用r1批准或付款材料。

本包只准备后续可审阅执行步骤，不创建权限、预算或验收成绩。工程源码、旧源码ZIP、B24、MC、其他任务、23份归档及历史失败均保留；本轮未运行卷API、服务或压测，账本未写入，未推送默认版本。

入口索引：

- `DECISIONS.md`：一次性待决定的精确事项、影响及独立准入条件。
- `OPERATIONS.md`、`volume/README.md`、`volume/ADMIN-COORDINATOR.md`：对象路径、身份链、管理员与普通进程的分工及失败保留。
- `layout/GROWTH.csv`、`layout/GROWTH.json`、`layout/LAYOUT.md`：9过程、18个独立固定VHD、源码/副本/日志/失败/终态的同口径增长表。
- `plans/provision-plan.json`、`plans/diagnostic-plan.json`、`plans/c64-plan.json`、`plans/budget.json`：有限顺序、请求分母、阶段截止和计费。
- `executor/prepare.py`：仅审查、封存、生成NOT_RUN报告；`build_bindings.py`生成9份PREP_ONLY模板；`admit.py`只核对后续真实准入回执，不创造准入。
- `executor/financial_provider.py`及[财务操作说明](revision-20261107-finance-quota/FINANCIAL-OPERATIONS.md)：已实现真实授权绑定、同步reserve→charge→原子proof及关闭未消费预留；默认dry，live须`--execute-authorized`与带外`--approved-user-decision-sha256`。须实际用户回复record并绑定package/session/base ledger/budget/provider，模板不足；8项temporary-ledger测试PASS，真实账本未写。
- `executor/host_controller.py`及其操作说明：一个普通控制器串行推进，同步调用provider后才使用付款proof；不预扣未运行臂、不等待外部writer，手动单次管理员入口。`build_session_review.py`仍生成明确NO_GO示例，不把示例当权限。
- `executor/phase_worker.py`、`live_runtime.py`、`resource_channel.py`、`native_observer.py`、`native_provenance.py`：未来执行及证据校验；默认均不启动业务。
- `REQUIREMENTS.md`、`VALIDATION.json`：证据层级、复用项与本轮新增检查；准备通过不等于最终验收通过。

纯离线入口（输出必须是不存在的新目录/文件）：

```powershell
$prep = 'workspace/routecache-opt-20261103-01a19fb2\c32-final-executable-prep-20261107'
Set-Location -LiteralPath $prep
python -X utf8 -B .\executor\prepare.py dry-run --out .\runs\operator-review-NEW
python -X utf8 -B .\executor\prepare.py report-not-run --out .\runs\operator-report-NEW
```

封存采用两层身份：先封存本包代码、计划和说明（排除runs/和__pycache__/）；再用这个seal生成runs/下的9份派生模板。模板不反向进入seal，避免循环哈希。准入时必须核实际seal、包内源文件及冻结builder重算的完整静态模板；真实卷GUID、helper PID、付款行和绝对阶段时钟只能由后续独立回执绑定。单独改模板、借旧seal、填写APPROVED字符串均不足以执行。

当前计划以`plans/budget.json`、`plans/ACTIVE-PLAN-BINDING.json`、`plans/AUDIT-FINAL.md`、`layout/FINAL-BINDING.json`及本目录说明为准。旧工程ACCEPTANCE、BUDGET-OPERATIONS-AMENDMENT、AUDIT-ROOT和FREEZE v2保留其形成时内容；其中250/560、2202/2742、9590及早期缺陷描述是历史快照，不是当前活动计划，也不是被覆盖的失败成绩。

正式运行版本仍为冻结DG22＋P，online_epochs关闭，完整缓存的L2实际驱动为memory。未证明真实Redis互操作；16个测试包通过不能改变这一状态。既有构建、race、干净副本证据复用，本轮未重做。

当前规划需要新增9635秒：provision230、真实专项605、C32六臂7800、C64两臂1000。每phase的完整库存和至少30秒RAM采样并行共用45秒；native八臂把这45秒计入原startup180，diag另明确新增45秒。拟转拨2787秒后保护余额11853秒，全部激活后累计74547秒。旧2742未计入diag准入窗口，已保留而不采用。实际仍64912秒、未预留5848秒、保护14640秒、C64预留1000秒。

真实采集公式是跨roots按物理ID去重后`max(sum logical,sum allocated)`；规划逐row保守sum与它不同。以宿主容器替代内层DB文件仍是method change，内层logical UNKNOWN、旧FAIL/partial不改写；采样峰值不冒充连续上界。

已核[本组26GiB配额提案](revision-20261107-finance-quota/QUOTA-PROPOSAL.md)：保存完整投影26888025008B，对26GiB名义余量1029262416B、严格追加最多1029262415B。当前24GiB门未改，旧NO_GO保留；只有用户明确批准本组修订并核全部执行源/绑定、定向边界及fresh库存后才可用26GiB。其他容量门和13.5GiB稳定30秒/12GiB启动/7.5GiB运行门不扩，不清缓存、不扩归档、不干预MC。

宿主metadata仍合8MiB：普通host3276800B＋finance376832B＋probe16384B=3.5MiB，authority4.5MiB；不另加门。下一次只需对`DECISIONS.md`四项逐项决定：计量方法、exact plan `16ac298e90bca0bc29a6841add32bd2575714e0b8152e298092e486ffddd4a4b`及16项helper/最终source范围、转拨2787秒、本组24→26GiB。批准本身不替代真实准入与最终验收。
