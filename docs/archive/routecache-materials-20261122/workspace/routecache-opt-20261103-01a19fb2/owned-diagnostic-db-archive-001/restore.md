# 精确关闭DB恢复

本目录只准备了三个已关闭DB共285个原成员的gzip副本。`plan.json`、`restore-map.json`和每个gzip的完整SHA、解压字节数及SHA都已经准备验证。独审通过前不能替换原件；当前prepare不删除原件。原001/003诊断失败状态、日志、HTTP、资源、source和账本保持原样。

允许范围：

- `diagnostic-acquire-001/native-stack/dependencies/qdrant-storage`
- `diagnostic-acquire-003/nc/dependencies/qdrant-storage`
- `diagnostic-acquire-003/nt/dependencies/qdrant-storage`

Root只能在新独审accepted且绑定本次script/plan后执行：

```powershell
Set-Location -LiteralPath 'workspace/routecache-opt-20261103-01a19fb2'
$env:PYTHONUTF8='1'
& 'workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe' -B diagnostic_db_archive_001.py apply --execute
```

恢复时一次显式指定`restore-map.json`中原source相对BASE路径，不支持通配符或目录展开。例如，先从map选定一个路径，再运行：

```powershell
& 'workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe' -B diagnostic_db_archive_001.py restore --source 'diagnostic-acquire-003/nc/dependencies/qdrant-storage/raft_state.json'
```

恢复程序核对冻结map、旧不可变账本prefix和允许的合法追加、完整gzip SHA、解压长度/SHA及现有目标。现有不同内容不覆盖，范围外路径拒绝。必须保留源目录；归档不会删除目录。恢复受原全局资源保护约束，空间不足会停止并保留恢复journal及partial文件。具体路径必须确实位于map，例子不能替代查map。

`phase-resource-forecast.json`包含v4新增800MiB配对预测下的条件投影，不能替代Root替换后的新完整库存准入。所有失败预扣不退；归档不消耗或重置正式候选名额。
