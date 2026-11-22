# 六份恢复索引

六份原路径现需显式恢复后才能直接读取。所有恢复映射与原mtime已保存，原工具CREATE_NEW禁止覆盖；恢复不承诺原FileID/ACL。本轮未执行恢复。

| 序号 | 原绝对路径 | gzip绝对路径 | 恢复映射 |
|---|---|---|---|
| 18 | workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c4096-l3-memory\artifacts\profile_export.jsonl | workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\18-baseline-9eb90ed33064-profile_export.jsonl.gz | workspace/routecache-opt-20261103-01a19fb2\c32-online-execution-v5-20261106\archive6\state\18\restore-map.json |
| 19 | workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c2048-baseline\artifacts\profile_export.jsonl | workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\19-baseline-26485b39fc36-profile_export.jsonl.gz | workspace/routecache-opt-20261103-01a19fb2\c32-online-execution-v5-20261106\archive6\state\19\restore-map.json |
| 20 | workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c1024-baseline\artifacts\profile_export_raw.jsonl | workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\20-openloop-50da1ef6f44b-profile_export_raw.jsonl.gz | workspace/routecache-opt-20261103-01a19fb2\c32-online-execution-v5-20261106\archive6\state\20\restore-map.json |
| 21 | workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-baseline\artifacts\profile_export.jsonl | workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\21-openloop-ea4bce27a371-profile_export.jsonl.gz | workspace/routecache-opt-20261103-01a19fb2\c32-online-execution-v5-20261106\archive6\state\21\restore-map.json |
| 22 | workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\artifacts\profile_export.jsonl | workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\22-openloop-92d80fff1bea-profile_export.jsonl.gz | workspace/routecache-opt-20261103-01a19fb2\c32-online-execution-v5-20261106\archive6\state\22\restore-map.json |
| 23 | workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\native\gateway.stdout.log | workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v4-route\23-openloop-0e357b8689de-gateway.stdout.log.gz | workspace/routecache-opt-20261103-01a19fb2\c32-online-execution-v5-20261106\archive6\state\23\restore-map.json |

复用归档工具的restore子命令，并指定source-plan SHA、authorization SHA及单个rank；绝不覆盖已有原文件。恢复会改变库存，任何后续准入必须重新盘点。
