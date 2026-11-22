# 一次性待决定事项

状态：PREPARED / NO_GO。以下均未获本轮执行批准；预算、管理员操作、空间和内存分别成立。批准其中一项不替代其他项，不能先建几块盘占资源。

| 决定 | 已准备的精确内容 | 影响与执行条件 |
|---|---|---|
| 1 计量契约 | 本文件及`OPERATIONS.md`、`layout/CONTRACT-DIFF.md`：旧门为运行期内层逐文件sum(max(logical,allocated))；新拟议口径为宿主固定容器max(EOF,allocation)计入全库存，整卷allocated只作单调用时点观察 | 内层logical保持UNKNOWN，旧门未通过，旧真实FAIL/partial不变。连续物理界仅在真实固定设备身份与全部写入束缚同时通过后成立。专项原256/32MiB、HTTP64MiB子门、formal768MiB早停/1GiB硬门、重试与内存门均不提高；若业务或证据装不下即FAIL，不调整口径制造成功 |
| 2 管理员对象与权限 | `volume/volume-plan.json`精确18个新fixed VHD；backing根`workspace/routecache-opt-20261103-01a19fb2\c32-final-execution-20261107\disks`，挂载根`local-input/20261107`，authority为该根下`authority` | 仅从CreateVirtualDisk→Attach→GetVirtualDiskPhysicalPath取得的新虚拟对象；按同句柄FileID/EOF/allocation/footer UUID、设备映射、卷GUID/NTFS序列/几何核对。任何目标已存在即拒绝。管理员只运行provision及有限观察/卸载coordinator；网关/Mock/L3/AIPerf由普通SID和独立phase限制SID运行，不授予整组管理员权限。实际ACL/token/卷API仍NOT_RUN，CreateProcessAsUser若1314不回退提权 |
| 3 保护预算转拨 | `plans/budget.json`默认B：2787秒从保护转入未预留；provision230＋专项605＋C327800＝8635，另C64仅原1000 | 转拨后未预留8635、保护11853；全消费后累计74547，未预留0、C64预留0。每臂准入库存与RAM并行共用45秒，native计入原180，专项额外45明确付费；原2202/2742均不足。实际无转拨、无新预留、无计费。异常清理不作重跑余额，不退款失败启动 |
| 4 空间与内存资源条件 | `layout/GROWTH.csv/json`、`space-candidates/CANDIDATES.md`、`CAPABILITY-FINAL-POINT.json` | 按完整布局至少缺1118221233字节规划余量。当前已知候选不足，尚无满足保护约束的完整空间处理操作可批准执行；需提供明确归属、足额且可审阅的资源处理条件，或继续保持NO_GO。本轮不新增归档、清缓存、升门、移动历史根或干预MC。最新RAM单点21394169856字节，当前点对稳定/启动门缺口均0；旧10.016GiB点和短缺记录仍保留，不能冒充当前缺口。连续30秒稳定尚NOT_RUN，执行时仍须13.5GiB稳定、12GiB原生启动、7.5GiB运行；不因单点变好取消门 |

普通SID：`S-1-5-21-579795416-3976474933-1047004540-1001`。挂载示例是`local-input/data`与`report`；每phase独立两卷，所有18个backing一直计库存。

空间数值是完整新布局相对已保存全库存及保守自有增量的规划差额，不是本轮新原子库存。后续fresh准入还保守保留完整176MiB，未扣除已落盘准备材料，实际可执行余量要求可能更高；用户提供等于规划差额的空间处理不保证准入。不得以旧点、采样峰值或额度批准替代最新真实检查。

建议一次回复按1/2/3分别明确批准或拒绝，并对4提供可满足缺口的具体资源条件。即使1—3同意，4没有真实满足也保持NO_GO；不立即提权、建卷或发压。实际执行前还需核最新完整库存、账本、源身份、权限与内存，不用这份准备材料替代真实回执。
