"""Offline evidence audit. Deliberately never opens heldout query files or HTTP."""
import base64
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import struct

OUT=Path(__file__).resolve().parent
ROOT=OUT.parent

def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def rows(path):
    return [json.loads(line) for line in path.open(encoding='utf-8') if line.strip()]

def encoded(row):return json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':'))

report={'schema':'offline-retrieval-evidence-v1','http_requests':0,'heldout_query_files_opened':0,'corpus':{},'native':{}}
by_size={}
for size,n in [('preview',50),('corpus-1k',1000),('corpus-10k',10000)]:
    directory=ROOT/size
    canonical=rows(directory/'anchors.jsonl')
    augmented=rows(directory/'bank-augment.jsonl')
    expanded=rows(ROOT/(size+'-expanded')/'anchors.jsonl')
    assert len(canonical)==n and len(augmented)==2*n and len(expanded)==3*n
    assert len({row['intent_id'] for row in canonical})==n
    assert len({(row['family'],encoded(row['rule_inputs'])) for row in canonical})==n
    assert len({row['prompt'] for row in expanded})==3*n
    assert len({row['record_id'] for row in expanded})==3*n
    assert Counter(encoded(row) for row in expanded)==Counter(encoded(row) for row in canonical+augmented)
    anchors={row['intent_id']:row for row in canonical}
    per_intent=Counter(row['intent_id'] for row in augmented)
    assert set(per_intent)==set(anchors) and set(per_intent.values())=={2}
    for row in expanded:
        truth=anchors[row['intent_id']]
        assert row['family']==truth['family'] and row['rule_inputs']==truth['rule_inputs']
        assert row['expected_answer']==truth['expected_answer']
        assert hashlib.sha256(row['expected_answer'].encode()).hexdigest()==row['expected_answer_sha256']
        assert row['request']['messages'][0]['content']==row['prompt']
        assert row['seed_fixture']['request']==row['request']
        assert row['seed_fixture']['response']==row['response']
        assert row['response']['choices'][0]['message']['content']==row['expected_answer']
    duplicate_answer_groups=Counter(row['expected_answer'] for row in canonical)
    report['corpus'][size]={'independent_rule_input_facts':n,'expressions':len(expanded),
        'expressions_per_fact':3,'families':dict(Counter(row['family'] for row in canonical)),
        'same_answer_multiple_fact_groups':sum(value>1 for value in duplicate_answer_groups.values()),
        'hashes':{str(path.relative_to(ROOT)):digest(path) for path in [directory/'anchors.jsonl',directory/'bank-augment.jsonl',ROOT/(size+'-expanded')/'anchors.jsonl']}}
    by_size[size]=set(anchors)
    if size=='corpus-1k':bank=expanded
assert by_size['preview']<=by_size['corpus-1k']<=by_size['corpus-10k']
report['nested_fact_ids']=True

# Only completed native evidence present at audit time is verified. No claims are
# inferred from the corpus's 30000 planned expressions alone.
source={row['prompt']:row for row in bank}
points_path=ROOT/'opt_n1000_v3-points.json'
if points_path.exists():
    points=json.loads(points_path.read_text(encoding='utf-8'))
    assert len(points)==3000
    assert len({point['id'] for point in points})==3000
    assert {point['payload']['question'] for point in points}==set(source)
    vectors=Counter();scopes=defaultdict(set)
    for point in points:
        payload=point['payload'];row=source[payload['question']]
        assert payload['entry_kind']=='routecache_semantic'
        assert payload['content_type'].startswith('application/json')
        body=json.loads(base64.b64decode(payload['value'],validate=True))
        assert body==row['response']
        assert body['choices'][0]['message']['content']==row['expected_answer']
        vector=point['vector']
        assert len(vector)==512 and all(math.isfinite(value) for value in vector)
        vectors[hashlib.sha256(struct.pack('<512f',*vector)).hexdigest()]+=1
        for key in ('tenant_scope','model_scope','revision_scope','knowledge_scope','constraint_scope','extra_scope','prompt_scope'):
            assert isinstance(payload[key],str) and payload[key]
            scopes[key].add(payload[key])
    assert all(len(value)==1 for value in scopes.values())
    audit=json.loads((ROOT/'opt_n1000_v3-import-audit.json').read_text(encoding='utf-8'))
    assert audit['native_points']==3000 and audit['unique_real_vectors']==len(vectors)
    report['native']['opt_n1000_v3']={'points':len(points),'finite_dimensions':512,
        'distinct_float32_vectors':len(vectors),'max_vector_duplicates':max(vectors.values()),
        'response_payloads_match_native_seed':True,'seven_scope_hashes_present_and_uniform':True,
        'points_sha256':digest(points_path),'source_sha256':audit['source_sha256'],
        'limitations':['Uniform hashes do not independently prove the owning code computed the intended scope hashes.',
                      'Unique vectors and native seed provenance do not establish real-model or business-data quality.']}
report['status']='PASS'
(OUT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'status':report['status'],'facts':{key:value['independent_rule_input_facts'] for key,value in report['corpus'].items()},'native':report['native']},ensure_ascii=True))
