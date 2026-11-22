from pathlib import Path
import json

OUT = Path(__file__).resolve().parent
data = json.loads((OUT / 'slots.json').read_text(encoding='utf-8'))
summary = []
for case in data['cases']:
    q = case['query']
    row = {'id': case['id'], 'query_slots': q['entry_slots'], 'query_claims': q['claim_scope_slots'], 'profiles': []}
    for profile in case['profiles']:
        p = profile['view']
        qs, ps = q['reader_derived_slots'], p['reader_derived_slots']
        delta = {key: {'query': qs.get(key), 'profile': ps.get(key)} for key in sorted(qs.keys() | ps.keys()) if qs.get(key) != ps.get(key)}
        item = {'variant': profile['variant'], 'slot_mismatch': profile['slot_mismatch'],
                'target_failures': profile['target_failures_in_rule_order'],
                'profile_claims': p['claim_scope_slots'], 'slot_differences': delta}
        if 'same_fact_hit_query' in profile:
            item['same_fact_hit_slot_mismatch'] = profile['same_fact_hit_slot_mismatch']
            item['same_fact_hit_target_failures'] = profile['same_fact_hit_target_failures']
        row['profiles'].append(item)
    summary.append(row)
(OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps(summary, ensure_ascii=False, indent=2))
