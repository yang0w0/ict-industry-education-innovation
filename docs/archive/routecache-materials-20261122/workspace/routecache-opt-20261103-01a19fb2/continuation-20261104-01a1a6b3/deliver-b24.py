"""Publish this closed pair's result; does not run tests/services or change ledgers."""
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
RUN = BASE / 't-01a1a6b3/b2'

def read(path):
    return json.loads(path.read_text('utf-8-sig'))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def ref(path):
    return {'path': str(path), 'sha256': sha(path)}

def write(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=True, indent=2)
        stream.write('\n')

decision = read(RUN / 'DO-value-and-cost-decision.json')
peer_path = HERE / 'pair-independent-review/b24-b2-pair-review-v2.json'
peer = read(peer_path)
assert peer['integrity_accepted_with_declared_scope'] is True
assert all(v is True for v in peer['checks'].values())
assert decision['capture_integrity'] is True
assert decision['value_gate']['project_metric_screen_passed'] is False
assert all(c['passed'] and c['count_complete'] for c in decision['all_backend_costs'].values())
groups_path = HERE / 'b24-group-analysis/summary.json'
backend_path = HERE / 'b24-backend-analysis/SUMMARY.json'
groups, backend = read(groups_path), read(backend_path)
candidate_path = HERE / 'candidate-b24/candidate-v24.json'
candidate = read(candidate_path)
assert all(sha(Path(candidate['source_root']) / n) == h for n, h in candidate['source_files'].items())
assert sha(Path(candidate['binary']['path'])) == candidate['binary']['sha256']
ledger = BASE / 'load-ledger.jsonl'
ledger_hash = sha(ledger)
rows = [json.loads(x) for x in ledger.read_text('utf-8').splitlines() if x.strip()]
charged = 22402 + sum(x['charged_seconds'] for x in rows if x.get('event') == 'LOAD_CHARGED_BEFORE_ACTIVATION')
assert charged == 41262
direct, gateway = decision['metrics']['direct'], decision['metrics']['gateway']
targets = {'TTFT_P99_ms': .5, 'all_TPOT_mean_ms': .2, 'NEW_window_P99_ms': .3}
gaps = {}
for name, target in targets.items():
    limit = direct[name] * (1 - target)
    reduction = (direct[name] - gateway[name]) / direct[name]
    gaps[name] = {'D': direct[name], 'O': gateway[name], 'reduction': reduction,
                  'required_reduction': target, 'maximum_allowed_O': limit,
                  'O_minus_allowed': gateway[name] - limit,
                  'shortfall_percentage_points': max(0, (target - reduction) * 100),
                  'passed': reduction >= target}
before_report = (BASE / 'REPORT.md').read_bytes()
with (HERE / 'report-before-b24.txt').open('xb') as stream:
    stream.write(before_report)
