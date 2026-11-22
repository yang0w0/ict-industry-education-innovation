from pathlib import Path
import hashlib
import json
import sys

here=Path(__file__).resolve().parent
source=Path(sys.argv[1]).resolve(strict=True)
old=here/'independent-overlay-red-v19'
out=here/'independent-overlay-green-r2'
out.mkdir(exist_ok=False)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
names=list(json.loads((here/'m11-source-freeze-v19.json').read_text('utf-8'))['source_files'])
overlay={}
for name in names:
    target=out/name.replace('/','__')
    target.write_bytes((source/name).read_bytes())
    if name=='internal/api/semantic_overlap.go':
        text=target.read_text('utf-8')
        anchor='func newSemanticOverlap(ctx context.Context, lookup func() cache.SemanticLookupResult, cancel context.CancelFunc) *semanticOverlap {\n'
        if text.count(anchor)!=1:raise RuntimeError('Test-only callback hook anchor changed')
        text=text.replace(anchor,anchor+'\tif independentReviewLookupOverride != nil { lookup = independentReviewLookupOverride }\n')
        text+='\nvar independentReviewLookupOverride func() cache.SemanticLookupResult\n'
        target.write_text(text,'utf-8',newline='\n')
    overlay[str(source/name)]=str(target)
fixture=old/'independent_overlap_review_test.go'
(out/fixture.name).write_bytes(fixture.read_bytes())
overlay[str(source/'internal/api'/fixture.name)]=str(out/fixture.name)
(out/'overlay.json').write_text(json.dumps({'Replace':overlay},ensure_ascii=False,indent=2)+'\n','utf-8')
receipt={'schema':'same_independent_handler_fixture_new_r2_overlay','original_fixture_sha256':sha(fixture),
         'copied_fixture_sha256':sha(out/fixture.name),'actual_source_sha256':{n:sha(source/n) for n in names},
         'overlay_sha256':sha(out/'overlay.json'),'overlay_file_sha256':{p.name:sha(p) for p in out.iterdir() if p.is_file()},
         'test_only_hook':'Only the callback passed to newSemanticOverlap can be replaced for the actual-handler panic fixture; no M8 code or production hook changed.',
         'original_red_retained':True,'native_load':False}
(out/'binding-before.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n','utf-8')
print(json.dumps({'overlay':str(out/'overlay.json'),'same_fixture_sha256':sha(fixture)}))
