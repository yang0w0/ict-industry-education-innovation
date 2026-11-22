# RouteCache一次新建卷组：离线准备

当前状态：未获增量批准，未转拨、计费、建卷、启动服务或压测。

本包从旧组已封存源码完整派生，旧组及全部失败原件保留。源码构建、race、干净副本与B24回退证据按身份复用；业务源码不变。

活动协议为plans/restart-plan.json和plans/budget.json：新会话8afe815050d24c739fea115df1f4bdc7，真实账本起点9fad0439257151b47b575c62916035926a0db80c1520d92b8961785393231ff9。旧2787秒转拨及230秒失败费已发生，不再执行或退款。

唯一待决事项是新增保护转拨230秒及一次新建卷尝试。完整计划9635秒，现未预留8405、C64专项1000；转后保护11623，全部消费后累计74777。原四项技术批准继承，不重问、不重写历史。

executor/restart_entry.py默认dry。只有实际增量回复SHA、精确新seal/index/scripts、旧请求前置拒绝证明、单次marker及互斥齐备后才可execute；再做新鲜完整库存、稳定RAM和预算准入。十八卷、十六管理员helper、180/220/230秒、全组9635秒及业务/资源/性能门不变。新入口只允许一次建卷；中断仅可财务结账，不能重复启动。

provision成功后仍使用静态九份PREP模板，真实manifest由proof注入。普通host的实际PID/creation/SID及actual-session绑定保留，管理员coordinator仅一次；provision到host的dispatch锁交接遇冲突即失败，不重试。

旧请求取消历史UNKNOWN；旧精确启动在卷API之前必核已失效付款ledger SHA，新入口每次live持锁复核，不把未见进程等同取消。当前候选NOT_ACCEPTED，正式新性能NOT_RUN，L2为memory，真实Redis互操作未验证。

runs下为审批材料、封存、静态模板、离线测试和将来的真实回执；它们不反向进入源码seal。旧revision/layout/审计文件是历史资料，不能作为本次实时准入或批准。
