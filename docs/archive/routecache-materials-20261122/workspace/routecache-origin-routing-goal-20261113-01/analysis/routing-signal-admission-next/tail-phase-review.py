"""Offline same-ID phase review. Never treat later outcomes as route inputs."""
import ast
import collections
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BATCH = ROOT / 'runs/routing-v12-cap16-screen-02'
OUT = Path(__file__).resolve().parent / 'tail-phase-01'
COORD = ROOT.parent / 'routecache-parallel-20261113/路由06语义超时逐请求复核.json'
EXPECTED = '3dac77811a408756f9b33850e459accf3d437aa3a69052cd20025f6b08cf2988'
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
assert hashlib.sha256(COORD.read_bytes()).hexdigest() == EXPECTED
shared = read(COORD)
timeout_ids = {(r['arm'], r['gateway_request_id']) for r in shared['records']}
assert len(timeout_ids) == 33
tree = ast.parse((ROOT / 'analysis/routing06-results/build_appendix.py').read_text(encoding='utf-8'))
plain = ast.literal_eval(next(n.value for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'plain_startup' for t in n.targets)))

def percentile(v, q):
    v = sorted(v)
    if not v:
        return None
    x = (len(v)-1)*q
    i = int(x)
    return v[i] if i+1 == len(v) else v[i]+(v[i+1]-v[i])*(x-i)

def stats(v):
    good = [x for x in v if isinstance(x, (int, float)) and not isinstance(x, bool)]
    return dict(n=len(v), known=len(good), unknown=len(v)-len(good),
                min=min(good) if good else None, p50=percentile(good, .5),
                p99=percentile(good, .99), max=max(good) if good else None)

OUT.mkdir(exist_ok=False)
rows, accepted_header_before_lookup, perarm = [], [], {}
for arm in sorted(BATCH.glob('[0-9][0-9]-*')):
    if not (arm / 'RESULT.json').exists():
        continue
    audited = read(arm / 'gateway/requests-audited.json')
    ids = {r['gateway_request_id']: r for r in audited}
    assert len(ids) == len(audited)
    threshold = percentile([r['native_ttft_ms'] for r in audited], .99)
    stages = collections.defaultdict(list)
    for r in read(arm / 'gateway/backend-work-audited.json')['records']:
        stages[r['request_id']].append(r)
    logs = {}
    for line in (arm / 'gateway/instance/gateway.log').read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('[startup]') or line in plain:
            continue
        r = json.loads(line)
        if r.get('msg') == 'request' and r.get('request_id') in ids:
            assert r['request_id'] not in logs
            logs[r['request_id']] = r
    assert logs.keys() == ids.keys()
    count = collections.Counter()
    for rid, audit in ids.items():
        log = logs[rid]
        end = log.get('request_execution_lookup_finished_elapsed_ns')
        headers = log.get('semantic_overlap_do_return_elapsed_ns')
        earlier_headers = isinstance(end, (int, float)) and isinstance(headers, (int, float)) and headers < end
        if audit['correct_l3_hit'] and earlier_headers:
            accepted_header_before_lookup.append(dict(arm=arm.name, request_id=rid,
                client_request_id=audit['client_request_id'], native_ttft_ms=audit['native_ttft_ms'],
                headers_ms=headers/1e6, lookup_done_ms=end/1e6,
                semantic_reason=log.get('semantic_reason'), correct_l3_hit=True,
                origin_first_body_ready='UNKNOWN: no qualified gateway O marker',
                later_same_id_mock=stages.get(rid)))
        if audit['native_ttft_ms'] < threshold:
            continue
        timeout = (arm.name, rid) in timeout_ids
        count['tail'] += 1
        count['timeout' if timeout else 'other'] += 1
        decision = log['route_decision_evidence'][0]
        selected = decision['selected_backend']
        fields = {(f['candidate_backend_id'], f['field']): f for f in decision['fields']}
        visible = [s for s in stages[rid] if s['classification'] == 'visible_origin']
        assert len(visible) <= 1
        names = ['effective_inflight', 'gateway_concurrency', 'backend_running', 'queue_depth',
                 'ewma_ttft_ms', 'effective_tpot_ms', 'concurrency_scale']
        count['cohort_'+audit['cohort']] += 1
        count['cache_'+audit['cache_status']] += 1
        count['node_'+str(audit.get('body_origin_node'))] += 1
        if visible:
            count['visible_queue_positive'] += visible[0]['queue_wall_ms'] > 0
        rows.append(dict(arm=arm.name, request_id=rid, native_client_request_id=audit['client_request_id'],
            own_arm_all_request_p99_ms=threshold, timeout_ID_from_shared_review=timeout,
            pre_dispatch=dict(timestamp=decision['decision_timestamp'], selected=selected,
                route_strategy=log.get('route_strategy'), output_class=log['output_class'],
                selected_fields={name: fields.get((selected, name)) for name in names},
                candidate_scores=decision['candidate_scores'], rejected_candidates=decision.get('rejected_candidates')),
            outcome_offline_only=dict(cohort=audit['cohort'], cache_status=audit['cache_status'],
                correct_l3_hit=audit['correct_l3_hit'], native_ttft_ms=audit['native_ttft_ms'],
                origin_node=audit.get('body_origin_node'), semantic_reason=log.get('semantic_reason'),
                semantic_timeout=log.get('semantic_timeout'), semantic_query_ms=log.get('semantic_query_ms'),
                upstream_headers_return_ms=headers/1e6 if isinstance(headers, (int, float)) else None,
                lookup_done_ms=end/1e6 if isinstance(end, (int, float)) else None,
                first_visible_ms=log.get('first_visible_ttft_ms'),
                upstream_work_released_ms=log.get('semantic_overlap_work_released_elapsed_ns', 0)/1e6,
                backend_same_request_stages=stages.get(rid),
                service_curve_reason=log.get('service_curve_tpot_reason')),
            missing=dict(origin_first_content_O='UNKNOWN', origin_observedAt='UNKNOWN',
                remote_capacity='UNKNOWN: local occupancy and sampled remote count are not physical capacity',
                client_R_and_clock_calibration='UNKNOWN')))
    perarm[arm.name] = dict(all_n=len(audited), all_request_p99_ms=threshold, counts=dict(count))

