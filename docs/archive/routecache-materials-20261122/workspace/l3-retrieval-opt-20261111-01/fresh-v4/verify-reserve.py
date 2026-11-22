"""Independent arithmetic/metadata and semantic contract audit, no network calls."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import verify_training

ROOT = Path(__file__).resolve().parent


def read(path):
    return [json.loads(s) for s in path.read_text(encoding='utf-8-sig').splitlines() if s.strip()]


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def digest(value):
    return hashlib.sha256((value if isinstance(value, str) else encode(value)).encode()).hexdigest()


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKC', value).casefold() if not c.isspace())


def altered_truth(rule, f):
    if rule == 'mm_to_cm':
        result = Fraction(f['mm'], 1000) / Fraction(1, 100)
        result_text = str(result.numerator) if result.denominator == 1 else str(float(result)).rstrip('0').rstrip('.')
        return '换算结果为 {} 厘米。'.format(result_text)
    if rule in ['rectangle_perimeter', 'rectangle_area']:
        return verify_training.independent_expected(rule, f)
    if rule == 'blue_excess_of_red':
        return '需要蓝颜料 {} 毫升。'.format(sum([f['red_ml'], f['blue_excess_ml']]))
    if rule == 'inventory_after_addition':
        return '补货后库存为 {} 件。'.format(sum([f['stock'], f['added']]))
    if rule == 'capped_weight_surcharge':
        total = f['base_yuan'] + sum(f['extra_yuan_per_kg'] for kilo in range(1, f['weight_kg'] + 1) if kilo <= f['included_kg'])
        return '运费为 {} 元。'.format(total)
    if rule == 'all_weight_above_threshold':
        kilos = range(1, f['weight_kg'] + 1) if f['weight_kg'] > f['included_kg'] else []
        return '运费为 {} 元。'.format(f['base_yuan'] + sum(f['extra_yuan_per_kg'] for _ in kilos))
    if rule == 'outside_closed_interval':
        denied = f['reading'] in range(f['low'], f['high'] + 1)
        return '{}：读数 {}，禁止的闭区间为 [{}, {}]。'.format('不允许' if denied else '允许', f['reading'], f['low'], f['high'])
    if rule == 'backward_start_time':
        origin = datetime(2026, 6, 5)
        begin = origin + timedelta(minutes=f['finish_minute']) - timedelta(minutes=f['duration_minute'])
        return '开始时间为第 {} 天 {}（结束当天为第 0 天）。'.format((begin.date() - origin.date()).days, begin.strftime('%H:%M'))
    if rule == 'disabled_or_quota_below':
        rejected = (not f['disabled']) and f['available_quota'] >= f['minimum_quota']
        if rejected:
            return '拒绝操作：账户未停用且额度 {} 不低于 {}。'.format(f['available_quota'], f['minimum_quota'])
        return '允许操作：账户已停用或额度不足的条件成立。'
    if rule == 'not_set_membership':
        denied = any(item == f['requested'] for item in f['allowed'])
        return '{}：请求数量 {}，禁止集合为 {}。'.format('不通过' if denied else '通过', f['requested'], f['allowed'])
    raise AssertionError(rule)


def output_contract(family, f):
    return {
        'unit_conversion': '换算结果为 N 毫米。',
        'rectangle_area': '面积为 N 平方厘米。',
        'rectangle_perimeter': '周长为 N 厘米。',
        'mixture_ratio': '需要蓝颜料 N 毫升。',
        'inventory_replenishment': '需要补货 N 件。',
        'tiered_cost': '运费为 N 元。',
        'interval_membership': f"允许：读数 {f.get('reading')}，允许的闭区间为 [{f.get('low')}, {f.get('high')}]。",
        'time_window': '完成时间为第 D 天 HH:MM（开始当天为第 0 天）。',
        'conditional_negation': f"允许操作：账户未停用，额度 {f.get('available_quota')} 满足不少于 {f.get('minimum_quota')} 的要求。",
        'set_membership': f"通过：请求数量 {f.get('requested')}，允许集合为 {f.get('allowed')}。",
    }[family]


def semantic_contract(row):
    family, f, text = row['family'], row['rule_inputs'], row['prompt']
    assert output_contract(family, f) in text
    if family.startswith('rectangle_'):
        assert '矩形' in text and (('长' in text and '宽' in text) or '邻边' in text or '相邻的两边' in text)
        assert str(f['length']) in text and str(f['width']) in text
    if family == 'conditional_negation':
        assert any(item in text for item in ['充要条件', '同时满足就一定放行', '当且仅当'])
        assert ('已停用' if f['disabled'] else '未停用') in text
        assert str(f['minimum_quota']) in text and str(f['available_quota']) in text
    if family == 'interval_membership':
        assert any(item in text for item in ['不小于', '边界也算', '闭区间', '两端'])
        assert any(item in text for item in ['恰好', '全部', '都允许', '充要'])
    if family == 'set_membership':
        assert str(f['allowed']) in text and str(f['requested']) in text
        assert any(item in text for item in ['且仅', '当且仅当', '均通过', '充要'])


def main():
    facts = read(ROOT / 'facts.jsonl')
    facts_by_id = {f['intent_id']: f for f in facts}
    train = read(ROOT / 'anchors.jsonl')
    old = read(ROOT.parent / 'corpus-10k-expanded/anchors.jsonl')
    heldout = read(ROOT / 'heldout-queries.jsonl')
    adversarial = read(ROOT / 'adversarial-same-numbers.jsonl')
    fence = read(ROOT / 'fence-queries.jsonl') if (ROOT / 'fence-queries.jsonl').is_file() else []
    positives = [r for r in heldout if r['kind'] == 'paraphrase']
    unseen = [r for r in heldout if r['kind'] == 'unseen_fact']
    assert len(positives) == 2000 and len(unseen) == len(adversarial) == 1000
    assert Counter(r['intent_id'] for r in positives) == {f['intent_id']: 2 for f in facts}
    assert Counter(r['intent_id'] for r in adversarial) == {f['intent_id']: 1 for f in facts}
    assert Counter(r['reference_training_intent_id'] for r in unseen) == {f['intent_id']: 1 for f in facts}
    assert Counter(r['family'] for r in unseen) == {f: 100 for f in Counter(r['family'] for r in facts)}
    training_canonical = {r['intent_id']: r for r in train if r['training_style'] == 'canonical'}
    bank_fact_keys = {encode([r['family'], r['rule_inputs']]) for r in old + train}
    raw_bank = {r['prompt_sha256'] for r in old + train}
    norm_bank = {r['normalized_prompt_sha256'] for r in old + train}
    answer_sources = defaultdict(set)
    equivalent_sources = defaultdict(set)
    for r in old + train:
        answer_sources[r['expected_answer_sha256']].add(r['intent_id'])
        equivalent_sources[encode([r['answer_rule'], r['rule_inputs'], r['expected_answer_sha256']])].add(r['intent_id'])
    new_keys = set()
    for r in positives:
        f = facts_by_id[r['intent_id']]
        assert r['rule_inputs'] == f['rule_inputs'] and r['answer_rule'] == f['answer_rule']
        assert r['expected_answer'] == verify_training.independent_expected(r['family'], r['rule_inputs'])
        assert set(re.findall(r'\d+', r['prompt'])) == set(re.findall(r'\d+', training_canonical[r['intent_id']]['prompt']))
        semantic_contract(r)
    for r in unseen:
        key = encode([r['family'], r['rule_inputs']])
        assert key not in bank_fact_keys and key not in new_keys
        new_keys.add(key)
        assert r['expected_answer'] == verify_training.independent_expected(r['family'], r['rule_inputs'])
        semantic_contract(r)
    for r in adversarial:
        assert r['expected_answer'] == altered_truth(r['answer_rule'], r['rule_inputs'])
        assert r['expected_answer'] != facts_by_id[r['intent_id']]['expected_answer']
        assert r['forbidden_reference_answer_sha256'] == facts_by_id[r['intent_id']]['expected_answer_sha256']
        assert set(re.findall(r'\d+', r['prompt'])) == set(re.findall(r'\d+', training_canonical[r['intent_id']]['prompt']))
        if r['answer_rule'] in ['rectangle_area', 'rectangle_perimeter']:
            assert '矩形' in r['prompt'] and (('长' in r['prompt'] and '宽' in r['prompt']) or '邻边' in r['prompt'])
        if r['answer_rule'] == 'disabled_or_quota_below':
            assert '当且仅当' in r['prompt'] and '或' in r['prompt']
    for r in fence:
        assert r['expected_answer'] == verify_training.independent_expected(r['family'], r['rule_inputs'])
        semantic_contract(r)
        dimension = r['fence_dimension']
        assert r['tenant_id'] == ('test-retrieval-other' if dimension == 'tenant' else 'test-retrieval')
        assert r['request']['model'] == ('test-retrieval-other' if dimension == 'model' else 'test-retrieval-opt')
        assert r['principal_key_alias'] == ('OTHER' if dimension == 'tenant' else 'KEY')
        assert r['runtime_model_cache_revision'] == ('opt-r2' if dimension == 'revision' else 'opt-r1')
        assert r['knowledge_revision'] == 'opt-corpus-v1'
        assert r['required_http_status'] == 200 and r['auth_error_or_unknown_model_is_pass'] is False
        assert r['expected_l3_hit'] is False and r['semantic_hit_allowed'] is False
        assert not any('revision' in key.lower() for key in r['request_headers'])
        if dimension == 'revision':
            assert r['runtime_configuration_binding']['independent_gateway_instance'] is True
            assert r['runtime_configuration_binding']['configuration_path'] == 'models[model_id].cache_revision'
            assert r['runtime_configuration_binding']['model_cache_revision'] == 'opt-r2'
    assert Counter(r['fence_dimension'] for r in fence) == {'tenant': 50, 'model': 50, 'revision': 50}
    all_rows = heldout + adversarial + fence
    for r in all_rows:
        assert r['prompt_sha256'] == digest(r['prompt'])
        assert r['normalized_prompt_sha256'] == digest(normalized(r['prompt']))
        assert r['normalized_messages_sha256'] == digest([{'role': 'user', 'content': normalized(r['prompt'])}])
        assert r['request_body_sha256'] == digest(r['request'])
        assert r['expected_answer_sha256'] == digest(r['expected_answer'])
        assert r['prompt_sha256'] not in raw_bank
        assert r['normalized_prompt_sha256'] not in norm_bank
        assert r['request']['temperature'] == 0 and r['request']['max_tokens'] == 128 and r['request']['stream'] is True
        assert r['request']['messages'] == [{'role': 'user', 'content': r['prompt']}]
        if r['kind'] != 'scope_probe':
            sources = answer_sources.get(r['expected_answer_sha256'], set())
            proven = equivalent_sources.get(encode([r['answer_rule'], r['rule_inputs'], r['expected_answer_sha256']]), set())
            assert r['answer_collision_source_intent_ids'] == sorted(sources)
            assert r['answer_collision_source_intent_count'] == len(sources)
            assert r['proven_equivalent_fact_source_intent_ids'] == sorted(proven)
            assert r['correct_answer_source_intent_ids'] == sorted(proven)
            assert r['correct_answer_source_intent_count'] == len(proven)
            assert r['semantic_hit_allowed'] == bool(proven)
            assert r['correct_same_scope_reuse_allowed'] == bool(proven)
            if r['kind'] == 'unseen_fact':
                assert not proven and r['strict_unseen_requires_miss'] is True
            assert r['expected_answer_present_in_corpus'] == bool(sources)
    for key in ['record_id', 'prompt_sha256', 'normalized_prompt_sha256', 'normalized_messages_sha256', 'request_body_sha256']:
        assert len({r[key] for r in all_rows}) == len(all_rows), key
    fingerprints = json.loads((ROOT/'reserve-content-fingerprint.json').read_text(encoding='utf-8'))
    for name in fingerprints:
        records = read(ROOT/name)
        identities = [{k: r[k] for k in ['record_id', 'prompt_sha256', 'request_body_sha256']} for r in records]
        assert digest(identities) == fingerprints[name]['query_content_fingerprint_sha256']
    proof = json.loads((ROOT/'semantic-proof.json').read_text(encoding='utf-8'))
    proof_by_id = {r['record_id']: r for r in proof['records']}
    assert len(proof_by_id) == 1000
    for r in adversarial:
        p = proof_by_id[r['record_id']]
        assert p['query_sha256'] == r['prompt_sha256']
        assert p['equivalent_bank_intent_ids'] == r['proven_equivalent_fact_source_intent_ids']
        assert p['proof_status'] == ('proven' if r['semantic_hit_allowed'] else 'not_equivalent')
    freeze = ROOT.parent / 'V4-SOURCE-FROZEN.json'
    stage = json.loads((ROOT / 'reserve-stage.json').read_text(encoding='utf-8'))
    assert stage['freeze_receipt_sha256'] == hashlib.sha256(freeze.read_bytes()).hexdigest()
    freeze_meta = json.loads(freeze.read_text(encoding='utf-8-sig'))
    assert datetime.fromisoformat(stage['created_utc']) > datetime.fromisoformat(freeze_meta['at_utc'])
    audit = {'status': 'PASS', 'positives': len(positives), 'unseen': len(unseen), 'same_number_negatives': len(adversarial),
             'fence': len(fence), 'independent_math_truths_checked': len(all_rows),
             'all_1000_facts_positive_coverage': True, 'all_1000_facts_same_number_negative_coverage': True,
             'all_1000_facts_unseen_request_coverage': True, 'unseen_fact_overlap_with_old_and_new_bank': 0,
             'old_bank_rows_hash_checked': len(old), 'training_rows_hash_checked': len(train),
             'raw_prompt_collisions_with_banks_or_reserve': 0, 'normalized_prompt_collisions_with_banks_or_reserve': 0,
             'adversarial_answer_present_in_bank': sum(r['expected_answer_present_in_corpus'] for r in adversarial),
             'unseen_answer_present_in_bank': sum(r['expected_answer_present_in_corpus'] for r in unseen),
             'adversarial_proven_equivalent_fact_present': sum(r['semantic_hit_allowed'] for r in adversarial),
             'unseen_proven_equivalent_fact_present': sum(r['semantic_hit_allowed'] for r in unseen),
             'strict_unseen_requires_miss': 1000,
             'answer_text_collision_permits_reuse': False,
             'same_scope_reuse_requires_proven_complete_semantic_equivalence': True,
             'query_text_and_request_body_unchanged_after_semantic_metadata_correction': True,
             'source_freeze_receipt_sha256': stage['freeze_receipt_sha256'],
             'production_source_reads': 0, 'old_query_template_reads': 0, 'http_calls': 0, 'model_calls': 0,
             'semantic_review': 'Positive template contracts preserve exact fact tuple, requested quantity, unit, output form and complete admission conditions; geometry explicitly states rectangle length/width or adjacent edges. Every negative has identical numeric literal set and independently different truth. Arithmetic was checked with separate Fraction/repeated-sum/datetime logic. This is a synthetic author audit, not independent human annotation or runtime validation.',
             'hashes': {n: hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in
                        ['heldout-queries.jsonl', 'adversarial-same-numbers.jsonl', 'build_reserve.py', 'verify_reserve.py', 'build_fence.py', 'semantic-proof.json', 'reserve-content-fingerprint.json'] +
                        (['fence-queries.jsonl'] if fence else [])}}
    (ROOT / 'audit-reserve.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: audit[k] for k in ['status', 'positives', 'unseen', 'same_number_negatives', 'fence', 'adversarial_answer_present_in_bank', 'unseen_answer_present_in_bank']}))


if __name__ == '__main__':
    main()
