"""Offline evidence report. No runtime, source edits, or performance reruns."""
import hashlib
import json
import statistics
from pathlib import Path

OUT = Path(__file__).resolve().parent
BASE = OUT.parent
RUN = BASE / 'member-validation/round06-query-facts-native'
SOURCE = OUT / 'round06-query-facts-v1/source'


def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def pin(p):
    return dict(path=str(p), sha256=hashlib.sha256(p.read_bytes()).hexdigest())


m = load(OUT / 'round06-negative-tail-measurements.json')
r = load(RUN / 'result.json')
ind = load(BASE / 'integration/round06-independent.json')
intake = load(BASE / 'member-validation/round06-query-facts/build-intake.json')
assert r['status'] == 'REJECTED_FIRST_PAIR_STOP'
assert ind['status'] == 'REJECTED_FIRST_PAIR_INDEPENDENTLY_RECOMPUTED'
result_current_pin = pin(RUN / 'result.json')
result_pin_matches_independent = result_current_pin['sha256'] == ind['result_sha256']
assert r['first_pair_exact_screen']['control_P99_ms'] == ind['arms']['A1']['p99_ms']
assert r['first_pair_exact_screen']['candidate_P99_ms'] == ind['arms']['B1']['p99_ms']
assert not r['directions'][0]['gates']['P99_gt_p02']
assert all(v for k, v in r['directions'][0]['gates'].items() if k != 'P99_gt_p02')

code_ranges = {
    'internal/api/server.go': [[815, 826], [851, 875], [1459, 1465], [3020, 3026]],
    'internal/api/request_execution.go': [[186, 218]],
    'internal/api/cache_handler.go': [[529, 537]],
    'internal/cache/semantic.go': [[1524, 1549], [1579, 1589], [1606, 1643], [1695, 1732], [1824, 1824]],
    'internal/cache/semantic_reuse_shadow.go': [[450, 466], [564, 582], [715, 731]],
    'internal/cache/semantic_observation.go': [[20, 60], [116, 124]],
}
code = []
for rel, ranges in code_ranges.items():
    p = SOURCE / rel
    item = pin(p)
    assert item['sha256'] == intake['full_candidate_source_pins'][rel]
    item['line_ranges'] = ranges
    code.append(item)

e02path = BASE / 'member-validation/round05-observation-E02/G/requests-observation-joined.json'
e02 = load(e02path)
hits = []
for index, row in enumerate(e02):
    if not row['reused']:
        continue
    e = row['event']
    assert e['semantic_reason'] == 'accepted' and 'reuse' not in e['semantic_observation']
    obs = e['semantic_observation']
    hits.append(dict(sequence=row['sequence'], first32=row['sequence'] < 32,
        request_id=row['actual_request_id'], TTFT_ms=row['TTFT_ms'],
        lookup_envelope_ms=(e['semantic_overlap_lookup_done_elapsed_ns']-e['semantic_overlap_lookup_start_elapsed_ns'])/1e6,
        observation=obs, pointer=dict(file=str(e02path), json_pointer=f'/{index}',
        gateway_file=str(e02path.parent/'logs/gateway.log'), gateway_line=e['source_log_line'])))
assert len(e02) == 139 and len(hits) == 43
groups = {}
for name, rows in [('first32', [h for h in hits if h['first32']]), ('after32', [h for h in hits if not h['first32']])]:
    stats = {}
    for key in ('TTFT_ms', 'embedding', 'vector', 'rerank'):
        values = [h[key] if key == 'TTFT_ms' else h['observation'][key]['caller_ns']/1e6 for h in rows]
        stats[key] = dict(min_ms=min(values), median_ms=statistics.median(values), max_ms=max(values))
    groups[name] = dict(n=len(rows), statistics=stats)

