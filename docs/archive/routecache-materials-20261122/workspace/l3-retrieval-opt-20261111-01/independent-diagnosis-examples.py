"""Enrich a few post-freeze failures, without rereading logs or any vectors."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parent
stats = json.loads((ROOT / 'INDEPENDENT-DIAGNOSIS.json').read_text(encoding='utf-8'))
result = json.loads((ROOT / 'final-v3-c64' / 'result.json').read_text(encoding='utf-8-sig'))
outcomes = {r['record_id']: r for r in result['requests'] if r['expected_hit']}
query_path = ROOT / 'final-v3-positive-queries.jsonl'
questions = {}
query_sha = hashlib.sha256()
with query_path.open('rb') as source:
    for raw in source:
        query_sha.update(raw)
        row = json.loads(raw)
        if row['record_id'] in outcomes:
            questions[row['record_id']] = {k: row.get(k) for k in (
                'record_id', 'intent_id', 'family', 'kind', 'split', 'prompt',
                'expected_reference_intent_id', 'reference_anchor_record_id',
                'paraphrase_variant', 'variant', 'rule_inputs')}

for example in stats['examples']:
    question = questions[example['record_id']]
    example['query'] = question
    same_fact_hits = [r for rid, r in outcomes.items() if r['correct_hit'] and questions.get(rid, {}).get('intent_id') == question['intent_id']]
    if same_fact_hits:
        hit = min(same_fact_hits, key=lambda r: r['record_id'])
        example['same_fact_hit'] = dict(questions[hit['record_id']], request_id=hit['request_id'])

intents = {v['query']['intent_id'] for v in stats['examples']}
anchor_path = ROOT / 'corpus-10k' / 'anchors.jsonl'
anchors = {}
anchor_sha = hashlib.sha256()
with anchor_path.open('rb') as source:
    for raw in source:
        anchor_sha.update(raw)
        row = json.loads(raw)
        if row['intent_id'] in intents:
            anchors[row['intent_id']] = {k: row.get(k) for k in ('record_id', 'intent_id', 'family', 'prompt', 'rule_inputs')}
for example in stats['examples']:
    example['reference_anchor'] = anchors.get(example['query']['intent_id'])

stats['sources']['positive_queries'] = str(query_path)
stats['sources']['positive_queries_sha256'] = query_sha.hexdigest()
stats['sources']['reference_anchors'] = str(anchor_path)
stats['sources']['reference_anchors_sha256'] = anchor_sha.hexdigest()
stats['matched_positive_query_metadata'] = len(questions)
stats['evidence_limits'] = [
    'The C64 gateway log has no l3_diagnostic stages; no per-candidate trace or slot-level attribution is available.',
    'Reference anchors identify the expected fact, not the actual retrieved top candidate.',
    'A post-freeze query example explains an existing boundary; it is not new independent validation.',
    'No original corpus/log/result/config/source file was modified; no services or vectors were used.',
]
(ROOT / 'INDEPENDENT-DIAGNOSIS.json').write_text(json.dumps(stats, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'matched_positive_query_metadata': len(questions), 'non_json_log_lines': len(stats['non_json_log_lines']), 'examples': stats['examples']}, ensure_ascii=False, indent=2))
