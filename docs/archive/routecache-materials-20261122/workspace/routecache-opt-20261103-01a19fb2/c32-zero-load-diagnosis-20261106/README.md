# 零负载诊断交付及复现

入口：[DIAGNOSIS.md](DIAGNOSIS.md)。源码链与机制：SOURCE-ANALYSIS.md（原始记录路径 `guard-source/SOURCE-ANALYSIS.md`）；唯一候选：MINIMAL-FIX.md（原始记录路径 `guard-source/MINIMAL-FIX.md`）；日志：[GUARD-TIMELINE.md](guard-logs/GUARD-TIMELINE.md)；分组：[P50-ANALYSIS.md](p50/P50-ANALYSIS.md)。

以下仅运行本目录脚本，读已有冻结数据并重建诊断产物。无网关、Mock、AIPerf或HTTP启动。

```powershell
$diagnosticRoot = 'workspace/routecache-opt-20261103-01a19fb2\c32-zero-load-diagnosis-20261106'
python -B "$diagnosticRoot\identity_audit.py" --out identity-after.json
python -B "$diagnosticRoot\inspect_mock_source.py"
python -B "$diagnosticRoot\guard-logs\analyze_guard.py"
python -B "$diagnosticRoot\p50\analyze_p50.py"
python -B "$diagnosticRoot\p50\render_report.py"
python -B "$diagnosticRoot\verify_delivery.py"
```

`identity-before.json` 是本轮起始快照，复现不覆盖它。`verify_delivery.py` 检查现有机制测试回执、输入身份、全量CSV和中位数，并重建本目录证据索引；索引排除自身以避免递归hash。重建结果含生成时刻，hash可能与原交付不同，应重新生成索引。

机制边界测试已执行3/3 PASS。如需独立复跑：

```powershell
python -B "$diagnosticRoot\guard-source\run_mechanism.py"
```

该脚本SHA核验后复制完整冻结guard源码，以编译桩隔离未测集成接口；启动的是Go单元测试，绝不启动服务。它会在guard-source内生成约61MiB可再生Go缓存和临时目录，本轮执行后已安全清除并保留回执。复跑后如需清理，只清理解析确认位于本诊断目录内的 `guard-source/go-cache`、`guard-source/go-tmp`，不要操作共享Go缓存。再次运行 `verify_delivery.py` 会拒绝未清理缓存，防止把它们当交付证据。

诊断输入沿用现有两臂全量请求，不修补、不重写、不补造旧记录。共31,835条，11,807共同输入与8,221新增前缀全量保留。账本增量0秒；B24保留；无Git提交、推送、部署。下一轮实施提示在 `NEXT-STEP-PROMPT.md`，仅供用户决定后复制，不构成当前执行授权。
