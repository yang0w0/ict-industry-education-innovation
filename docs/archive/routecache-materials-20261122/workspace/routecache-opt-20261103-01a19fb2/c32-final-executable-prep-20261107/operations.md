# 受限执行及契约操作说明

本文件是后续获准且所有资源准入成立时的操作顺序，本轮不执行。真实卷、ACL、token、named pipe、设备API与实际退出均NOT_RUN；当前进程未获提升权限。

## 对象与计量

执行卷清单是`volume/volume-plan.json`，其18行公共容量字段与`layout/volume-plan.json`匹配，另由冻结生成器加入绝对backing/mount路径和权限身份。每phase新data/report两份固定VHD，不复用前臂数据库；18个backing不覆盖、不删除、不压缩、不稀疏、不扩容。新backing绝对根为`workspace/routecache-opt-20261103-01a19fb2\c32-final-execution-20261107\disks`，新挂载点为`local-input/<phase>\data|report`；管理员authority精确为`local-input/authority`，不遍历挂载根计库存。

旧采集器跨全部roots按物理文件ID集合U去重，分别累计`L=sum(logical EOF_i)`、`A=sum(allocated_i)`，最后门量为`max(L,A)`；不是`sum(max(logical_i,allocated_i))`，也不是L+A。增长规划表逐row保守上界再求sum，是未来预留估计，不改变实际采集公式。

新容器方案在宿主全库存中将每个backing作为一个物理文件计一次，仍用上述去重后总量公式；它以容器替代内层DB文件，是**method change**。整卷bitmap观察DB/temp/已删除但尚占簇/NTFS元数据，不能证明内层逻辑长度总和。**inner logical=UNKNOWN，旧门没有通过，旧真实FAIL/partial原样保留。** 单调用位图只给时点观察，sampled maximum不代表连续峰值。连续物理界还须实际固定容量、allocation/不扩容与全部业务写入OS约束同时通过。业务能否装入仍UNKNOWN，写满、丢证据、错误读回或逃逸即FAIL。

实际全库存沿用原16行/14唯一根及3依赖排除项，保留全部历史；加入工程根后17/15，再加入authority和普通TEMP差分探针父目录，后续运行合计19行/17根。backing在原证据根计，内层不重复加；挂载根不作为普通目录递归扫描。此次没有重新扫描全库存、没有收窄范围。

## 管理员与普通控制器

1. 普通控制器核对最终seal、现有源/模型/DLL/AIPerf身份及预算。须明确批准转拨2787秒且provision前完整布局资源准入满足后才有新的实际账本事件。每phase在其预算时钟起点前付款一次；随后完整库存与RAM至少30秒采样并行共享45秒，首次普通差分探针建立也在该窗口计费，失败不退款。native八臂的窗口包含在原startup180；diag单独增加45秒。不得预充所有后再拿未执行臂预算重跑。
2. 单独提升的provision入口只接受冻结清单和身份。先拒绝任何既有backing/挂载/authority目标；用FULL_PHYSICAL_ALLOCATION新建fixed VHD并从该句柄取得API物理路径。核对新RAW、虚拟、非boot/system且大小匹配后才初始化单MBR、offset1MiB单分区、NTFS4096、挂载精确新目录。格式化按实际新InputObject，不接收猜测DiskNumber，不对C/E物理盘或其他卷format/partition/clean。
3. 操作后登记有界回执，再核实际EOF、allocation、同句柄FileID/final path/链接数/属性/footer fixed type及UUID、设备映射、partition offset/length、卷GUID/NTFS序列号/簇几何。成功末尾才写权威manifest，失败保留partial回执而不冒充权威成功。authority由BA拥有、保护父链，普通SID只读；目标冲突/身份不一致不回退猜测。中途失败保留所有backing和回执，只在既有230秒中的40秒处理准确匹配的新自有对象，失败不重试。
4. provision成功时该40秒整组异常清理额度延期一次，用于整组中止后仍未使用的卷，不能被每phase再领取。平时每phase自己的40秒只关闭该phase业务、两helper及卸载两卷；最终不留一个未计费的18卷卸载阶段。已经卸载的backing继续计库存。
5. 管理员只启动有限`admin_coordinator.py`，exact ordinary controller PID＋GetProcessTimes创建身份＋SID经named-pipe内核验证。白名单9phase顺序；只接收typed phase_start/phase_stop/end_session，不接受任意命令、路径、GUID或磁盘编号。每次只观察当前phase两卷，每helper只访问对应固定manifest卷；会话总截止最多9635秒，失去控制器或超时即关闭自有job并保留失败。
6. 网关/Mock/L3/AIPerf使用普通源token派生的WRITE_RESTRICTED独立phase SID，禁用权限、禁止elevated/admin token。CreateRestrictedToken→显式三stdio handle列表→suspended child→kill-on-close Job→Resume；CreateProcessAsUser失败1314就拒绝，不转管理员运行。普通管理员建卷不等于普通进程能读卷句柄；FSCTL只在已提升的有限helper中执行，业务只读受保护结果。
7. 普通TEMP先建立有归属、可创建/追加/删除的基准，再由受限worker证明该同目录写入被拒；data/report写应成功。另对authority及观察证据做append/delete/rename拒绝检查。设置TEMP只说明路径意图，实际token和差分探针失败则不启服务。探针父目录36字节sentinel及16KiB保守包络在原finish64MiB内；保留失败，不清理缓存。

