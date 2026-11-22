"""Offline audit using independently expressed arithmetic and formatting checks."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import unicodedata
import uuid

ROOT = Path(__file__).resolve().parent


def load(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8-sig').splitlines() if line]


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode('utf-8')


def hash_value(obj):
    data = obj.encode('utf-8') if isinstance(obj, str) else encode(obj)
    return hashlib.sha256(data).hexdigest()


def normalize(text):
    folded = unicodedata.normalize('NFKC', text).casefold()
    return ''.join(c for c in folded if not c.isspace())


def independent_expected(family, p):
    if family == 'unit_conversion':
        value = Fraction(p['cm'], 100) / Fraction(1, 1000)
        assert value.denominator == 1
        return '换算结果为 {} 毫米。'.format(value.numerator)
    if family == 'rectangle_area':
        total = sum(p['length'] for _ in range(p['width']))
        return '面积为 {} 平方厘米。'.format(total)
    if family == 'rectangle_perimeter':
        return '周长为 {} 厘米。'.format(sum([p['length'], p['width'], p['length'], p['width']]))
    if family == 'mixture_ratio':
        return '需要蓝颜料 {} 毫升。'.format(sum(p['red_ml'] for _ in range(p['blue_per_red'])))
    if family == 'inventory_replenishment':
        difference = Fraction(p['target']) + Fraction(-p['stock'])
        assert difference >= 0 and difference.denominator == 1
        return '需要补货 {} 件。'.format(difference.numerator)
    if family == 'tiered_cost':
        charged_kilos = list(range(p['included_kg'] + 1, p['weight_kg'] + 1))
        total = sum([p['base_yuan']] + [p['extra_yuan_per_kg'] for _ in charged_kilos])
        return '运费为 {} 元。'.format(total)
    if family == 'interval_membership':
        accepted = p['reading'] in range(p['low'], p['high'] + 1)
        return '{}：读数 {}，允许的闭区间为 [{}, {}]。'.format(
            '允许' if accepted else '不允许', p['reading'], p['low'], p['high'])
    if family == 'time_window':
        zero = datetime(2026, 1, 1)
        end = zero + timedelta(minutes=p['start_minute']) + timedelta(minutes=p['duration_minute'])
        day_number = (end.date() - zero.date()).days
        return '完成时间为第 {} 天 {}（开始当天为第 0 天）。'.format(day_number, end.strftime('%H:%M'))
    if family == 'conditional_negation':
        enabled = not p['disabled']
        quota_sufficient = p['available_quota'] >= p['minimum_quota']
        if enabled and quota_sufficient:
            return '允许操作：账户未停用，额度 {} 满足不少于 {} 的要求。'.format(p['available_quota'], p['minimum_quota'])
        if not enabled:
            return '拒绝操作：账户已停用。'
        return '拒绝操作：账户未停用，但额度 {} 低于 {} 的要求。'.format(p['available_quota'], p['minimum_quota'])
    if family == 'set_membership':
        accepted = any(item == p['requested'] for item in p['allowed'])
        return '{}：请求数量 {}，允许集合为 {}。'.format('通过' if accepted else '不通过', p['requested'], p['allowed'])
    raise AssertionError(family)


def main():
    facts = load(ROOT / 'facts.jsonl')
    anchors = load(ROOT / 'anchors.jsonl')
    seeds = load(ROOT / 'native-seed-fixtures.jsonl')
    with (ROOT.parent / 'corpus-10k/anchors.jsonl').open(encoding='utf-8-sig') as handle:
        # Do not inspect old prompt text, only the approved fact and hash fields.
        old = [json.loads(line) for line in handle if line.strip()]
    old_keys = {encode([r['family'], r['rule_inputs']]) for r in old}
    old_raw_hashes = {r['prompt_sha256'] for r in old}
    old_norm_hashes = {r['normalized_prompt_sha256'] for r in old}
    new_keys = {encode([r['family'], r['rule_inputs']]) for r in facts}
    assert len(facts) == len(new_keys) == 1000
    assert len(anchors) == len(seeds) == 3000
    family_counts = Counter(f['family'] for f in facts)
    assert len(family_counts) == 10 and set(family_counts.values()) == {100}
    assert len(old_keys) == 10000 and not (old_keys & new_keys)
    facts_by_id = {f['intent_id']: f for f in facts}
    assert len(facts_by_id) == len(facts)
    for fact in facts:
        assert independent_expected(fact['family'], fact['rule_inputs']) == fact['expected_answer']
        assert hash_value(fact['expected_answer']) == fact['expected_answer_sha256']
        assert fact['synthetic'] is True
    group = defaultdict(list)
    for i, row in enumerate(anchors):
        uuid.UUID(row['record_id'])
        fact = facts_by_id[row['intent_id']]
        for key, value in fact.items():
            assert row[key] == value, (i, key)
        prompt = row['prompt']
        assert row['intent_id'] not in prompt and row['record_id'] not in prompt
        assert row['prompt_sha256'] == hash_value(prompt)
        assert row['normalized_prompt_sha256'] == hash_value(normalize(prompt))
        assert row['normalized_messages_sha256'] == hash_value([{'role': 'user', 'content': normalize(prompt)}])
        request = row['request']
        assert request == {'model': 'test-retrieval-opt', 'messages': [{'role': 'user', 'content': prompt}],
                           'temperature': 0, 'max_tokens': 128, 'stream': True}
        assert row['request_body_sha256'] == hash_value(request)
        assert row['seed_fixture_body_sha256'] == hash_value(row['seed_fixture'])
        assert row['tenant_id'] == 'test-retrieval'
        assert row['request_headers'] == {'X-Tenant-Id': 'test-retrieval'}
        assert row['allowed_scope'] == {'tenant_id': 'test-retrieval', 'model': 'test-retrieval-opt'}
        assert row['kind'] == 'anchor' and row['split'] == 'training'
        assert row['seed_fixture'] == seeds[i]
        assert row['seed_fixture']['request'] == request
        assert row['seed_fixture']['response'] == row['response']
        assert row['seed_fixture']['content_type'] == 'application/json; charset=utf-8'
        assert row['seed_fixture']['store_semantic'] is True
        response = row['response']
        assert response['model'] == request['model']
        assert response['id'] == 'chatcmpl-' + row['record_id']
        assert response['choices'] == [{'index': 0, 'message': {'role': 'assistant', 'content': fact['expected_answer']}, 'finish_reason': 'stop'}]
        assert row['prompt_sha256'] not in old_raw_hashes
        assert row['normalized_prompt_sha256'] not in old_norm_hashes
        if row['family'].startswith('rectangle_'):
            assert '矩形' in prompt
            assert ('长' in prompt and '宽' in prompt) or '邻边' in prompt
            assert '平方厘米' in prompt if row['family'] == 'rectangle_area' else '周长为 N 厘米' in prompt
            assert str(row['rule_inputs']['length']) in prompt and str(row['rule_inputs']['width']) in prompt
        if row['family'] == 'conditional_negation':
            assert any(marker in prompt for marker in ['当且仅当', '条件满足便允许', '必要且充分条件'])
        if row['family'] == 'interval_membership':
            assert any(marker in prompt for marker in ['闭区间', '两个端点都包括', '至少'])
        group[row['intent_id']].append(row)
    for field in ['record_id', 'prompt', 'prompt_sha256', 'normalized_prompt_sha256',
                  'normalized_messages_sha256', 'request_body_sha256', 'seed_fixture_body_sha256']:
        assert len({r[field] for r in anchors}) == len(anchors), field
    for items in group.values():
        assert len(items) == 3
        assert {r['training_style'] for r in items} == {'canonical', 'training_1', 'training_2'}
    answer_sources = defaultdict(list)
    for fact in facts:
        answer_sources[fact['expected_answer_sha256']].append(fact['intent_id'])
    collisions = {k: v for k, v in answer_sources.items() if len(v) > 1}
    audit = {
        'status': 'PASS', 'facts': len(facts), 'training_rows': len(anchors),
        'independently_recomputed_truths': len(facts), 'per_family': dict(family_counts),
        'unique_fact_tuples': len(new_keys), 'unique_record_ids': len({r['record_id'] for r in anchors}),
        'unique_original_prompts': len({r['prompt'] for r in anchors}),
        'unique_normalized_messages_hashes': len({r['normalized_messages_sha256'] for r in anchors}),
        'unique_request_body_hashes': len({r['request_body_sha256'] for r in anchors}),
        'old_fact_tuple_overlap': len(old_keys & new_keys), 'old_raw_prompt_hash_overlap': 0,
        'old_normalized_prompt_hash_overlap': 0, 'old_fact_tuples_checked': len(old_keys),
        'holdout_queries_generated': 0, 'http_calls': 0, 'model_calls': 0,
        'vector_generation': False,
        'same_answer_multi_fact_groups': len(collisions),
        'same_answer_multi_fact_intents': sum(len(v) for v in collisions.values()),
        'correct_same_scope_answer_reuse_allowed': True,
        'normalized_message_audit_is_runtime_equivalence': False,
        'review_limits': 'Arithmetic is recomputed for every fact. Authored expressions are checked for distinct raw/normalized text and numeric/rule/shape/output invariants; this does not establish model behavior, embedding uniqueness, runtime key uniqueness, or human paraphrase annotation.',
        'hashes': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                   for name in ['facts.jsonl', 'anchors.jsonl', 'native-seed-fixtures.jsonl', 'build_training.py', 'verify_training.py', 'manifest-training.json']},
    }
    (ROOT / 'audit-training.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': audit['status'], 'facts': len(facts), 'training_rows': len(anchors),
                      'old_fact_overlap': audit['old_fact_tuple_overlap'],
                      'audit_sha256': hashlib.sha256((ROOT / 'audit-training.json').read_bytes()).hexdigest()}))


if __name__ == '__main__':
    main()