now = datetime.now(timezone.utc)
result = {
    'schema': 'B24_native_C64_closed_pair_delivery_v1', 'at_utc': now.isoformat(),
    'at_asia_shanghai': now.astimezone(timezone(timedelta(hours=8))).isoformat(),
    'goal_status_observed': 'active', 'goal_complete': False,
    'A': {'original_checkout_modified_this_round': False,
          'contribution': '选择性派发策略在B23工作树M11实现，作为明确组合候选B24；没有新增A20成绩或修复历史6条未知成本的声明。'},
    'B': {'candidate': ref(candidate_path), 'binary': candidate['binary'],
          'implementation': 'M8发布一次实际Stage1；M11仅candidates等完整安全lookup，definite_miss/escalate保留派发；M0新增staged枚举。默认legacy/modular不变。',
          'production_go_files_changed_from_B23': 5, 'total_delta_files_from_B23': 13,
          'source_files_bound': len(candidate['source_files']),
          'runtime_configuration': {'cache.l3.execution_core': 'staged', 'cache.l3.overlap_upstream': False}},
    'scope': {'C': 64, 'native': 'AIPerf', 'workers': 8, 'record_processors': 4,
              'issue_seconds_per_arm': 60, 'finite_frozen_input_cap': 6000,
              'roles': ['direct', 'gateway'], 'serial': True,
              'fresh_initialization_each_arm': True, 'same_single_Mock_curve_resources_and_input_rule': True,
              'completed_request_counts_equalized_or_tail_removed': False,
              'new_open_loop_matrix': False},
    'metrics': decision['metrics'], 'metric_gate': decision['value_gate'], 'target_gaps': gaps,
    'three_separate_decisions': {
        'mechanism_executed': True,
        'mechanism_population': {'all_gateway': 1990, 'observed_candidates': 672,
                                 'candidates_HIT_zero_Do': 460, 'candidates_final_MISS': 212,
                                 'observed_definite_miss': 1318, 'observed_escalate': 0, 'Stage1_UNKNOWN': 0},
        'backend_offload': {'accepted_HIT_actual_Do_calls': 0, 'accepted_HIT_Mock_received': 0,
                            'accepted_HIT_executed_units': 0, 'avoided_business_dispatches': 460,
                            'avoided_share_of_all_gateway_requests': 460 / 1990,
                            'direct_business_backend_records': 1534, 'gateway_business_backend_records': 1530,
                            'direct_business_executed_units': 77482, 'gateway_business_executed_units': 77213,
                            'direct_including_four_primes_units': 77699, 'gateway_including_four_primes_units': 77430,
                            'scope': '零Do、空attempt、完整Mock无记录与原count_complete门共同证明本轮460次零派发；不同完整人群的总量不证明精确因果计算节省。B23这些HIT原本也为0输出单位，不能把B24的0单位称为新增生成节省。'},
        'all_three_end_to_end_targets_passed': False},
    'cross_groups': groups['cross_groups'],
    'group_quantiles': groups['headline_quantile_rule'],
    'group_metric_mapping': groups['group_metric_mapping'],
    'candidate_MISS_wait': {'n': 212, 'mean_ms': 25.062507547169808, 'P99_ms_nearest_rank': 65.999,
                            'max_ms': 78.0344, 'group_TTFT_P99_ms_nearest_rank': 1245.5408,
                            'meaning': '直接观测到的派发前gate等待。候选MISS形成新的等待尾部；不能用总体P99相减断言阶段贡献。'},
    'backend_stage_analysis': backend['arms'],
    'closed_loop_interpretation': {
        'observed': 'D/O完成1534/1990；O多456条但实际生成仍1534/1530。NEW排队均785.334/787.804ms；97.78%/97.69%触及固定800ms规则。首UUID开始后60秒内30/32个在途点样本均63.967/63.563。',
        'inference': '这些事实符合固定C64快速HIT触发补发、持续生成负载仍接近满位的解释；零派发有工程价值，但本轮没有明显降低NEW/MISS后端等待。',
        'limits': '不是逐个补发的反事实证明；不以units/60冒充精确到达率；点样本不是时间加权或连续占用证明，原10..60窗启动零值全部保留。'},
    'independent_pair_review': ref(peer_path),
    'evidence': {'decision': ref(RUN / 'DO-value-and-cost-decision.json'),
                 'group_summary': ref(groups_path), 'cross_groups_csv': ref(HERE / 'b24-group-analysis/cross-groups.csv'),
                 'backend_summary': ref(backend_path),
                 'canonical_source_review': ref(HERE / 'candidate-b24/independent-review-v24.json'),
                 'controller_review': ref(RUN / 'controller-review-c064-route-b-staged-do-v24-attempt2.json'),
                 'protocol': ref(RUN / 'protocol-c064-route-b-staged-do-v24-attempt2.json'),
                 'storage_lossless_apply': ref(HERE / 'storage-recovery-v1/APPLY-RESULT.json'),
                 'storage_restore_map': ref(HERE / 'storage-recovery-v1/RESTORE-MAP-proposed.json')},
    'preserved_failures': {
        'original_test_failures': 'M8/M11初稿fixture失败、race加载失败、10ms超时fixture在race下35pass/2fail均保留。普通原版及仅测试timeout300ms overlay的37项race验证通过，生产查询预算未改。',
        'b1_preparation': 'CP936路径编码失败的plan/protocol及独审保留；未启动负载、计费0。b2以UTF8 fail-closed wrapper生成新的冻结协议。',
        'reviewer_v1': '新配对独审v1误将base URL与完整chat endpoint直接比较；v2按实际endpoint拼接修正。原始采集/门未失败或回写。',
        'A20_historical_unknown_cost': '6条仍未知，不回填0。'},
    'budget': {'before': 40762, 'new_charged_seconds': 500, 'charged_seconds': charged,
               'total_seconds': 86400, 'protected_hold_seconds': 14640,
               'remaining_after_hold_seconds': 86400 - charged - 14640,
               'complete_candidate_slots_used': 2, 'complete_candidate_slots_max': 3,
               'new_complete_acceptance_reservations': 0, 'refund': 0,
               'ledger_sha256': ledger_hash},
    'qualification': {'new_integrity_complete_screen_pairs_this_chat': 1,
                       'inherited_B23_integrity_complete_screen_pairs': 1,
                       'performance_qualified_pairs': 0, 'formal_completed_pairs': 0},
    'selection': {'winner': None, 'engineering_preference': '保留B23+B24组合的安全零派发能力；不将其采用为性能达标方案。A原树保留。',
                  'unchanged_B24_repetitions': False, 'new_candidate_selected': False,
                  'next_basis': '下个可发压候选必须实际改变NEW/MISS的queue/prefill/decode，并在计入网关等待、吞吐和补发后有机会覆盖627.509ms TTFT与8.734ms/Mock单位NEW窗口缺口。仅消除候选MISS约66ms等待也不足以覆盖当前主缺口，不据此单独追加压测。',
                  'not_a_universal_impossibility_claim': True},
    'limits': ['本地单Mock60秒短筛，不是官方600秒、长期稳定性、真实PPU/Qwen或三组独立合格复验。',
               'Mock工作单位不是模型token；缓存交付与后端生成分开。',
               '精确远端释放时刻、完整HTTP函数返回时刻仍未知；本地取消/Close不是远端停止ACK。',
               'D四次匿名prime仅聚合成本完整，逐prime精确身份仍未知。'],
    'Minecraft': 'untouched: no termination, pause or working-set trim',
    'shared_REPORT_prior_body_sha256': hashlib.sha256(before_report).hexdigest()
}
target = HERE / 'RESULT-B24-C64-v1.json'
write(target, result)
text = f'''B24 C64/60秒公平D/O结果（{result['at_asia_shanghai']}）

机制通过，整体性能未达标，无赢家。保留B23+B24的安全零派发能力，不对不变B24追加三组复验。

460/1990条业务请求（23.116%）最终HIT且Do=0、Mock接收=0；1530次业务Do均有终态与工作单位。真实Stage1：672 candidates=460 HIT+212 MISS，1318 definite_miss=995 NEW+323 REPEAT；escalate和UNKNOWN均0。
候选最终MISS的新增gate等待：均25.063ms，P99 65.999ms，最大78.034ms；该组TTFT P99 1245.541ms。这是直接等待观测，不用总体P99差推阶段耗时。

主指标 D→O，改善率(D-O)/D：
TTFT P99：1187.046668→1221.032448ms，-2.863053%，目标>=50%，FAIL。
全请求逐请求TPOT算术均值：26.946050553→20.647480618ms/Mock单位，+23.374743%，目标>=20%，PASS。
NEW窗口P99：29.664387179→29.498846835ms/Mock单位，+0.558044%，目标>=30%，FAIL。
对应O阈值TTFT<=593.523334ms、NEW窗口<=20.765071026；当前分别还高627.509114ms、8.733775810ms/Mock单位。

NEW排队均值785.334→787.804ms，prefill120.477→120.347ms；NEW decode墙钟/N均32.332801→32.233938ms/Mock单位，未有足够幅度改善。
D/O完成1534/1990，native完成吞吐24.814469→32.237085请求/秒；实际业务后端记录1534/1530，业务执行单位77482/77213（含四次prime77699/77430）。这些不同完整人群总量不证明精确因果计算节省。
首UUID开始后60秒内30/32个后端在途点样本均63.967/63.563，非连续占用证明；原10..60秒窗含O启动零值并保留。与固定C64闭环补发抵消大部分持续负载下降的解释相符，不把units/60当到达率。

完整性、成本、资源、终态、来源绑定独审通过；错误与客户端取消均0。各臂独立通过16GiB/30秒稳定门、final16GiB、native12GiB与实时保护。MC未操作。
A原树本轮未改；B24改5个生产Go文件及对应配置、契约和测试，绑定46份WIP源码。未放松安全阈值或修改冻结Mock/SSE分块。
新增计费500秒，累计41262/86400秒，保护14640不变；未新增完整验收名额。Goal active，未完成，正式/合格复验0。

后续优先保留组合工程底座；尚无足以覆盖NEW/MISS阶段剩余缺口的新候选，不为HIT交付或微小开销继续重复发压。不新增开环矩阵，不将条件推断扩大成所有网关策略不可能。
完整分组见b24-group-analysis/cross-groups.csv，后端与点采样见b24-backend-analysis/SUMMARY.json，配对独审见pair-independent-review/b24-b2-pair-review-v2.json。
本地Mock短筛不代表官方600秒、真实PPU/Qwen或长期验收。
'''
with (HERE / 'RESULT-B24-C64-v1.txt').open('x', encoding='utf-8', newline='\n') as stream:
    stream.write(text)
