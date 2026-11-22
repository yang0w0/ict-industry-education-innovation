# 唯一建议：固定容量自有卷 + 整卷一次位图；尚未批准/部署

这是供用户审阅的方法变更，不是原失败已通过。本目录不提供创建/挂载/格式化/扩容命令或实际执行入口，不调用真实服务或卷API。旧专项FAIL、partial与UNKNOWN全部保留。

## 原门与问题所属层

业务要求是实际请求、读回、存储和必要记录全部成功；资源目标是限定自有增长并保留全范围资源准入。当前方法用非原子逐目录全盘点证明完整logical/allocated，再对最大值守门。连续写入引起的临时文件和目录轮转会破坏扫描自身的稳定性假设，三次扫描失效不等于业务错误。反之，HTTP 200不证明业务最终读回或容量合规。

原 `c32-online-execution-v5-20261106/qdrant-plan.json` 明确：

| 不变目标 | 原scope与上限 |
|---|---|
| data联合门 | `[iv32/d01, execution-v5/qdrant-check]` 两根物理ID去重后的 `max(logical,allocated) <= 268435456` |
| report门 | `execution-v5/qdrant-report` 独立 `max(logical,allocated) <= 33554432`，32MiB是原已冻结门 |
| HTTP证据 | 64MiB，是data256MiB内的子门，不能另加到data之外 |
| 终态余量 | data/report各1MiB；终态回执各最多256KiB，原门内保留 |
| 全范围 | 原16行/14唯一根、3个依赖目录排除项、物理ID去重，24GiB/32GiB及单臂门、内存/预算门 |

当前partial后两次超过256MiB的数值不能证明同时刻越门，也不能证明合规。旧13项停止测试没有解决这个问题。

## 具体差异

| 条款 | 原方法 | 建议变更及不可省略条件 |
|---|---|---|
| 新执行存储 | 当前主机目录中的动态DB、临时、日志与HTTP文件 | 管理员新建两块仅本项目使用的固定VHD：data目标虚拟磁盘255MiB、report目标31MiB；旧数据不移动、不覆盖。Qdrant storage/snapshots/temp、全部运行时数据/日志、HTTP请求响应均映射data卷，报告/采样/失败证据均映射report卷。不得泄漏至默认临时路径或其他盘。 |
| 主机计量身份 | 内层逐文件logical/allocated之和 | 原全部根继续盘点，新增两个固定backing文件一并计入。内层对象全部由该容器物理承载；不得同时把容器和内层计两次。明确改为主机容器计量；内层logical总量仍UNKNOWN，尤其稀疏文件可能大于卷容量，不伪造原字段。 |
| 自有完整取样 | 要求活跃动态目录在前后枚举间稳定，最多3次 | 同一已验证卷句柄，读取几何 → 单次 `FSCTL_GET_VOLUME_BITMAP(LCN=0)` 整卷取满 → 再读几何；记录单次API前后时间、原始buffer哈希。非零起点、错误/短buffer/ERROR_MORE_DATA、卷身份/几何变化一律失败。不分页拼接、不重试挑样本。 |
| 容量连续上界 | 非原子扫描无法证明 | 只有全部写入被束缚于独占固定容量设备、几何在整个运行期间不可扩容且无逃逸的条件审计通过后，才能由设备边界给出连续上界；位图只提供调用区间内一个时点的完整allocated观察。当前适配器始终返回continuous_upper_bound=null，不把采样峰值当证明。 |
| metadata/临时/删除但仍打开文件 | 路径枚举无法保证同时刻覆盖 | 整卷位图包含全部已分配簇，涵盖NTFS元数据与仍占簇的对象；容量总边界包括它们，不忽略临时文件或内核占用。 |
| 固定backing附加开销 | 无 | 固定VHD footer、主机簇round-up、NTFS内层元数据和每卷1MiB预留均实际计入，不假定255/31MiB参数等于最终backing分配。实际data backing `max(EOF,allocation)` 必须≤256MiB，report backing必须≤32MiB，否则不准入，不提高门。禁用差分盘、自动增长、稀疏/压缩backing。 |
| 目录映射与全局盘点 | 原固定14唯一根 | 原全部16行/14唯一根保持，backing置于原证据根下独占新目录，新增交付源码/构建/报告根按实际并集补入，不移出范围。卷挂载点不能放在扫描树内以旁路原reparse拒绝；内层存储有明确卷GUID→backing映射。原历史根仍扫描，不视为容器替代的可删项。 |
| 业务与性能 | 原参数、Mock、输入和对照 | 只改存储/观测实现，业务参数和cap不改；这仍改变I/O路径，不能继承历史成绩。最终D/G采用同一新观测，全部开销计入，不扣除或声称扰动抵消。 |
| 停止 | 已离线通过但未绑定 | 原 `stop_control.py` SHA 7e60e49c78893ac92b17115352bbcfd33521986d9a56330c98404c5d1181eb8a 字节级复用；新的native边界检查取消，错误先锁存并请求精确自有关闭，不等待扫描。同步系统调用仍不能保证瞬时中断；真实关闭时延必须实测。 |

