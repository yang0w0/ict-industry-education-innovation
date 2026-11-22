# R10 正式执行失败报告（EXECUTION-REVIEW-R10）

时间：2026-11-08 13:56–13:01（本地）。R10 组按用户批准执行，建卷阶段失败，组已按冻结契约闭 FAIL。不重试、不补臂、未开 R11。

## 一、执行到哪一步（全部有回执）

1. 12:56:57 入口 `--execute` 启动。只读门全过：grant（40693657…）、seal（6bf9a088…）、实际 index（be7ea6b6…）、指定解释器、互斥、旧请求拒绝、身份。
2. 预检 60 秒窗 GO（完整库存、稳定 RAM）。
3. **真实 635 秒双目的地转拨入账**：保护 11623→10988、未预留 8165→8770、C64 1000→1030。
4. 建卷 230 收费（65612→65842），RunAs 发起，**用户确认 UAC，句柄返回（PID 63648）**——R9 的 RunAs 修复在本机实测有效（旧组 180 秒无句柄的失败模式已消除）。
5. 提权 admin 执行 provision.py：**VHD 创建成功**（diag01-data.vhd）、**挂载成功**（\\.\PhysicalDrive2）。
6. **initialize 步骤失败**：存储子进程（powershell.exe -File volume/initialize_partition.ps1）1 秒内退出码 1。
7. 干净回滚：卸载、全部持有句柄关闭、backing 保留、admin 退出 1 → supervisor PROVISION_FAIL → 入口退出 1。
8. 财务按契约闭合：**只收 230 一次**，GROUP_RESERVATION_CLOSED + FINANCE_SESSION_CLOSED（reason=provision_supervisor_failure），业务阶段全部未启动。账本 140039 B，SHA abc24a1f…c8b0fa；余量：未预留 8540／保护 10988／C64 1030；守恒 65842+8540+10988+1030=86400。

## 二、根因（已离线复现，只读验证）

- 封存调用 `powershell.exe -NoProfile -NonInteractive -File <initialize_partition.ps1>` **不带 -ExecutionPolicy 开关**（windows_backend.py L237；restricted_launcher.py L101 同样模式）。
- stderr 证据（534 B，已保留）："无法加载文件……未进行数字签名……当前系统策略不允许运行未经数字签名的脚本"（SecurityError/UnauthorizedAccess）。
- 本机新起上下文的有效策略为 CurrentUser=RemoteSigned；**workspace/ 路径被判定为远程区**——判别实验：刚创建的平凡无签名脚本在 local-input/Temp 可运行、在 workspace/ 被拦（与单文件 MotW 无关：initialize_partition.ps1 无 Zone.Identifier，仅 :$DATA 3237 B；E: 为 Fixed NTFS）。
- 本会话终端可用是因 Process 作用域 Bypass（环境变量）；**UAC 提权进程重建环境、不继承该变量**，故 admin 撞上 RemoteSigned 拦截。
- 反向验证：显式 `-ExecutionPolicy Bypass -File` 可加载该脚本（到达 Get-Content 报缺请求文件）——脚本本身完好，环境放行即可执行。

## 三、结论

- R10 封包自身无缺陷：链路前 5 环（预检、转拨、收费、UAC/RunAs 句柄、VHD 创建/挂载）全部实测通过；失败是**主机环境（PowerShell 执行策略 × E: 路径远程区判定）拦截了封存的无签名 helper**。
- R10 组为终态 FAIL（marker 已消费、财务已闭）。按契约：无重试、无替换臂、不自动开 R11。

## 四、后续选项（待用户决定，未执行任何一项）

- **A 环境修复**：明确批准放宽用户作用域 PowerShell 执行策略（如 CurrentUser=Bypass），R11 以**不变源**重新封包（新 nonce、绑定 R10 闭组、新 635 转拨审批）。注：权限系统已阻止代理单方面设置该系统安全项，需用户明确授权或自行设置。
- **B 包修订**：R11 修订两个封存 powershell 调用点加 `-ExecutionPolicy Bypass`——扩大冻结管理员 helper 范围，需完整重封+回归+新审批。
- **C 停止**：保留全部证据，验收保持 NOT_RUN。

无论选哪项，R10 的 marker 已消费、财务已闭 FAIL：任何下一次尝试都需要新组与新的一次明确批准。当前余量：保护 10988 秒（可再覆盖一次 635+9800 计划），未预留 8540／C64 1030。

## 五、证据清单

`execute-r10/run.log`；`live-<nonce>/provision/{provision-supervisor-result,provision-failure-evidence,fresh-preflight}.json`、`provision-launch.jsonl`；`volume/runs/<nonce>/{provision-progress.jsonl,diag01-data-storage.stderr.bin,diag01-data-request.json}`；账本尾 5 事件（transfer635→reserve→charge230→closed→FINANCE_SESSION_CLOSED）。