## 全写路径

| 写入者/对象 | 精确边界 |
|---|---|
| Qdrant storage、snapshots、temp | 当前data卷`qdrant-storage`、`qdrant-snapshots`、`qdrant-temp`，由实际role_config封存；不存在默认回落目录 |
| 网关配置、Mock/网关/L3 stdout/stderr | 当前data卷及角色显式日志名；配置脱敏，密钥仅本地合成值；L2驱动memory |
| HTTP原请求/响应、错误/取消及元数据 | 当前data卷`http`、`http-meta`；Authorization不写元数据；旧HTTP64MiB专项子门保留 |
| AIPerf SQLite、raw/processed/trace/profile导出、native stdout/stderr、observer mmap、输入解压 | 当前data卷`client`、`input`及显式artifact-dir；输出分母全部保留，四prime另记 |
| TEMP/TMP/TMPDIR/APPDATA/LOCALAPPDATA/USERPROFILE、HF/tokenizer/UV/PIP/XDG cache | 当前data卷`process-env/<key>`及显式cache子目录；不下载、不安装；不改系统HOME |
| bitmap通道、封闭日志索引、资源、完整库存、错误/终态、worker两stdio | 当前report卷；bitmap BA所有/普通只读。stop文件普通可读写、phase SID只读，当前实现由admin coordinator接typed RPC后写单字节S；终态4×256KiB预分配槽 |
| 管理员authority manifest、coordinator log | 精确authority仅管理员写、普通只读；日志4MiB，manifest/claim等另保守512KiB，均在原8MiB合计子门内 |
| 普通控制器最终身份/闭合小记录、原native-final字节副本 | 原证据根新metadata子目录，不能写authority；host cap3276800B，单条256KiB/有限文件、不重置组计数。每phase绑定/付款来源副本等放本phase report只读host-resource内 |
| 财务intent/shadow/恢复证据与普通probe | finance cap376832B，probe16384B；与host3276800B合3670016B=3.5MiB，加authority4.5MiB共8MiB，仍在原finish64MiB内，不另加门。失败/partial证据也计入 |
| 新准备脚本/fixture/失败测试、最终索引 | 原audit112MiB与finish剩余56MiB包络；旧源码包和干净副本只读复用不再复制 |

Windows KnownFolder、WER/崩溃转储、未知库缓存及子进程均不能仅靠环境变量排除；实际WRITE_RESTRICTED写检查和只读依赖校验有任一无法闭环即NO_GO。观察器错误、系统代写可能性及未测logical不写成已解决。

完整规划投影为26888025008B；当前aggregate early仍24GiB，历史严格门NO_GO原样保留。[本组26GiB提案](revision-20261107-finance-quota/QUOTA-PROPOSAL.md)的名义余量为1029262416B，严格追加上限1029262415B。只有精确本组配额修订获批、所有执行源/绑定核对及定向边界检查完成后才可用26GiB；fresh库存、32GiB hard、32GiB宿主可用空间保留、每phase容量及RAM门不变。

## 唯一专项与正式顺序

provision上限230秒包含完整18对象工作180秒、异常40秒、记账10秒。实机是否能装入此上限未证明；到期保留失败，不静默延长。

