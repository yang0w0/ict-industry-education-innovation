# R11 离线修订评审（REVIEW-R11）

授权范围：仅离线修订、验证、封包（用户选项 B）。系统执行策略（CurrentUser/LocalMachine/组策略）未做任何修改；真实转拨、RunAs、建卷、压测均未启动。R10 的 VHD、marker 与失败证据全部原地保留并逐项 SHA 绑定。

## 一、Issue 1 —— 固定解释器/参数/进程级策略的封存 PowerShell 调用

- `volume/windows_backend.py`、`volume/restricted_launcher.py` 新增 `powershell_argv()`：固定 SystemRoot 完整解释器路径；调用前核验封存脚本固定路径与 SHA（INIT_PS1_SHA=a91b5059…、PHASE_ACL_SHA=7463e7c0…，两个 .ps1 字节未动）；命令行固定为 `-NoProfile -NonInteractive -ExecutionPolicy Bypass -File <script>`；**只允许本调用点的白名单旗标**（-RequestFile / -RequestJson），任何附加/覆盖开关（含二次 -ExecutionPolicy）或含 NUL 的参数在启动前拒绝。策略作用域严格限于该子进程。
- 三情况替身测试（`volume/test_volume.py::PowershellPinnedInvocation`，4/4 通过，无磁盘/卷 API）：①正常调用——精确 argv 校验 + 实际以 Bypass 启动回显替身（exit 0, STAND_IN_OK）；②脚本被替换——篡改替身与错误 SHA 的真脚本均在启动前被拒；③参数越界——`-Command`、`-ExecutionPolicy Restricted` 注入与 NUL 参数全部被拒；另验证 restricted_launcher 的 ACL 命令 argv 精确锁定（捕获不启动）。
- **实际管理员脚本成功执行仍记为 PENDING_VERIFICATION**（离线套件无法证明提权运行）。

## 二、Issue 2 —— 新未占用根 + R10 遗留保留

- 新执行根 `workspace/routecache-opt-20261103-01a19fb2\c32-final-execution-r11-20261108`、新挂载父 `local-input/RouteCacheAcceptanceR11`、新挂载根 `local-input/20261108`——入口验证确认三者当前均未占用。
- 同步更新：`volume/scope.py`（MOUNT_ROOT+执行根校验）、`volume/bitmap_helper.py`、`volume/seal_plan.py`、`volume/windows_backend.py`（权威清单路径）、`executor/final_review.py`、`executor/build_bindings.py`、`executor/build_session_review.py`、`volume-plan.json`（18×2 路径+根）、`restart_authorization`（新根 require）、`restart_entry`（守卫路径环）。
- 权限清单（tool_sha256）：四个调用点工具更新（scope.py / windows_backend.py / restricted_launcher.py / bitmap_helper.py），其余 12 个 helper 与 R10 一致；祖先 SHA 绑定于 R10_SESSION_TOOLS。
- R10 保留物绑定核验：VHD（267,387,392 B，SHA 278a5aff…，前后一致）、marker（已消费、保留）、18 个挂载锚点+authority 目录、supervisor result/failure evidence/launch journal/progress journal/stderr——`restart_authorization` 与 `restart_entry` 守卫逐项校验，篡改即拒。
- 容量预检计入保留 VHD：VHD 位于 fullscope 第 11 根（证据根）内，每次新鲜完整库存自动计入 gate_bytes。

## 三、Issue 3 —— R10 闭组勘误与 230 秒单目的地财务

- `ERRATUM-R10-CLOSURE.json`（追加，旧回执不追改）：从原始账本重算——140,039 B / abc24a1f…；R10 段 [135735:140039] SHA a089a2bb…，恰为五事件（635 双目的地转拨→建卷 230 收费→FAIL 闭组）；终态 65842/8540/10988/1030；实际结果取代离线投影（只收 230，业务阶段 0）。
- 9800 秒计划不变；R11 仅申请 **230 秒保护→未预留**（10988→10758、8540→8770，C64 1030 不转）。守恒式：65842+9800+10758=86400；75642+10758=86400；8770+1030=9800。
- 临时账本 `VERIFY-TRANSFER-R11.json` passed=true：S1 原子 230 单目的地转拨；S2 重复激活不二次扣费；S3 四故障点崩溃恢复无双重扣费；S4 拒绝 470/630 提案、R10 已消费决策、R8 已撤回 nonce、**R10 真实 grant 逐字重放**、R10 型 grant+陈旧基；S5 建卷失败只收 230 一次（终态 66072/8540/10758/1030/0）且后续阶段全部不启动。真实账本全程逐字节未动。

## 四、回归与只读准入

- 26 模块套件（沿用身份未变的网关测试，仅更新 R10 数字夹具）：**25/25 全绿**（含 plans/validate_plans 收据：default_transfer=230、projected_total=75642）。实际变更集 34 文件，全部在声明 CHANGED 范围内（无越界、无新增成员）。
- `ENTRY-VERIFY-R11.json` passed=true：实际 pending index（243ed75f…）只读加载、指定 venv psutil、外来解释器拒、validate_approval(230)、模板 grant 拒、结构门全量通过、old_request_guard 通过（R10 helper 陈旧基拒绝+保留物在位+R11 根未占用）、账本未动、marker 未消费。
- 预检：第一次运行在**测试夹具污染状态**（18,865 个多余文件）下超窗失败（60.0s/80477 部分文件）——记为无效诊断；按 R10 流程清单清理（1,043 目录+122 散文件，0 失败，工作区恢复 2774+23 精确状态）后，**第一次有效预检通过**：58.656s ≤ 60s、86079 文件完整、gate（含保留 VHD）23,384,287,528 + 3,990,953,984 = 27,375,241,512 ≤ 26 GiB（余量 542,045,912 B）、RAM 最低 18,287,624,192 ≥ 13.5 GiB 且 30s 稳定、保留 VHD 前后 SHA 一致、账本未动、marker 未消费。

## 五、交付物

- 新包：seal SHA256 **a6bae2fe289f85486ea8319755b751d0e2aa1d364640c147af20f8d00a0b580e**（2774 成员，changed_vs_r10=34，added/removed=0）；计划 SHA256 d3eb6697…664a50；nonce 95374a6d…919d84。
- 正式批准文字：`seal-r11/runs/APPROVAL-TEXT.md`（绑定上述计划/封包/nonce，明示 230 单目的地、新根、R10 证据保留、一次建卷尝试、失败即停）。
- 当前状态：真实账本 140,039 B / abc24a1f…（未动）；余额 65842/8540/10988/1030；formal_performance=NOT_RUN；等待用户一次实际批准，批准前不启动任何真实操作。

## 六、过程记录（透明）

修订经 3 个阶段脚本（revise_r11.py + 两段 resume + 测试补丁 + 转义/键名修复），全部带出现次数断言；过程中修复了三处自引入缺陷（prearm 缩进假设、raw 字符串双重转义、immutable 身份排除键大小写——后者为 R10 遗留隐患，因 R10 时 C64 1000→1000 未暴露）。每一步回执在 `repair-r11/`。
