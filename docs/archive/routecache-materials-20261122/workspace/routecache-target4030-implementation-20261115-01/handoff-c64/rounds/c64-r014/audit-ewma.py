"""Read actual request-bound M7 evidence; no gateway internals or traffic."""
import collections
import datetime
import json
import math
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from round_runtime import HERE, LEDGER, hc


def audit(log, expected_ids, weight, output, arm):
    counts = collections.Counter()
    sources, fallback, seen, fresh_by_backend = [collections.Counter() for _ in range(4)]
    values, ages, examples = [], [], []
    with output.open('x', encoding='utf-8') as out:
        for line_number, line in enumerate(log.open(encoding='utf-8'), 1):
            try:
                row = json.loads(line)
            except ValueError:
                counts['non_json_lines'] += 1
                continue
            rid = row.get('request_id')
            if rid not in expected_ids:
                continue
            seen[rid] += 1
            counts['business_access_logs'] += 1
            counts['http_errors'] += row.get('status') != 200
            counts['adapter_do_calls'] += row.get('semantic_overlap_do_calls', 0)
            counts['upstream_ttft_observed'] += 'upstream_first_visible_ttft_ms' in row
            counts['upstream_ttft_unobserved'] += 'upstream_first_visible_ttft_ms' not in row
            for decision in row.get('route_decision_evidence', []):
                counts['actual_picks'] += 1
                matched = (decision['request_id'] == rid and
                           decision['decision_backend_matches_scheduler_choice'] is True and
                           row.get('backend_id') == decision['selected_backend'])
                counts['dispatch_matches'] += matched
                fields = {(f['candidate_backend_id'], f['field']): f for f in decision['fields']}
                fresh_values = []
                for candidate in decision['candidate_scores']:
                    counts['candidates'] += 1
                    backend = candidate['backend_id']
                    field = fields.get((backend, 'ewma_ttft_ms'))
                    if field is None:
                        counts['missing_field'] += 1
                        continue
                    value, age = field.get('value'), field.get('age_at_decision_ms')
                    finite = isinstance(value, (int, float)) and math.isfinite(value)
                    norm = min(1, max(0, value / 3000)) if finite else None
                    actual = candidate['contributions']['ewma_ttft']
                    expected = weight * norm if finite else None
                    arithmetic = finite and math.isclose(actual, expected, rel_tol=0, abs_tol=1e-12)
                    timestamp_ok = False
                    if field.get('source_sample_timestamp') and isinstance(age, (int, float)):
                        delta = (datetime.datetime.fromisoformat(decision['decision_timestamp']) -
                                 datetime.datetime.fromisoformat(field['source_sample_timestamp'])).total_seconds() * 1000
                        timestamp_ok = abs(delta - age) < .02
                    native = (field.get('valid') is True and field['source'] == 'request_path_ewma'
                              and field['fallback_used'] is False)
                    fresh = (native and finite and value > 0 and timestamp_ok and
                             isinstance(age, (int, float)) and 0 <= age <= 5000)
                    counts['finite_value'] += finite
                    counts['arithmetic_match'] += arithmetic
                    counts['timestamp_age_match'] += timestamp_ok
                    counts['native_valid'] += native
                    counts['fresh_native'] += fresh
                    counts['participated'] += field.get('participated') is True
                    counts['selection_flag_match'] += candidate['selected_by_scheduler'] == (backend == decision['selected_backend'])
                    sources[field['source']] += 1
                    fallback[field.get('fallback_reason', '')] += 1
                    if finite:
                        values.append(value)
                    if isinstance(age, (int, float)):
                        ages.append(age)
                    if fresh:
                        fresh_by_backend[backend] += 1
                        fresh_values.append(value)
                    binding = dict(arm=arm, line=line_number, request_id=rid, backend_id=backend,
                        decision_timestamp=decision['decision_timestamp'], selected_backend=decision['selected_backend'],
                        field=field, effective_value_ms=value, normalized_value=norm, normalization_limit_ms=3000,
                        configured_weight=weight, expected_contribution=expected, actual_contribution=actual,
                        actual_cost=candidate['cost'], contribution_sum=sum(candidate['contributions'].values()),
                        arithmetic_match=arithmetic, timestamp_age_match=timestamp_ok, fresh_native=fresh,
                        selected_by_scheduler=candidate['selected_by_scheduler'], dispatch_match=matched)
                    out.write(json.dumps(binding, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n')
                    if not arithmetic and len(examples) < 3:
                        examples.append(binding)
                if len(fresh_values) == 4:
                    counts['all_four_fresh_native_decisions'] += 1
                    counts['all_four_fresh_nonconstant_decisions'] += max(fresh_values) - min(fresh_values) >= 1
    complete = set(seen) == set(expected_ids) and all(n == 1 for n in seen.values())
    return dict(arm=arm, expected_requests=len(expected_ids), complete_unique_access_logs=complete,
        counts=dict(counts), sources=dict(sources), fallbacks=dict(fallback),
        fresh_by_backend=dict(fresh_by_backend), effective_value_range_ms=[min(values), max(values)] if values else None,
        age_range_ms=[min(ages), max(ages)] if ages else None, arithmetic_failure_examples=examples,
        log_path=str(log), log_sha256=hc.sha(log), bindings_path=str(output), bindings_sha256=hc.sha(output))


def prior():
    previous = LEDGER / 'rounds/C64-R013'
    groups = collections.defaultdict(set)
    for line in (previous / 'performance-request-observations.jsonl').open(encoding='utf-8'):
        item = json.loads(line)
        groups[item['window']].add(item['request_id'])
    folder = HERE / 'prior-r013-ewma'
    folder.mkdir(exist_ok=False)
    summaries = [audit(LEDGER.parent.parent / 'rc4030-perf/c64-r013/runs' / name / 'gateway.log',
                       ids, .2, folder / (name + '.jsonl'), name) for name, ids in sorted(groups.items())]
    hc.write_new(HERE / 'prior-r013-ewma-audit.json', dict(schema='c64-r014-prior-ewma-audit-v1',
        status='OBSERVED_NOT_NEW_WEIGHT_QUALIFICATION', windows=summaries,
        inputs=dict(path=str(previous / 'performance-request-observations.jsonl'),
                    sha256=hc.sha(previous / 'performance-request-observations.jsonl')),
        scope='All 12158 R013 measured requests; overlap arms remain distinct. Both had EWMA weight0.20. No new requests.',
        limits=['Observed dispatch-to-first-visible TTFT, not pure prefill or future decode work.',
                'Effective stale/fallback values are not fresh native samples.',
                'Timestamp mismatches are preserved; not repaired or promoted.',
                'No new performance comparison or adoption.'], task_complete=False))
    print(json.dumps(dict(status='PRIOR_AUDITED', requests=sum(len(v) for v in groups.values()),
                         candidates=sum(x['counts'].get('candidates', 0) for x in summaries))))


if __name__ == '__main__':
    prior()