arms = {}
for arm, a in m.items():
    assert a['observer_config_OFF'] and a['observer_fields_absent_in_all_access_rows']
    assert a['P99_ms'] == ind['arms'][arm]['p99_ms']
    rawpath = RUN / arm / 'G/raw/requests.jsonl'
    assert pin(rawpath)['sha256'] == ind['arms'][arm]['raw_sha256']
    for input_path, expected_sha in a['inputs_sha256'].items():
        assert pin(Path(input_path))['sha256'] == expected_sha
    tails = []
    for index, t in enumerate(a['tail']):
        g, s = t['gateway'], t['stage']
        assert g['semantic_reason'] in ('accepted', 'slot_conflict', 'stage2_admission_rejected')
        tails.append(dict(sequence=t['sequence'], first32=t['first32'], cohort=t['cohort'],
            path='normal_HIT' if t['reused'] else 'normal_origin', client_TTFT_ms=t['TTFT_ms'],
            gateway_lookup_envelope_ms=t['lookup_ms'],
            gateway_lookup_done_to_cache_write_or_origin_visible_ms=t['lookup_done_to_first_write_ms'],
            gateway_Do_headers_return_elapsed_ms=g['semantic_overlap_do_return_elapsed_ns']/1e6,
            semantic_reason=g['semantic_reason'],
            remote_first_content_elapsed_ms=s['first_content_elapsed_ms'],
            remote_queue_wall_ms=s['queue_wall_ms'], remote_prefill_wall_ms=s['prefill_wall_ms'],
            remote_status=s['status'],
            measurement_pointer=f'{OUT / "round06-negative-tail-measurements.json"}#/{arm}/tail/{index}',
            raw_pointers=t['pointers']))
    arms[arm] = dict(n=a['n'], P99_ms=a['P99_ms'], tail_n=7, first32_in_tail=a['first32_in_tail'],
        HIT_in_tail=a['HIT_in_tail'], observer_config_OFF=True, normal_phase_breakdown='UNKNOWN', tail=tails)

