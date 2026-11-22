# 精确16文件 Windows 归档工具

仅执行本轮当前用户授权，不调用旧授权。真实入口同时绑定计划 SHA `665d72da8d2f683b73e052bfb9a96a759182d706b3dc5e26b7e9f50b46f55e69`、已批准证据索引 SHA、索引内原 restore-map、当前 authorization SHA、Python EXE/DLL SHA 及 Python 3.14.4 / zlib 1.3.1.zlib-ng。JSON 从同一份已哈希字节解析，避免先验哈希与后读文本分离。

默认没有真实操作。`inspect` 只核对授权/计划/映射/压缩运行时，不打开16份数据源。`archive --execute` 按精确 execution_order 串行处理全部16项；没有第17项、缓存清理、目录递归删除、按路径 unlink、服务或压测入口。所有状态写入本工具 `state/`。合成测试只使用 `synthetic-fixtures/fixture-*`，测试清理前核对绝对父路径。

每个源用 `GENERIC_READ|DELETE`、share=0 打开，核对 final path、卷/FileID、nlink=1、大小、mtime、完整 SHA；父目录无 DELETE 共享的句柄防止处理时目录改名。仅 `SetFileInformationByHandle(FileDispositionInfo)` 操作这一原句柄，不按路径删除来源。

SOURCE_VERIFIED 回执保存实际源句柄的完整 `source_identity_actual`，包括逻辑/分配字节；删除前复核同一实际几何未漂移，不以旧规划 allocation 代替。ARCHIVE_VERIFIED 另存完整 `archive_identity_actual`。不可变映射的 `archive_identity` 只保留稳定卷/FileID/nlink；整批关闭后的最终档案 allocation 仍由主控制器独立测量，用于真实净节省。

目标使用 CREATE_NEW，禁止覆盖；持有不允许其他写入/删除的句柄。gzip 固定 empty filename / level6 / mtime0 / 1MiB流式块，实际写入量不得超过批准 archive_bytes。flush+fsync 后完整重读压缩 SHA/长度，再完整解压核对原 SHA/长度。随后 DuplicateHandle 降为只读，转换时无保护空窗。所有已完成目标保持受保护直至整批最终回执 fsync；恢复批次先保护并完整核验既有已提交目标，再处理其他来源。整批结束前再次重验全部档案。

每文件先 fsync 不可变 `restore-map.json` 和 `delete-ready.json`，再原子 write-through 写 `journal.json` 的 READY_TO_DELETE。删除前持有这两个元数据文件的防写删句柄，重新核对映射/回执 SHA 与原句柄完整 SHA，最后才标记原句柄删除。映射保存批准路径、完整长度/SHA、原mtime、原身份及实际档案身份；旧报告、SHA256SUMS、失败分类和配置均不改。

阶段为 SOURCE_VERIFIED → ARCHIVE_CREATING → ARCHIVE_CREATED → ARCHIVE_FSYNCED → ARCHIVE_VERIFIED → READY_TO_DELETE → DELETE_MARKED → COMMITTED。中断后完整且身份匹配的已记录目标可以重新验证并继续；已提交条目只确认数据和映射，不重复删除。CREATE_NEW成功但身份尚未写入 journal 的目标、任何部分/损坏目标、缺失已记录目标、损坏映射、变化的源或重新出现的源路径均保留并停止，不能自动覆盖或追加其他文件。失败证据使用唯一时间戳/UUID文件名，不被下一次恢复覆盖。源已消失只在 durable ready/map 与完整档案均核验时确认恢复状态，不伪造原删除动作的直接观测。

`restore --rank N --execute` 只从该已记录档案向精确原路径 CREATE_NEW，禁止覆盖已有路径；完整字节/SHA核对后设原mtime。原FileID/ACL不承诺恢复，实际新身份另录。部分恢复失败保留现场与档案，不能自动截断再写。

真实入口每1秒、每个流块触发轻量宿主检查：可用内存至少7GiB、卷空闲至少32GiB；失败在本次实例内锁存。此工具不重扫完整库存、不替代32GiB硬峰值计划或24GiB后续负载准入。整批完成后由主控制器重新完整库存、独立验证16档案、检查剩余全部准入；本工具不会启动ABBA或扣账。

fsync、write-through原子替换及不可变回执覆盖进程中断恢复；不声称文件系统/控制器掉电提供跨文件原子事务。若最后错误回执本身因介质故障不能写入，先前每文件 durable journal/map/ready 与已验证档案仍是恢复依据，必须停止，不凭缺少最新错误行继续。

验证：完整15项Windows合成测试及14个中断边界子案例通过；最终追加2项检查不可变失败证据与同一哈希快照JSON解析，以及1项真实源/目标句柄几何回执检查。最终只读真实合同 inspect 通过，真实16源尚未由本工具处理。

固定入口：

```powershell
$auth = (Get-FileHash -LiteralPath '<execution-root>/authorization.json' -Algorithm SHA256).Hash.ToLowerInvariant()
& '<pinned-Python314-python.exe>' -B '<execution-root>/archive-tool/archive_exact.py' inspect --authorization-sha256 $auth
& '<pinned-Python314-python.exe>' -B '<execution-root>/archive-tool/archive_exact.py' archive --execute --authorization-sha256 $auth
```

同一 archive 命令是显式恢复入口；部分/冲突状态仍会拒绝，不自动清除现场。恢复某一原路径使用同一入口 `restore --rank N --execute`。真实命令只应由主控制器在工具/回执复核后调用。
