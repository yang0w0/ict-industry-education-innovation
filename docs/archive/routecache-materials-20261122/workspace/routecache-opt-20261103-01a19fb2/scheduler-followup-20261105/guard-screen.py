"""One frozen S1-DG22 diagnostic screen; no services, load or source changes.

Conditional T/D means use decision total inflight, not decode exposure. A
redirect is a one-step diagnostic on the original S1 state, not a new path.
"""
import argparse
import collections
import datetime
from decimal import Decimal
import gzip
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
NS = 1_000_000_000
UNIT = 'ms/mock_output_work_unit'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def integer(x):
    return finite(x) and int(x) == x


def band(x, bounds):
    return sum(x >= b for b in bounds)


def parameters(reg):
    model, gate = reg['model'], reg['guard']
    return {'width': model['occupancy_band_width'],
            'fit_min': model['minimum_fit_samples_per_cell'],
            'cal_min': model['minimum_calibration_samples_per_cell'],
            'prompt_bounds': model['prompt_bounds'], 'output_bounds': model['output_bounds'],
            'max_age_ns': int(model['maximum_sample_age_seconds'] * NS),
            'ratio': gate['sole_tradeoff_ms_T_per_ms_D'],
            'support_gate': reg['offline_admission']['minimum_fully_supported_decision_fraction_each_S1_arm'],
            'change_gate': reg['offline_admission']['minimum_error_exceeding_supported_redirects_each_S1_arm']}