write(HERE / 'CURRENT.json', {'goal_status': 'active', 'objective_complete': False,
      'result_latest': target.name, 'candidate': 'candidate-b24/candidate-v24.json',
      'last_run': '../t-01a1a6b3/b2', 'last_run_state': 'complete2/2 integrity PASS; performance FAIL',
      'charged_seconds': charged, 'protected_hold_seconds': 14640,
      'no_unchanged_repeat_scheduled': True, 'winner': None, 'next_candidate_selected': False,
      'Minecraft': 'protected and untouched', 'older_CURRENT_not_rewritten': True})
prefix = '''# 最新实测：B24零派发生效，NEW后端等待未改善，整体未达标（2026-11-04）

新鲜原生AIPerf C64/w8/RP4串行D/O，各发压60秒，同冻结有限50/50输入与独立初始化。D/O1534/1990条，错误和客户端取消均0；完整性、成本、资源和终态独审通过。O的460 HIT全部零Do/零Mock接收；672 candidates中另212条最终MISS，派发前实测等待均25.063ms/P99 65.999ms。NEW排队均785.334→787.804ms，prefill120.477→120.347ms，实际业务后端记录1534→1530；符合闭环补发使持续后端负载仍接近满位的解释，不是精确到达率或连续占用证明。

|指标|D|B24 O|改善率|目标|
|---|---:|---:|---:|---:|
|TTFT P99 ms|1187.046668|1221.032448|-2.863053%|>=50% FAIL|
|全请求TPOT算术均值 ms/Mock单位|26.946050553|20.647480618|23.374743%|>=20% PASS|
|NEW窗口P99 ms/Mock单位|29.664387179|29.498846835|0.558044%|>=30% FAIL|

保留B23+B24安全零派发工程能力，没有性能赢家，不追加不变B24三组复验。Goal active未完成；累计41262/86400秒，保护14640不变，正式与合格复验0，MC未关闭/暂停/修剪。未选出足以改变NEW/MISS queue/prefill/decode并覆盖剩余差距的新候选，不扩大为所有策略不可能。主指标原口径不变；不是官方600秒或真实PPU验收。

[完整结果](continuation-20261104-01a1a6b3/RESULT-B24-C64-v1.json) · [分组表](continuation-20261104-01a1a6b3/b24-group-analysis/cross-groups.csv) · [配对独审](continuation-20261104-01a1a6b3/pair-independent-review/b24-b2-pair-review-v2.json)。下列历史原文完整保留。

---

'''.encode('utf-8')
assert (BASE / 'REPORT.md').read_bytes() == before_report
(BASE / 'REPORT.md').write_bytes(prefix + before_report)
assert sha(ledger) == ledger_hash
assert (BASE / 'REPORT.md').read_bytes()[len(prefix):] == before_report
print(json.dumps({'delivered': str(target), 'goal_status': 'active', 'winner': None,
                  'new_load_seconds': 500, 'charged_seconds': charged, 'ledger_unchanged_by_delivery': True}, ensure_ascii=True))
