from pathlib import Path
import hashlib
import json

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
stats = json.loads((ROOT / 'INDEPENDENT-DIAGNOSIS.json').read_text(encoding='utf-8'))
by_intent = {e['query']['intent_id']: e for e in stats['examples']}
augments = {k: [] for k in by_intent}
source_path = ROOT / 'corpus-10k' / 'bank-augment.jsonl'
digest = hashlib.sha256()
with source_path.open('rb') as source:
    for raw in source:
        digest.update(raw)
        row = json.loads(raw)
        if row['intent_id'] in augments:
            augments[row['intent_id']].append({
                'variant': 'native-bank-augment-' + str(row['augmentation_variant']),
                'record_id': row['record_id'], 'prompt': row['prompt']})
cases = []
for intent, example in by_intent.items():
    anchor = example['reference_anchor']
    profiles = [{'variant': 'native-anchor', 'record_id': anchor['record_id'], 'prompt': anchor['prompt']}]
    profiles += sorted(augments[intent], key=lambda p: p['variant'])
    assert len(profiles) == 3
    case = {'id': example['family'], 'family': example['family'],
            'observed_terminal_reason': example['semantic_reason'],
            'query': example['query']['prompt'], 'profiles': profiles,
            'note': 'Profiles reconstructed from frozen native-import question inputs, not actual retrieved Top-1 payloads.'}
    if example.get('same_fact_hit'):
        case['same_fact_hit_query'] = example['same_fact_hit']['prompt']
    cases.append(case)

conditional_profiles = next(c['profiles'] for c in cases if c['family'] == 'conditional_negation')
for name, question in [
    ('conditional_operation_requires', '操作要求账户未停用并且可用额度不少于665。当前账户未停用、额度670，应批准还是拒绝？说明原因。'),
    ('conditional_sufficient_just_if', '只要账户未停用且额度不少于665就允许操作。账户未停用，额度为670，是否允许？请说明判断依据。'),
    ('conditional_sufficient_enough', '账户未停用且额度不少于665即可操作。账户未停用，额度为670，是否允许？请说明判断依据。'),
]:
    cases.append({'id': name, 'family': 'conditional_negation', 'query': question,
                  'profiles': conditional_profiles, 'note': 'Constructed scope diagnostic; not a new independent quality sample.'})

for name, question in [
    ('rectangle_equal_unspecified_edges', '矩形两边分别为30厘米和30厘米，请计算它的面积（平方厘米）。'),
    ('rectangle_equal_explicit_adjacent', '矩形的两条邻边分别为30厘米和30厘米，请计算它的面积（平方厘米）。'),
    ('rectangle_cross_unit_equal_unspecified', '矩形两边分别为1米和100厘米，请计算它的面积（平方厘米）。'),
]:
    reference = ('长方形长1米、宽100厘米，求面积，单位用平方厘米。'
                 if 'cross_unit' in name else '长方形长30厘米、宽30厘米，求面积，单位用平方厘米。')
    cases.append({'id': name, 'family': 'rectangle_area', 'query': question,
                  'profiles': [{'variant': 'constructed-diagnostic-reference', 'prompt': reference}],
                  'note': 'Constructed ambiguity diagnostic; unlabeled equal opposite sides do not determine a rectangle.'})

fixture = {'purpose': 'Frozen-v3 parser diagnosis only; zero model/network calls; no source changes',
           'bank_augment_source': str(source_path), 'bank_augment_sha256': digest.hexdigest(), 'cases': cases}
(OUT / 'fixtures.json').write_text(json.dumps(fixture, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
virtual = ROOT.parent / 'routecache-final-engineering-20261106' / 'internal' / 'cache' / 'v4_slot_external_test.go'
overlay = {'Replace': {str(virtual): str(OUT / 'v4_slot_external_test.go')}}
(OUT / 'overlay.json').write_text(json.dumps(overlay, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'cases': len(cases), 'native_profile_triples': len(by_intent)}, ensure_ascii=False))
