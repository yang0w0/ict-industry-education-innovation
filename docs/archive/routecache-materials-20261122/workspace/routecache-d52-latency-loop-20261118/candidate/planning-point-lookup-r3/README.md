# r3 原答来源点读闸门

pt1 记录了 1,263 次点读 HTTP 和 128 次严格正确点读。共同正确的 779 次 L3 请求中，124 次成功点读的同键 P99 从 68.48 ms 降到 23.16 ms，其余 655 次从 85.27 ms 升到 101.90 ms。r3 用本地证据在 HTTP 前筛掉未证明有来源对的尝试。 [pt1 同键复算](../../analysis/c64-planning-point-pt1-branch-matched-safe.json)

- 仅在同一进程的 Qdrant 写回获得 `ok/completed`，且原答具备有效 `stop`、完整 planning 算式及当前策略证明后，才随 Stage1 写入有界提示。提示仅保存任务、来源哈希、答案身份和秒级期限。
- 从原 Stage1 候选中核对同任务、同查询上下文、不同请求与提示、不同完成 ID、同模型的一对来源。得到一对才沿用 r2 的原始 ID 集合发起点读。既有的两次权威读取、租户围栏、最终版本、论证和答案标准继续适用。
- 刷新开始即弃用旧提示。现有 scroll 不取完成来源，旧 `sourceDigest` 也无法证明原答仍是此前的完成。跨副本、冷索引、过期、写入不确定及并发变化均走原 lookup。原存储字段、scroll 投影及依赖保持原样。

开关 `ROUTECACHE_PLANNING_POINT_LOOKUP` 默认关闭。以冻结 7ff7 为父，构建前验证并逐字节复现 r2，再在新目录生成 r3。

```bash
python -B build.py --out local-repro
```

实际 [构建回执](local-verified/receipt.json)记录了输入、Linux amd64 产物和两档测试的 SHA-256。每档通过 13 项顶层测试及共 58 个含子用例的检查。pt1 原档没有可判定同进程提示跨刷新覆盖率的记录。r3 的实际命中保留率、请求节省和尾延迟未测。
