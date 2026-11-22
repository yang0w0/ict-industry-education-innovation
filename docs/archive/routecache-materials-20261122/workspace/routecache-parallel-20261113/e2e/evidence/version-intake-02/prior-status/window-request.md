# E2E 功能门窗口申请

- 本线：`01a1d356-9a61-7e83-856d-6fbbf3f7fe90`。
- 只写 `workspace/routecache-parallel-20261113\e2e`；两主线及原库只读。
- 受测：路由 `INTEGRATION-v7.json` 的逐文件副本、已构建 `c9e20e94…`，本线已在归档副本封存 adaptive P1 两项非 Go 测试/文档（`evidence/probe/PROBE-SEALED.json`）。所有 Go/go.mod/go.sum 与现有集成构建收据一致。
- 复用：原 v7 全量 Go/结构/race、集成 Go/结构/race；原 `repository-e2e-03` 失败和 P2/P4/SDK 原始通过记录均保留。
- 本线仅执行一次新的集成功能组合 `tests/run-all.ps1`，不重复缓存侧同一版本运行；无 `-IncludeBenchmark`、无发压、无正式准入。
- 需要两主线明确交接或项目协调方明确签发给本线的排他交接；仅看到 RELEASED 或 ETA 不构成窗口。预计 3–8 分钟，冷 Go 编译可能延长；GOMAXPROCS=4，私有临时目录/Go 缓存/SDK 副本。
- 端口：私有 Gateway 48090；原脚本固定的本线独占 Mock 9001/9002/9003。启动前核对端口空闲。
- 完成后逐个正常关闭本线服务，记录 PID/二进制 SHA/退出码/是否强制及端口释放；保留任何失败候选并明确分类。
- 原始断言不下调：900ms 扰动、流量严格下降、60 BYPASS、P2/P4 身份隔离和 SDK13 检查；loopback trusted proxy 与独立测试管理员身份绑定完整配置。
- 状态：REQUESTED_EXPLICIT_HANDOVER；完整入口已准备，Python AST、PowerShell解析、私有Go依赖校验、SDK17包真实import与P1离线A/B正例和不迁移/缓存回放负例均通过；原生服务尚未启动。
- 精确 source map SHA256：`c6c806fb0e7101d59c2f999edf69025587de2835dea07fe3661144ad50bbf4ec`；Go/模块与集成构建逐字节相同。
- 单入口：`gate.py run`。两主线交接收据或项目协调方交接文件须明确接收本线（thread ID见首项）、允许的排他运行阶段与有效期。本线将实际交接原件SHA、对应source map/binary与请求SHA绑定到自己的 `WINDOW-GRANT.json`；也检查其他已登记专线的窗口，HELD_BETWEEN_PHASES等未释放状态继续阻止启动。不会自行把 RELEASED 当作授权。