assert len(rows) == 101
assert sum(r['timeout_ID_from_shared_review'] for r in rows) == 33
other = [r for r in rows if not r['timeout_ID_from_shared_review']]
assert len(other) == 68
groups = collections.defaultdict(list)
for r in other:
    o = r['outcome_offline_only']
    groups[(r['arm'], o['cohort'], o['cache_status'], o['origin_node'])].append(r)
group_rows = []
for key, members in groups.items():
    stages = [s for r in members for s in r['outcome_offline_only']['backend_same_request_stages'] if s['classification'] == 'visible_origin']
    group_rows.append(dict(arm=key[0], cohort_offline=key[1], cache_status=key[2], origin_node=key[3],
        n=len(members), native_ttft_ms=stats([r['outcome_offline_only']['native_ttft_ms'] for r in members]),
        same_id_visible_mock_queue_ms=stats([s['queue_wall_ms'] for s in stages]),
        same_id_visible_mock_prefill_ms=stats([s['prefill_wall_ms'] for s in stages]),
        same_id_visible_mock_first_content_elapsed_ms=stats([s['first_content_elapsed_ms'] for s in stages]),
        recorded_predispatch_queue_depth=stats([r['pre_dispatch']['selected_fields']['queue_depth']['value'] for r in members]),
        request_ids=[r['request_id'] for r in members]))
summary = dict(status='READ_ONLY_P0_PHASE_REVIEW_NO_NEW_TEST', n=9949, own_arm_p99_tail=101,
    timeout_shared_review_reused=33, other_tail=68, shared_review_sha256=EXPECTED,
    accepted_L3_with_headers_before_lookup=len(accepted_header_before_lookup), per_arm=perarm,
    limits=['Header arrival is not origin first-content readiness; never subtract full header-to-lookup gap as saved TTFT.',
            'Mock elapsed stages are backend-relative; no calibrated gateway arrival/emission clock.',
            'Tail membership and NEW/REPEAT/HIT/MISS are offline outcomes, not inputs to a candidate.',
            'No synthetic replayed queue/throughput or P99. No frozen source/config/return altered.'])
for name, data in [('SUMMARY.json', summary), ('TAIL-101-SAME-ID.json', rows),
                   ('OTHER-68-GROUPS.json', group_rows), ('CORRECT-HIT-HEADERS-FIRST.json', accepted_header_before_lookup)]:
    (OUT / name).write_text(json.dumps(data, indent=2), encoding='utf-8')
print(json.dumps(dict(tail=101, timeout=33, other=68,
    accepted_HIT_headers_before_lookup=len(accepted_header_before_lookup),
    other_counts=dict(collections.Counter((r['outcome_offline_only']['cache_status']+'|'+str(r['outcome_offline_only']['origin_node'])) for r in other)))))
