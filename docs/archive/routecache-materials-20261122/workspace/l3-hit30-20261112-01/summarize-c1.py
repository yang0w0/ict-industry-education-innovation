"""Export observed candidates for matching-version M8 analysis; do not guess gates."""
from collections import Counter, defaultdict
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def rows(path):
    return [json.loads(line) for line in path.open(encoding='utf-8') if line.strip()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--attempt', default='01')
    args = parser.parse_args()
    assert args.attempt.isascii() and args.attempt.isalnum()
    folder = ROOT / ('c1-' + args.attempt)
    assert read(folder / 'execution.json')['state'] == 'PASS'
    records = [read(path) for path in sorted(folder.glob('request-*.json'))]
    assert len(records) == 40
    by_sequence = defaultdict(lambda: defaultdict(list))
    for role in ('qdrant', 'embedding', 'reranker'):
        for event in rows(folder / (role + '-tap.jsonl')):
            marker = event.get('query')
            if marker is not None:
                by_sequence[marker['sequence']][role].append(event)
    judge_by_hash = defaultdict(list)
    for event in rows(folder / 'judge/requests.jsonl'):
        meta = event.get('text_meta', {}).get('current_question')
        if meta:
            judge_by_hash[meta['sha256']].append(event)
    traces = read(folder / 'traces.json')
    exports, families = [], defaultdict(Counter)
    for record in records:
        sequence = record['sequence']
        observed = by_sequence[sequence]
        searches = [event for event in observed['qdrant'] if '/points/search' in event['path'] or '/points/query' in event['path']]
        candidates = []
        for event in searches:
            result = (event.get('response') or {}).get('result', [])
            if isinstance(result, dict):
                result = result.get('points', [])
            assert isinstance(result, list)
            candidates.extend(dict(search_sequence=event['sequence'], server_sent_success=event.get('sent_success'), **candidate) for candidate in result)
        question = record['request']['messages'][-1]['content']
        judge = judge_by_hash[hashlib.sha256(question.encode()).hexdigest()]
        before = record['cache_before']['semantic_l3'].get('reuse_shadow') or {}
        after = record['cache_after']['semantic_l3'].get('reuse_shadow') or {}
        counters = {key: value - before.get(key, 0) for key, value in after.items()
                    if isinstance(value, int) and not isinstance(value, bool) and key not in {'latency_p95_ms', 'active'}}
        if counters.get('busy_skipped', 0):
            category = 'busy_skip_observed'
        elif counters.get('no_candidates', 0) and searches and not candidates:
            category = 'native_vector_response_empty'
        elif counters.get('no_candidates', 0) and not searches:
            category = 'pre_search_or_unobserved_reason_UNKNOWN'
        elif counters.get('no_candidates', 0) and not observed['reranker']:
            category = 'native_candidates_returned_prefilter_or_score_reason_UNKNOWN'
        elif counters.get('no_candidates', 0):
            category = 'rerank_observed_final_score_or_margin_reason_UNKNOWN'
        elif record['correct_l3_hit']:
            category = 'correct_l3_hit'
        elif judge:
            category = 'review_seen_no_hit'
        else:
            category = 'other_terminal_or_gate_UNKNOWN'
        export = dict(sequence=sequence, cohort=record['cohort'], family=record.get('family'),
            question=question, expected_answer=record['expected_answer'], response_answer=record['answer'],
            cache_status=record['cache_status'], cache_layer=record['cache_layer'], correct_l3_hit=record['correct_l3_hit'],
            wrong_reuse=record['wrong_reuse'], coarse_observed_category=category, reuse_counter_delta=counters,
            public_trace=traces.get(str(sequence)), native_search_calls=searches, native_candidates=candidates,
            actual_embedding_calls=observed['embedding'], actual_rerank_calls=observed['reranker'], judge_audit=judge,
            unknown_details=['hard slot / role extraction / output binder / absolute score / margin require matching-version M8 overlay',
                             'server response or sent_success alone is not proof the gateway consumed it'])
        exports.append(export)
        if record['cohort'] == 'REPEAT':
            f = families[record['family']]
            f['requests'] += 1
            f['correct_l3_hits'] += record['correct_l3_hit']
            f['native_search_calls'] += len(searches)
            f['native_candidates_returned'] += len(candidates)
            f['rerank_calls'] += len(observed['reranker'])
            f['judge_calls_observed'] += len(judge)
            for key, value in counters.items():
                f['counter_' + key] += value
            f['category_' + category] += 1
    with (folder / 'candidate-inputs.jsonl').open('x', encoding='utf-8') as stream:
        for row in exports:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    summary = dict(scope='C1 fixed 40-request diagnostic prefix only; does not apportion all historical 513',
                   repeats=sum(row['cohort'] == 'REPEAT' for row in records),
                   correct_l3_hits=sum(row['correct_l3_hit'] for row in records),
                   errors=sum(not row['complete'] for row in records), wrong_reuse=sum(row['wrong_reuse'] for row in records),
                   families={key: dict(value) for key, value in families.items()})
    with (folder / 'diagnostic-summary.json').open('x', encoding='utf-8') as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
