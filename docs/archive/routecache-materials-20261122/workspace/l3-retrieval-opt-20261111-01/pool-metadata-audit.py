"""Audit actual NEW wire bodies; inherited unused fixture hashes are not evidence."""
import hashlib
import json
import re
import harness as h
rows=h.lines(h.OUT/'geometry-v3-pool-queries.jsonl')
bank={row['prompt'] for row in h.lines(h.OUT/'corpus-10k-expanded/anchors.jsonl')}
seen=set();audit=[]
for row in rows:
    if row['kind']!='new':continue
    text=row['request']['messages'][0]['content']
    match=re.fullmatch(r'请计算整数(\d+)与(\d+)的和，只返回精确整数结果。',text);assert match
    expected=str(sum(map(int,match.groups())))
    assert row['expected_answer']==expected and text==row['prompt']
    assert text not in seen and text not in bank and row['expected_l3_hit'] is False
    seen.add(text);audit.append(dict(record_id=row['record_id'],prompt_sha256=hashlib.sha256(text.encode()).hexdigest(),
        expected_answer_sha256=hashlib.sha256(expected.encode()).hexdigest()))
assert len(audit)==200 and len(rows)==400
h.save(h.OUT/'geometry-v3-new-wire-audit.json',dict(new_requests=200,unique_wire_prompts=200,
    outside_all_30000_bank_questions=True,arithmetic_ground_truth_verified=True,records=audit,
    source_sha256=h.sha(h.OUT/'geometry-v3-pool-queries.jsonl'),
    note='The deep-copied fixture intent/reference/hash fields in source NEW rows are unused inherited metadata. This receipt verifies the actual request prompt and expected arithmetic answer; do not use inherited hashes as integrity evidence.'))
