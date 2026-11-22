# R10 封包规范（Spec Mode 固化）

依据：用户 2026-11-07 指令全文 + repair-r9 三证据件 + seal-r8 现行实现。仅授权离线修订/验证/封包；真实账本、RunAs、建卷、AIPerf、发布均不在本轮。

## 0. 基础事实（已核验，不再重读）
- 账本：workspace/routecache-opt-20261103-01a19fb2\load-ledger.jsonl，135735 B，SHA d1c48b6591c7ff08180de1a7fedb7d8b3e08452b972e4b9e17f52c4001e04e53。
- 余额：累计65612／未预留8165／保护11623／C64专项1000／活跃0（总86400）。
- r8 会话 8afe 已执行：230 转拨(11853→11623,8405→8635)+建卷失败收230一次；470/630 提案未执行，被 635 取代。
- 指定解释器：从现有 packet 的 session.helper_python 读取路径并核对 SHA；已验证值 P=workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe。所有构建/测试/入口验证统一用 P 并保留 -E -S -B。
- 原始扫描器：证据根 storage_inventory_v5.py，24900 B，SHA 96d97a8fd637420fbe214728e1cc68b2222440f8ddb09b982e0b6db849d80e7e（64KiB 分页同句柄至 ERROR_NO_MORE_FILES）。
- 最近只读诊断：56.078s，17 根，79838 文件，errors=0；测得余量 886,519,752 B 仅用于报告，不进任何门常量（不再跑 90s 诊断复述）。
- 容量字段语义：建卷前预检＝当次完整库存 gate_bytes＋计划增长 3,990,953,984 B 对照 26GiB 门；建卷后 remaining_growth_bytes 仍为 184,549,376 B（176MiB，不变）。
- seal-r10 工作区=seal-r8 robocopy 副本（2773 文件，/XD runs __pycache__ .next）+空 runs\；r10 nonce=36e92178dd61c1e5e6496eb8e6114a57。

## 1. 新时间窗与费用（用户数字，取代 R9B Option A）
- 阶段改名：shared-prearm45→shared-prearm60；qdrant-original200→qdrant-revised230；startup_and_health_inside_original200→startup_and_health_inside_revised230；startup180→startup195；original560→original590（diag 内 650−60）；absolute45→absolute60；charged45→charged60；'inside original200'→'inside revised230'。
- diag01 偏移：volume-bind10=10，qdrant-revised230=240，remaining-stack180=420，real-functions120=540，stop-shared40=580，accounting10=590；+prearm60=650。
- native 偏移：startup=195；c64：native-full-profile=435，actual-dual-drain=465，stop-shared40=505；c32：975/1265/1305。
- 费用：provision230；diag01=650；6×C32=1315；2×C64=515。合计 230+650+6×1315+2×515=9800。
- 预检：建卷前 60s 收费前；各臂启动窗 195s（预检≤60s+135s 余量）；diag 预检 60s；Qdrant 窗 230s；两次串行库存见证各 60s（230−120=110 为预算余量，不得报告为实测）；扫描后 90s 新鲜度独立保留。
- 验收契约（容量/稳定RAM≥14495514624/完整性/身份/去重/性能）沿用，仅窗口数值更新。

## 2. 预算转拨 635（双目的地，显式）
- 635=605(unreserved 8165→8770)+30(C64_reserved 1000→1030)；protected 11623→10988。
- 转拨后：未预留8770／保护10988／C64 1030；全部消费后累计 75412。
- 守恒式（唯一口径，禁止重复加 9800）：执行前 65612＋9800＋10988＝86400；全部消费后 75412＋10988＝86400；目的地覆盖 8770＋1030＝9800。
- 事件 schema（r8 单目的地基础上扩展）：event/session_nonce/transfer_seconds=635/from_bucket='protected'/protected_before=11623/protected_after=10988/unreserved_before=8165/unreserved_after=8770/C64_reserved_before=1000/C64_reserved_after=1030/destinations=[{bucket:'unreserved',seconds:605,before:8165,after:8770},{bucket:'C64_reserved',seconds:30,before:1000,after:1030}]/total_ceiling=86400/authorization。
- grant.decisions={'protected_transfer_seconds':635,'transfer_destination_unreserved_seconds':605,'transfer_destination_C64_seconds':30,'one_new_provision_attempt':True}。
- 建卷失败：只收 230 一次，后续阶段不启动（沿用 r8 语义，金额不变）。

