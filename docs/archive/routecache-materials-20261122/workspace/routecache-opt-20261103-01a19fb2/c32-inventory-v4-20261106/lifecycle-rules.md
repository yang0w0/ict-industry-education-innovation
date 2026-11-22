# 固定 Qdrant 1.15.1 的动态库存边界（离线依据）

官方 `v1.15.1` annotated tag 为 `1404ba50da9d70ad0a49a7e3bb2c1acb4848d276`，指向 commit `af7ab5b192f01c9d9cd7fff119eab2ae73755cc0`。它与原验收日志中的 `af7ab5b1` 前缀一致；正常二进制仍以本地SHA为准，没有重编译或声称可复现构建。没有本地版本源码，仅对官方固定commit的必要文件与固定依赖取证，未下载整个仓库。原始文件、SHA和逐项行号见 `source-evidence.json`。

v3真实专项的直接事实是：当前owner下payload_index `.log`枚举后消失，以及同一segment.json路径出现不同FileID；完整计数因此为null。两个完整fullscan均为attempt1，虽各区间有真实turnover，也没有覆盖自然retry。源码支持合法生命周期解释，但没有OS删除/rename调用轨迹证明那次事件的具体执行者；compaction仍是推断。

## 实现依据

- segment状态文件名为segment.json；save_state调用atomic_save_json，后者使用AtomicFile AllowOverwrite。[固定源码](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/segment/src/segment/segment_ops.rs#L336)、[IO实现](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/common/io/src/file_operations.rs#L20)
- Cargo.lock固定atomicwrites0.4.4；官方crate的SHA已与lock checksum相符。其临时对象是目标同父目录中的`.atomicwrite<random>`目录，内部tmpfile.tmp；Windows提交使用MoveFileExW REPLACE_EXISTING和WRITE_THROUGH。因此旧路径相同而FileID不同可以来自正常原子保存，临时目录也会创建和消失。[依赖锁](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/Cargo.lock)、[固定crate源码](https://docs.rs/crate/atomicwrites/0.4.4/source/src/lib.rs)
- segment创建使用UUID子目录；优化器把构建完毕的临时segment整体rename到segments/UUID。drop_data先将UUID路径改扩展为UUID.deleted，再递归移除。[UUID生成](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/segment/src/segment_constructor/segment_constructor_base.rs#L763)、[构建后迁入](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/segment/src/segment_constructor/segment_builder.rs#L679)、[退休目录删除](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/segment/src/segment/entry.rs#L744)
- 临时构建父目录实际为shard/temp_segments，子目录前缀segment_builder_；装载时clear_temp_segments会清除旧临时树。它不是YAML里任意qdrant-temp路径的泛授权。[目录常量和父路径](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/collection/src/optimizers_builder.rs#L21)、[临时目录构造](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/segment/src/segment_constructor/segment_builder.rs#L769)
- payload_index可打开RocksDB；其选项启用日志复用及过期文件删除。仅盯6位数字.sst/.log会漏掉同一存储引擎的其它普通文件及JSON/temp生命周期。[索引后端](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/segment/src/index/struct_payload_index.rs#L312)、[RocksDB选项](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/segment/src/common/rocksdb_wrapper.rs#L52)
- 同一Cargo.lock固定qdrant/wal commit `c4b26b9c0ccc0e06ba7391189e4c8eac051ca531`。WAL实现会创建open段、将段rename为closed段并在prefix_truncate删除旧段，装载时删除tmp段。因此shard/wal下普通文件的命名变化与消失也具有版本依据；wal目录本身仍应绑定固定身份。[固定WAL实现](https://github.com/qdrant/wal/blob/c4b26b9c0ccc0e06ba7391189e4c8eac051ca531/src/lib.rs#L390)、[段迁名](https://github.com/qdrant/wal/blob/c4b26b9c0ccc0e06ba7391189e4c8eac051ca531/src/lib.rs#L546)
- SerdeWal的first-index不是.json扩展名，但flush_first_index同样调用atomic_save_json。因此wal内也会出现同父`.atomicwrite<random>`临时目录及tmpfile.tmp，并以原子提交替换first-index的文件身份；不能按.json扩展名或只允许普通临时文件来定义生命周期。[first-index常量](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/collection/src/wal.rs#L76)、[原子保存调用](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/collection/src/wal.rs#L209-L220)

## 建议的结构化准则

这些是供scanner/retry共同实现和测试的规则，文档本身不授予执行或修改历史证据的权限。

| 层级 | 规则 |
| --- | --- |
| 当前调用显式给定的唯一owner/qdrant-storage及drive到它的全部祖先 | 固定身份、普通目录、无reparse；根消失/替换/权限失败不可retry。不能借路径字符串或同名PID重新确认所有权。 |
| collections、预期collection、数字shard与segments容器 | 创建完成后绑定稳定anchor。当前阶段没有删除集合/分片或替换容器的操作，故这些对象替换不可retry。首次建库期间若尚未存在，应在明确setup阶段注册；不把任意后发现collection当既有授权。 |
| segments/UUID、segments/UUID.deleted动态单元及其普通后代 | 可正常创建、消失、整体迁入或退出，包含内部文件同路径原子替换、嵌套普通目录变化；根据结构和实际旧/新见证申请有界fresh retry，不逐basename扩白名单。若跨attempt该动态单元已退休，不要求已退休子目录身份永远存在；固定anchor仍须相同。 |
| shard/temp_segments/segment_builder_*及普通后代 | 固定版本明确的临时构建单元；只在当前owner、预期collection/shard和明确阶段内开放。startup整树清理应发生在阶段注册之前；不把固定anchor变化混为子树rotation。 |
| 上述动态单元内.atomicwrite随机目录及其后代 | 临时目录创建/消失与目标文件同路径FileID变更属于有依据的候选生命周期。必须记录旧枚举身份、新对象身份/类型、稳定anchor证据和变化原因；不能只凭字符串排除它们的字节。 |
| shard/wal的普通文件后代与原子保存临时目录 | 活动WAL数据子树的段创建/迁名/截断、first-index同路径原子替换、`.atomicwrite<random>`目录及其tmpfile.tmp创建/消失均有版本依据，可按typed见证申请有界fresh retry；wal容器固定，不把其它任意目录或未证明的类型替换放开。此行补充版本依据，不修改既有原WAL授权边界。 |
| 历史数据、其它任务、MC、当前根之外或无版本依据的路径 | 默认deny；任何missing/replaced/added错误均保持失败。active数据树可动态不等于整个qdrant-storage任意位置可替换。 |

每次变化都先保留原始完整错误及旧/新typed witnesses，原样给出complete字段null和partial下界。有界重试只能取得一份新的完整成功采样，不能过滤错误后宣称原采样完整。普通文件/目录reparse、跨卷/越界、类型冲突、权限错误、owner或稳定anchor变化一律失败。fresh完整值与observed sampled maximum分开；后者不是两次扫描间真实峰值上界。原3attempt/45秒/8MiB及全部资源门保持，最终不能取得完整值则NO_GO。

v4还须以合成正负对照覆盖JSON原子保存、动态目录轮换、文件创建/消失、父anchor替换拒绝和历史默认拒绝；本任务没有发起真实诊断、压缩、归档、删除、缓存清理或计费。
