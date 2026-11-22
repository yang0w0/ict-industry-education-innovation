"""Recompute target gap and same-ID slow NEW evidence from closed native arms."""
import collections
import csv
import hashlib
import json
from pathlib import Path

from recompute import stats, lines

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / 'runs/combination-target-01'
OUT = ROOT / 'analysis/slow-new-gap'
OUT.mkdir(exist_ok=True)
sources = {}
baseline = []
for arm in ('05-B','08-B'):
    path = BATCH/arm/'baseline/aiperf/profile_export.jsonl'
    sources[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    for event in lines(path):
        metric = event['metrics']['time_to_first_token']
        assert metric['unit']=='ms'
        baseline.append(metric['value'])
assert len(baseline)==1940
BASELINE_P99 = stats(baseline)['p99']
TARGET = .60*BASELINE_P99
assert abs(TARGET-258.3390486)<1e-8
arms = ['06-R1', '07-R1']
with (BATCH/'recomputed/requests.csv').open(encoding='utf-8-sig', newline='') as f:
    rows = [r for r in csv.DictReader(f) if r['arm'] in arms]
assert len(rows) == 3376
assert len({(r['arm'], r['gateway_id']) for r in rows}) == len(rows)
over = [r for r in rows if float(r['native_ttft_ms']) > TARGET]
assert len(over) == 741
slow = [r for r in rows if r['cohort']=='NEW' and r['node'].endswith(('-3','-4'))
        and r['dispatch_to_first_body_ms'] and float(r['dispatch_to_first_body_ms']) > TARGET]
assert len(slow) == 570
sources[str((BATCH/'recomputed/requests.csv').relative_to(ROOT))] = hashlib.sha256((BATCH/'recomputed/requests.csv').read_bytes()).hexdigest()
details = []; summary = {}; repeat_misses = []
def load(path):
    data = path.read_bytes()
    sources[str(path.relative_to(ROOT))] = hashlib.sha256(data).hexdigest()
    return json.loads(data.decode('utf-8-sig'))
for arm in arms:
    folder = BATCH/arm/'gateway'
    subset = [r for r in slow if r['arm']==arm]
    wanted = {r['gateway_id'] for r in over if r['arm']==arm}
    stages = collections.defaultdict(list)
    for m in load(folder/'backend-work-audited.json')['records']:
        if m['request_id'] in wanted:
            stages[m['request_id']].append(m)
    gw = {}
    log = folder/'instance/gateway.log'
    sources[str(log.relative_to(ROOT))] = hashlib.sha256(log.read_bytes()).hexdigest()
    for line in log.open(encoding='utf-8-sig'):
        try:
            g = json.loads(line)
        except json.JSONDecodeError:
            continue
        rid = g.get('request_id')
        if rid in wanted:
            assert rid not in gw, f'duplicate gateway log {rid}'
            gw[rid] = g
    assert set(gw) == wanted
    config = load(folder/'instance/config.json')['cache']['l3']
    for r in over:
        if r['arm']!=arm or r['cohort']!='REPEAT' or r['cache']!='MISS' or not r['node'].endswith(('-3','-4')):
            continue
        g = gw[r['gateway_id']]
        matches=stages[r['gateway_id']]
        assert len(matches)==1 and matches[0]['status']=='completed'
        m=matches[0]
        fast=[n for n in g.get('decode_guard_decision',{}).get('nodes',[]) if n['instance_id'].endswith(('-1','-2'))]
        repeat_misses.append(dict(arm=arm,gateway_id=r['gateway_id'],
            mock_queue_ms=m.get('queue_wall_ms'),mock_prefill_ms=m.get('prefill_wall_ms'),
            mock_first_content_ms=m.get('first_content_elapsed_ms'),
            fast_eligible_observed=len(fast),fast_max_projected_inflight=max((n['projected_inflight'] for n in fast),default=None),
            final_reason=g.get('semantic_reason'),lookup_joined=g.get('request_execution_lookup_joined'),
            lookup_abandoned=g.get('request_execution_lookup_abandoned'),
            discarded_hit=g.get('request_execution_discarded_lookup_hit'),
            exact_cache_stored=g.get('cache_stored'),
            candidate_trace_present=any(k in g for k in ('semantic_stage1_candidate_count','semantic_candidate_count','semantic_score','semantic_margin','l3_trace')),
            answer_guard=config.get('answer_guard'),reuse_shadow=config.get('reuse_shadow')))
    for r in subset:
        rid = r['gateway_id']; g = gw[rid]
        stage = stages[rid]
        assert len(stage)==1, (rid, len(stage))
        m = stage[0]
        assert m['status']=='completed' and m['backend_id'].endswith(r['node'][-2:])
        guard = g.get('decode_guard_decision', {})
        fast = [n for n in guard.get('nodes',[]) if n['instance_id'].endswith(('-1','-2'))]
        # Decode-guard node set is post-S1 hard filter; it does not retain S1 score fields.
        lookup = g.get('request_execution_lookup_finished_elapsed_ns')
        returned = g.get('semantic_overlap_do_return_elapsed_ns')
        dispatch = g.get('gateway_dispatch_started_elapsed_ms')
        d = dict(arm=arm, gateway_id=rid, client_id=r['client_id'], node=r['node'],
            native_ttft_ms=float(r['native_ttft_ms']),
            dispatch_to_body_ms=float(r['dispatch_to_first_body_ms']),
            dispatch_elapsed_ms=dispatch,
            lookup_finished_ms=None if lookup is None else lookup/1e6,
            do_return_ms=None if returned is None else returned/1e6,
            lookup_finished_before_headers=None if lookup is None or returned is None else lookup<=returned,
            fast_eligible_observed=len(fast),
            fast_min_projected_inflight=min((n['projected_inflight'] for n in fast), default=None),
            fast_max_projected_inflight=max((n['projected_inflight'] for n in fast), default=None),
            guard_phase=guard.get('phase'), guard_reason=guard.get('reason'),
            route_strategy=g.get('route_strategy'),
            full_cost_evidence_present=bool(g.get('route_decision_evidence')),
            mock_queue_ms=m.get('queue_wall_ms'), mock_prefill_ms=m.get('prefill_wall_ms'),
            mock_first_content_ms=m.get('first_content_elapsed_ms'),
            mock_decode_to_first_content_ms=None if m.get('first_content_elapsed_ms') is None or m.get('decode_start_elapsed_ms') is None else m['first_content_elapsed_ms']-m['decode_start_elapsed_ms'],
            dispatch_body_minus_mock_first_content_ms=None if m.get('first_content_elapsed_ms') is None else float(r['dispatch_to_first_body_ms'])-m['first_content_elapsed_ms'])
        details.append(d)
    sub = [d for d in details if d['arm']==arm]
    summary[arm] = dict(n=len(sub), all_gateway_rows=sum(r['arm']==arm for r in rows),
        fast_eligible_counts=dict(collections.Counter(d['fast_eligible_observed'] for d in sub)),
        fast_min_projected_below_knee=sum(d['fast_min_projected_inflight'] is not None and d['fast_min_projected_inflight']<=16 for d in sub),
        fast_projected_max=max(d['fast_max_projected_inflight'] or 0 for d in sub),
        full_cost_evidence=sum(d['full_cost_evidence_present'] for d in sub),
        lookup_before_headers=sum(d['lookup_finished_before_headers'] is True for d in sub),
        lookup_after_headers=sum(d['lookup_finished_before_headers'] is False for d in sub),
        missing_lookup_or_header=sum(d['lookup_finished_before_headers'] is None for d in sub),
        mock_queue_positive=sum(d['mock_queue_ms']>0 for d in sub),
        mock_prefill_already_over=sum(d['mock_prefill_ms']>TARGET for d in sub),
        mock_first_content_already_over=sum(d['mock_first_content_ms']>TARGET for d in sub),
        metrics={key:stats([d[key] for d in sub if d[key] is not None]) for key in (
            'native_ttft_ms','dispatch_to_body_ms','lookup_finished_ms','do_return_ms',
            'mock_queue_ms','mock_prefill_ms','mock_first_content_ms',
            'mock_decode_to_first_content_ms','dispatch_body_minus_mock_first_content_ms')},
        guard_reasons=dict(collections.Counter(d['guard_reason'] for d in sub)))
with (OUT/'requests.csv').open('w', encoding='utf-8', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(details[0])); w.writeheader(); w.writerows(details)
result = dict(status='CLOSED_NATIVE_SAME_ID_RECOMPUTED', source_batch=str(BATCH),
    baseline_n=len(baseline),baseline_p99_ms=BASELINE_P99,
    target_ms=TARGET, n=len(rows), over_target=len(over), over_pct=len(over)/len(rows)*100,
    slow_new_dispatch_over=len(slow), slow_new_pct=len(slow)/len(rows)*100,
    remaining_other_over=len(over)-len(slow),
    visible_slow_origin_over=len(slow)+len(repeat_misses),
    visible_slow_fraction_of_all_over=(len(slow)+len(repeat_misses))/len(over),
    slow_repeat_miss_evidence=dict(n=len(repeat_misses),final_reasons=dict(collections.Counter(d['final_reason'] for d in repeat_misses)),
        lookup_joined=sum(d['lookup_joined'] is True for d in repeat_misses),
        lookup_abandoned=sum(d['lookup_abandoned'] is True for d in repeat_misses),
        discarded_hit=sum(d['discarded_hit'] is True for d in repeat_misses),
        exact_cache_stored=sum(d['exact_cache_stored'] is True for d in repeat_misses),
        candidate_trace_present=sum(d['candidate_trace_present'] for d in repeat_misses),
        mock_queue_positive=sum(d['mock_queue_ms']>0 for d in repeat_misses),
        mock_prefill_already_over=sum(d['mock_prefill_ms']>TARGET for d in repeat_misses),
        fast_eligible_counts=dict(collections.Counter(d['fast_eligible_observed'] for d in repeat_misses)),
        fast_projected_max=max(d['fast_max_projected_inflight'] or 0 for d in repeat_misses),
        config_per_arm={a:dict(answer_guard=next(d['answer_guard'] for d in repeat_misses if d['arm']==a),reuse_shadow=next(d['reuse_shadow'] for d in repeat_misses if d['arm']==a)) for a in arms},
        safe_recoverable_hits=None,
        limitation='cache_stored is exact M11 response completion, not successful asynchronous semantic Put; no historical candidate/score/margin proof; cannot assign v7/v9 guard rejection causes to this old source.'),
    linear_p99_index=.99*(len(rows)-1),
    target_gap=dict(over_at_most_33='Sufficient for P99 <= target; 34 is interpolation-boundary dependent',
        over_at_least_35='Necessarily fails target', minimum_total_over_requests_to_change=707,
        conservative_total_to_change=708, minimum_slow_NEW_to_change_if_all_other_over_eliminated=536,
        minimum_visible_slow_origin_to_change_if_all_other_over_eliminated=697,
        slow_NEW_only_insufficient='Even fixing all 570 leaves171 other over-target requests',
        all_slow_origin_effect='731 observed slow origins exceed target; rerouting them would change queueing/throughput, so benefit is NOT proven by these counts'),
    arms=summary, limitations=[
        'LEAN logs omit full weighted costs/queue signal timestamps/TTFT sample identity; no historical score reconstruction.',
        'Hard-filter eligibility and projected gateway inflight are predecision proxies, not remote free capacity. Canceled work can still run.',
        'Mock queue/prefill/content spans are same-ID outcomes only, never online decision features.',
        'Difference of two same-ID durations lumps transport, buffering, gateway delivery and stage-origin offset; it is not pure gateway holding.',
        'lookup before response headers rules out post-header lookup wait for that request; no claim all other gateway time is zero.',
        'Counts are necessary observed-sample gap statements, not a counterfactual throughput or rerouting guarantee.'],
    sources_sha256=sources)
(OUT/'summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
with (OUT/'slow-repeat-miss.csv').open('w',encoding='utf-8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(repeat_misses[0]));w.writeheader();w.writerows(repeat_misses)
print(json.dumps({k:v for k,v in result.items() if k not in ('arms','sources_sha256')},ensure_ascii=False))
for arm, s in summary.items():
    print(arm, json.dumps({k:v for k,v in s.items() if k!='metrics'},ensure_ascii=False))
    print(json.dumps(s['metrics'],ensure_ascii=False))
