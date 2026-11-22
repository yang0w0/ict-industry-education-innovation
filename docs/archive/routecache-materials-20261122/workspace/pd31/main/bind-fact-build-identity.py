import hashlib,json,time
from collections import Counter
from pathlib import Path
B=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
tests=B/'validation/question-fact-cache-module-tests-2';build=B/'validation/build-gateway-facts-1'
tr,br=read(tests/'result.json'),read(build/'result.json')
assert tr['passed'] and br['passed'] and tr['source_unchanged'] and br['source_unchanged']
assert tr['go_sources_after']==br['go_sources_after']
counts=Counter();names={}
for line in (tests/'command.log').read_text(encoding='utf-8').splitlines():
    r=json.loads(line);n=r.get('Test');act=r.get('Action')
    if n and act in ('pass','fail','skip'):
        counts[('sub_' if '/' in n else 'top_')+act]+=1;names[n]=act
assert counts['top_fail']==counts['sub_fail']==0
fact={n:v for n,v in names.items() if n.startswith('TestSemanticQuestionFact') and '/' not in n}
assert len(fact)>=8 and all(v=='pass' for v in fact.values())
corpus=B/'a/question-fact-corpus-report-attempt-2.json';c=read(corpus)
assert c['safety_passed'] and c['counts']['all_rows']==14468 and c['counts']['failed_rows']==0
binary=B/'bin/gateway-facts.exe'
r=dict(schema='pd31_gateway_question_facts_identity_v1',path=str(binary),sha256=sha(binary),bytes=binary.stat().st_size,
    base_binary_sha256=read(B/'main/gateway-layer-identity.json')['sha256'],build_group='build-gateway-facts-1',
    test_groups=['question-fact-cache-module-tests-2'],counts=dict(counts),new_fact_tests=fact,
    skipped_top_level_tests=[n for n,v in names.items() if v=='skip' and '/' not in n],
    go_sources_sha256=br['go_sources_after'],source_before_after_stable=True,
    receipts=[dict(path=str(p),sha256=sha(p)) for p in (tests/'result.json',build/'result.json',corpus,B/'a/question-fact-corpus-refs-v1.json',B/'c/series-question-fact-supplement-v8.json')],
    corpus_counts=c['counts'],corpus_is_not_hit_or_source_or_performance_proof=True,
    negative_attempts_preserved=['question-fact-cache-module-tests-1'],
    scope='Known requested subject/property hard consistency with fresh source questions; same numeric/negation/layer/score/margin/TTL and all controlled evidence gates.',created_unix_ns=time.time_ns())
with (B/'main/gateway-facts-identity.json').open('x',encoding='utf-8') as f:json.dump(r,f,ensure_ascii=False,indent=2)
print(json.dumps(dict(binary_SHA=r['sha256'],counts=r['counts'],fact_tests=fact,corpus_rows=14468)))
