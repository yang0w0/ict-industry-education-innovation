from pathlib import Path
import difflib,hashlib,json,re
OUT=Path(__file__).resolve().parent
PAR=OUT.parent/'round05-observation-v1'
SRC=OUT/'source'
assert hashlib.sha256((PAR/'observation.patch').read_bytes()).hexdigest()=='78f5260dc82b94fe6c7b56953b13b361edc7af7da1dc5409844c00cfd957fa92'
for f in json.loads((PAR/'STATIC-CHECKS.json').read_text(encoding='utf-8'))['changed_files']:
    assert hashlib.sha256((PAR/'source'/f['path']).read_bytes()).hexdigest()==f['candidate_sha256']
parent={p.relative_to(PAR/'source').as_posix():p.read_bytes() for p in (PAR/'source').rglob('*') if p.is_file()}
child={p.relative_to(SRC).as_posix():p.read_bytes() for p in SRC.rglob('*') if p.is_file()}
assert set(parent)<=set(child)
allowed={'internal/cache/semantic_reuse_shadow.go','internal/cache/semantic_reuse_query_facts_test.go','docs/interfaces/cache.md'}
changes=[];patch=[]
for n,b in sorted(child.items()):
    a=parent.get(n,b'')
    if a==b:continue
    assert n in allowed,n
    changes.append(dict(path=n,parent_sha256=hashlib.sha256(a).hexdigest() if n in parent else None,candidate_sha256=hashlib.sha256(b).hexdigest()))
    patch.extend(difflib.unified_diff(a.decode('utf-8').splitlines(keepends=True),b.decode('utf-8').splitlines(keepends=True),fromfile='a/'+n if n in parent else '/dev/null',tofile='b/'+n))
assert {x['path'] for x in changes}==allowed
f='internal/cache/semantic_reuse_shadow.go'
a=parent[f].decode('utf-8');b=child[f].decode('utf-8')
# The lookup body differs only by one lazy state value and two equivalent hard-slot call sites.
start='func (s *semanticCache) evaluateReuseObserved('
aa=a[a.index(start):];bb=b[b.index(start):]
bb=bb.replace('\n\tquerySlotFacts := semanticReuseQuerySlotFacts{}','').replace('querySlotFacts.matches(q, e)','semanticReuseEnforceSlots(q, e)')
assert aa==bb,'Lookup control/fence/write/clock/observation body changed'
# Independent oracle is the sealed old helper algorithm, not the new wrapper.
old=a[a.index('func semanticReuseEnforceSlots('):a.index('\nfunc semanticReuseAnswerContract(')]
test=child['internal/cache/semantic_reuse_query_facts_test.go'].decode('utf-8')
oracle=test[test.index('func round06LegacyEnforceSlots('):test.index('\nfunc round06Task(')]
def strip(t):return re.sub(r'\s+','',re.sub(r'//[^\n]*','',t))
assert strip(old.replace('semanticReuseEnforceSlots','round06LegacyEnforceSlots'))==strip(oracle)
pure=b[b.index('func semanticReuseHardSlotFacts('):b.index('\nfunc semanticReuseAnswerContract(')]
assert all(x not in pure for x in ('time.','context.','store.','http.','go func','ExpiresAt','reuseGeneration','finalFence'))
(OUT/'query-facts.patch').write_text(''.join(patch),encoding='utf-8',newline='')
result=dict(status='STATIC_PATCH_AND_FROZEN_ORACLE_PASS_NOT_COMPILED',parent_patch_sha256=hashlib.sha256((PAR/'observation.patch').read_bytes()).hexdigest(),patch_sha256=hashlib.sha256((OUT/'query-facts.patch').read_bytes()).hexdigest(),changes=changes,checks=['All8 sealed observation parent files hash-match','Only3 assigned M8/doc files changed','Lookup body restores exactly with only lazy-state/call substitutions removed','Independent legacy test oracle matches sealed old algorithm','Prepared cache contains only owned facts map/bool; no clock/store/candidate state'],Go='NOT_RUN',HTTP='NOT_RUN',performance='NOT_RUN')
(OUT/'STATIC-CHECKS.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
