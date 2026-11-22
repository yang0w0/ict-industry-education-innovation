"""Repeat a complete failed C1 phase without changing frozen settings or samples."""
import json
import harness as h
from experiment import run

frozen=json.loads((h.OUT/'final-v3-settings-frozen.json').read_text(encoding='utf-8'))
assert frozen['binary_sha256']==h.sha(h.OUT/'bin/candidate-gateway.exe')
assert frozen['selection_sha256']==h.sha(h.OUT/'selected-profile-v3.json')
old=json.loads((h.OUT/'final-v3-c1/result.json').read_text(encoding='utf-8'))
outliers=[row for row in old['requests'] if row['e2e_ms']>120000 or not row['complete']]
assert len(outliers)==2 and all(row['e2e_ms']>10000000 for row in outliers)
h.save(h.OUT/'environment-pause-evidence.json',dict(original_phase='final-v3-c1',original_errors=old['groups']['ALL']['errors'],
    outliers=outliers,original_phase_used_for_latency_or_acceptance=False,
    action='Repeat entire C1 phase with identical frozen parameters and labels; never remove individual failures to declare a pass.'))
known={row['intent_id'] for row in h.lines(h.OUT/'corpus-1k/anchors.jsonl')}
rows=[row for row in h.lines(h.OUT/'corpus-10k/heldout-queries.jsonl') if row['intent_id'] not in known]
rows += [row for row in h.lines(h.OUT/'corpus-10k/adversarial-same-numbers.jsonl') if row['intent_id'] not in known]
assert len(rows)==16400
options=dict(frozen['options'],execution_core='legacy',overlap_upstream=False)
value=run('final-v3-c1-repeat1','opt_n10000_v3',rows,concurrency=1,**options)
summary=value['groups']['ALL'];h.save(h.OUT/'final-v3-repeat-receipt.json',dict(phase='C1 complete repeat',
    parameters_unchanged=True,selection_sha256=frozen['selection_sha256'],binary_sha256=frozen['binary_sha256'],
    result=summary,l3=value['cache_after']['semantic_l3']))
assert summary['wrong_hits']==0 and summary['errors']==0,'complete C1 repeat failed'
for name in ('final-v3-c64','final-v3-fence','final-v3-revision'):
    prior=json.loads((h.OUT/name/'result.json').read_text(encoding='utf-8'))['groups']['ALL']
    assert not prior['wrong_hits'] and not prior['errors'],'another phase requires its own complete repeat'
assert frozen['selection_sha256']==h.sha(h.OUT/'selected-profile-v3.json')
