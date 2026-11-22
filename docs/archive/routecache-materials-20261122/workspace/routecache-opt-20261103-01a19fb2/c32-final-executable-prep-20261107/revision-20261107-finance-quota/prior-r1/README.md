# 最终验收执行准备包：NO_GO，项目尚未完成

本包只准备后续可审阅执行步骤，不创建权限、预算或验收成绩。工程源码、旧源码ZIP、B24、MC、其他任务、23份归档及历史失败均保留；本轮未运行卷API、服务或压测，账本未写入，未推送默认版本。

入口索引：

- `DECISIONS.md`：一次性待决定的精确事项、影响及独立准入条件。
- `OPERATIONS.md`、`volume/README.md`、`volume/ADMIN-COORDINATOR.md`：对象路径、身份链、管理员与普通进程的分工及失败保留。
- `layout/GROWTH.csv`、`layout/GROWTH.json`、`layout/LAYOUT.md`：9过程、18个独立固定VHD、源码/副本/日志/失败/终态的同口径增长表。
- `plans/provision-plan.json`、`plans/diagnostic-plan.json`、`plans/c64-plan.json`、`plans/budget.json`：有限顺序、请求分母、阶段截止和计费。
- `executor/prepare.py`：仅审查、封存、生成NOT_RUN报告；`build_bindings.py`生成9份PREP_ONLY模板；`admit.py`只核对后续真实准入回执，不创造准入。
- `executor/host_controller.py`及其操作说明：一个普通控制器串行推进，手动单次管理员入口；未来逐phase使用真实付款/准入材料，不预扣全部未运行臂。`build_session_review.py`生成明确NO_GO的可审阅session与proof示例，不把示例当实际权限。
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

完整布局计划门值26888025008字节，原24GiB门25769803776字节，严格小于门至少需减少1118221233字节。已有4个未归档候选即使全部按历史可得收益273052740字节计算仍差845168493字节，不形成可执行解锁方案。不得省略失败臂、卸载后免记库存、扩大限额或把位图采样峰值称为连续上界。
