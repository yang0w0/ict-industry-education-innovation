# 现有 B24 / DG22 完整缓存源码审计

封存与静态检查：PASS。业务源码、规则、二进制未修改，未发业务请求。

B24 / DG22 二进制分别为 8aa1304e…b1a4001 / 8337d4df…aae09e2；逐文件哈希在 JSON。两版本 M8 解析和缓存实现与共同父封存一致。

关缓存需同时关闭 cache.enabled 与 cache.l3.enabled；完整缓存沿用 enforce / staged / overlap_upstream=false。staged 本身启用协调并发路径，因此逐条 HIT 的 Do=0 仍需实测，不能由 X-Cache-Status 推断。

初始化四条必须是真实成功回源，全部成功排空且无重试。客户端请求数或HIT标签不能代替证明；staged HIT可能已提前选点/预留，需单独验证释放。前四 Pick 不训练，下一条 SelectedAt 为学习锚。

DG22 只上报完整成功、无错误/取消/重试的 DISABLED/MISS 流式真实 Mock 回源，排除 HIT/MERGED；单位和来源严格校验。fit/cal 的有效纳入数不能用 submitted 字段代替。

CommitRegistered 在与 guard 选择共用锁内完成真实登记和预留移交；租约幂等结算，结束仍按真实工作释放，无预测提前释放。

实际回放答案/条目适用范围、零额外 Do、每臂真实初始化、训练样本与释放闭合由新实验逐请求证据验真。所有未知项保留 UNKNOWN。
