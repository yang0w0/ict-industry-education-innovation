# S07 既有 window_samples=1024 单点诊断

只改既有键 `routing.service_curve.window_samples: 1024`；沿用 qualified 3b63、observed、min8、严格零/正两侧、finite、TTL60000ms和全部公式。根执行 fresh RR 对照；本成员不生成配置、不执行程序。历史缓存/identity 接口提案保持封存、未实施。

**容量结论有条件成立。** 根已见单 backend 最多587业务请求，加最多4prime为591；512<591≤1024，1024是该上界的 nextPow2，不扫描其他点。新进程中某 backend×实际class 的**全部 ObserveDecode/put 次数**（不只有效 queue 样本，包含prime/其他合法观测）若≤1024，ring便不会因容量覆盖该格任何已写样本。S07若超过1024则不能沿用此保证；历史上界不是吞吐预测。

**边界。** `docs/interfaces/config.md:614,640` 的公开契约要求非负整数，0未配置；本项未记载业务上限。M7 `servicecurve.go:374–384` 对 WindowSamples≤0归一为64，正值不钳制、不设上限，1024原样保留；MinSamples独立归一，未与window互相夹取。负数在配置契约层拒绝，不能用M7兜底冒充配置合法。M0实现不在本次读取范围，未执行check-config；根应以既有Description确认实际1024/min8/TTL60000，不能只看输入文件。

**内存与CPU。** 每ring预分配64→1024，原始样本槽为16倍，增加960×sizeof(serviceSample)。样本按值含四组33桶解码暴露直方图，即使 exposure_training=false 仍占槽。按常见amd64布局静态估算约824B/样本，单ring约0.80MiB；若4后端×1实际class，加1个tier ring，共约4.02MiB槽载荷（原约0.25MiB），不含分配/字符串/临时切片等；未运行sizeof或内存测量。

put仍O(1)，普通缓存命中仍O(1)。dirty读取扫描实际count，另有分位数/分档排序；queue hinge对n个有效样本、u个不同压力约O(n log n+n×u)，最坏O(n²)。64→1024时二次部分理论规模可达256倍，但当前count、不同压力数和缺两侧提前返回决定实际开销，不能当实测CPU倍率。`ServiceCellFor/Snapshot` 在s.mu内read，额外拟合可能增加锁等待和TTFT；本次不运行profile。

**TTL与归因限定。**

- 1024只取消上述计数范围内的容量覆盖，不延长任何原样本TTL；年龄严格>60000ms仍排除。零侧可能在60秒末/排空期正常到期，模型应立即如实invalid并fallback，无put也遵守已qualified TTL缓存失效。
- 未出现合格两侧、有效样本不足8、x/y不合法或压力不能辨识时，仍应原fallback；不能发明早期零样本，也不能从prime落点推断首128分配。
- 这是**共享 ServiceCurve 窗口键**：`servicecurve.go:1404,1412` 同时用于backend×class与tier；影响queue、TPOT baseline/knee/slope、均值/分位和output-share等数据。排序公式不改，但不能把S07任何差异仅归因“保住queue零侧”。tier汇总多backend，已见总量可>1024，其容量仍可能滚动；冻结前基线估计也可能不同。
- 若该格总写入≤1024仍无hinge，容量覆盖已可排除，下一步只能按现有证据区分TTL/两侧/有效性；末态不证明模型全程持续生效。S07结果仍未知，不承诺达到双门。

源码范围仅M7及公开配置契约；无源码/接口/日志/时源/guard变更，无新补丁或模型缓存。
