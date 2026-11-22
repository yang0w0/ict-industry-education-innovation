"""Bind actual composite QA and unchanged production sources to candidate binary."""
import hashlib,json,time
from pathlib import Path
B=Path(__file__).resolve().parents[1];R=B.parent/'ict-industry-education-innovation-develop'
read=lambda p:json.loads(Path(p).read_bytes())
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
full=B/'validation/ambiguous-writeback-full-tests-1'
api=B/'validation/ambiguous-writeback-api-tests-2'
build=B/'validation/build-gateway-admission-all-1'
f,a,b=[read(p/'execution-identity.json') for p in (full,api,build)]
assert all(h==sha(R/p) for p,h in b['go_sources_before'].items())
changed=[p for p,h in f['go_sources_before'].items() if h!=b['go_sources_before'][p]]
assert changed==['internal/api/semantic_writeback_admission_test.go']
assert read(full/'result.json')['source_unchanged'] and not read(full/'result.json')['passed']
assert read(api/'result.json')['passed'] and read(build/'result.json')['passed']
def actions(folder):
    out=[]
    for line in (folder/'command.log').read_text(encoding='utf-8').splitlines():
        try:r=json.loads(line)
        except ValueError:continue
        if r.get('Action') in ('pass','fail','skip'):out.append(r)
    return out
fa,aa=actions(full),actions(api)
packages={x['Package']:x['Action'] for x in fa if 'Test' not in x}
assert [p for p,s in packages.items() if s=='fail']==['maas-smart-gateway/internal/api']
assert all(x.get('Package')=='maas-smart-gateway/internal/api' for x in aa)
new_m8=[x['Test'] for x in fa if x['Action']=='pass' and x.get('Test','').startswith('TestSemanticAmbiguousWriteback') and '/' not in x['Test']]
assert len(new_m8)==6
new_api=[x['Test'] for x in aa if x['Action']=='pass' and x.get('Test','').startswith('TestSemanticWritebackAdmissionPreservesResponsesAndExactCache/')]
assert len(new_api)==4
corpus=read(B/'a/question-fact-corpus-report-attempt-3.json');assert corpus['safety_passed']
checks=read(B/'main/gateway-admission-build-checks-v1.json');assert checks['passed']
binary=Path(checks['binary']['path']);assert sha(binary)==checks['binary']['sha256']
paths=[full/'result.json',api/'result.json',build/'result.json',B/'main/gateway-admission-build-checks-v1.json',B/'main/m11-ambiguous-writeback-v1/revision2.json',B/'a/question-fact-corpus-report-attempt-3.json',B/'c/i8230-final-source-review-v1.json',B/'c/ambiguous-writeback-integrated-static-review-v1.json']
result=dict(schema='pd31_gateway_ambiguous_writeback_identity_v1',created_unix_ns=time.time_ns(),**checks['binary'],base_binary_sha256=sha(B/'bin/gateway-facts.exe'),build_group=build.name,test_groups=[full.name,api.name],composite_test_verdict='Full sweep122 has only API fixture model-name failures; fixture-only fix, complete API124 passed. All other production Go inputs identical; negative122 preserved.',full_sweep_packages=packages,new_M8_tests=new_m8,new_API_cases=new_api,only_test_input_changed_between_full_sweep_and_build=changed,go_sources_sha256=b['go_sources_before'],source_before_after_stable=True,corpus_counts=corpus['counts'],corpus_is_not_hit_source_or_performance_proof=True,receipts=[dict(path=str(p),sha256=sha(p)) for p in paths],qualified_formal_rounds_for_this_binary=0,github_CI='not_run',scope='Default-false low-margin writeback admission only. No score/TTL/Mock/input/failure-denominator relaxation. All prior results/binaries retained.')
with (B/'main/gateway-admission-identity.json').open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
print(json.dumps(dict(identity=str(B/'main/gateway-admission-identity.json'),sha256=sha(B/'main/gateway-admission-identity.json'),binary=checks['binary'])))