diag01上限605秒：先增加共享45秒完整库存/稳定RAM准入（两项并行，首次普通基准在内），随后绑定/受限探针10；原Qdrant工作200；其余五角色装配180；完整L3/回放/隔离/错误/取消/物理读回120；共同停止40；记账10。旧250无法包含这些新增操作，旧560也没有首次45秒准入。原101 HTTP准确为1 health＋100业务（9准备、80变更、11结束）。新固定28请求、统计等待2..12、health额外0..45分别记，总controller131..186。8个推理请求中7完整＋1真实可见后取消，401另记；应用内部HTTP不偷塞controller分母。另两次完整宿主库存要与实际mutation区间重叠，每次一call≤45秒、无重试，位图持续观察。所有步骤在各自绝对截止内；不能装入即FAIL。

C32六臂按D/G、G/D、D/G串行，各1300秒：从预算起点共享startup180（包含45秒并行准入、helper/token/探针/材料化及服务启动、四prime）＋native600发压/120grace/60export＋290排空＋共同停止40＋记账10。准入完成不重置180；四prime不入测量分母。三对各自满足P99 TTFT降低40%、全请求平均TPOT降低30%，所有6臂及P50取舍完整披露，任一失败不择优替换。

C64严格两臂D/G各500秒：180共享启动（含45秒并行准入不续时）＋60发压＋120grace＋60export＋30排空＋40共同停止＋10记账，总1000秒。workers8/RP4、cap6000显式区别C32的4/2、48000。仅容量/运行/完整性发布门，性能全部照报，不另加40/30硬门，也不当C32长测或跨轮稳定性。

每phase正常结束或首错均以原first-close共同40秒为截止，不能RPC后重新起40秒。原始最后API可早于或晚于first-close（失败时在途）；helper最后完整call必须在实际最后API与worker退出/stdIO释放之后开始。先核worker实际退出、Job无后代、stdio释放，再停止两个helper并核真实OS退出码，最后精确卸载两卷。任何forced/超时/未知身份不通过，保留原始结果。

## 准备输入到真实输入的有限派生

seal内的`volume/volume-plan.json`、session/proof示例始终保持NOT_APPROVED/PREP_ONLY；不能原地改它们再沿用旧SHA。用户对精确seal及本文件范围明确批准后，操作人员只在新的runs/或计入包络的控制目录保存派生JSON，输出用x模式拒绝覆盖并记录自身SHA。

卷计划只能在原18行、路径、尺寸、helper表及所有权逐字段不变的前提下，依据真实整组资源准入和批准回执，将`execution_admission`派生为APPROVED并附来源引用；新SHA传给provision。它表示已有事实，不能只修改字符串制造事实。初次资源评估用尚未建卷的完整既有范围加全部3990953984字节未来预留；建卷后阶段准入改为实际19行/17根、18个backing计一次，再保守留完整176MiB。

实际mounted manifest只能来自provision权威输出。普通host的actual-session仅替换真实controller PID/FILETIME/SID，完整来源和最终SHA交给单次管理员入口；实际deadline由已计费起点推导，不能用人工等待续期。业务binding由冻结builder重算加admit真实proof生成。

财务入口`executor/financial_provider.py`已经实现。它核实际用户回复record的`origin=explicit_user_message`、非模板与非空user_reply，并用独立带外`--approved-user-decision-sha256`核该record；record须绑定精确package SHA、session nonce、初始ledger SHA、budget计划SHA、provider源码SHA及四项决定。缺任何授权或只填APPROVED/示例模板即拒绝。默认CLI只输出DRY_RUN_ONLY；真实写入还须`--execute-authorized`，详见[财务操作说明](revision-20261107-finance-quota/FINANCIAL-OPERATIONS.md)。

首次唯一`PROTECTED_BUDGET_TRANSFER`保持2787及保护14640→11853、未预留5848→8635、总86400。provider在原dispatch兼容锁下同步ensure当前phase的reserve→charge→原子发布`precharge-input.json`及ledger snapshot后才把真实proof交host；host不自制外部付款输入、不等待另一个缺失writer。fee为provision230、diag605、C321300/C64500，C64仅原1000用途hold；不预扣未执行phase。账本以旧prefix不变的持久化事务发布，intent/partial保留；重复恢复只确认财务提交，不授权业务重跑。close只release未消费预留，已收费失败不退。8项temporary-ledger测试PASS；实际provider-host整合独立收口，不把临时账本结果当真实授权、容量或性能证据。本轮真实ledger没有新增转拨/预留/收费。
