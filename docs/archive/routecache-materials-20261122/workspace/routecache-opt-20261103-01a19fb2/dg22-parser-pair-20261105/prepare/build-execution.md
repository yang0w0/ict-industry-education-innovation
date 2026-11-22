只构建现有两文件解析 overlay 的生产 gateway；没有服务、AIPerf、负载或账本计费。

root 先写独立 `root-build-admission.json`，字段：`scope=DG22_existing_parser_overlay_production_build_v1`、`root_admitted=true`、最终 `build_script_sha256`、`build_inputs_sha256`、`reserve_bytes=681574400`、`no_native_load=true`、最新 `charged_before`、`cleanup_owned_regenerable_scratch_after_success=true`。

唯一实际入口（脚本内部持 global dispatch lock，外层不重复持同一锁）：

```powershell
$env:PYTHONUTF8='1'
& 'workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe' -X utf8 'workspace/routecache-opt-20261103-01a19fb2\dg22-parser-pair-20261105\prepare\build-controlled.py' execute --inputs 'workspace/routecache-opt-20261103-01a19fb2\dg22-parser-pair-20261105\prepare\build-inputs-v2.json' --authorization 'workspace/routecache-opt-20261103-01a19fb2\dg22-parser-pair-20261105\prepare\root-build-admission.json'
```

650MiB 是独立串行构建操作预算，未声称历史实测上界。80MiB 两 exe、512MiB 自有 cache/tmp、58MiB 日志和收尾；600MiB 总量、480MiB scratch 提前停止，100ms 采样，仍可能因冷构建超界失败。全部新文件均在本库存根。现有模块缓存只读、禁止下载、模块输入逐项 SHA 前后核对；Go 用户配置和 telemetry 也归本轮 scratch。进程先悬挂创建，再取 PID/create、入 kill-on-close Job，记录后才恢复；只停止该 owned 后代。

原解析 O 必须重现冻结 SHA `8337d4dfa68ab23ee6bac1430409fa35c4d10c7c7aa32743a36155496aae09e2`，否则停止，保留证据并先核因，不能用不同 O 继续。P 仅两个已验生产文件，不含 test helper 映射。失败保留构建现场；成功时仅按预先枚举的本轮 scratch 文件单独清理，保留完整构建日志、源清单、命令、二进制与收据。

成功后 root 依据 `build-receipt.json` 生成 native runtime identity，重新审/freeze，再以 fresh 全库存 +538MiB 准入四个原生臂；构建预算与原生预测不并发、不降低库存门。
