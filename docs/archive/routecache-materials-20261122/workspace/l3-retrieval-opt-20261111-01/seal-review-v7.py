"""Join independent domain receipts while binding unchanged owning sources."""
import datetime as dt
import json
from pathlib import Path
import harness as h

folder=h.OUT/'epoch-v7/independent-safety-review'
parts=[folder/'math-core-receipt.json',folder/'logic/receipt.json']
sources={}
for path in parts:
    value=json.loads(path.read_text(encoding='utf-8'))
    assert value['all_checks_pass'] is True and value['unresolved_blockers']==0
    entries=value.get('source_sha256') or [dict(path=str(h.ROOT/name),sha256=digest) for name,digest in value['source_hashes'].items()]
    for item in entries:
        source=Path(item['path']).resolve();assert source.is_relative_to(h.ROOT.resolve())
        assert h.sha(source)==item['sha256']
        if source in sources:assert sources[source]==item['sha256']
        sources[source]=item['sha256']
prior=json.loads((h.OUT/'epoch-v7/source-before.json').read_text(encoding='utf-8'))
allowed={'docs/interfaces/cache.md','internal/cache/semantic_task_body.go'}
changed=[]
for name,item in prior.items():
    actual=h.sha(h.ROOT/name)
    if actual!=item['sha256']:
        assert name in allowed,'unexpected owning source change: '+name
        changed.append(name)
new_go={p.relative_to(h.ROOT).as_posix() for p in (h.ROOT/'internal/cache').glob('*.go') if p.relative_to(h.ROOT).as_posix() not in prior}
assert new_go=={'internal/cache/semantic_task_ast'+suffix+'.go' for suffix in ('','_test','_math','_math_test','_logic','_logic_test')}
doc=h.ROOT/'docs/interfaces/cache.md';sources[doc]=h.sha(doc)
value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),all_checks_pass=True,unresolved_blockers=0,
    source_sha256=[dict(path=str(p),sha256=d) for p,d in sorted(sources.items())],
    independent_parts=[dict(file=str(p),sha256=h.sha(p)) for p in parts],
    unchanged_prior_source_files=len(prior)-len(changed),changed_prior_files=changed,new_go_files=sorted(new_go),
    known_false_negative='Account forward implication with comma before consequent unsupported; original independent failed positive-control log retained. No production change to chase this coverage.',
    scope='Independent non-author finite core/math and logic checks plus source identity and docs static review; owner full/vet/race and live retrieval/isolation validation remain required.',
    limitations=['Not arbitrary natural language proof, universal zero-error guarantee, production DoS proof, or real model/GPU measurement.'])
destination=folder/'receipt.json'
with destination.open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)
print(json.dumps(dict(all_checks_pass=True,source_files=len(sources),unchanged_prior_source_files=value['unchanged_prior_source_files'],receipt=str(destination))))