255/31MiB是预留footer与簇round-up的规划值，不是已测合规证据。按4KiB主机簇且传统固定VHD footer512字节的示意计算，合计backing allocation约299900928字节（286MiB+8KiB）；实际创建前必须查格式及allocation，不能拿该示意值准入。内层卷小于磁盘，NTFS metadata会进一步减少业务可用空间。另有运行代码、绑定与日志开销；本目录目前约30KiB，由最终完整盘点实际计入。

不用VSS：无需影子副本存储或卷写冻结，不创建覆盖其他任务卷的快照。没有修改重试次数、容量门、业务操作数量、缓存或调度来制造通过。

## 当前实现与验证边界

`volume_observation.py` 包含只读Windows backend及解析适配，`stop_control.py`与旧文件同SHA。适配器整卷取满、一次调用、容量/身份检查与取消均已实现；没有自动声明固定设备、写入束缚、连续峰值或运行通过。真实VHD、nativeAPI、存储布局绑定、真实停止时延均NOT_RUN。

初轮9/9 PASS（原始工具输出，回执 `validation-run01.json`）；增加native调用短返回/ERROR_MORE_DATA边界检查后11/11 PASS（`validation-run02.log`）。随后发现Python同名模块缓存可使“已核文件SHA”与实际导入对象不一致，改为直接编译执行已哈希字节并补缓存冲突负例，最终12/12 PASS（`validation-run03.log`）。前两轮记录保留，`FINAL-SOURCE-BINDING.json`为最终身份，旧`SOURCE-BINDING.json`只描述上一轮。只测试新适配及原停止控制绑定，不重复原13项或65项。Windows backend由假的DeviceIoControl检查参数/返回长度；不能冒充真实卷API通过。

## 一次性所需决定与最小后续条件

用户需决定是否接受上表“内层逐文件计量→保留全范围主机计量+受限卷位图”的方法修订，并提供/允许管理员准备仅本项目的两块固定容量卷；拒绝或不能提供时，连续写DB取样/容量验收继续BLOCKED，工程源码工作继续。

当前进程Administrator=false；本机只有diskpart/vssadmin，未发现New-VHD/Mount-VHD/diskshadow。微软文档规定只有管理员能打开卷句柄；本轮未调用真实FSCTL，实际返回码NOT_RUN，不伪造AccessDenied。管理员准备卷不等于本任务获得提权，也不授权触碰E/C整盘或其他任务。

接受后必须在任何发压前冻结：真实卷GUID/序列号/几何、固定backing FileID/EOF/allocation/ACL、所有写入路径与新完整根并集、关闭调用源码/二进制/配置、精确预算及一次专项验证顺序。容量不足、日志丢失、disk-full、重解析逃逸、业务/读回/覆盖/终态或真实退出失败均保留失败即停；不得再以增大磁盘或新增专项挑成功。性能验证按最终源码和新观测另行预注册，不能让此离线12项替代。

## 官方依据

- [FSCTL_GET_VOLUME_BITMAP](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-fsctl_get_volume_bitmap)：位图对应一个时点；卷持续写入后该结果可立即过时；管理员卷句柄要求。
- [VOLUME_BITMAP_BUFFER](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ns-winioctl-volume_bitmap_buffer)：起始LCN、cluster数及每位含义。
- [NTFS_VOLUME_DATA_BUFFER](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ns-winioctl-ntfs_volume_data_buffer)：序列号、扇区/簇总数及尺寸，用于同句柄几何核验。
- [管理VHD](https://learn.microsoft.com/en-us/windows-server/storage/disk-management/manage-virtual-hard-disks)：固定/动态磁盘模式及管理员/Backup Operators前提。
