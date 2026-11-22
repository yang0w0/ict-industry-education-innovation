# r2最终装配审计：代码准备完成，真实运行未批准

旧r1全文及原seal位于revision-20261107-finance-quota/prior-r1；旧FAIL/partial不覆盖。

- 单一financial_provider已实现，host同步等待本阶段reserve、charge和atomic proof完成；不再依赖外部将来生成precharge文件。实际用户回复record、带外SHA、source/package/session/初始账本/预算绑定缺一即拒。
- 已提交事件由确定event_id及完整旧账本前缀识别；中断shadow/receipt保留，旧快照、重复/错序、无付款及不同activation_owner重启均拒。只释放未消费预留，已计费失败不退。
- 临时账本正常九阶段已通过；另有实际临时provider贯穿HostController九阶段的交接证据。正常完整费用含provision共10笔，9635秒；真实账本仍64912/5848/14640/C641000。
- 普通控制目录独立于新backing根，finance按已声明report卷GUID写付款文件、返回精确C路径。兼容dispatch锁在host存活期持有，所有管理员/模型/服务操作仍NOT_RUN。
- 旧采集公式纠正为物理ID去重后max(sum logical,sum allocated)，原采集代码不改。新容器计量仍是method change，inner logical=UNKNOWN。
- 24GiB为已核工程冻结配额；26GiB仅本组提案，完整授权链及严格边界分支已实现和离线验证，默认仍24。hard32GiB/磁盘余量/单臂/RAM13.5稳定30秒、12启动、7.5运行及业务/性能规则全部保持。
- 完整增长投影26888025008字节不变；26GiB规划名义余量1029262416，严格门可追加最多1029262415。新准备和r1保全仍在原audit112MiB内；metadata总8MiB不增加。

本轮没有写真实账本、创建/挂载/格式化/卸载卷、启服务、发HTTP或负载、运行Go构建/race/65项或旧负载。首轮unittest误发现的3项旧离线用例已在日志保留并修正选择，不冒称新稳定性。

正式九阶段均NOT_RUN，项目尚未完成。具体代码/日志身份、r2增长复算和四项待决定见VALIDATION.json、DECISIONS.md及revision-20261107-finance-quota材料。
