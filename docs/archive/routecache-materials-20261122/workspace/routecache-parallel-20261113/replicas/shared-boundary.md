# 共享集合结论

当前支持边界是同机、两个独立集合、独立 owner、每集合唯一协作部署进程。共享集合不受支持；不改变原 Go 配置门。SQLite `BEGIN IMMEDIATE` 仅保证使用同一注册库的部署工具不会重复启动一个集合，不能阻止裸二进制、别的主机或 Qdrant 管理员的写入。

以下依据均来自 SHA256 `3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3` 的封存源码。`source/` 是其独立解包副本，不读取活动树推断历史行为。

原生补充已改绑封存v8：源码ZIP `63f4d5ae6d031f31d88277a79cbb0b8d1c86aa18b01222749ac07e366b20b3d9`。本表涉及的四个存储/配置文件与v7逐字节一致，证明见 `STORAGE-PROTOCOL-v8.json`。首个批次的启动失败保留；修正批次 `runs/native-supplement-v8-yaml-02/RESULT.json` 已实际复现下述三种存储反例，FINAL-VERIFIED.json另验证退出与端口。

| 必需能力 | 当前存储协议 | 阻断 |
|---|---|---|
| 唯一维护者及原子故障接管 | lifecycle store 仅 load/flush/delete 三个接口；没有 acquire/renew/compare-and-swap | owner 字段可由多个进程相同使用，没有互斥依据 |
| 失权后的服务端 fencing | DELETE 过滤 entry_kind + owner + IDs | 不比较持有者、epoch、版本、保护时间；已发出的旧请求仍可提交 |
| 热度归并 | flush 用 set_payload 覆盖 snapshot | 同一组的较旧快照可以覆盖另一副本的新命中/频次；不是增量归并 |
| 命中与删除互斥 | semanticLifecycle 的 gate/mu/pins/generation 均是本进程内存状态 | A 的有效 delivery pin 对 B 的删除不可见 |
| 跨 owner Reset | Qdrant Reset 只过滤 entry_kind=routecache_semantic | 在共享集合会删除其他 owner 的语义点 |
| 同集合新旧进程交接 | 本地 gate 与服务端已发出 HTTP 请求之间没有事务 | 仅让租约过期、切换 owner 或写 epoch 标签，不足以 fencing |

复核入口：`source/internal/cache/semantic_lifecycle.go`、`semantic_lifecycle_qdrant.go`、`semantic.go` 的 Qdrant Reset，及 `source/internal/config/semantic_lifecycle.go`。

原生补充 `native_probe.py` 已执行当前adapter等价的存储操作序列：新热度30之后旧快照10覆盖；epoch2后旧DELETE仍删除；Reset删除foreign owner。成功回执中passed=true，三项观测均实际断言通过。该反例不声称Qdrant本身绝无其它并发能力，只证明本次绑定的客户端协议缺少所需条件。

保留独占门并使用分库，避免为未证能力新增 Redis/etcd 租约后冒充支持。共享模式下一步需要一个能在每次写入/更新/删除提交时原子验证 epoch 的存储或受控写入边界，同时解决跨副本 pin、热度归并、Reset 作用域及延迟旧 RPC；必须先封存新协议并测唯一维护者、失权请求和崩溃接管，再考虑解除门。

本线故障接管采用新集合，旧集合永久隔离，可能冷启动回源；不将它叫作同集合热接管。干净退出须退出0、worker joined、pending=0、active=0、无强制取消、排空≤8000ms，才允许注册库复用原集合。
