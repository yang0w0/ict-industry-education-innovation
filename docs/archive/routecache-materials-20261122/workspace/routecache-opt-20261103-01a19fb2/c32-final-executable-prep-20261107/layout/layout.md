# 同一完整布局：9个过程、18份独立固定VHD，NO_GO_SPACE

本轮只做离线可执行准备，未建卷、挂载、格式化、提权、启服务或发压，未重新扫描完整根。`volume-plan.json`是与volume helper共同使用的唯一主接口；`LAYOUT.json`、`GROWTH.csv/json`与`targeted-owned-growth.json`给出同一组数值和身份。

## 容量分配与保留

| 顺序 | phase_id | 用途 | data virtual MiB | report virtual MiB | 每过程宿主backing门值字节 |
|---:|---|---|---:|---:|---:|
| 1 | diag01 | 唯一真实业务/观测/停止专项 | 255 | 31 | 299900928 |
| 2 | c32-p1-d | C32第1组直连D | 255 | 63 | 333455360 |
| 3 | c32-p1-g | C32第1组网关G | 511 | 127 | 668999680 |
| 4 | c32-p2-g | C32第2组网关G | 511 | 127 | 668999680 |
| 5 | c32-p2-d | C32第2组直连D | 255 | 63 | 333455360 |
| 6 | c32-p3-d | C32第3组直连D | 255 | 63 | 333455360 |
| 7 | c32-p3-g | C32第3组网关G | 511 | 127 | 668999680 |
| 8 | c64-d | C64原用途独立短测D | 127 | 31 | 165683200 |
| 9 | c64-g | C64原用途独立短测G | 255 | 63 | 333455360 |

所有data/report backing各自独立，新建失败、未完成、业务失败的容器全部保留；卸载不释放库存记账，不用上一臂的空间冒充下一臂独立容量。容器不改名复用、不扩容、不修剪、不删除。一个控制器串行运行9个过程；性能失败不能触发额外替补臂。

上述尺寸是可审阅的固定容量分配，**不是**测得的业务最大需求，不是把旧D/G或online_epochs ABBA存储预测乘倍数。没有为了适配当前24GiB余量缩小容器，也不声称这组尺寸是项目所需容量的通用最小值。业务输出/数据库是否能装入仍UNKNOWN：空间耗尽、完整证据写不下或读回失败就失败即停，保留原始材料，不截断或删除数据来判PASS。

每个C32臂600秒发压，3D+3G顺序D/G、G/D、D/G；C64两臂独立，不能替代C32长测。最终统一预算采用`../plans/budget.json`默认B：provision230秒、真实专项605秒、C32每臂1300秒合计7800秒，未预留需求8635秒；C64仅原用途1000秒，全部新增9635秒。当前未预留5848秒，拟从保护预算转拨2787秒后保护余额11853秒；全部激活时累计74547秒。该转拨仍待用户决定，实际保护余额14640秒与账本未改。旧8050/2202仅属于`draft01/`的已废止下界，不再作为最终计划。

内存门绑定实际owning C32冻结计划`c32-toolchain-fixed-20261106/runner-src/plan.json`：服务前14495514624字节稳定30秒、原生启动12884901888字节、运行8053063680字节。旧`new-final-resource-assessment.json`将runtime误写为8589934592的字段不是本次协议；本轮不修改或覆盖该历史评估，也不更改实际门。预算和内存协议文件SHA绑定在`LAYOUT.json`中。

## 外层宿主与内层的不同计量

每份文件只允许固定VHD格式。virtual size按MiB对齐，EOF按virtual+512字节footer核验；E盘实际主机cluster为4096，规划allocation按EOF向上整簇。18份virtual合计3630MiB；EOF合计3806340096字节，条件性allocation合计3806404608字节。创建后必须核对真实FileID、EOF、allocation、footer fixed类型及UID、API磁盘身份与卷GUID；任何不符合冻结边界的结果保留并拒绝执行，不能把规划值写成已测值。

每卷MBR单分区，起始offset1MiB，NTFS4096簇；不自动加GPT/MSR。分区表/对齐、NTFS MFT、日志/位图、临时和删除但仍占用的簇、每卷1MiB终态槽全部在固定虚拟设备内部，因此减少业务可用空间，不再加到宿主backing总额外。实际格式化元数据量与业务可用容量未测，不假定等于virtual。

