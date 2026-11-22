import collections
import hashlib
import json
import math
from pathlib import Path

root = Path(__file__).resolve().parent.parent
source = root / 'b' / 'low-formal-o-projection.json'
data = json.loads(source.read_text(encoding='utf-8-sig'))
groups = collections.defaultdict(list)
for row in data['rows']:
    stages = {s['stage']: s for s in row['L3_stages']}
    if len(stages) != len(row['L3_stages']):
        raise ValueError('duplicate stage in request ' + str(row['trace_index']))
    reason = stages.get('final', {}).get('reason', 'missing')
    groups[reason].append((row, stages))

def summary(values):
    values = sorted(values)
    return {'n': len(values), 'p50': values[math.ceil(.5 * len(values)) - 1] if values else None,
            'p99': values[math.ceil(.99 * len(values)) - 1] if values else None}

result = {'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
          'scope': 'formal O only; stage observations are per request, no cross-process subtraction or serial-sum inference',
          'all_reason_counts': {key: len(value) for key, value in groups.items()},
          'groups': {}}
for reason in ('low_margin', 'accepted', 'slot_conflict'):
    rows = groups[reason]
    metrics = {'client_ttft_ms': [], 'gateway_semantic_ms': [], 'embedding_ms': [], 'qdrant_ms': [], 'rerank_ms': []}
    for row, stages in rows:
        first = row['client_clock'].get('first_content_elapsed_ns')
        if first is not None:
            metrics['client_ttft_ms'].append(first / 1e6)
        semantic = row['gateway_clock'].get('semantic_query_ms')
        if semantic is not None:
            metrics['gateway_semantic_ms'].append(semantic)
        for stage in ('embedding', 'qdrant', 'rerank'):
            value = stages.get(stage, {}).get('elapsed_ms')
            if value is not None:
                metrics[stage + '_ms'].append(value)
    result['groups'][reason] = {'count': len(rows), **{k: summary(v) for k, v in metrics.items()}}
result['interpretation'] = 'Descriptive stage distributions only; overlap, clocks, causal contribution, and missing stages cannot be inferred from percentile differences.'
out = Path(__file__).with_name('formal-o-stage-summary.json')
out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, ensure_ascii=False))
