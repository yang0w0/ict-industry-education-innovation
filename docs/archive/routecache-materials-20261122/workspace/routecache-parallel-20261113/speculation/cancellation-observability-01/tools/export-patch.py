"""Export only the diagnostic diff against the verified sealed source map."""
import difflib
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def main():
    baseline=json.loads((ROOT/'BASELINE.json').read_text('utf-8'))
    source=ROOT/'source';owner=Path(baseline['owner']);patch=[];changed=[]
    for p in sorted(source.rglob('*')):
        if not p.is_file():continue
        rel=p.relative_to(source).as_posix();data=p.read_bytes();sha=hashlib.sha256(data).hexdigest()
        if baseline['source_sha256'].get(rel)==sha:continue
        old=owner/rel
        if rel in baseline['source_sha256']:
            assert hashlib.sha256(old.read_bytes()).hexdigest()==baseline['source_sha256'][rel], 'owning baseline drift: '+rel
            old_text=old.read_text('utf-8-sig').splitlines(keepends=True)
            old_name='a/'+rel
        else:old_text=[];old_name='/dev/null'
        new_text=p.read_text('utf-8-sig').splitlines(keepends=True)
        patch.extend(difflib.unified_diff(old_text,new_text,fromfile=old_name,tofile='b/'+rel))
        changed.append(dict(path=rel,sha256=sha,baseline_sha256=baseline['source_sha256'].get(rel)))
    production=[x['path'] for x in changed if x['path'].endswith('.go') and not x['path'].endswith('_test.go')]
    assert all(p.startswith(('services/mock-backend/','internal/backend/mock_trace_clock')) for p in production)
    (ROOT/'changes.patch').write_text(''.join(patch),encoding='utf-8',newline='')
    (ROOT/'PATCH-MANIFEST.json').write_text(json.dumps(dict(changed=changed,production_scope=production,
        strategy_change=False,default_lifecycle_trace=False,baseline=baseline['integration_map_sha256']),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    # Archive is a source/test fixture snapshot, without build/cache/native output.
    with zipfile.ZipFile(ROOT/'source.zip','w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(source.rglob('*')):
            if p.is_file():z.write(p,p.relative_to(source).as_posix())
    receipt=dict(changed_files=len(changed),patch_sha256=hashlib.sha256((ROOT/'changes.patch').read_bytes()).hexdigest(),
        source_zip_sha256=hashlib.sha256((ROOT/'source.zip').read_bytes()).hexdigest())
    (ROOT/'EXPORT.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(receipt))


if __name__=='__main__':main()
