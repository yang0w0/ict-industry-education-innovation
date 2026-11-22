"""Pure synthetic-control arithmetic and categories; not a finalized native adapter."""
import math
from fractions import Fraction


def finite(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def wire_fields(events, request_start_ms, clock_id, output_units=None, native=None, terminal=None):
    """Already parsed events only. Header/role times cannot stand in for content."""
    native = native or {}
    sse = [e for e in events if e.get('kind') == 'sse']
    role = [e for e in sse if 'role' in e.get('delta', {})]
    body = [e for e in sse if isinstance(e.get('delta', {}).get('content'), str)
            and len(e['delta']['content']) > 0]
    first, last = (body[0] if body else None), (body[-1] if body else None)
    missing = []
    elapsed = None
    if first is None:
        missing.append('NO_NONEMPTY_CONTENT_OBSERVED')
    elif first.get('clock_id') != clock_id:
        missing.append('REQUEST_CONTENT_CLOCK_DOMAIN_MISMATCH')
    elif not finite(request_start_ms) or not finite(first.get('time_ms')) or first['time_ms'] < request_start_ms:
        missing.append('INVALID_REQUEST_CONTENT_CLOCK')
    else:
        elapsed = first['time_ms'] - request_start_ms
    span = None
    if first and last and first.get('clock_id') == last.get('clock_id') and finite(first.get('time_ms')) and finite(last.get('time_ms')):
        if last['time_ms'] >= first['time_ms']:
            span = last['time_ms'] - first['time_ms']
    return {'first_event': sse[0] if sse else None, 'first_role_event': role[0] if role else None,
        'first_nonempty_content': first, 'last_content': last,
        'output_units_as_reported': output_units, 'content_frame_count': len(body),
        'first_content_elapsed_ms': elapsed, 'first_content_missing_reasons': missing,
        'wire_content_span_ms': span,
        'receive_content_event_gap_mean_ms': span / (len(body) - 1) if span is not None and len(body) > 1 else None,
        'native_TTFT_as_supplied': native.get('ttft'), 'native_ITL_as_supplied': native.get('itl'),
        'native_decode_duration_as_supplied': native.get('decode_duration'),
        'formal_TPOT_normalized': None, 'TPOT_mapping_status': 'FINAL_NATIVE_SCHEMA_ADAPTER_UNBOUND',
        'terminal_as_reported': terminal,
        'whitespace_policy': 'Prototype uses literal nonempty string; whitespace-only flags require explicit final adapter contract handling.',
        'whitespace_only_content_frames': sum(not e['delta']['content'].strip() for e in body)}


def actual_do_class(record):
    calls = record.get('actual_do_events')
    if calls is None:
        return 'UNKNOWN'
    if not calls:
        return 'NONE_VERIFIED' if record.get('do_observation_complete') is True else 'UNKNOWN'
    final_id = record.get('final_actual_do_id')
    final = [e for e in calls if e.get('do_id') == final_id] if final_id else calls if len(calls) == 1 else []
    if len(final) != 1:
        return 'MULTIPLE_OR_FINAL_DO_UNRESOLVED'
    return {'mock-a': 'FAST_ACTUAL_DO', 'mock-b': 'SLOW_ACTUAL_DO'}.get(final[0].get('node'), 'UNKNOWN_NODE')


def cross_categories(records, measured_direct_p99):
    threshold = .6 * measured_direct_p99 if finite(measured_direct_p99) and measured_direct_p99 > 0 else None
    cells = {}
    fast_queue, fast_batch, fast_unknown = 0, 0, 0
    ordered = []
    for record in records:
        do = actual_do_class(record)
        cohort = record.get('cohort') if record.get('cohort') in ['NEW', 'REPEAT'] else 'UNKNOWN'
        delivery = record.get('delivery_source') if record.get('delivery_source') in ['origin', 'replay', 'mixed'] else 'UNKNOWN'
        key = '|'.join([cohort, delivery, do])
        c = cells.setdefault(key, {'all': 0, 'over_line': 0, 'within_or_equal': 0, 'TTFT_missing_or_line_unknown': 0})
        c['all'] += 1
        ttft = record.get('first_content_TTFT_ms')
        if threshold is None or not finite(ttft):
            c['TTFT_missing_or_line_unknown'] += 1
        else:
            c['over_line' if ttft > threshold else 'within_or_equal'] += 1
            ordered.append((ttft, record.get('request_id'), delivery))
        if do == 'FAST_ACTUAL_DO':
            observations = record.get('fast_node_congestion') or {}
            queue, batch = observations.get('queue_delay_ms'), observations.get('batch_multiplier')
            fast_queue += finite(queue) and queue > 0
            fast_batch += finite(batch) and batch > 1
            fast_unknown += not finite(queue) or not finite(batch)
    rank = None
    if records and len(ordered) == len(records) and threshold is not None:
        ordered.sort(key=lambda r: r[0])
        position = (len(ordered) - 1) * .99
        lo, hi = math.floor(position), math.ceil(position)
        q = ordered[lo][0] + (position - lo) * (ordered[hi][0] - ordered[lo][0])
        rank = {'population': len(ordered), 'zero_based_position': position, 'lo': lo, 'hi': hi,
            'linear_P99_ms': q, 'numeric_within_0_6_D': q <= threshold,
            'origin_zero_based_ranks': [i for i, (_, _, delivery) in enumerate(ordered) if delivery == 'origin']}
    return {'line_ms': threshold, 'line_source': '0.6 * supplied contemporaneous measured D_P99 only',
        'cells': cells, 'fast_actual_Do_queue_positive': fast_queue,
        'fast_actual_Do_batch_positive': fast_batch, 'fast_actual_Do_congestion_fields_unknown': fast_unknown,
        'full_population_rank_diagnostic': rank, 'formal_PASS': False}


def tpot_mixture(g_rows, d_rows, g_expected, d_expected, verified):
    """(1-h)r only when all eligibility conditions hold; failed rows stay present."""
    requirements = ['final_adapter_bound', 'complete_population', 'same_contemporaneous_comparison',
                    'uniform_locked_unit', 'correct_complete_zero_replay_proof']
    gaps = [key for key in requirements if verified.get(key) is not True]
    if len(g_rows) != g_expected or len(d_rows) != d_expected or g_expected <= 0 or d_expected <= 0:
        gaps.append('POPULATION_INCOMPLETE_OR_EMPTY')
    error_rows = sum(r.get('terminal') != 'success' for r in g_rows + d_rows)
    invalid_rows = sum(not finite(r.get('normalized_tpot')) for r in g_rows + d_rows)
    if error_rows:
        gaps.append('ERROR_CANCELLED_OR_INVALID_TERMINAL_ROWS_RETAINED')
    if invalid_rows:
        gaps.append('MISSING_OR_INVALID_TPOT_ROWS_RETAINED')
    units = {r.get('unit') for r in g_rows + d_rows}
    if units != {'ms/Mock-unit'}:
        gaps.append('UNIT_MISMATCH_OR_UNBOUND')
    replay = [r for r in g_rows if r.get('delivery_source') == 'replay']
    origin = [r for r in g_rows if r.get('delivery_source') == 'origin']
    if len(replay) + len(origin) != len(g_rows):
        gaps.append('REMAINING_SAMPLES_NOT_PROVEN_ORIGIN')
    if any(r.get('correct_complete_zero_replay') is not True or r.get('normalized_tpot') != 0 for r in replay):
        gaps.append('REPLAY_ZERO_CORRECTNESS_COMPLETENESS_UNPROVEN')
    if not origin:
        gaps.append('ORIGIN_MEAN_UNDEFINED_DO_NOT_MULTIPLY_UNKNOWN_R_BY_ZERO')
    output = {'G_all_rows': len(g_rows), 'D_all_rows': len(d_rows), 'error_cancelled_rows': error_rows,
        'missing_invalid_TPOT_rows': invalid_rows, 'h': None, 'r': None, 'one_minus_h_times_r': None,
        'gate_0_70': 'UNKNOWN', 'stretch_0_60': 'UNKNOWN', 'remaining_conditions': gaps, 'formal_PASS': False}
    if gaps:
        return output
    d_mean = sum(Fraction(str(r['normalized_tpot'])) for r in d_rows) / len(d_rows)
    if d_mean <= 0:
        output['remaining_conditions'] = ['NONPOSITIVE_D_MEAN']
        return output
    h = Fraction(len(replay), len(g_rows))
    origin_mean = sum(Fraction(str(r['normalized_tpot'])) for r in origin) / len(origin)
    r = origin_mean / d_mean
    product = (1 - h) * r
    all_g_mean = sum(Fraction(str(r['normalized_tpot'])) for r in g_rows) / len(g_rows)
    assert product == all_g_mean / d_mean
    output.update(h=float(h), r=float(r), one_minus_h_times_r=float(product),
        gate_0_70='MEETS_CONDITIONAL_ALGEBRA' if product <= Fraction(7, 10) else 'MISSES_CONDITIONAL_ALGEBRA',
        stretch_0_60='MEETS_CONDITIONAL_ALGEBRA' if product <= Fraction(6, 10) else 'MISSES_CONDITIONAL_ALGEBRA')
    return output