固定VHD设备边界在身份不变、不扩容、全部写入受限的条件下给出连续物理容量界。整卷单次bitmap只给一个调用区间内的时点allocated观察，不能给连续峰值。内层逐文件logical EOF总和仍UNKNOWN，尤其稀疏文件可以有大于卷容量的logical EOF。继承采集算法为物理ID去重后分别累计logical与allocated，再取`max(sum(logical),sum(allocated))`；新方法把宿主容器EOF/allocation作为两条通道的文件记录，内层不重复计数。逐行保守增长规划不是采集器实测公式，不改原算法来制造一致。

原全范围16行/14唯一根、三个依赖排除项和物理ID去重保留，旧有效快照加工程根为17行/15根。后续runtime再明确加入authority与普通TEMP差分探针父目录，共19行/17根；本轮没有对新范围重扫。backing存放原证据根内：`c32-final-execution-20261107/disks/<phase>-<kind>.vhd`；挂载点是全新的`local-input/<phase>\<kind>`。不递归挂载根，不重复计内层，也不通过reparse遗漏backing或临时文件。原23归档、恢复映射、失败记录、源码包和全部旧根都保留。

宿主NTFS MFT/目录系统元数据不是原“根内文件EOF/allocation”计量字段；不借此宣称所有主机字节的物理硬界，原32GiB磁盘余量门继续执行。依赖模型/工具仅按现有固定身份只读复用，不在新过程里复制、更新或下载。

## 所有输出的归属与逃逸边界

| 对象 | 归属 | 边界/失败规则 |
|---|---|---|
| Qdrant storage/snapshots/temp、Mock/网关日志、stdout/stderr、RPC请求响应及原HTTP证据 | 当前phase data卷 | 显式绝对路径，原单流/HTTP子门保留；卷不足即停，不过滤后台错误 |
| 原生AIPerf SQLite/临时DB、raw导出、HTTP trace、profile/解析/请求分母与输出、原生stdout/stderr | 当前phase data卷；观察结果索引可写report卷 | `--artifact-dir`与所有原生输出根映射；四条prime独立保存；全部成功/错误/取消/超时请求保留 |
| 完整库存快照、bitmap原始结果、来源与节点/等待/回源、资源记录、失败快照、关闭与终态 | 当前phase report卷 | 不把停库后的盘点替代运行期证明；在途取消结果不作为有效样本；写不下仍是验收失败 |
| Python字节码、tokenizer/HF/UV/PIP等运行期缓存与临时文件 | 当前phase data/temp或拒绝写入 | 禁止安装/自动下载；显式cache参数/环境与实际工具行为一起核验，不能只设置TEMP就声称已沙箱化 |
| 管理/helper身份、所有权/阶段终态等卷外控制元数据 | 管理authority在`local-input/authority`；普通控制记录在原证据根新的metadata目录 | 合计8MiB总子门、单条256KiB和有限文件数，authority日志4MiB为其子门；计入原finish64MiB，不另加；authority无挂载点并加入runtime库存 |
| 新prep脚本、schema、离线fixture、源码快照、失败测试日志和审计 | 本次prep/audit目录 | 原audit112MiB总包络；本轮已有小文件消耗在内，不再作为额外增长双加 |
| 后续索引/manifest与最终交付小包 | 原finish64MiB剩余包络 | metadata8MiB以外最多56MiB；任何额外副本/重建产物必须先重新核对包络，不隐含免费空间 |
| 已有工程源、clean copy、B24 copy、pending源包及既有失败 | 原路径保留 | 按下面基数/定向增量计量，不挪出库存，不reset/clean |

环境重定向不是操作系统写沙箱证明。库内部默认缓存、Windows KnownFolder/WER/崩溃转储、未识别配置或子进程写路径仍有残余UNKNOWN；必须由执行前路径/依赖行为验证排除，排除不了就拒绝执行。不能把漏掉的宿主写入算作符合固定设备界。

`bounded_evidence.py`将每卷1MiB终态余量具体化为最多4个256KiB固定槽：先完整写零并fsync，payload先fsync，再提交length+SHA header；原位写一次，既不append/truncate也不删除。未提交半成品、损坏及超大记录准确拒绝，保留原字节。实际槽allocation仍需与卷/文件身份绑定；离线用例只证明格式和写入边界，不能证明建卷成功或业务完整。

