# 追加授权17：单文件无损归档

仅归档当前用户明确列出的第17份历史文件；未把整个候选池作为授权。旧16份归档、映射及所涉SHA256SUMS清单的处理前后身份见 preserved-before.json / preserved-after.json。

archive17.py 按源绝对路径唯一选取候选记录，固定源身份和压缩结果，复用未经修改的 archive_exact.py Batch / restore_entry。正常archive入口拒绝目标已存在、状态目录已存在或源身份变化；没有自动重试。

源文件已在压缩文件完整SHA/长度和流式解压SHA/长度核验、恢复映射及delete-ready回执持久化之后，通过原排他句柄标记删除。原mtime保存在 plan.json 和 state/17/restore-map.json。完整结果见 completion.json；逐阶段持久日志见 state/17/journal.json。

**旧路径现在需要恢复才能直接读取。恢复绝不覆盖已有文件。** 以下是恢复命令，仅说明用法，本次未执行恢复：

```powershell
$env:PYTHONUTF8='1'
& 'local-input/python.exe' -B 'workspace/routecache-opt-20261103-01a19fb2\c32-online-epochs-resume17-20261106\archive17\archive17.py' restore --execute --plan-sha256 6bddf40075b73429c79d093c28cc87b18c455cb5171aab6837ece7c601a3667b --authorization-sha256 cff7c804d36795730bb810bebef9df4573367ef2131d36012d7bd2d0e0a24929
```

恢复使用CREATE_NEW，核对完整原文SHA/长度后恢复原mtime；原FileID/ACL不承诺恢复。任何冲突或部分恢复结果均保留现场并停止。