def cell(row, node, p):
    """Feature belongs to this historical decision, not its completed request."""
    q, out = row.get('prompt_tokens'), row.get('expected_output')
    inflight = node.get('effective_inflight')
    if (not integer(q) or q < 0 or not integer(out) or out < 0 or
            not integer(inflight) or inflight < 0 or node.get('valid') is not True):
        return None
    projected = int(inflight) + 1
    return (node['id'], band(q, p['prompt_bounds']), band(out, p['output_bounds']),
            (projected - 1) // p['width'])


def actual_candidate(row):
    return next((n for n in row['candidates'] if n['id'] == row.get('base_chosen')), None)


def observation_valid(row):
    o = row.get('observation') or {}
    return (row.get('base_reconstructed') is True and o.get('t_valid') is True and
            o.get('d_valid') is True and o.get('unit') == UNIT and bool(o.get('source')) and
            finite(o.get('t_ms')) and o['t_ms'] > 0 and finite(o.get('d_ms')) and o['d_ms'] > 0 and
            integer(row.get('completion_ns')) and integer(row.get('decision_ns')) and
            row['completion_ns'] >= row['decision_ns'])


def unambiguous_before(row, boundary):
    uncertainty = row.get('completion_uncertainty_ns', 0)
    return integer(row.get('completion_ns')) and row['completion_ns'] + uncertainty < boundary


def fit_model(rows, anchor, p):
    cutoff = anchor + 10 * NS
    cells = collections.defaultdict(list)
    excluded = collections.Counter()
    for r in rows:
        if not observation_valid(r):
            excluded['invalid_observation_or_base'] += 1
            continue
        if not unambiguous_before(r, cutoff):
            excluded['not_confirmed_completed_before_10s'] += 1
            continue
        n = actual_candidate(r)
        k = cell(r, n, p) if n else None
        if k is None:
            excluded['missing_actual_candidate_cell'] += 1
            continue
        cells[k].append(r)
    result = {}
    for key, a in cells.items():
        result[key] = {'fit_n': len(a), 'T': sum(r['observation']['t_ms'] for r in a)/len(a),
                       'D': sum(r['observation']['d_ms'] for r in a)/len(a),
                       'fit_oldest_ns': min(r['completion_ns'] for r in a),
                       'fit_latest_ns': max(r['completion_ns'] for r in a),
                       'fit_request_ids': [r['request_id'] for r in a]}
    return result, dict(excluded)


def nearest_rank(a, quantile=.95):
    return sorted(a)[math.ceil(quantile*len(a))-1]


def calibrate(rows, anchor, model, p):
    start, cutoff = anchor + 10*NS, anchor + 20*NS
    residuals = collections.defaultdict(list)
    excluded = collections.Counter()
    for r in rows:
        at = r.get('decision_ns')
        if not integer(at) or at - r.get('decision_uncertainty_ns', 0) < start or at + r.get('decision_uncertainty_ns', 0) >= cutoff:
            excluded['outside_unambiguous_10_to_20s_decisions'] += 1
            continue
        if not observation_valid(r) or not unambiguous_before(r, cutoff):
            excluded['not_confirmed_valid_completion_before_20s'] += 1
            continue
        n = actual_candidate(r)
        key = cell(r, n, p) if n else None
        m = model.get(key)
        if m is None or m['fit_n'] < p['fit_min']:
            excluded['unsupported_frozen_fit_cell'] += 1
            continue
        if at - m['fit_oldest_ns'] > p['max_age_ns']:
            excluded['fit_sample_age_exceeded'] += 1
            continue
        o = r['observation']
        residuals[key].append({'request_id': r['request_id'], 'at_ns': r['completion_ns'],
                               'T_error': abs(o['t_ms']-m['T']), 'D_error': abs(o['d_ms']-m['D'])})
    for key, a in residuals.items():
        model[key].update(cal_n=len(a), E_T=nearest_rank([v['T_error'] for v in a]),
                          E_D=nearest_rank([v['D_error'] for v in a]),
                          cal_oldest_ns=min(v['at_ns'] for v in a),
                          cal_latest_ns=max(v['at_ns'] for v in a),
                          cal_request_ids=[v['request_id'] for v in a])
    return dict(excluded)


def prediction(row, n, model, p):
    key = cell(row, n, p)
    e = {'id': n['id'], 'cell': list(key) if key else None, 'supported': False}
    m = model.get(key)
    if m is None:
        e['reason'] = 'missing_node_total_occupancy_length_fit_cell'
        return e
    e.update({k: v for k, v in m.items() if not k.endswith('_request_ids')})
    if m['fit_n'] < p['fit_min']:
        e['reason'] = 'fit_samples_below_registered_minimum'
    elif m.get('cal_n', 0) < p['cal_min']:
        e['reason'] = 'same_node_same_cell_calibration_below_registered_minimum'
    elif row['decision_ns'] - min(m['fit_oldest_ns'], m['cal_oldest_ns']) > p['max_age_ns']:
        e['reason'] = 'registered_maximum_sample_age_exceeded'
    elif max(m['fit_latest_ns'], m['cal_latest_ns']) >= row['decision_ns']:
        e['reason'] = 'future_or_simultaneous_observation_not_visible'
    else:
        e.update(supported=True, reason='supported_local_total_occupancy_cell')
    return e


def guard(row, model, p):
    out = {'request_id': row['request_id'], 'decision_ns': row.get('decision_ns'),
           'decision_start_ns': row.get('decision_start_ns'),
           'decision_uncertainty_ns': row.get('decision_uncertainty_ns', 0),
           'original': row.get('base_chosen'), 'chosen': row.get('base_chosen'),
           'fully_supported': False, 'changed': False, 'predictions': []}
    nodes = row['candidates']
    if not row.get('base_reconstructed'):
        out['reason'] = 'actual_S1_choice_not_reconstructed'
        return out
    if len(nodes) != 2 or len({n.get('id') for n in nodes}) != 2 or actual_candidate(row) is None:
        out['reason'] = 'not_exactly_two_known_eligible_candidates'
        return out
    out['predictions'] = [prediction(row, n, model, p) for n in nodes]
    if not all(n['supported'] for n in out['predictions']):
        out['reason'] = 'both_node_T_D_and_calibration_not_supported'
        return out
    out['fully_supported'] = True
    original = next(n for n in out['predictions'] if n['id'] == row['base_chosen'])
    alternative = next(n for n in out['predictions'] if n['id'] != row['base_chosen'])
    # Decimal operations preserve the registered strict/closed boundaries
    # without introducing an unregistered floating-point tolerance.
    dec = lambda x: Decimal(str(x))
    gap = dec(original['D'])-dec(alternative['D'])
    error = dec(original['E_D'])+dec(alternative['E_D'])
    saving = gap-error
    loss = max(Decimal(0), dec(alternative['T'])-dec(original['T'])+dec(original['E_T'])+dec(alternative['E_T']))
    allowance = dec(p['ratio'])*saving
    out.update(D_gap=float(gap), D_error_sum=float(error), lower_decode_saving=float(saving),
               upper_first_body_loss=float(loss), allowed_first_body_loss=float(allowance))
    if gap <= 0:
        out['reason'] = 'original_not_predicted_decode_slower'
    elif gap <= error:
        out['reason'] = 'decode_difference_within_calibrated_error'
    elif loss > allowance:
        out['reason'] = 'conservative_first_body_loss_exceeds_frozen_tradeoff'
    else:
        out.update(chosen=alternative['id'], changed=True, reason='one_supported_error_exceeding_redirect')
    return out


def concentration(rows, choice_key, anchor):
    """Descriptive completion-clock order; ambiguous intervals stay disclosed."""
    usable = [r for r in rows if r.get(choice_key) and integer(r.get('decision_ns'))]
    usable.sort(key=lambda r: (r['decision_ns'], r['request_id']))
    switches, longest, current, previous = 0, 0, 0, None
    node_longest = collections.Counter()
    ambiguous, same_clock, overlap = [], 0, 0
    windows = {100_000_000: collections.defaultdict(collections.Counter), NS: collections.defaultdict(collections.Counter)}
    for i, row in enumerate(usable):
        chosen = row[choice_key]
        if previous is not None and previous != chosen:
            switches += 1
        current = current+1 if chosen == previous else 1
        longest = max(longest, current)
        node_longest[chosen] = max(node_longest[chosen], current)
        previous = chosen
        for width, counts in windows.items():
            counts[(row['decision_ns']-anchor)//width][chosen] += 1
        if i:
            before = usable[i-1]
            equal = row['decision_ns'] == before['decision_ns']
            error_overlap = row['decision_ns']-row.get('decision_uncertainty_ns', 0) <= before['decision_ns']+before.get('decision_uncertainty_ns', 0)
            selection_overlap = integer(row.get('decision_start_ns')) and row['decision_start_ns'] <= before['decision_ns']
            same_clock += int(equal)
            overlap += int(selection_overlap)
            if equal or error_overlap or selection_overlap:
                ambiguous.append({'before': before['request_id'], 'after': row['request_id'],
                                  'same_clock': equal, 'precision_overlap': error_overlap,
                                  'selection_interval_overlap': bool(selection_overlap)})
    window_rows = []
    for width, counts in windows.items():
        for bucket, c in sorted(counts.items()):
            total = sum(c.values())
            window_rows.append({'window_ms': width//1_000_000, 'bucket': bucket,
                                'requests': total, 'node_counts': dict(c), 'maximum_share': max(c.values())/total})
    return {'requests': len(usable), 'missing_choice_or_clock': len(rows)-len(usable),
            'switches': switches, 'longest_run_in_completion_clock_order': longest,
            'node_longest_runs_in_completion_clock_order': dict(node_longest),
            'same_clock_adjacent_pairs': same_clock, 'selection_overlapping_adjacent_pairs': overlap,
            'ambiguous_adjacent_pairs': ambiguous,
            'ordering_limit': 'descriptive timestamp/request_id order; no global Pick sequence; overlapping/tied order is UNKNOWN',
            'windows': window_rows}


def screen_arm(arm, rows, anchor, p):
    model, fit_exclusions = fit_model(rows, anchor, p)
    cal_exclusions = calibrate(rows, anchor, model, p)
    evaluation, pre20, boundary = [], [], []
    for row in rows:
        at, uncertainty = row.get('decision_ns'), row.get('decision_uncertainty_ns', 0)
        if not integer(at):
            boundary.append(row)
        elif at-uncertainty >= anchor+20*NS:
            evaluation.append(row)
        elif at+uncertainty < anchor+20*NS:
            pre20.append(row)
        else:
            boundary.append(row)
    decisions = [guard(row, model, p) for row in evaluation]
    # Boundary-uncertain records remain in the >=20s denominator as unknown,
    # rather than shrinking the denominator by discarding difficult records.
    for row in boundary:
        decisions.append({'request_id': row['request_id'], 'decision_ns': row.get('decision_ns'),
                          'decision_start_ns': row.get('decision_start_ns'),
                          'original': row.get('base_chosen'), 'chosen': row.get('base_chosen'),
                          'fully_supported': False, 'changed': False,
                          'reason': 'evaluation_boundary_or_clock_UNKNOWN', 'predictions': []})
    decisions.sort(key=lambda d: (d['decision_ns'] if integer(d['decision_ns']) else -1, d['request_id']))
    counts = collections.Counter(d['reason'] for d in decisions)
    supported = sum(d['fully_supported'] for d in decisions)
    redirects = [d for d in decisions if d['changed']]
    direction = collections.Counter((d['original'], d['chosen']) for d in redirects)
    support_rate = supported/len(decisions) if decisions else 0
    gate = support_rate >= p['support_gate'] and len(redirects) >= p['change_gate']
    original = concentration(decisions, 'original', anchor)
    altered = concentration(decisions, 'chosen', anchor)
    by_id = {d['request_id']: d for d in decisions}
    full_choices = []
    for row in rows:
        full_choices.append(by_id.get(row['request_id']) or {
            'request_id': row['request_id'], 'decision_ns': row.get('decision_ns'),
            'decision_start_ns': row.get('decision_start_ns'),
            'decision_uncertainty_ns': row.get('decision_uncertainty_ns',0),
            'original': row.get('base_chosen'), 'chosen':row.get('base_chosen')})
    result = {'arm': arm, 'full_native_requests': len(rows), 'first20_decisions': len(pre20),
              'evaluation_requests_including_unknown': len(decisions), 'boundary_or_clock_unknown': len(boundary),
              'fit_completed_requests': sum(m['fit_n'] for m in model.values()),
              'calibration_requests_with_supported_fit': sum(m.get('cal_n', 0) for m in model.values()),
              'calibration_window_10_to20_decisions':sum(integer(r.get('decision_ns')) and anchor+10*NS <= r['decision_ns'] < anchor+20*NS for r in rows),
              'calibration_window_valid_confirmed_completions_before20':sum(integer(r.get('decision_ns')) and anchor+10*NS <= r['decision_ns'] < anchor+20*NS and observation_valid(r) and unambiguous_before(r,anchor+20*NS) for r in rows),
              'fit_exclusions': fit_exclusions, 'calibration_exclusions': cal_exclusions,
              'fully_supported': supported, 'fully_supported_fraction': support_rate,
              'reason_counts': dict(counts), 'redirects': len(redirects),
              'redirect_directions': [{'from': a, 'to': b, 'requests': n} for (a,b),n in sorted(direction.items())],
              'admission_signal_gate_pass': gate, 'support_gate_pass': support_rate >= p['support_gate'],
              'opportunity_gate_pass': len(redirects) >= p['change_gate'],
              'examples': redirects[:10], 'original_concentration': original,
              'guard_frozen_state_concentration': altered,
              'full_native_original_concentration':concentration(full_choices,'original',anchor),
              'full_native_guard_frozen_state_concentration':concentration(full_choices,'chosen',anchor),
              'trajectory_limit': 'single-step guard on original S1 snapshots, no altered feedback; no client performance inference'}
    cells = [{'arm': arm, 'cell': list(key), **m} for key, m in sorted(model.items())]
    for d in decisions:
        d['arm'] = arm
    return result, decisions, cells


def normalize_reconstruction(data):
    # The producer contract is checked rather than deriving actual S1 choice
    # from the minimum historical score or drawing another random number.
    arms=[]
    for arm in data['arms']:
        if not integer(arm.get('first_decision_ns')) or arm['first_decision_ns']<=0:
            raise ValueError('missing actual first-decision clock; do not guess anchor')
        rows=[]
        for r in arm['records']:
            if not integer(r.get('decision_precision_ns')) or r['decision_precision_ns']<0:
                raise ValueError('missing/noninteger/negative decision precision')
            rows.append({'request_id':r['request_id'], 'decision_ns':r['decision_completed_unix_ns'],
                         'decision_start_ns':r.get('decision_started_unix_ns'),
                         'decision_uncertainty_ns':r.get('decision_precision_ns',0),
                         'completion_uncertainty_ns':r.get('decision_precision_ns',0),
                         'completion_ns':r.get('completion_unix_ns'),
                         'base_chosen':r.get('screening_baseline_choice'),
                         'base_reconstructed':r.get('known_observed_choice') is True and r.get('chosen_in_probability_support') is True,
                         'prompt_tokens':r.get('prompt_tokens'),'expected_output':r.get('expected_output'),
                         'candidates':[{'id':node,'effective_inflight':c.get('effective_inflight'),'active_decode':c.get('active_decode'),'valid':integer(c.get('effective_inflight')) and c['effective_inflight']>=0} for node,c in r.get('candidates',{}).items()],
                         'observation':r.get('observation') or {}})
        arms.append({'arm':arm['arm'],'first_decision_ns':arm['first_decision_ns'],'rows':rows})
    return arms


def save_json(path, data):
    if Path(path).exists():
        raise FileExistsError(f'retain existing evidence: {path}')
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n', 'utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['freeze','screen'])
    args = parser.parse_args()
    files = [HERE/'guard-screen.py', HERE/'test-guard-screen.py', HERE/'preregistration.json', HERE/'reconstruction.json']
    if args.action == 'freeze':
        save_json(HERE/'guard-source-freeze.json', {'schema': 'S1_DG22_offline_source_freeze_v1',
                  'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  'files': {p.name: sha(p) for p in files}, 'new_load_charge_seconds': 0})
        print('guard sources, registration and reconstruction sealed; no screen run')
        return
    frozen = json.loads((HERE/'guard-source-freeze.json').read_text('utf-8'))
    for path in files:
        if sha(path) != frozen['files'][path.name]:
            raise ValueError(f'source seal mismatch: {path.name}')
    reg = json.loads((HERE/'preregistration.json').read_text('utf-8'))
    p = parameters(reg)
    data = json.loads((HERE/'reconstruction.json').read_text('utf-8'))
    arms = normalize_reconstruction(data)
    results, decisions, cells = [], [], []
    for arm in arms:
        if arm['arm'] not in reg['offline_admission']['both_arms_required']:
            continue
        result, ds, cs = screen_arm(arm['arm'], arm['rows'], arm['first_decision_ns'], p)
        results.append(result); decisions.extend(ds); cells.extend(cs)
    if {a['arm'] for a in results} != set(reg['offline_admission']['both_arms_required']):
        raise ValueError('both registered S1 arms must be retained')
    eligible = all(r['admission_signal_gate_pass'] for r in results)
    summary = {'schema':'S1_DG22_frozen_trajectory_screen_v1', 'candidate':reg['candidate'],
               'source_freeze_sha256':sha(HERE/'guard-source-freeze.json'), 'parameters':p,
               'arms':results, 'signal_gate_pass':eligible,
               'disposition': 'signal_supported_but_online_adapter_not_validated' if eligible else 'CLOSE_OFFLINE_KEEP_B24',
               'native_metrics':'UNKNOWN; no native arms activated', 'new_load_charge_seconds':0,
               'already_viewed_data':'diagnostic only; not independent holdout',
               'unselected_outcomes':'UNKNOWN; redirects are not measured TTFT/TPOT benefits'}
    save_json(HERE/'guard-screen.json',summary)
    output = HERE/'guard-decisions.jsonl.gz'
    if output.exists(): raise FileExistsError(output)
    with gzip.open(output,'wt',encoding='utf-8') as f:
        for d in decisions: f.write(json.dumps(d,ensure_ascii=False,allow_nan=False)+'\n')
    save_json(HERE/'guard-cells.json',{'schema':'S1_DG22_fit_calibration_cell_evidence_v1','cells':cells})
    print(json.dumps({'arms':[{'arm':r['arm'],'supported':r['fully_supported'],'evaluation':r['evaluation_requests_including_unknown'],'redirects':r['redirects']} for r in results], 'signal_gate_pass':eligible}))


if __name__ == '__main__':
    main()