report = dict(
    status='REJECTED_PRESERVED_READ_ONLY_ANALYSIS_COMPLETE',
    conclusions_one_screen=[
        '保留拒绝：A1 681/P99 342.983760ms；B1 677/P99 338.445852ms；改善1.323068%未达严格>2%，不提升、不合并、不补B2/A2。5例功能及其余护栏PASS不改变拒绝。',
        '按各臂P99阈值取最慢7条：A1首32占6/7、HIT占4/7；B1首32占7/7、HIT占3/7。14条终态均normal路径，不支持沿用round04 after32或reuse局部过滤主因。',
        '7条accepted HIT：gateway查找包络353.0231–617.7872ms，查找结束至缓存首写0–0.5297ms；另7条origin查找2.3300–11.2480ms，之后首内容可见间隔311.6583–349.7244ms。两类尾部必须分开。',
        'E02仅作既有诊断参照：139业务/43 normal HIT；首32的6 HIT embedding/vector/rerank caller中位87.2097/23.4563/266.97815ms，后续37 HIT为19.8853/1.5460/29.9430ms。首波正常依赖路径值得优先定位，不能只拿21例reuse fallback概括全P99。',
        'round06 phaseOFF缺少normal子阶段；Do返回仅为headers；remote首内容是引擎自身scheduler事件时长。不同原点不可相减，caller/RPC/排队/调度不能当CPU耗时，根因及候选间接资源影响UNKNOWN。',
        '最小下一步只做既有E02首波normal rerank日志关联补账；不产出新候选、不运行Go/HTTP/服务/压测，关联证据不足即UNKNOWN。'
    ],
    scoring=dict(result=result_current_pin, independent=pin(BASE/'integration/round06-independent.json'),
        independent_recorded_result_sha256=ind['result_sha256'],
        result_pin_matches_independent=result_pin_matches_independent,
        result_pin_caveat='Current result.json bytes differ from the independent report pin. Both hashes retained; current P99 values and raw input hashes verified equal. No claim of exact result-file lineage or cause of change.',
        exact_screen=r['first_pair_exact_screen'], gates=r['directions'][0]['gates'],
        current_control_retained=r['current_control_retained'], candidate_promoted=False,
        B2_A2='NOT_RUN_STOPPED', formal_pairs=0, real_GPU='NOT_RUN'),
    definitions=dict(tail='non-prime business rows with client TTFT >= own-arm linear-interpolated P99; 7 per arm',
        first32='sequence 0..31; no startup deletion',
        gateway_lookup_envelope='lookup_done_elapsed_ns minus lookup_start_elapsed_ns; includes scheduling/waits, not pure cache CPU',
        post_lookup='cache ttft_ns (HIT) or origin first_visible_ttft_ns minus lookup_done_elapsed_ns; same gateway handler origin',
        remote_first='shared-gpu mock_request_stages.first_content_elapsed_ms; scheduler_event_wall; cancelled HIT remains cancelled_or_incomplete',
        units='all displayed durations ms; raw gateway fields ns'),
    round06_arms=arms,
    E02_reference_only=dict(input=pin(e02path), business_n=139, accepted_normal_HIT_n=43,
        groups=groups, normal_HIT_rows=hits,
        limitation='phaseON older observation window; never mixed with round06 scoring or claimed as its stage breakdown. Caller durations include waits; speculative rerank caller measures apply wait, not full speculative RPC lifespan. Do not add caller/work/shared_wait or subtract their sum from client TTFT as CPU/local-filter residual.'),
    timing_boundaries=[
        'Client TTFT uses client measurement clock/origin; gateway elapsed uses handler start; engine first_content uses remote scheduler event origin. No measured request-specific transport/submit offset bridges all three.',
        'Within-gateway lookup-to-first-write/visible differences are valid elapsed intervals. Client-minus-gateway and engine-minus-gateway are not causal cache/CPU residuals.',
        'staged overlap lookupPriority makes successful Do headers insufficient to choose upstream. server.go waits for semantic selection before body reading; a remote positive first_content does not prove gateway had read or flushed it.',
        'normal rerank may speculate before embedding/vector completion; speculative caller is apply wait. New caller/work/shared_wait are nested concepts. No disjoint additive wall-time partition is established.',
        'No CPU profile for these exact tail requests: CPU cause UNKNOWN. Off-observer absence means unmeasured, never zero.'
    ],
    code_evidence=dict(pinned_to=pin(BASE/'member-validation/round06-query-facts/build-intake.json'), files=code,
        interpretation='accepted normal return at semantic.go:1824; admission reject at1579–1589; reuse_enforce returns early at1543–1550 and reuse_verified atsemantic_reuse_shadow.go:731. Query-facts change is only in reuse hard_slots/final fence, not a measured direct normal-tail stage. Indirect contention effect UNKNOWN.'),
    smallest_next_step=dict(count=1, status='PROPOSED_NOT_EXECUTED',
        action='仅离线补账E02首32六个normal HIT的rerank：对照现有caller mode与reranker.log的launch/release批次，核验是否有可证明的请求/RPC关联；没有关联ID或时钟桥则请求级排队/RPC分解保持UNKNOWN，禁止按行序猜配。',
        why='既有首波normal HIT rerank caller 102.8934–320.9968ms，优先级高于继续优化未覆盖本次尾部的reuse hard_slots；尚不构成优化收益证据。',
        input=pin(e02path.parent/'logs/reranker.log'),
        no_new_candidate=True, runtime='NOT_RUN; only sole validation member may run under coordinator authorization'),
    artifacts=dict(measurements=pin(OUT/'round06-negative-tail-measurements.json'),
        measurement_builder=pin(OUT/'analyze_round06_negative.py'), report_builder=pin(Path(__file__))),
    validation=dict(raw_count_and_hash_and_P99_rows=1358, exact_tail_request_joins=14,
        prior_normal_HIT_observations=43, candidate_source_pins_verified=len(code),
        Go='NOT_RUN', HTTP='NOT_RUN', service='NOT_RUN', performance_rerun='NOT_RUN', source_changes=False)
)
target = OUT/'round06-negative-tail-analysis.json'
target.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
assert len(load(target)['conclusions_one_screen']) == 6
print(json.dumps(dict(status='PASS_OFFLINE', report=str(target), tail_joins=14, E02_normal_HIT=43, source_pins=len(code)), ensure_ascii=False))
