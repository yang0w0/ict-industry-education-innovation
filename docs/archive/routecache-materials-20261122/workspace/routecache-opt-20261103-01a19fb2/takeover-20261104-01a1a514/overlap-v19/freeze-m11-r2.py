from pathlib import Path
import difflib
import hashlib
import json
import sys

source=Path(sys.argv[1]).resolve(strict=True)
here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
prior=json.loads((here/'m11-source-freeze-v19.json').read_text('utf-8'))
names=list(prior['source_files'])
out=here/'m11-source-freeze-v19-r2.json'
copyroot=here/'frozen-v19-r2-source'
if out.exists() or copyroot.exists():raise RuntimeError('Preserve existing r2 freeze')
green=here/'independent-overlay-green-r2'
binding=json.loads((green/'binding-before.json').read_text('utf-8'))
current={n:sha(source/n) for n in names}
if current!=binding['actual_source_sha256']:raise RuntimeError('Sources changed after same-fixture green')
if sha(green/'independent_overlap_review_test.go')!=binding['original_fixture_sha256']:raise RuntimeError('Independent fixture drift')
for name,digest in prior['source_files'].items():
    if sha(here/'frozen-v19-source'/name)!=digest:raise RuntimeError('Original failed v19 source changed')
patches={}
for label,original in [('v19',here/'frozen-v19-source'),('v18',here/'before')]:
    pieces=[]
    for name in names:
        old=original/name
        before=old.read_text('utf-8').splitlines(keepends=True) if old.exists() else []
        after=(source/name).read_text('utf-8').splitlines(keepends=True)
        pieces.extend(difflib.unified_diff(before,after,fromfile='a/'+name if old.exists() else '/dev/null',tofile='b/'+name))
    path=here/f'm11-{label}-to-v19-r2.patch'
    with path.open('x',encoding='utf-8',newline='\n') as handle:handle.write(''.join(pieces))
    patches[label]={'path':str(path),'sha256':sha(path)}
copyroot.mkdir()
for name in names:
    target=copyroot/name
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb') as f:f.write((source/name).read_bytes())
    if sha(target)!=current[name]:raise RuntimeError('r2 full-copy mismatch')
paths=['m11-source-freeze-v19.json','v19-independent-rejection-001.json',
       'independent-overlay-red-v19/go-test-002.log',
       'independent-overlay-green-r2/overlay.json','independent-overlay-green-r2/binding-before.json',
       'independent-overlay-green-r2/independent_overlap_review_test.go',
       'independent-overlay-green-r2/go-test-001.log','api-package-r2-001.log']
value={'schema':'M11_overlap_source_freeze_v19_r2','source_root':str(source),'source_files':current,
       'full_source_copy':str(copyroot),'patches':patches,
       'v19_failed_frozen_source_sha256':prior['source_files'],'original_v19_retained':True,
       'fixes':['Own Response before first Do; panic cleanup closes response before work/inflight release',
                'Discarded/clientcancel/retry/sendErr responses close before accounting release',
                'Only cancellation-derived errors with the cache-winner cause are neutral; concurrent real faults remain real',
                'Cancel an uncommitted routing lease when a cache HIT returns early'],
       'verification':{'same_independent_actual_handler_overlay':{'exit_code':0,'tests':3,'seconds':0.060,
           'fixture_sha256':binding['original_fixture_sha256'],'log':'independent-overlay-green-r2/go-test-001.log'},
           'ordinary_API_package':{'exit_code':0,'seconds':3.239,'log':'api-package-r2-001.log'},
           'race':'not run on r2; prior v19 startup execution error is preserved separately; not a pass'},
       'evidence_sha256':{n:sha(here/n) for n in paths},'independent_final_review_pending':True,
       'scope':'New HIT/unused-response lifecycle and error attribution. Do/Close is local ownership closure; remote work end/fullHTTP release remain unknown. Inherited stream-loop cancellation is not newly certified.',
       'native_load':False,'performance_valid':False,'formal_pairs_added':0,'frozen_do_not_edit':True}
with out.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'manifest':str(out),'sha256':sha(out),'source_files':current,'patches':patches}))
