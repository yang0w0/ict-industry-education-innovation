# 已批准r2装配顺序（只读审查）

本记录只读现源码与既有r2模板，未启动服务、卷/token/pipe API、压测或账本写入。实际操作仅root单入口执行。

1. 保存真实四项回复记录及其外部SHA，绑定既有r2 seal/volume-plan/quota/budget/provider身份；创建运行用approval/finance packet副本，保持所有已封源码不变。全组绝对deadline从本次真实激活起固定，不在provision、UAC或host启动后重给9635秒。
2. 新鲜资源准入GO后，用财务入口prepare-provision完成真实转拨及provision230 reserve/charge，再管理员provision18卷。使用从封存volume-plan派生的运行plan副本，仅补真实ordinary SID及APPROVED准入，记录副本SHA；不要修改封存volume/volume-plan.json。local-input/c32-final-execution-20261107必须尚不存在；普通财务/host元数据只写独立c32-final-control-20261107。
3. 确认权威local-input/provision-manifest.json实际MOUNTED_NOT_ACCEPTED、nonce一致、18项按9phase×data/report原顺序齐全。用财务complete-provision PASS及该真实manifest引用持久化关闭230；失败保留费用并停止后续。
4. 从r2 review派生全新的approved host-plan/session/finance packet：替换权威manifest路径/SHA、真实financial_authorization、APPROVED字段及原共同deadline，并刷新host-plan/session引用SHA；保留phase_inputs.template指向原r2九份PREP模板及原SHA，proof_inputs只用PROVIDER_SYNCHRONOUS。不要使用UNBOUND manifest、NO_GO proof示例或UNAPPROVED决定样例。
5. ordinary host_controller以四份精确输入SHA及--approved-user-decision-sha256启动。其纯财务门要求provision已经charged并closed PASS，且实际manifest18项已绑定。host核自身普通PID/原始creation FILETIME/SID，保存actual-session.json并打印真实SHA；保持这个host进程存活。
6. 管理员只启动一次admin_coordinator，使用host刚打印的actual-session及其真实SHA、同一权威manifest/SHA。kernel pipe客户必须仍是该ordinary host PID/creation/SID。不要把review-session送管理员，也不要重新启动另一个host冒充原PID。收到ADMIN_SESSION_STARTED后，由原host自动串行运行九phase；各phase财务ensure/资源门/原截止/原40秒停止及末次end_session都由此入口完成。

## 确定的接口约束及当前阻断

- **模板不能重建为runtime模板。** admit.validate_prepared_template固定重算build(None,seal)，要求完整exact equality。mounted后执行build_bindings --runtime-manifest会改变模板，首次已收费diag bind将被拒；真实卷pair/GUID由proof→admit.bind注入。
- **provision门不可倒序。** FinancialProvider.from_packet对host普通动作同时要求provision charged=true/outcome=PASS、真实manifest状态/nonce及18项固定顺序。prepare/complete-provision CLI通过内部_finance_action完成前置，不等于host已经可启动。
- **source身份必须保持。** host及管理员均核runtime source表；admit还核整个seal的每个已封成员。写运行派生文件到runs/，不要改封存源、计划或历史fixture；actual-session只动态绑定controller身份，不改包source表或工具链digest。
- **共同deadline未绑定则拒。** r2 review-session当前deadline=null且PREP_ONLY；必须派生真实运行session。管理员等待、UAC、首helper样本和token/probe均消耗已存在窗口，不可在人工等待后刷新9635。
- **已确认未解决：provision缺全组180秒工作截止。** 当前volume/provision.py无工作deadline参数/看门狗，只有异常后的40秒清理看门狗；不能把计划180当已实施。root须在首次真实卷激活前补齐或给出已实现的外层有界控制，不应仅依赖循环最终返回。
- **已观察权限风险，实际尚未验证：** root报告普通token缺SeIncreaseQuota。restricted_launcher实际采用CreateProcessAsUserW；1314分支明确拒绝且无提权/普通Popen fallback。只读RAM/库存GO不能证明该调用可用；未调用时应写NOT_RUN，不能凭权限清单声称已成功或凭推测声称确定失败。

本notes写完后停止EvidenceRoot文件写入，供root执行唯一新鲜库存/RAM准入。
