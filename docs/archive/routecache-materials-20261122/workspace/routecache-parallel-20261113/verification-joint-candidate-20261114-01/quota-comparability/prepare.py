"""Build a preparation snapshot from the previous sealed references only."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OLD = ROOT.parent.parent / 'verification-decision-888-20261113-02' / 'proposed-settlement-01'
PINS = {}


def read(path, digest):
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest, str(path)
    PINS[str(path)] = digest
    return json.loads(raw.decode('utf-8-sig'))


def write(name, value):
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    assert not (ROOT / 'DELIVERY.json').exists(), 'Published snapshot is immutable'
    delivery = read(OLD / 'DELIVERY.json', 'd291bc4e2bffcb29105eb572f199c559f9955969d7aab0d7949832bd5126a162')
    manifest = read(OLD / 'FILES-SHA256.json', delivery['manifest_sha256'])
    prior = read(OLD / 'FUTURE-MEASUREMENT-PLAN.json', manifest['FUTURE-MEASUREMENT-PLAN.json'])
    owner = read(OLD / 'OWNING-AUTHORITY.json', manifest['OWNING-AUTHORITY.json'])
    for key in ['profiles', 'host_controller', 'financial_provider']:
        ref = owner['owning_modules'][key]
        path = Path(ref['sealed_copy'])
        assert hashlib.sha256(path.read_bytes()).hexdigest() == ref['sha256']
        PINS[str(path)] = ref['sha256']
    bundle_ref = prior['sources'][0]
    bundle = read(Path(bundle_ref['sealed_snapshot']), bundle_ref['sha256'])
    reports_ref = bundle['legacy_sources']['reports']
    reports_path = Path(bundle_ref['path']).parent / reports_ref['copy']
    assert hashlib.sha256(reports_path.read_bytes()).hexdigest() == reports_ref['sha256']
    PINS[str(reports_path)] = reports_ref['sha256']
    routing_path = ROOT.parent.parent / 'routing-performance-lead' / 'capacity-observer-891-review-01' / 'JOINT-ROUTING-EVIDENCE-HANDOFF-01.json'
    routing = read(routing_path, 'b871f2f67e950687a5f95b62a2513f66b7fcf8b0831a6f9c8ae533e379e08e9d')
    engineering = routing['exact_existing_frozen_engineering_references_not_formal_DG_binding']
    write('ROUTING-SOURCE-CONTEXT.json', {
        'handoff_path': str(routing_path), 'handoff_sha256': PINS[str(routing_path)],
        'evidence_use': 'EXISTING_ENGINEERING_SOURCE_CONTEXT_ONLY_NOT_NEW_FORMAL_WORKLOAD',
        'engineering_references_as_received': engineering,
        'formal_binding_from_routing': routing['formal_DG_current_frozen_source'],
        'referenced_input_labels_banks_not_opened_or_rehashed': True,
        'actual_joint_request_count': None, 'actual_joint_request_hard_bound': None,
        'old_public65536_C32x60_OFFONONOFF_is_current_formal_workload': False,
        'handler8_draft_and_G0_different_full_CFG_may_cross_subtract_cost': False,
        'tagged_template_logical_bytes_not_growth_or_free_space_proof': 2209557373})
    write('SOURCE-PINS.json', {'pins': PINS, 'old_packages_written_or_resealed': False,
        'live_canonical_ledger_opened_or_replayed': False, 'historical_accepted_charged_snapshot_only': 66072,
        'historical_charged_snapshot_is_current_available_funds': False,
        'owning_authority_reference': str(OLD / 'OWNING-AUTHORITY.json'),
        'raw_native_requests_or_private_792_read': False,
        'profile_and_metric_definitions_verified_from_sealed_sources': True,
        'memory_use': 'MEMORY.md:348 was navigation only; profile settings were reverified against sealed profiles.py.'})

    candidate = {'status': 'PREPARATION_ONLY_SOURCE_NOT_FROZEN', 'expected_source_files_from_dispatch_not_measurement': 900,
        'sole_product_writer_thread': '01a1d356-90d7-7372-b6f4-9f0db82ef61d',
        'expected_product_root': str(ROOT.parent.parent / 'answer' / 'joint-candidate-891-893-892-c07-01'),
        'expected_components_from_dispatch': ['891', '893 L3', '897 C07 capacity', '892 SSE'],
        'actual_source_sha256': None, 'actual_source_file_count': None, 'actual_gateway_sha256': None,
        'actual_complete_G_CFG_sha256': None, 'actual_backend_manifest_sha256': None,
        'actual_workload_manifest_sha256': None, 'actual_initial_bank_manifest_sha256': None,
        'E2E_qualification': 'PENDING_INDEPENDENT_FINAL_SOURCE_QUALIFICATION_BY_9a61',
        'resource_gates': 'PENDING_9c11_EVIDENCE', 'formal_performance': 'NOT_RUN_UNKNOWN',
        'prior_888_891_qualification_inherited': False, 'this_document_issues_window_or_financial_grant': False}
    write('CANDIDATE-BOUNDARY.json', candidate)

    dimensions = [
        ('source', '同一最终source/源码清单与SHA，D所用Mock也绑定同一包', 'D不运行gateway；G运行最终gateway，差异仅已冻结角色定义', 'writer90d7→组长', 'final source ZIP+逐文件manifest+gateway/Mock SHA'),
        ('config', '共同请求参数和backend设置相同；完整CFG与差异allowlist冻结', 'D是真双backend直连，不是cache-off B；G仅允许预注册机制差异', 'writer90d7/正式控制器owner→组长', '完整D/G配置、环境白名单、精确diff及SHA'),
        ('input_bank', '同一请求输入bank、序列映射、文件SHA和数据版本', '角色专有缓存存储不等于输入bank', '正式workload拥有者→组长', '输入bank manifest/path/SHA/行数/行ID及payload hash契约'),
        ('order_seed', '同一sequential采样算法、seed、循环/耗尽策略、顺序映射', '闭环吞吐不同可导致实际前缀不同，须按预注册分布判据核验', '正式workload/控制器owner→组长', '最终seed与顺序策略SHA、实际request ordinal链'),
        ('load_model', '并发32、600秒issue；原profile提案120秒grace/cap48000/4 workers/2 processors待最终绑定', '原profile为no-fixed-schedule闭环；当前joint实际N/硬上限UNKNOWN，不从旧工程池继承', '正式控制器owner→组长', '最终AIPerf解析配置及实际到达/活跃并发、issue开始结束证明'),
        ('realized_mix', 'NEW/REPEAT、长度、类别/语种/轮次、输出长度的实际分布可比', '完整请求数量可不同；差异容许范围或周期平衡证明必须事前冻结', 'workload拥有者+指标复核→组长', '事前容差/证明及每臂实际全请求类别、输入/输出units分布'),
        ('model_backend', '相同model alias及真实backend类型、节点数、二进制/权重/Mock曲线/seed', 'DeepSeek33BV3只是原alias；联合候选最终backend不得从旧包自动继承', 'backend/配置拥有者→组长', 'backend manifest、实际解析模型/两节点实例、Mock或真实模型类型'),
        ('output_termination', 'max输出、stop/EOS、流模式、temperature、tokenizer/计量units及终止策略相同', '缓存一次重放可能改变帧数，不能通过缩短答案或单位差异制造TPOT收益', 'writer90d7+workload owner→组长', '请求策略SHA、每请求输出units/finish_reason、答案完整性与usage/timing证据'),
        ('initial_bank', '每臂独立启动；初始bank、容量、TTL、seed admission及版本可审', 'D不经缓存；G的冷/暖策略、初始内容与预热副作用须预注册', '缓存/银行owner→组长', 'G初始bank manifest/SHA和复位方式；D无缓存说明；不在线Reset伪装fresh'),
        ('prime', '原方案每臂4次初始化调用、请求ID/内容、目标、时间和副作用单列', 'G额外控制RPC不复制给D冒充业务；这些请求不进600秒业务分母', '控制器/依赖owner→组长', '实际4 prime与health/readiness/control RPC清单及父scope'),
        ('terminal_denominator', '保留success/error/timeout/cancelled/not_dispatched五类全人口', '停止首失败，保留失败臂；不删失败、不补臂、不换次序', '指标复核/控制器owner→组长', 'native完整导出、all_rows/dispatched与五类计数核对'),
        ('tpot_denominator', '全请求等权TPOT主指标，保留真实native replay零；另报合格TPOT行数', '缺失/无效TPOT或失败使主门不能通过，不补零；origin-only仅诊断', '指标复核/归一化适配owner→组长', '原始native逐行TPOT及units契约、单帧replay零的适用证明'),
        ('ttft_tail', '每臂全请求native TTFT linear P99，按D/G逐对比较', '不混轮、不按HIT筛选；零D基准、缺行或失效指标不计算提升率', '指标复核→组长', 'native TTFT原字段、完整人口、分位算法与逐对结果'),
        ('errors_cancellation', '同一超时120秒、取消传播与失败终止策略', '失败/超时/取消/not_dispatched计数非零则完整性门不通过', 'E2E9a61/控制器owner→组长', '真实终态、错误、取消/超时证据和对应进程清理'),
        ('clocks', '记录实际budget/startup/prime/issue/native/export/drain/cleanup/return边界', 'UTC用于跨进程对齐；monotonic/clock_id用于时差；前台命令wall不替全窗', '控制器owner+9c11→组长', '同scope clock_id、绝对截止线、首次stop、实际退出/归还收据'),
        ('shared_processes', '以PID+creation identity+原scope归属共享依赖一次', '不将同一Qdrant/Mock/observer uptime重复摊给每臂，signal包含于父项', '9c11/实际运行owner→组长', '进程实例/子树/端口和stdio闭合，batch父scope与引用边'),
        ('resources', '同资源资格与执行根/卷规则，稳定RAM与磁盘增长门满足', '两角色固有依赖差异单列；不以历史空闲点值或容器健康代替资格', '资源9c11→组长', '最终source/CFG/银行对应真实资源门及独占窗口证据'),
        ('quota_authority', '明确当前适用单位、完整计量边界、资金归属、可用额证明', 'USER_ONLY财权；旧66072/8540/9800/230与机器票不构成新可用资金', '原ledger/controller财务owner→组长', '当前范围规则+实际批准/额度证明；本轮不读取live ledger')]
    matrix = [{'dimension': key, 'shared_requirement': common, 'allowed_difference_or_trap': diff,
               'source_provider_via_lead': provider, 'required_original_input': required,
               'current_evidence_state': 'PENDING_FINAL_FREEZE_OR_ACTUAL_RUN',
               'matched_after_execution': None} for key, common, diff, provider, required in dimensions]
    write('COMPARABILITY-MATRIX.json', {'status': 'PREPARATION_ONLY_NOT_COMPARABLE_YET', 'dimensions': matrix,
        'same_config_is_not_same_realized_distribution': True,
        'closed_loop_count_equality_required': False,
        'realized_mix_acceptance_thresholds': None,
        'final_candidate_G_CFG_inherited_from_e657': False})

    arms = []
    for a in prior['arms']:
        arms.append({'phase_id': a['proposal_phase_id'].removeprefix('PROPOSED-'), 'role': a['role'],
            'concurrency': a['concurrency'], 'issue_seconds': a['issue_seconds'], 'grace_seconds': a['grace_seconds'],
            'workers': a['workers'], 'record_processors': a['record_processors'],
            'legacy_profile_request_cap_proposal_not_final': a['request_cap'],
            'final_effective_request_cap': None, 'actual_issue_request_count': None,
            'seed_proposal_not_final': 2026110303, 'sampling': 'sequential/no-fixed-schedule closed loop',
            'request_timeout_seconds': 120, 'planned_prime_requests': 4, 'fresh_independent_restart': True,
            'initial_bank_sha256': None, 'workload_sha256': None, 'source_sha256': None,
            'complete_role_CFG_sha256': None, 'actual_started': None, 'actual_returned': None,
            'runtime_ticket': None, 'session_nonce': None, 'status': 'UNISSUED_PROPOSAL_NOT_RUN',
            'accounting_pool': 'C32_NEW_SCOPE_UNBOUND' if a['concurrency'] == 32 else 'C64_SEPARATE_PROTECTED_ORIGINAL_OBLIGATION'})
    freeze = {'status': 'DRAFT_REQUIRED_INPUTS_NULL', 'arms': arms,
        'source_sha256': None, 'binary_manifest_sha256': None, 'complete_CFG_manifest_sha256': None,
        'workload_manifest_sha256': None, 'initial_bank_manifest_sha256': None,
        'ordering_and_payload_map_sha256': None, 'backend_manifest_sha256': None,
        'output_termination_policy_sha256': None, 'cache_warm_initialization_policy_sha256': None,
        'realized_mix_acceptance_policy_sha256': None, 'metric_adapter_sha256': None,
        'owned_clock_and_closure_protocol_sha256': None, 'current_resource_qualification_sha256': None,
        'current_quota_scope_rule_sha256': None, 'current_available_quota_proof_sha256': None,
        'fresh_runtime_authorization': None,
        'C32_pairs': [['c32-p1-d', 'c32-p1-g'], ['c32-p2-d', 'c32-p2-g'], ['c32-p3-d', 'c32-p3-g']],
        'each_pair_minimum': {'TTFT_P99_reduction': .4, 'all_request_mean_TPOT_reduction': .3},
        'each_pair_stretch': {'TTFT_P99_reduction': .5, 'all_request_mean_TPOT_reduction': .4},
        'C64_budget_protection_seconds_historical': 1030, 'C64_replaces_C32_pair': False}
    write('FREEZE-TEMPLATE.json', freeze)

    clock_fields = ['budget_started', 'startup_started', 'prearm_completed', 'prime_started', 'prime_completed',
        'issue_started', 'issue_stopped', 'native_completed', 'export_completed', 'first_stop_signal',
        'native_drained', 'gateway_drained', 'services_stopped', 'stdio_released', 'actual_window_returned']
    write('MEASUREMENT-CONTRACT.json', {
        'status': 'EXECUTABLE_ARITHMETIC_SPEC_PREPARED_RAW_ADAPTER_NOT_BOUND',
        'metric_definition_authority': 'PROPOSED_REUSE_OF_SEALED_RULES; final joint workload/token/error/TPOT definition is not frozen by this package',
        'arithmetic_entry': 'python -B measurement.py --normalized-data <future-normalized-document.json>',
        'entry_does_not_run_services_or_issue_load': True,
        'native_export_adapter': 'NOT_IMPLEMENTED_OR_QUALIFIED_FOR_FINAL_SOURCE_HERE; bind existing owning adapter/source SHA and test before formal use',
        'arithmetic_helper_is_formal_controller': False,
        'normalized_row_required_fields': ['request_id', 'scope=measured', 'terminal', 'ttft_ms', 'tpot_ms_per_mock_unit', 'replay', 'request_class'],
        'normalization_requires_owner_source_mapping': ['raw native file+SHA and row locator', 'input ordinal+payload hash',
            'terminal mapping and complete native all_rows', 'TTFT/TPOT raw units and missingness',
            'replay/cache-layer source proof', 'output units/finish_reason and timestamps'],
        'request_terminals': ['success', 'error', 'timeout', 'cancelled', 'not_dispatched'],
        'population': 'All native request records across the full issue+grace/export completion; not just success/HIT/origin subset.',
        'TPOT_primary': 'Arithmetic sum of valid native per-request TPOT / all_rows, only evaluable when qualified_TPOT_rows == all_rows and all terminals success. Keep native replay zeros; do not manufacture zeros for missing/invalid values.',
        'TPOT_diagnostics': ['all_rows', 'qualified_TPOT_rows', 'undefined/invalid reasons', 'replay zero count', 'origin-only mean labelled nonprimary'],
        'TTFT_P99': 'Sort all qualified native request TTFTs; h=(N-1)*0.99; linearly interpolate floor/ceil. Full population qualification required.',
        'pair_gate': 'Each of three pairs simultaneously G_P99 <= 0.60*D_P99 and G_meanTPOT <= 0.70*D_meanTPOT. D references must be positive.',
        'stretch': 'Each pair G_P99 <= 0.50*D_P99 and G_meanTPOT <= 0.60*D_meanTPOT.',
        'failure_policy': ['retain original arm and all failures', 'first failure stops later dispatch', 'unstarted arms NOT_RUN', 'no rerun/replacement or pooled compensation'],
        'complete_native_issue_seconds_C32': 600, 'C64': 'Separate 64-concurrency D/G60s; no substitution or invented 40/30 qualification claim',
        'success_rps': 'successful measured request count / full issue_seconds; report completion-window rate separately',
        'clock_fields': [{'field': f, 'UTC': None, 'monotonic_ns': None, 'clock_id': None, 'source_receipt_SHA': None} for f in clock_fields],
        'clock_rules': ['A monotonic delta requires the same clock_id; UTC correlation requires recorded clock uncertainty.',
            'Do not reset startup/cleanup deadlines; hold window until actual own process/tree/stdout/port closure and actual return.',
            'Configured timeout/issue length and command wall are neither complete lifecycle nor financial charge.'],
        'dependency_attribution': 'One original batch/window parent per shared instance; child references are nonadditive. Independent restarted instances retain distinct identities.',
        'metric_units': 'ms and ms/Mock work unit if Mock backend confirmed; alias alone proves neither backend nor real-token generation speed.',
        'reports_py_reference': {**reports_ref, 'sealed_copy': str(reports_path)}})

    write('CONDITIONAL-BUDGET.json', {
        'status': 'PLANNING_ONLY_NOT_QUOTE_OR_AUTHORIZATION',
        'C32_pure_issue_lower_bound_seconds': 6 * 600,
        'C64_separate_pure_issue_lower_bound_seconds': 2 * 60,
        'C32_plus_C64_pure_issue_seconds': 6 * 600 + 2 * 60,
        'issue_lower_bound_is_full_lifecycle_or_charge': False,
        'C32_conditional_historical_lifecycle': {
            'condition': 'Only if the new owning controller keeps the exact legacy per-arm offsets and proves them adequate for final joint source/config/bank/resources; includes startup/prearm, not outside provisioning/diagnosis.',
            'per_arm_planned_stop_offset_seconds': 1305, 'six_arm_seconds': 7830,
            'components_seconds_for_six': {'startup_including_prearm': 1170, 'issue': 3600, 'grace_allowance': 720,
                'native_export_allowance_from_975_minus_195_600_120': 360, 'dual_drain_allowance': 1740, 'service_stop_allowance': 240},
            'offsets_per_arm': prior['planned_finite_offsets_not_actual_clocks']['C32'],
            'actual_lifecycle_seconds': None, 'current_required_quota_seconds': None,
            'old_finite_stage_reference_seconds_not_current_charge': 7890},
        'C64_conditional_historical_lifecycle': {'per_arm_planned_stop_offset_seconds': 505, 'two_arm_seconds': 1010,
            'offsets_per_arm': prior['planned_finite_offsets_not_actual_clocks']['C64'],
            'historical_protected_book_seconds': 1030, 'current_spendable_or_transferable_amount': None,
            'may_fund_C32': False},
        'combined_C32_C64_conditional_planned_lifecycle_seconds_excluding_outside_work': 8840,
        'outside_work_not_in_8840': ['provisioning and real resource qualification', 'independent final-source E2E/adapter qualification',
            'bank preparation and snapshot/restore/archive outside phase scope', 'diagnosis', 'actual cleanup or return overruns'],
        'diagnostic_640s_historical_envelope_not_new_run_budget': '60 prearm +580 stop offset; new source applicability unproven',
        'actual_total_lifecycle_budget_seconds': None, 'current_required_quota_seconds': None,
        'current_proven_available_quota_seconds': None, 'funding_shortfall_seconds': None,
        'currency': None, 'monetary_amount': None, 'financial_signer': 'USER_ONLY',
        'historical_66072': 'Accepted charged snapshot only; not recomputed or current balance',
        'old9800_and230': 'Not reused as new approval, expense, available funds or new shortfall',
        'current_rule_and_authorization': 'UNKNOWN_UNBOUND_TO_FINAL_JOINT_CANDIDATE',
        'resource_or_quota_affordability': 'UNKNOWN', 'formal_dispatch_admission': 'NOT_ADMITTED_PENDING_FROZEN_INPUTS_AND_REAL_GATES',
        'currency_unknown_blocks_authorized_engineering_preparation': False,
        'ledger_write_charge_transfer_refund_actions': 0})

    write('FEASIBILITY.json', {
        'status': 'CONDITIONAL_ANALYSIS_ONLY_PERFORMANCE_UNKNOWN',
        'protocol_preparation': 'Feasible offline; three C32 pairs/six arms and independent C64 profile definitions are available.',
        'runtime_resource_feasibility': 'UNKNOWN until 9c11 provides final-source/bank resource evidence',
        'quota_affordability': 'UNKNOWN until actual owner binds current scope/rule and proves available quota',
        '40_30_and50_40_performance': 'UNKNOWN_NOT_RUN',
        'mean_TPOT_conditional_equation': 'G_mean/D_mean = (1-h)*alpha + h*beta, under identical request/output distributions; alpha=miss mean/D mean, beta=hit mean/D mean.',
        'conditional_hit_share_for_target_t': 'h >= (alpha-(1-t))/(alpha-beta), only alpha>beta; values >1 imply infeasible under those assumptions. Not a measured hit-rate requirement or prediction.',
        'tail_rule': 'A mean/hit rate cannot establish P99. Exact each-pair native all-request q_G(.99) <=0.6*q_D(.99) is required; inspect MISS/NEW/REPEAT slow tails and queue/drain delays separately.',
        'diagnostic_slices_not_target_denominators': ['NEW/REPEAT', 'HIT/MISS and wrong reuse', 'origin queue/admission',
            'cache lookup and publication/drain', 'input/output length and each backend', 'timeouts/errors/cancellations'],
        'no_claim': ['No new throughput, latency or price measured.', 'No prior 888/891 gain transferred to expected900.',
                     'No inference from Mock TPOT or alias to real-model speed.', 'No cross-pair pooled pass.']})

    gaps = [
        ('FINAL-SOURCE', 'writer90d7', 'Final joint source manifest/count/SHA, gateway/Mock binaries and independent E2E9a61 qualification; expected900 is not a seal.'),
        ('ROLE-CFG-BACKEND', 'writer/config/backend owners', 'Complete role CFG, D/G diff allowlist, actual backend manifest/model alias/output termination policy and units.'),
        ('WORKLOAD-BANK', 'formal workload/bank owner', 'Immutable public formal input bank/sequence/payload hashes/seed/cycle policy, G initial bank/TTL/capacity/warm protocol; no 792 opening.'),
        ('REALIZED-MIX', 'workload owner + metric verifier', 'Preregister closed-loop prefix/distribution acceptance tolerances or balanced-period proof, plus per-arm input/output/class distribution collection mapping.'),
        ('NATIVE-ADAPTER', 'owning formal metric/controller owner with E2E9a61', 'Final native schema→normalized-row adapter and SHA; complete population, replay zero/undefined TPOT mapping, raw witness chain qualification. Arithmetic helper is not that adapter/controller.'),
        ('RESOURCE-CLOCKS', 'resource9c11 + owning controller', 'Final roots/resources/initial banks, stable RAM/growth and ownership; full clocks/instance/stdio/port/actual return receipt contract and gates.'),
        ('CURRENT-QUOTA', 'original owning ledger/controller financial authority', 'Current explicit scope/unit/lifecycle/funding rule and existing verified available-quota proof for this exact candidate. Do not open/replay live ledger in this task.'),
        ('RUNTIME-WINDOW', 'sole machine-ticket issuer via lead', 'Only after concrete source/workload/gates exist: actual scoped ticket/nonce and owning controller binding. This preparation is no ticket.')]
    write('REQUIRED-INPUTS.json', {'route_once_via_lead': '01a1d4a5-a285-7a91-ba62-c3b0d6c07853',
        'items': [{'gap_id': key, 'source_owner_via_lead': provider, 'required_original': text, 'state': 'PENDING'} for key, provider, text in gaps],
        'current_user_spend_or_transfer_decisions': [],
        'conditional_future_user_decision': 'Only if an actual purchase/spend or protected-budget transfer becomes necessary, first supply exact scope, amount/proven interval, source/rule and funding; then request real user decision.',
        'currency_contract_rate_usage_invoice_needed_only_for_actual_monetary_settlement': True,
        'missing_currency_is_engineering_preparation_gate': False})
    write('RESULT.json', {'status': 'OFFLINE_PREPARATION_COMPLETE_DYNAMIC_BINDINGS_PENDING',
        'C32_order': 'DG/GD/DG', 'C32_arms': 6, 'issue_seconds_each': 600,
        'pure_C32_issue_seconds': 3600, 'conditional_legacy_C32_lifecycle_seconds': 7830,
        'C64_separate_arms': 2, 'C64_issue_seconds_each': 60, 'C64_protected_historical_book_seconds': 1030,
        'performance_40_30': 'UNKNOWN_NOT_RUN', 'quota_affordability': 'UNKNOWN',
        'dynamic_gaps': len(gaps), 'current_user_financial_decisions': [],
        'new_Go_HTTP_native_scans_formal_792': 0, 'ledger_writes_charges_transfers_refunds': 0})

    lines = ['# 联合候选配额与同负载可比性准备', '',
        '本包仅离线准备。900是派单预期，最终source、完整CFG、输入/初始bank、workload与实际backend未冻结；尚不具备正式可比性或运行准入。',
        '产品仅由90d7写；9a61独立验收、9c11资源资格各自负责。原888/891资格与旧G e657配置均不自动继承。', '',
        '|维度|共同要求|角色差异/容易误判处|必需原件|', '|---|---|---|---|']
    lines += [f"|{r['dimension']}|{r['shared_requirement']}|{r['allowed_difference_or_trap']}|{r['required_original_input']}|" for r in matrix]
    lines += ['', 'C32按DG/GD/DG六臂各600秒；每对TTFT P99至少下降40%、全请求等权mean TPOT至少下降30%，冲刺50%/40%。三对各自通过，不能混轮/删失败/仅取HIT分母。',
        '纯issue下界3600秒=60分钟；旧控制器1305秒/臂的生命周期参考合计7830秒=130.5分钟，仅在新控制器沿用并证明适用时成立，且不含外置provision/诊断/独立资格。它不是当前费用。',
        'C64原D/G各60秒、历史保护账桶1030独立；条件化生命周期两臂1010秒，C32+C64共8840秒，仍不含外置工作与实际归还超限。',
        '完整新生命周期预算、实际计费规则、已证明可用配额及差额均UNKNOWN。旧66072只作历史已接受快照，不读live ledger；旧9800/230不能升级新批准。当前无采购/扣款/转拨，也不求空白批准。',
        '600秒闭环吞吐不同会改变实际输入前缀/NEW-REPEAT和输出units分布；同SHA/seed不等于实际负载分布已可比。请求数可不同，容差或周期平衡证明必须在开跑前冻结，当前不编造阈值。',
        '路由b871f2f6来源仅给工程G0上下文：tagged-template逻辑2209557373B、public65536池、C32×60 OFFONONOFF均不是新formal workload；当前实际N/硬上限UNKNOWN。handler8 draft全CFG不同，不能跨减成本；引用labels路径/SHA但未打开。',
        'TTFT采用完整native人口linear P99。TPOT另列全请求/合格行数，原生replay零保留；失败或无效/缺失TPOT不能丢行、补零或升级主门通过。Mock单位不能包装真实模型生成速度。',
        'measurement.py仅为可执行离线量算定义，不是正式控制器或raw-native适配器；最终适配器/来源SHA和实际source/clock/closure证据仍待绑定。当前40/30达标UNKNOWN，命中率均值方程不能证明P99。',
        '当前授权的工程准备不等待货币费率。具体八类必缺输入与负责人见REQUIRED-INPUTS.json，只经组长一次转交；资源/正式窗口/792/新Go/HTTP/扫描均未获本包授权。', '',
        '离线自检：python -B test_measurement.py。未来归一化文件仅量算：python -B measurement.py --normalized-data <file.json>。不要执行旧finance或原控制器。']
    (ROOT / 'HANDOFF.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('Prepared:18 comparability dimensions,8 missing-input groups; no new runtime or ledger work')


if __name__ == '__main__':
    main()
