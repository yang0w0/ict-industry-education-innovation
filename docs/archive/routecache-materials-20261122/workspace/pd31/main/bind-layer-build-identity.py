"""Bind the new M8-only correction to actual serialized checks and binary."""
import hashlib,json,time
from collections import Counter
from pathlib import Path
B=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
tests=B/'validation/cache-layer-module-tests-2';build=B/'validation/build-gateway-layer-1'
tr,br=read(tests/'result.json'),read(build/'result.json')
assert tr['passed'] and br['passed'] and tr['source_unchanged'] and br['source_unchanged']
counts=Counter();names={}
for line in (tests/'command.log').read_text(encoding='utf-8').splitlines():
    row=json.loads(line);name=row.get('Test');action=row.get('Action')
    if name and action in ('pass','fail','skip'):
        counts[('sub_' if '/' in name else 'top_')+action]+=1;names[name]=action
new=['TestSemanticCacheLayerOrdinalAliases','TestSemanticCacheLayerOrdinalConflicts',
     'TestSemanticCacheLayerOrdinalKeepsTierAndOrder','TestSemanticLookupRejectsOrdinalCacheLayerWrongReuse',
     'TestSemanticLookupAcceptsOrdinalCacheLayerAliases']
assert all(names.get(n)=='pass' for n in new) and counts['top_fail']==counts['sub_fail']==0
p=B/'bin/gateway-layer.exe';old=read(B/'main/gateway-drain-identity.json')
result=dict(schema='pd31_gateway_layer_identity_v1',path=str(p),sha256=sha(p),bytes=p.stat().st_size,
    base_binary_sha256=old['sha256'],build_group='build-gateway-layer-1',test_groups=['cache-layer-module-tests-2'],
    build_receipt=dict(path=str(build/'result.json'),sha256=sha(build/'result.json')),
    test_receipt=dict(path=str(tests/'result.json'),sha256=sha(tests/'result.json')),
    source_before_after_stable=True,go_sources_sha256=br['go_sources_after'],
    counts=dict(counts),new_top_level_tests=dict.fromkeys(new,'pass'),
    skipped_top_level_tests=[n for n,state in names.items() if state=='skip' and '/' not in n],
    negative_attempts_preserved=['cache-layer-module-tests-1'],
    scope='Only explicit Chinese ordinal cache level aliases 第X层/第X级; original score/margin/directionality/TTL/workload/Mock remain.',
    correctness_supplement=dict(path=str(B/'c/series-syntax-layer-supplement-v7-1.json'),sha256=sha(B/'c/series-syntax-layer-supplement-v7-1.json')),
    created_unix_ns=time.time_ns())
out=B/'main/gateway-layer-identity.json'
with out.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
print(json.dumps(dict(binary_SHA=result['sha256'],counts=result['counts'],new_tests_passed=5)))