## 3. seal-r10 修订清单（assert 精确出现次数，失败即停）
执行器（12）：
- admit.py：offsets 两处、fees{650,1315×6,515×2}、proof 10988/635、expected transfer 全字段（含 C64_before/after+destinations）、validate_approval(…,635)×2（bind 内）、prearm 窗 30–60s、inventory/见证 60s 窗（finished-inventory_start≤60e9；45e9→60e9 全局）、90s 新鲜度保留、建卷后 remaining==184549376（176MiB 不变）、startup 初始 195。
- financial_provider.py：FEES=[230,650,1315×6,515,515]；INITIAL 不变；validate_grant decisions=635 三键、validate_approval(…,635)；transfer 校验新 schema+_state 全字段校验+state.update(protected=10988,unreserved=8770,C64_reserved=1030)；ensure_stage proof 635/10988/184549376（176MiB 不变）；from_packet validate_approval(…,635)。
- restart_authorization.py 门改写：NONCE=36e92178dd61c1e5e6496eb8e6114a57；PRIOR 指向 seal-r8。两段历史分开绑定：(a) 8afe 旧组＝实际建卷失败并收费 230 的已闭组——保留旧组失败校验、迟到请求拒绝、OLD 前缀 117897/9fad0439、122044 字节边界与探针尾迹校验（PROBE_TAIL_SHA=3dae991e…，122044:135735）；(b) R8＝已撤回、未执行的封包——另行验证 APPROVAL-WITHDRAWN.json，R8 package-seal 实际 SHA=3e10f11191107200d8c75ced700830d573ba30ea8805e930990e9a6d92b87dee。BASE_BYTES=135735/BASE_SHA=d1c48b65…；transfer 前缀校验改 635 五事件（新 schema）；CHANGED=13 源文件+4 计划 JSON+INPUT-IDENTITY.json+3 docs；ADDED={volume/storage_inventory_v5.py}；frozen-diag 改 window_revision(prior_diag) 深度变换后与 new_diag 全等（除 nonce）；identity 排除字段加 ledger/charged/unreserved/protected/C64_reserved/at_utc。
- host_controller.py：9635→9800（3 处，含 root_global_deadline）；validate_approval(…,635)；单次库存窗 45s→60s×2；'shared45'→'shared60'；prearm 尾限 45s→60s×2；'qdrant-original200'→'qdrant-revised230'；'Single diagnostic scan exceeded45s'→60s。
- resource_channel.py：L174 deadline 45→60；相关 45s 窗文案同步 60。
- provision_supervisor.py：L277 preflight 45→60；L301 initial_shared45_exhausted→60；L533 9635→9800。
- phase_worker.py：offsets 同 admit；qdrant stage timeout 200→230；id/text 改名；195。
- prepare.py：c32_plan charge 1315、all_owned_startup 195、startup_includes_prearm shared 60、c32 total 6×1315=7890；c64 arm 515/total 1030；all_new_charge 9800；blocked 文案 635；require 校验和 7890/1030/9800。
- build_bindings.py：scanner→volume/storage_inventory_v5.py（ref+deps）；'startup180'→'startup195'（4 处）；c64 arm 515/1030；diag 650/qdrant-revised230。
- build_session_review.py：max_session_seconds 9800；decisions 635 三键；budget_transfer_seconds=635、required=635。
- bootstrap_host.py：max_session_seconds==9800；root9635→root9800 文案。
- final_review.py：(9635,2787,11853,74547)→(9800,635,10988,75412)；守恒式按字段语义改：执行前 65612+9800+10988==86400、全部消费后 75412+10988==86400、目的地覆盖 8770+1030==9800；删除重复加 9800 的公式；L38 历史 fixture 不改。
- restart_entry.py：拷自 repair-r9（psutil 修复版），改 NONCE=36e92178…、L269 9635→9800、ensure_designated_psutil 的解释器改从 packet 的 session.helper_python 读取并核对 SHA（已验证值 workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe）、old_request_guard 期望前缀更新为 r8 已撤回授权（470/635 拒绝）。
计划 JSON（4）：diagnostic-plan.json（charge 605→650、stage 改名/45→60/200→230、startup180→startup195×1、original560→original590、absolute45→absolute60、charged45→charged60、shared_seconds 45→60、inventory_call_max_seconds 45→60、fullscope_each_max_seconds 45→60；L1292 等点批 '605' 值不动）；budget.json（real_diagnostic 650、C32 7890、C64 1030、all_new_charge 9800、unreserved_needed 8770、minimum_transfer 635、protected_after 10988、charged_if_all 75412、条件规则字符串更新、alternative_A HISTORICAL 不动）；c64-plan.json（arm 515/total 1030、all_owned_startup 195、prearm 键名 195、C32_unchanged 1315/7890）；restart-plan.json（整体重写 r10 数字：650/1315/515/9800/635/8770/10988/1030/195/230/60；保留 original_authorization/old_group_closure/old_execution_seal/unchanged_volume_plan/reused_runas_repair/failed_* 引用与 growth/RAM 字段）。
测试（15+）：executor\test_host_controller.py、test_host_financial_handoff.py、test_host_control_root.py、test_native_memory_clock.py、test_native_post_initialization.py、test_phase_worker.py、test_financial_provider.py、volume\test_admin_coordinator.py；plans\validate_plans.py、test_plans.py、test_financial_inputs.py、test_resource_policy.py、test_root_audit.py——所有 9635/470/11153/8635/605/1300/500/2787/8405/11853 常量按新数改写；历史 fixture（2787/8635 旧事件、final_review L38）保留原值。
其他：INPUT-IDENTITY.json at_utc 更新为 r10 时刻；HOST-CONTROLLER.md/README.md/DECISIONS.md 内 9635/470/605 等描述同步；DOC 不新建。

