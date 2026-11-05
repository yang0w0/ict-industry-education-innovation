"""M16 finite-tier D/O verdict from immutable small audits and exact SHA.

No services, replay or raw-body decompression. inspect_pair consumes explicitly
bound audit/plan references. summarize consumes finite_tier_audit_manifest_v1:
 candidate_id, candidate_fingerprint, fixed_low_boundary='8/5', candidate_count,
 timebox, now_asia_shanghai, pure_load={used_seconds,reserved_seconds},
 cases=[{id,tier,required,rounds:[{status,pair?,reason?,diagnostic_repeat?,
 preregistered_purpose?}]}]. Pair requires case_id/tier/round/rps/scenario/seed/
 seconds/candidate_fingerprint/reuse_authorized and D/O references, each with
 audit={path,sha256}, plan={path,sha256}. Reuse also requires reused=true,
 reuse_reason and reuse_scope_matches=true; the finite canonical plan must
 explicitly authorize it. Unsupported legacy formats require explicit identity
 mapping, never an automatic promotion to a new evidence grade.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
from pathlib import Path

TIERS = {'L1': (64, 60, 1), 'L2': (12, 180, 1), 'L3': (4, 600, 3)}
MIN_SAMPLES = {'L1': 100, 'L2': 100, 'L3': 300}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def exact(value):
    need(type(value) is int or isinstance(value, (str, Decimal)), 'exact number required')
    return Fraction(value)


def small(reference):
    path = Path(reference['path'])
    need(path.is_absolute() and path.is_file() and path.stat().st_size <= 8 * 1048576,
         'absolute immutable small artifact required')
    raw = path.read_bytes()
    need(hashlib.sha256(raw).hexdigest() == reference['sha256'], 'small artifact SHA differs')
    return json.loads(raw, parse_float=Decimal)


def mock_curve(plan):
    argv = plan['mock_argv'][1:]
    result, i = [], 0
    while i < len(argv):
        if argv[i] in ('-addr', '-rng-seed'):
            i += 2
        else:
            result.append(argv[i]); i += 1
    return result


def fingerprint(plan):
    """Exclude registered endpoint/collection identities, retaining all knobs."""
    overrides = json.loads(json.dumps(plan['gateway_overrides'], default=str), parse_float=Decimal)
    overrides.get('server', {}).pop('listen', None)
    for model in overrides.get('models', []):
        for endpoint in model.get('endpoints', []):
            endpoint.pop('url', None)
    l3 = overrides.get('cache', {}).get('l3', {})
    for name in ('embedding', 'reranker'):
        l3.get(name, {}).pop('endpoint', None)
    for name in ('address', 'collection'):
        l3.get('vector_store', {}).pop(name, None)
    value = dict(assets={k: v['sha256'] for k, v in plan['assets'].items()},
                 template=plan['gateway_template']['sha256'], overlay=plan['candidate']['sha256'],
                 overrides=overrides, curve=mock_curve(plan), model=plan['model'],
                 max_tokens=plan['max_tokens'], deadline=plan['request_timeout_seconds'],
                 drain=plan['drain_seconds'], capture={k: v for k, v in plan['capture_limits'].items()
                                                    if k != 'max_events'})
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':'), default=str).encode()).hexdigest()


def arm(reference, name, pair):
    audit, plan = small(reference['audit']), small(reference['plan'])
    need(audit['schema'] == 'extreme_load_independent_audit_v1', 'unsupported audit: explicit reuse mapping required')
    need(audit['arm'] == plan['arm'] == name and audit['run_id'] == plan['run_id'] and
         audit['plan_sha256'] == reference['plan']['sha256'], 'arm/plan mismatch; G cannot substitute for D')
    need(exact(plan.get('rps_rational', plan['rps'])) == exact(pair['rps']) and plan['scenario'] == pair['scenario'] and
         plan['rng_seed'] == pair['seed'] and plan['formal_seconds'] == pair['seconds'], 'paired scope/seed/window differs')
    need(plan['max_tokens'] == 512 and plan['request_timeout_seconds'] == 30 and plan['drain_seconds'] == 30 and
         plan['capture_limits']['timeout_seconds'] == 10, 'output/deadline/transport changed')
    phase = next(p for p in plan['phases'] if p['name'] == 'formal')
    return audit, plan, phase


def inspect_pair(pair):
    tier = pair['tier']
    need(tier in TIERS and pair['seconds'] == TIERS[tier][1] and
         type(pair['reuse_authorized']) is bool, 'explicit tier/window/reuse decision required')
    D, dp, dt = arm(pair['D'], 'D', pair)
    O, op, ot = arm(pair['O'], 'O', pair)
    need([(p['name'], p['count'], p['trace_sha256']) for p in dp['phases']] ==
         [(p['name'], p['count'], p['trace_sha256']) for p in op['phases']], 'source/warm/formal inputs differ')
    need(dt['trace_sha256'] == ot['trace_sha256'] and dt['count'] == ot['count'], 'input/absolute trajectory differs')
    need(all(dp['assets'][k]['sha256'] == op['assets'][k]['sha256'] for k in ('mock_binary', 'loadgen_binary')) and
         mock_curve(dp) == mock_curve(op), 'backend curve or generator differs')
    need(fingerprint(op) == pair['candidate_fingerprint'], 'candidate/optimization policy splice')
    if pair.get('reused', False):
        need(pair['reuse_authorized'] and pair['reuse_reason'] and pair['reuse_scope_matches'] is True,
             'old evidence lacks explicit identity/scope reuse admission')
    result = dict(case_id=pair['case_id'], tier=tier, round=pair['round'], comparison='D/O',
                  rps=pair['rps'], evidence_seconds=pair['seconds'], D_run=D['run_id'], O_run=O['run_id'],
                  D_planned=D['planned'], O_planned=O['planned'],
                  D_failures_or_undispatched=D['all_planned_failure_or_undispatched'],
                  O_failures_or_undispatched=O['all_planned_failure_or_undispatched'],
                  experiment_valid=bool(D['experiment_valid'] and O['experiment_valid']),
                  capacity_pass=bool(D['capacity_pass'] and O['capacity_pass']),
                  D_capacity_pass=D['capacity_pass'], O_capacity_pass=O['capacity_pass'],
                  overload_recovery_pass=None,
                  audit_refs={k: pair[k]['audit'] for k in ('D', 'O')}, metric_state='not_comparable',
                  TTFT_improvement=None, NEW_improvement=None, target_pass=False, valid_performance_failure=False)
    if not (D['experiment_valid'] and O['experiment_valid']):
        return dict(result, reason='original immutable audit invalid; do not invent corrected measurement')
    if D['all_planned_failure_or_undispatched'] or O['all_planned_failure_or_undispatched']:
        return dict(result, reason='failed population; residual-success P99 is not full-pair acceptance')
    d, o = D['phases']['formal'], O['phases']['formal']
    need(d['planned'] == o['planned'] == dt['count'] and d['planned'] > 0 and
         d['preregistered_NEW'] == o['preregistered_NEW'], 'empty or different denominator')
    for report in (d, o):
        need(report['complete_success'] == report['planned'] and report['TTFT_success_ms']['n'] == report['planned'] and
             report['actual_NEW_generation_samples'] == report['preregistered_NEW'] ==
             report['NEW_window_ms_per_Mock_workunit']['n'], 'metric population incomplete')
        for key in ('TTFT_success_ms', 'NEW_window_ms_per_Mock_workunit'):
            n = report[key]['n']
            need(report[key]['p99_rank'] == ((99 * n + 99) // 100 if n else None), 'actual nearest-rank differs')
    Dq, Oq = d['TTFT_success_ms']['p99'], o['TTFT_success_ms']['p99']
    need(Dq is not None and Oq is not None and exact(Dq) > 0, 'TTFT ratio undefined')
    ttft = 1 - exact(Oq) / exact(Dq)
    result.update(TTFT_improvement=str(ttft), D_TTFT_P99_ms=Dq, O_TTFT_P99_ms=Oq,
                  D_NEW_samples=d['preregistered_NEW'], O_NEW_samples=o['preregistered_NEW'])
    if not d['preregistered_NEW']:
        return dict(result, metric_state='NEW_not_applicable', reason='no NEW generation population; never zero or100percent improvement')
    Dn, On = d['NEW_window_ms_per_Mock_workunit']['p99'], o['NEW_window_ms_per_Mock_workunit']['p99']
    need(Dn is not None and On is not None and exact(Dn) > 0, 'NEW ratio undefined')
    new = 1 - exact(On) / exact(Dn)
    sufficient = min(d['planned'], o['planned'], d['preregistered_NEW'], o['preregistered_NEW']) >= MIN_SAMPLES[tier]
    passed = sufficient and ttft >= Fraction(1, 2) and new >= Fraction(3, 10)
    result.update(metric_state='defined' if sufficient else 'insufficient_samples',
                  minimum_samples=MIN_SAMPLES[tier], NEW_improvement=str(new), D_NEW_P99=Dn, O_NEW_P99=On,
                  target_pass=passed, valid_performance_failure=sufficient and not passed,
                  evidence_level={'L1':'60s_short_screen','L2':'180s_retest','L3':'600s_formal_round'}[tier],
                  statistic_scope='original unrounded small-audit nearest-rank values; sampleN retained, no new uncertainty claim')
    if any(len(p.get('segments', [])) > 1 or p.get('profile', 'steady') != 'steady' for p in (dp, op)):
        result.update(metric_state='segment_audit_missing', target_pass=False, valid_performance_failure=False,
                      reason='whole-window P99 cannot replace preregistered segment audits; values are diagnostic only')
    return result


def time_budget(timebox, used_seconds, reserved_seconds, candidate_count, now):
    start, end = [datetime.fromisoformat(timebox[k]) for k in ('received_at_asia_shanghai', 'deadline_asia_shanghai')]
    last = datetime.fromisoformat(timebox['last_new_load_at_asia_shanghai'])
    scenarios_end = datetime.fromisoformat(timebox['no_new_scenarios_after_asia_shanghai'])
    now = datetime.fromisoformat(now)
    need(all(t.tzinfo is not None for t in (start, end, last, scenarios_end, now)), 'explicit timezone required')
    need(end-start == timedelta(hours=240) and end-last == timedelta(hours=12) and
         end-scenarios_end == timedelta(hours=24), 'deadline moved or closing reserve shortened')
    need(now >= start, 'clock precedes frozen start; timing provenance must be resolved')
    used, reserve = exact(used_seconds), exact(reserved_seconds)
    need(used >= 0 and reserve >= 0 and type(candidate_count) is int, 'invalid actual/reserved load ledger')
    return dict(load_budget_pass=used+reserve <= 86400 and 0 <= candidate_count <= 3,
                pure_load_used_seconds=str(used), pure_load_reserved_seconds=str(reserve),
                remaining_seconds=str(Fraction(86400)-used-reserve), new_load_time_open=now<last,
                new_scenario_time_open=now<scenarios_end, hard_deadline_reached=now>=end,
                maximum_three_candidate_base_load_seconds=79200,
                auxiliary_costs='startup/preheat/drain/build/audit also require wall-time and12h budget reviews')


def summarize(manifest):
    need(manifest['schema'] == 'finite_tier_audit_manifest_v1', 'explicit finite-tier manifest required')
    need(exact(manifest['fixed_low_boundary']) == Fraction(8, 5), 'conservative1.6 boundary changed')
    counts, verdicts, cases, seen_audits = Counter(), [], [], set()
    observed = {'TTFT': None, 'NEW': None}
    required_worst = {'TTFT': None, 'NEW': None}
    complete, required_pass, formal_pass, any_measured_failure = True, True, True, False
    for case in manifest['cases']:
        tier = case['tier']; need(tier in TIERS and type(case['required']) is bool, 'case tier/obligation missing')
        counts[tier] += 1; slots = case['rounds']
        ordinary = [s for s in slots if not s.get('diagnostic_repeat', False)]
        repeats = [s for s in slots if s.get('diagnostic_repeat', False)]
        need(len(ordinary) == TIERS[tier][2] and len(repeats) <= (1 if tier=='L2' else 0), 'round/repeat cap exceeded')
        if repeats: need(repeats[0]['preregistered_purpose'], 'purposeful repeat needs prior purpose')
        failed_formal, passed, seeds, nonlow_formal = False, True, set(), 0
        for number, slot in enumerate(slots, 1):
            if slot['status'] != 'closed':
                complete = complete and not case['required']; passed = False
                need(slot['dispatched'] == 0 and set(slot['planned_requests']) == {'D', 'O'} and
                     all(type(n) is int and n >= 0 for n in slot['planned_requests'].values()),
                     'unexecuted arm identities need explicit planned/undispatched counts')
                verdicts.append(dict(case_id=case['id'],tier=tier,round=number,status=slot['status'],
                                     reason=slot['reason'],planned_requests=slot['planned_requests'],
                                     dispatched=0,passed=False)); continue
            need(not (tier=='L3' and failed_formal), 'formal round started after valid performance failure')
            pair = slot['pair']
            need(pair['case_id']==case['id'] and pair['tier']==tier and pair['round']==number and
                 pair['candidate_fingerprint']==manifest['candidate_fingerprint'], 'cross-case/candidate splice')
            if tier=='L3': need(pair['seed'] not in seeds, 'formal seeds are not independent')
            seeds.add(pair['seed'])
            for name in ('D','O'):
                key = pair[name]['audit']['sha256']; need(key not in seen_audits, 'same arm counted as another round'); seen_audits.add(key)
            item = inspect_pair(pair); item['excluded_extreme_low'] = exact(pair['rps']) < Fraction(8,5); verdicts.append(item)
            if not item['experiment_valid'] or item['metric_state'] != 'defined':
                complete = complete and not case['required']; passed = False
            if tier=='L3' and item['valid_performance_failure'] and not item['excluded_extreme_low']: failed_formal = True
            if not item['excluded_extreme_low']:
                if tier == 'L3': nonlow_formal += 1
                if item['metric_state']!='defined': complete = complete and not case['required']
                for metric,key in (('TTFT','TTFT_improvement'),('NEW','NEW_improvement')):
                    if item[key] is not None and (observed[metric] is None or exact(item[key]) < exact(observed[metric][key])):
                        observed[metric] = item
                    if case['required'] and item[key] is not None and (required_worst[metric] is None or
                            exact(item[key]) < exact(required_worst[metric][key])):
                        required_worst[metric] = item
                passed = passed and item['target_pass']; any_measured_failure = any_measured_failure or item['valid_performance_failure']
        if case['required']: required_pass = required_pass and passed
        if tier=='L3': formal_pass = formal_pass and passed and nonlow_formal == 3 and all(s['status']=='closed' for s in ordinary)
        cases.append(dict(id=case['id'],tier=tier,required=case['required'],passed=passed))
    need(len({c['id'] for c in manifest['cases']}) == len(cases), 'duplicate case')
    need(all(counts[t] <= limits[0] for t,limits in TIERS.items()), 'tier case cap exceeded')
    budget = time_budget(manifest['timebox'],manifest['pure_load']['used_seconds'],manifest['pure_load']['reserved_seconds'],manifest['candidate_count'],manifest['now_asia_shanghai'])
    complete = bool(cases) and complete and all(required_worst.values()) and budget['load_budget_pass']
    return dict(schema='finite_tier_worst_verdict_v1',candidate_id=manifest['candidate_id'],
                global_worst=required_worst if complete else None,observed_subset_worst=observed,
                global_scope='exact finite required cases only; not superseded Cartesian or arbitrary-load proof',
                required_comparable_coverage_complete=bool(complete),finite_required_target_pass=bool(complete and required_pass),
                tier3_three_round_formal_pass=bool(counts['L3'] and formal_pass),any_measured_nonlow_failure=any_measured_failure,
                cases=cases,rounds=verdicts,tier_case_counts=dict(counts),time_budget=budget,
                old_3420_status='not_executed_after_plan_revision; never passed',
                observed_subset_warning='Observed subset only;60/180s does not establish600s formal acceptance')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,required=True); parser.add_argument('--manifest-sha256',required=True)
    parser.add_argument('--out',type=Path,required=True); args=parser.parse_args()
    try:
        need(args.out.is_absolute(), 'absolute output required')
        result=summarize(small(dict(path=str(args.manifest),sha256=args.manifest_sha256)))
        result['manifest_sha256']=args.manifest_sha256; code=0 if result['finite_required_target_pass'] else 1
    except (ValueError,KeyError,TypeError,OSError,StopIteration) as exc:
        result=dict(schema='finite_tier_worst_verdict_v1',global_worst=None,finite_required_target_pass=False,
                    error=dict(type=type(exc).__name__,reason=str(exc))); code=2
    with args.out.open('x',encoding='utf-8') as output:
        json.dump(result,output,ensure_ascii=False,indent=2,default=str,allow_nan=False); output.write('\n')
    print(json.dumps({k:result.get(k) for k in ('finite_required_target_pass','tier3_three_round_formal_pass','error')})); return code


if __name__=='__main__':
    raise SystemExit(main())
