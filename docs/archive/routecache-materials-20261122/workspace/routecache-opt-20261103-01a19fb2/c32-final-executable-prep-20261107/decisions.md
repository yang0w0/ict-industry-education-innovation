# 一次性待决定事项

状态：PREPARED / NO_GO。以下均未获本轮执行批准；预算、管理员操作、空间和内存分别成立。批准其中一项不替代其他项，不能先建几块盘占资源。

| 决定 | 已准备的精确内容 | 影响与执行条件 |
|---|---|---|
| 1 计量契约 | 旧采集器对跨roots物理文件ID集合U去重后，分别求L=sum(logical EOF)、A=sum(allocated)，门量为max(L,A)，不是逐file取max再求和。新提案以宿主固定容器替代内层DB文件计量，保留整卷allocated单调用观察 | 这是method change，不能当旧采集器修复或旧门通过。内层logical保持UNKNOWN，旧真实FAIL/partial原样保留。规划逐row的保守sum不是实际采集公式。连续物理界仍须实际设备身份与全部写入束缚通过；专项256/32MiB、HTTP64MiB、formal768MiB early/1GiB hard不变 |
| 2 管理员对象与权限 | 精确`volume/volume-plan.json` SHA256=`16ac298e90bca0bc29a6841add32bd2575714e0b8152e298092e486ffddd4a4b`：9phase/18个全新fixed VHD、16项helper表及最终package/source绑定；backing根为证据根下`c32-final-execution-20261107\disks`，挂载根`local-input/20261107`，authority为其下`authority` | 仅从CreateVirtualDisk→Attach→GetVirtualDiskPhysicalPath取得的新虚拟对象；按同句柄FileID/EOF/allocation/footer UUID、设备映射、卷GUID/NTFS序列/几何核对。已有目标即拒绝。管理员只运行精确provision和有限coordinator/helper；业务普通受限token。实际ACL/token/卷API仍NOT_RUN，1314不回退提权；不批准任意磁盘或命令 |
| 3 保护预算转拨 | `plans/budget.json`默认B：2787秒从保护转入未预留；provision230＋专项605＋C327800＝8635，另C64仅原1000 | 转拨后未预留8635、保护11853；全消费后累计74547，未预留0、C64预留0。每臂准入库存与RAM并行共用45秒，native计入原180，专项额外45明确付费；原2202/2742均不足。实际无转拨、无新预留、无计费。异常清理不作重跑余额，不退款失败启动 |
| 4 本组工程配额24→26GiB | [QUOTA-PROPOSAL.md](revision-20261107-finance-quota/QUOTA-PROPOSAL.md)已核原材料及拥有源：24GiB为历史工程aggregate early冻结值；仅拟本组改为26GiB=27917287424B，当前24GiB=25769803776B尚未改 | 保存完整投影26888025008B，对26GiB名义余量1029262416B；保持严格小于门，最多追加1029262415B。这是明示配额取舍，32GiB hard及其他门不变，旧24GiB NO_GO不改写。条件分支和授权/严格边界检查已实现并离线验证；仅获本组明确批准后才允许选择26，仍须fresh全库存。不是已取得实际容量或业务通过；不清缓存、扩归档、移动历史或干预MC |

普通SID：`S-1-5-21-579795416-3976474933-1047004540-1001`。挂载示例是`local-input/data`与`report`；每phase独立两卷，所有18个backing一直计库存。

普通财务及host元数据分别位于证据根`c32-final-control-20261107\finance-<nonce>`和`host-control-<nonce>`，仍计原8MiB子门；不提前占用必须全新的backing execution_root，也不要求普通进程写管理员只读目录。阶段付款文件仅写受保护manifest声明的report卷GUID，凭据返回精确C挂载路径；没有物理C/E盘写入或分区权限扩展。

投影是已保存库存与保守增长规划，不是新鲜原子库存；176MiB完整增长预留、全部backing、临时文件和失败证据均保留。实际准入仍须全范围物理ID去重采集。RAM单点不替代13.5GiB连续30秒稳定证明，原生启动12GiB、运行7.5GiB均不扩。

下一次具体决定仅为这四项：1容器计量method change；2上述exact plan及16项helper/最终source核对后的管理员范围；3转拨2787秒；4仅本组aggregate early改26GiB。请分别批准或拒绝，不再以泛泛“提供足额空间”代替第4项。四项同意也不跳过fresh库存、RAM、源与权限门，不立即产生运行成绩。

`executor/financial_provider.py`现已实现财务入口：须实际用户回复record及带外确认SHA，并绑定package、session、初始ledger、budget和provider源码；模板或单改APPROVED不足。财务CLI默认dry，live还须`--execute-authorized --approved-user-decision-sha256 <真实SHA>`。reserve→charge→原子proof由provider同步交host，关闭只release未消费预留，失败费用保留。8项temporary-ledger测试PASS不表示真实账本授权或运行验收；见[财务操作说明](revision-20261107-finance-quota/FINANCIAL-OPERATIONS.md)。

本轮审批文件身份（完整包以r2 seal为准）：

- executor/financial_provider.py SHA256 `03467d3ea5f59ddabe4fe1d3d23919b199dbaa1902199245f90423dc6ab12621`
- executor/host_controller.py SHA256 `b18b404ef7c800464f9f230234f74fbe199852815f3da678687a91b7fc090fe7`
- executor/resource_policy.py SHA256 `13ebd13710ff44af7db379f37ee6c40d7cbb264f31f03500aa4cf3c464e4f68f`
- plans/budget.json SHA256 `8a9ffbc76113c2ede24da411c2c2fa433a312fa1a1a582048f026c315e2e46f3`
- volume/volume-plan.json SHA256 `16ac298e90bca0bc29a6841add32bd2575714e0b8152e298092e486ffddd4a4b`
- revision-20261107-finance-quota/QUOTA-PROPOSAL.md SHA256 `a4eb00db7f8fce1d59bb28a63650814b05cb6bba68ca1faa4f76ccd9c1a0ddd4`
