# v4 库存分类与绑定边界

仅准备与离线验收，不授予真实专项、ABBA、服务或账本操作权限。

`LiveInventory(..., allowed_retry_roots=[storage], active_scope={"storage_root": str(storage), "collection": exact_name, "shard": "0", "temp_segments": true})` 必须在当前stack初始化之后构造。root、collections、精确collection、shard0、segments、wal及其全部祖先均须已存在、普通且身份稳定；启用temp_segments时该容器也须已存在。不得从候选目录自动挑collection或把其他任务root加入范围。静态库存使用空allowed_retry_roots。

普通文件的新增、消失和同路径替换不按文件名筛选；新增与替换必须有新对象的同句柄身份/类型证据。允许的动态目录单元限版本证实的segments/UUID与UUID.deleted及内部普通目录、显式temp_segments/segment_builder_*子树、atomicwrites临时目录；稳定容器不随之放开。全部混合错误逐项分类，任一权限、历史、越界、reparse、类型或未支持的parent变化即停止。失败原scan完整保留并保持完整字段null，仅后续fresh完整scan可返回；3次/共同45秒/8MiB不变。

`inventory_binding_v4.bind_runner(..., active_scope=scope)` 只绑定明确私有且未使用的runner，工厂把该scope传入旧调用闭包，并重绑定异常与资源guard函数。原run_arm及停止链源码不改。scope不匹配拒绝；返回的回执不能改写工厂捕获的scope。静态绑定只替换inventory，不改变check或LIMITS。新binding固定旧v3依赖和新v4共9项源身份。

fresh逻辑/分配/gate保持独立；conservative_guard_bytes仅是采样完整最大值和partial下界的保守组合，不是扫描间真实峰值上界。guard view只接收完整fresh成功结果。

除显式稳定锚点外，失败事实中所有不属于允许轮转单元的普通parent身份也跨attempt保留，防止失败后到下一次完整scan之间替换未知容器。UUID内部等明确动态单元不被这项规则锁死。实际加载的v3计时引擎及其scanner来源同时核验，旧源码仍保持不变。

share7并不保证Windows writer完全不受影响。正常metadata观察结束后的生命周期测试通过，与child metadata句柄仍打开时的确定性rename探针是独立结论。后者若Win5，则必须保留NONINTERFERENCE_BLOCKED，不能用宏观测试成功替代真实专项准入。根/祖先身份检查也不能发现完全发生于两次检查之间的替换再恢复，不声称原子或线性一致库存。
