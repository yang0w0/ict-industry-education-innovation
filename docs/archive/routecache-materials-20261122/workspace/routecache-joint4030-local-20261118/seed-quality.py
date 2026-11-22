"""Fail the whole warmup when any generated seed is unusable; never cherry-pick."""
import json


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON field')
        result[key] = value
    return result


def require_seed_quality(rows):
    if not rows:
        raise ValueError('Seed quality gate failed: empty warmup')
    failures = []
    for row in rows:
        reason = None
        if row.get('status') != 200 or row.get('done') is not True:
            reason = 'incomplete_transport'
        elif row.get('oracle_ok') is not True:
            reason = 'oracle_failed'
        elif row.get('finish_reasons') != ['stop']:
            reason = 'incomplete_generation'
        else:
            try:
                answer = json.loads(row['answer'], object_pairs_hook=unique_object)
                if (not isinstance(answer, dict) or set(answer) != {'result', 'reason'}
                        or type(answer['result']) is not int
                        or not isinstance(answer['reason'], str) or not answer['reason'].strip()):
                    reason = 'invalid_output_contract'
            except (ValueError, TypeError, KeyError):
                reason = 'invalid_json'
        if reason:
            failures.append({'intent_id': row.get('intent_id'), 'reason': reason})
    if failures:
        raise ValueError('Seed quality gate failed before measurement: ' + json.dumps(failures, ensure_ascii=False))
    return {'passed': True, 'seeds': len(rows)}
