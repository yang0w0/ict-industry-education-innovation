import hashlib,json,tarfile,difflib,sys
from pathlib import Path
repo=Path(sys.argv[1]); root=Path(__file__).resolve().parent
old=root.parent/'v5-tail-race'
before=json.loads((old/'build-receipt.json').read_text())['source_files']
after=json.loads((root/'build-receipt.json').read_text())['source_files']
changed=[p for p in sorted(after) if before.get(p)!=after[p]]
patch=[]
with tarfile.open(old/'core-source.tar.gz','r:gz') as archive:
    names=set(archive.getnames())
    for p in changed:
        original=archive.extractfile(p).read().decode('utf-8').replace('\r\n','\n').splitlines(keepends=True) if p in names else []
        current=(repo/p).read_text(encoding='utf-8').splitlines(keepends=True)
        patch.extend(difflib.unified_diff(original,current,fromfile='a/'+p if original else '/dev/null',tofile='b/'+p))
(root/'production-v5-to-v6.patch').write_bytes(''.join(patch).encode('utf-8'))
(root/'changed-production.json').write_text(json.dumps({'baseline':'frozen V5 source; not claimed historically optimal','files':changed},indent=2),encoding='utf-8')
print(json.dumps({'changed_production_files':len(changed),'patch_bytes':(root/'production-v5-to-v6.patch').stat().st_size}))