## 既有基数、定向增量与精确缺口

复用唯一完整v5库存`new-final-stock.json`（SHA `9ab942c92798a9796834db161443f29b451cf6be44b6b04d5f1a717cc517a792`），logical22791610920、allocated22786380712字节；它是完整的非原子扫描，不是此刻原子快照或连续上界。本轮没有再次调用完整inventory。

只对本任务自有目录做同句柄FileID/EOF/allocation定向测量，文件级结果见`targeted-owned-growth.json`。旧clean/source127896629 logical及129694104 allocated、旧before-delta备份6337/8192已在快照基数内，不双加。新B24 copy（包含构建二进制）75776459/77551288，source delivery目录27761585/27771096均在快照后创建。工程根和review目录新增/改写也计入；无法精确差分的改写旧文件按当前全量保守重记，未把它说成真实新增精确值。

本轮计入基数的定向增量为logical103652659、allocated105460104字节；逐行保守growth求和为105460104字节。new-prep小文件已观察但从原112MiB audit总包络扣，不与完整预留重复相加。后续新文件、draft01历史备份和保留的失败夹具也用这个包络；本轮measurement之后的写入不是遗漏的免费空间。

最终预测严格使用原admission的`旧stock gate + 未来projected bytes`口径：旧gate22791610920 + GROWTH全部行counted_growth_bytes求和4096414088 = 26888025008。它是未来准入的保守规划，不是重计旧库存。旧draft01分别推演logical/allocated后再max得到更紧的26886153051，但与逐行保守growth表的口径不同，已完整保留为历史，不用于最终准入；新JSON由行求和生成并校验。

| 项目 | 字节 |
|---|---:|
| 18个固定backing条件性allocation | 3806404608 |
| 原audit112MiB + finish64MiB | 184549376 |
| frozen_future_growth_bytes | **3990953984** |
| 基数 + 逐行保守定向增量 + 完整未来布局的计划门值 | **26888025008** |
| 原24GiB门 | **25769803776** |
| 为满足严格小于门所需的减少量（差值+1） | **1118221233** |

此处future数值的knowledge是 **conditional hard reservation, not measured demand**；创建、格式化、allocation/身份与写入束缚尚未实机验证。数值封存并不等于准入。即仅旧stock logical加18盘EOF，忽略所有本轮新增和audit/finish预留，也已达26597951016字节，至少需要减少828147241字节才能严格小于24GiB；因此本指定布局确实NO_GO，不能靠省略日志、忽略失败臂或卸载盘来制造通过。

当前布局的完整计划缺口约1.04GiB；这不是声称任何可能实现都必需同样容量。下一步必须由用户明确决定空间方案、保护预算拟转拨2787秒及管理员准备条件；本轮不自动缩容、追加归档、清缓存、改门或挑选新参数，不创建前几块盘抢占资源。

## 离线验证与原始失败

固定槽初轮5项执行：3通过、2ERROR；magic字符串多1字节被固定header截断，回读准确失败。原源码、失败log和4份fixture全部保留。仅修正magic为准确16字节，换新的夹具目录执行最终5/5通过；没有覆盖失败记录。原12项观测控制测试、65项及真实专项均未重跑。

账本113304字节、SHA `f35d5cee7f360e89887fcd2d9473e3bd2d2c35de448073cf66b36a706da60f83`不变。源包SHA `4784f6ae0621155d46c9a50eb1b72063f46345336e98e7bd1372af93eeea3dd9`及manifest身份已核，仍NOT_ACCEPTED，未改源码或源包。

固定预分配和footer计算依据：[Microsoft原生VHD类型](https://learn.microsoft.com/en-us/windows/win32/vstor/about-vhd)、[固定VHD文件大小与512字节footer](https://learn.microsoft.com/en-us/azure/virtual-machines/windows/prepare-for-upload-vhd-image)。位图时点语义依据：[FSCTL_GET_VOLUME_BITMAP](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-fsctl_get_volume_bitmap)。

Final prearm revision: diagnostic605=parallel prearm45+original560; all eight native prearms are inside their original startup180. Prior2742 proposal is superseded, not executed. See ../plans/budget.json and ../OPERATIONS.md. Historical FREEZE v2 remains retained; FINAL-BINDING.json binds the current revision.