## 4. 验证与封包
- 临时账本（mode='temporary'）覆盖：原子转拨 635 双目的地、重复激活拒、崩溃恢复（fault 点 before_shadow/partial_shadow/before_replace/after_replace）、旧授权（470/630/r8 已撤回）拒、建卷失败只收 230 一次且后续阶段不启动；真实账本不写。账本 SHA 采样规则：扫描开始前/结束后各一次。
- 受控时钟：两次扫描各 60s、截止前后、失败结账。
- 只读入口：P -E -S -B 真实只读验证（含模板 grant 拒绝、old_request_guard）；最终验证使用新封包实际生成的 index 与 SHA。
- 封包：自建 seal 表（2774 文件=2773+storage_inventory_v5.py，新 schema r10、review formal_performance=NOT_RUN、authorization 描述 635）→ build_bindings --out --seal → 材料组（NEW-NONCE/NINE-PHASE-TEMPLATE/CONDITIONAL-BUDGET/PENDING-APPROVAL-GRANT/pending-finance-packet/pending-entry-index/PLAN/APPROVAL-TEXT/MATERIALS-AFTER-APPROVAL/SOURCE-DIFF）；审批原文+计划原件保留；单向派生：实际用户回复→grant→实际 packet→实际 index→最终命令。
- 新包建卷前预检：独立只读入口一次，报告 60s 窗实测+余量，不消费 marker；正式执行须重新准入。
- 交付：新封包＋验证结果＋一条正式批准文字（绑定新计划、635 分配、一次建卷尝试、9800 总上限、失败即停）；失败则交付具体阻断。历史已批准事项不再询问。真实转拨、RunAs、建卷、AIPerf 和发布留待正式批准，本轮不执行。

## 5. 不改清单
冻结历史源（worker-*-sources/host-final-sources/prepare_plans.py/prearm_contract.py）、alternative_A 块、final_review L38 历史 fixture、2787/8405 历史事件 fixture、归档/恢复映射、Minecraft、B24、旧失败证据、seal-r8/seal-r7/prep 原件。
