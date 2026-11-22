# memo-functional-01（历史请求：已完成并返还）

COMPLETED / RELEASED / ACCEPTED。已使用 WINDOW-GRANT-functional-01.json 完成普通、构建、配置与真实race，最终以 WINDOW-RETURN-functional-01.json 和 delivery-functional-01/EXPORT.json 为准；不能复用已消耗的功能票。以下为该功能批次历史规格。当前源码为 `source-current`，由最新已封存联合源码 ZIP `603362b119fc5b620e40009c4c5f5d0f35242573eafa22fe6107e82a6f0b66e4` 移植 memo 自有 6 文件最小差异。完整 v8 答案闭环和联合路由/API 均保留，MIGRATION-v8.json 记录逐文件 SHA。未摄入未封存整数开发修复。

该批已按 replicas 之后的独占票完成并实际返还，缓存负责人已接受。下一阶段只等待新组合 exact 构建与独立性能票；不占用后续排队窗口。

入口（在本目录）：`python -B run_checks.py --ticket <absolute-grant.json> --go <go-bootstrap.exe> --gcc <existing-gcc16-root> --out checks-v8-01`。runner 从 `source-current` 模块解析实际 Go1.27.4，保留 GCC 的有效 ASCII 路径，记录二进制 SHA；期望编译/普通全 M8 测试、全构建、结构、4份完整配置检查、定向 race 用时约5–10分钟，仅随机 loopback httptest，不启 BGE/Qdrant/Mock 原生服务或发压。

兼容负责人标准票据：state=GRANTED、owner_thread=`01a1d356-96c4-7391-b186-323efaafefe2`、granted_by_thread=缓存负责人、scope 包含 `memo-functional-01`、not_before_unix/expires_unix、root_has_no_active_services=true；启动前另做当前进程/队列核验。票据时间只限制新步骤准入，实际已开始子进程必须终止后才能返还。

测试包括正负查找/RPC对照、发布/删除（含提交状态不明）失效、TTL边界、模型版本/回滚、取消/最终围栏、完整输入字段、多租户、复用请求对象及消息缓冲区、Reset后驻留与池归零、并发容量和答案守卫。开关不可在现有实例内改 opts；回滚为关闭配置后按既有流程重建实例，验证 off/on 配置与不同实例相同源码。

功能窗口不授权工程性能。后续独立票才可运行 `run_native.py --phase memo-only`（guard-only/memo-only 三对反转）；Gref-combination 是另一批 Gref/Gref-memo 三对，完整配置来自 `frozen-controls-v8`，不搜索D/L/权重、不将Gref称为G0。`PROTOCOL.json` 和 `NATIVE-CONFIG-FREEZE-v8.json` 已冻结同对仅 memo.enabled 不同；没有CPU/P99收益或正式40/30结论。
