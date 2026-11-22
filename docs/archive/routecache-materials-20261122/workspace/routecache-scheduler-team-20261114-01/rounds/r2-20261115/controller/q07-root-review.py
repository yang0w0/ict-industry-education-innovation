import json
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / 'members/D-audit/q07-functional-runs/Q07-20261115-01/Q_TIMING_ON'
ledger = json.loads((DIRECTORY / 'ledger.json').read_text(encoding='utf-8'))
logs = {}
for line in (DIRECTORY / 'gateway.log').read_text(encoding='utf-8-sig').splitlines():
    try:
        entry = json.loads(line[line.index('{'):])
    except (ValueError, TypeError):
        continue
    if entry.get('msg') == 'request':
        assert entry['request_id'] not in logs
        logs[entry['request_id']] = entry
assert len(ledger) == len(logs) == 264
rows = []
for record in ledger:
    log = logs[record['headers']['x-request-id']]
    assert record['state'] == 'COMPLETE' and log['status'] == 200 and log['backend_generation_complete']
    selected = [c for d in log['route_decision_evidence'] for c in d['candidate_scores'] if c['selected_by_scheduler']]
    assert len(selected) == 1 and selected[0]['backend_id'] == log['backend_id']
    score = selected[0]
    assert log['service_curve_tpot_valid'] and log['service_curve_output_units'] == 128
    rows.append({'sequence': record['sequence'], 'backend': log['backend_id'],
                 'guard_mode': score.get('prediction_guard_mode'), 'guard_source': score.get('ttft_residual_source'),
                 'guard_samples': score.get('ttft_residual_samples'), 'selection': score.get('selection_strategy'),
                 'actual_ttft_ms': log['first_visible_ttft_ms'], 'raw_ttft_ms': score['predicted_ttft_ms'],
                 'conservative_ttft_ms': score.get('conservative_ttft_ms', 0),
                 'actual_tpot_ms': log['service_curve_tpot_ms'], 'pred_tpot_ms': score['predicted_tpot_ms'],
                 'base_tpot_ms': score['service_curve_base_tpot_ms'], 'amp': score['service_curve_amplification'],
                 'expected_output': log['expected_output_tokens'], 'estimated_prompt': log['estimated_prompt_tokens'],
                 'projected_decode_tokens': score['projected_decode_tokens'], 'projected_decode_load': score['projected_decode_load'],
                 'actual_queue_ms': log.get('stage_queue_wait_ms'), 'pred_queue_ms': score['predicted_queue_wait_ms'],
                 'cost': score['cost'], 'violation': score['violation_reason']})


def stats(values):
    if not values:
        return {'n': 0}
    values = sorted(values)
    return {'n': len(values), 'mean': sum(values) / len(values), 'min': values[0],
            'p50': values[math.ceil(len(values) * .5) - 1], 'p95': values[math.ceil(len(values) * .95) - 1], 'max': values[-1]}


out = {'n': len(rows), 'status': 'PARTIAL_ACTUAL_SELECTED_SOURCE_DIAGNOSTIC_ONLY'}
for name, group in [('first128', rows[:128]), ('second128', rows[128:256]), ('last8', rows[256:])]:
    predicted = [row for row in group if row['pred_tpot_ms'] > 0]
    out[name] = {
        'n': len(group), 'backend_counts': dict(Counter(row['backend'] for row in group)),
        'guard_sources': dict(Counter(str(row['guard_source']) for row in group)),
        'selection_strategies': dict(Counter(str(row['selection']) for row in group)),
        'learned_selected_n': sum(row['guard_source'] == 'completed_request_quantile' and row['guard_samples'] >= 30 for row in group),
        'pred_tpot_ms': stats([row['pred_tpot_ms'] for row in predicted]),
        'actual_tpot_ms_for_predicted': stats([row['actual_tpot_ms'] for row in predicted]),
        'pred_to_actual_tpot_ratio': stats([row['pred_tpot_ms'] / row['actual_tpot_ms'] for row in predicted]),
        'expected_output': stats([row['expected_output'] for row in group]),
        'projected_decode_tokens': stats([row['projected_decode_tokens'] for row in group]),
        'violations': dict(Counter(row['violation'] for row in group)),
    }
out['last8_rows'] = rows[256:]
out['limits'] = 'No-prime burst functional case, not S09 steady performance. No temporal queue causality or per-sample admission/contribution proof. Projected token semantics must be source-verified; raw numeric differences alone are not unit-error proof.'
target = ROOT / 'reference/Q07-actual-prediction-root-review.json'
target.write_bytes((json.dumps(out, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
print(json.dumps({k: v for k, v in out.items() if k != 'last8_rows'}, ensure_ascii=False))
