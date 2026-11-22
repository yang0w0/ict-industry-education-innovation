"""Audit the exposed pool's declared problem facts; do not create a final holdout."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
source=root.parent/'l3-retrieval-opt-20261111-01/final-v7-positive-queries.jsonl'
split=json.loads((root/'dataset-split.json').read_text(encoding='utf-8'))
rows=[json.loads(line) for line in source.read_text(encoding='utf-8').splitlines()]
sha=lambda raw:hashlib.sha256(raw).hexdigest()
encode=lambda value:json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')
old={intent:part for part in ('tuning','holdout') for intent in split[part+'_intents']}
groups=defaultdict(list)
for row in rows:
    facts=dict(row['rule_inputs'])
    if row['family'] in ('rectangle_area','rectangle_perimeter'):
        facts={'unordered_dimensions_cm':sorted([facts['length'],facts['width']])}
    if row['family']=='set_membership':facts['allowed']=sorted(set(facts['allowed']))
    identity=dict(family=row['family'],facts=facts,scope=row['allowed_scope'])
    groups[sha(encode(identity))].append(row)
crossed=[key for key,rs in groups.items() if len({old[r['intent_id']] for r in rs})>1]
assignments={r['intent_id']:dict(canonical_group=key,
    development_partition='holdout' if int(sha(('canonical-development-v1/'+key).encode()),16)%4==0 else 'tuning')
    for key,rs in groups.items() for r in rs}
report=dict(source_sha256=sha(source.read_bytes()),source_records=len(rows),canonical_groups=len(groups),
    family_counts=dict(Counter(r['family'] for r in rows)),
    groups_with_multiple_intent_ids=sum(len(rs)>1 for rs in groups.values()),
    original_cross_partition_groups=len(crossed),original_cross_partition_records=sum(len(groups[k]) for k in crossed),
    cross_partition_by_family=dict(Counter(groups[k][0]['family'] for k in crossed)),
    source_fact_ids_split_between_partitions=sum(len({old[r['intent_id']] for r in rows if r['source_fact_intent_id']==identity})>1
        for identity in {r['source_fact_intent_id'] for r in rows}),
    answer_text_conflicts=sum(len({r['expected_answer'] for r in rs})>1 for rs in groups.values()),
    corrected_development_counts=dict(Counter(v['development_partition'] for v in assignments.values())),
    original_split_preserved=True,assignments=assignments,
    identity_contract='Declared family + complete rule_inputs + scope; rectangle dimensions commute, set member order irrelevant. Output contracts and request roles are NOT claimed equivalent.',
    acceptance='EXPOSED ENGINEERING DATA ONLY. Original intent split leaks declared same problems. Canonical regrouping is a development repair, not a fresh final holdout. Template-family-disjoint new final data must be frozen after tuning.')
out=root/'canonical-split-audit-01.json'
with out.open('x',encoding='utf-8') as stream:json.dump(report,stream,indent=2,ensure_ascii=False)
print(json.dumps({k:v for k,v in report.items() if k not in ('assignments','identity_contract','acceptance')},ensure_ascii=False))
