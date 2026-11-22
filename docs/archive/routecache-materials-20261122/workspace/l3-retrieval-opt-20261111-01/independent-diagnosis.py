"""Offline scalar-only diagnosis of a frozen C64 result; no services or vectors."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parent
RUN = ROOT / 'final-v3-c64'
result_bytes = (RUN / 'result.json').read_bytes()
result = json.loads(result_bytes.decode('utf-8-sig'))
requests = result['requests']
positives = {r['request_id']: r for r in requests if r['expected_hit']}
all_reasons = Counter()
family_reasons = defaultdict(Counter)
stage1_reasons = defaultdict(Counter)
stage1_verdicts = defaultdict(Counter)
lookup_failures = Counter()
joined = {}
duplicate_ids = Counter()
log_sha = hashlib.sha256()
log_rows = 0
non_json_lines = []

with (RUN / 'gateway.log').open('rb') as source:
    for line_number, raw in enumerate(source, 1):
        log_sha.update(raw)
        if not raw.strip():
            continue
        try:
            row = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            non_json_lines.append({'line': line_number, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()})
            continue
        if row.get('msg') != 'request':
            continue
        log_rows += 1
        rid = row.get('request_id')
        req = positives.get(rid)
        if req is None:
            continue
        duplicate_ids[rid] += 1
        diagnostic = row.get('l3_diagnostic') or {}
        stages = diagnostic.get('stages') or []
        stage1 = next((s for s in stages if s.get('stage') == 'stage1'), {})
        final = next((s for s in reversed(stages) if s.get('stage') == 'final'), {})
        reason = 'HIT' if req.get('correct_hit') else row.get('semantic_reason', '<missing>')
        family = req['family']
        all_reasons[reason] += 1
        family_reasons[family][reason] += 1
        stage1_reasons[family][stage1.get('reason') or '<none>'] += 1
        stage1_verdicts[family][stage1.get('verdict', '<missing>')] += 1
        for stage in stages:
            if stage.get('status') == 'failed':
                lookup_failures[(stage.get('stage'), stage.get('error', stage.get('reason', '')))] += 1
        # Keep only diagnostic scalar fields. Candidate documents/vectors and
        # replay text are neither retained nor inspected by this analysis.
        joined[rid] = {
            'record_id': req['record_id'], 'request_id': rid,
            'family': family, 'kind': req['kind'], 'correct_hit': req['correct_hit'],
            'semantic_reason': reason, 'l3_ms': req['l3_ms'], 'e2e_ms': req['e2e_ms'],
            'stage1': {k: stage1.get(k) for k in ('verdict', 'reason', 'candidate_count', 'elapsed_ms')},
            'final': {k: final.get(k) for k in ('outcome', 'reason')},
            'execution': {k: row.get(k) for k in (
                'request_execution_selected_outcome',
                'request_execution_abandoned_lookup_reason',
                'request_execution_stage1_verdict')},
        }

samples = []
for family, counts in sorted(family_reasons.items()):
    for reason, count in counts.most_common():
        candidates = [v for v in joined.values() if v['family'] == family and v['semantic_reason'] == reason]
        if reason == 'HIT' or reason in ('stage2_admission_rejected', 'timeout', 'canceled', 'execution_upstream_selected'):
            continue
        sample = min(candidates, key=lambda r: r['record_id'])
        samples.append(dict(sample, reason_group_count=count))

summary = {
    'purpose': 'Post-freeze diagnosis only; no parameter/code changes or new validation',
    'sources': {
        'result': str(RUN / 'result.json'),
        'result_sha256': hashlib.sha256(result_bytes).hexdigest(),
        'gateway_log': str(RUN / 'gateway.log'), 'gateway_log_sha256': log_sha.hexdigest(),
    },
    'request_count': len(requests), 'positive_count': len(positives),
    'joined_positive_count': len(joined), 'request_log_rows': log_rows,
    'non_json_log_lines': non_json_lines,
    'missing_positive_request_ids': sorted(set(positives) - set(joined)),
    'duplicate_positive_request_ids': {k: v for k, v in duplicate_ids.items() if v != 1},
    'positive_reasons': dict(all_reasons.most_common()),
    'positive_reasons_by_family': {k: dict(v.most_common()) for k, v in sorted(family_reasons.items())},
    'positive_stage1_reasons_by_family': {k: dict(v.most_common()) for k, v in sorted(stage1_reasons.items())},
    'positive_stage1_verdicts_by_family': {k: dict(v.most_common()) for k, v in sorted(stage1_verdicts.items())},
    'positive_failed_stages': [{'stage': k[0], 'error': k[1], 'count': v} for k, v in lookup_failures.most_common()],
    'families': {k: {field: v[field] for field in ('positives', 'correct_hits', 'positive_hit_rate', 'wrong_hits', 'errors')} for k, v in result['groups'].items()},
    'cache_after_semantic': result['cache_after']['semantic_l3'],
    'frozen_options': result['options'],
    'examples': samples,
}
(ROOT / 'INDEPENDENT-DIAGNOSIS.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: summary[k] for k in ('request_count', 'positive_count', 'joined_positive_count', 'missing_positive_request_ids', 'duplicate_positive_request_ids', 'positive_reasons', 'positive_reasons_by_family', 'positive_stage1_reasons_by_family', 'positive_failed_stages')}, ensure_ascii=False, indent=2))
