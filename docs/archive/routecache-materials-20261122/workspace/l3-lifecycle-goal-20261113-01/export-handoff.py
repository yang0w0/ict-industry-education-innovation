"""Export archive-bound source and a portable patch; never read mutable source."""
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import benchlib as b

version=sys.argv[1] if len(sys.argv)>1 else 'v1'
qualified=b.ROOT/'qualified'/version
binding=b.a.read(qualified/'QUALIFIED.json')
baseline=b.a.read(b.ROOT/'baseline-source.json')
out=b.ROOT/'handoff'/(sys.argv[2] if len(sys.argv)>2 else version)
out.mkdir(parents=True,exist_ok=False)
old_archive=b.ROOT.parent/'l3-tail-fix-20261113-01/tested-source-49bb5caf.zip'
names=set(baseline)|{name for name in binding['source_sha256'] if name.endswith('.go') and name.startswith(('internal/','cmd/'))}
names.update(name for name in binding['source_sha256'] if name.startswith('internal/cache/testdata/'))
modified=[]
with zipfile.ZipFile(old_archive) as old, zipfile.ZipFile(qualified/'tested-source.zip') as new:
    with zipfile.ZipFile(out/'source.zip','x',zipfile.ZIP_DEFLATED) as archive, (out/'changes.patch').open('x',encoding='utf-8',newline='\n') as patch:
        for name in sorted(names):
            data=new.read(name)
            assert hashlib.sha256(data).hexdigest()==binding['source_sha256'][name]
            archive.writestr(name,data)
            previous=old.read(name) if name in baseline else b''
            if previous==data:continue
            modified.append(name)
            before=previous.decode('utf-8').replace('\r\n','\n').splitlines(keepends=True)
            after=data.decode('utf-8').replace('\r\n','\n').splitlines(keepends=True)
            for line in difflib.unified_diff(before,after,fromfile='a/'+name if name in baseline else '/dev/null',tofile='b/'+name):
                patch.write(line if line.endswith('\n') else line+'\n\\ No newline at end of file\n')
    check=out/'apply-check'
    check.mkdir()
    for name in baseline:
        target=check/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(old.read(name))
# Strict LF patch context first needs verified CRLF baseline normalization.
preparation={}
for name in modified:
    if name not in baseline:continue
    target=check/name
    data=target.read_bytes()
    if b'\r\n' not in data:continue
    normalized=data.replace(b'\r\n',b'\n')
    preparation[name]=dict(original_sha256=hashlib.sha256(data).hexdigest(),normalized_sha256=hashlib.sha256(normalized).hexdigest())
    target.write_bytes(normalized)
b.save(out/'baseline-newline-preparation.json',preparation)
(out/'prepare-baseline-newlines.py').write_text('''import hashlib,json,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve()
rules=json.loads(Path(__file__).with_name('baseline-newline-preparation.json').read_text(encoding='utf-8'))
for name,rule in rules.items():
    target=(root/name).resolve()
    assert target.is_relative_to(root)
    data=target.read_bytes()
    assert hashlib.sha256(data).hexdigest()==rule['original_sha256'],name
    normalized=data.replace(b'\\r\\n',b'\\n')
    assert hashlib.sha256(normalized).hexdigest()==rule['normalized_sha256'],name
    target.write_bytes(normalized)
''',encoding='utf-8')

git=['git','-c','core.autocrlf=false','-c','core.eol=lf','apply']
result=subprocess.run([*git,'--check',str(out/'changes.patch')],cwd=check,capture_output=True,text=True,encoding='utf-8')
(out/'apply-check.log').write_text(result.stdout+result.stderr,encoding='utf-8')
assert result.returncode==0,result.stderr
result=subprocess.run([*git,str(out/'changes.patch')],cwd=check,capture_output=True,text=True,encoding='utf-8')
assert result.returncode==0,result.stderr
eol={}
with zipfile.ZipFile(out/'source.zip') as archive:
    for name in names:
        if b.a.sha(check/name)==binding['source_sha256'][name]:continue
        data=(check/name).read_bytes();expected=archive.read(name)
        normalized=data.replace(b'\r\n',b'\n')
        assert normalized==expected.replace(b'\r\n',b'\n'),name
        assert expected==normalized.replace(b'\n',b'\r\n'),name
        eol[name]=dict(newline='CRLF',normalized_sha256=hashlib.sha256(normalized).hexdigest())
        (check/name).write_bytes(expected)
assert all(b.a.sha(check/name)==binding['source_sha256'][name] for name in names)
b.save(out/'newline-restoration.json',eol)
(out/'restore-newlines.py').write_text('''import hashlib,json,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve()
rules=json.loads(Path(__file__).with_name('newline-restoration.json').read_text(encoding='utf-8'))
for name,rule in rules.items():
    target=(root/name).resolve()
    assert target.is_relative_to(root)
    data=target.read_bytes().replace(b'\\r\\n',b'\\n')
    assert hashlib.sha256(data).hexdigest()==rule['normalized_sha256'],name
    target.write_bytes(data.replace(b'\\n',b'\\r\\n'))
''',encoding='utf-8')
b.save(out/'EXPORT.json',dict(version=version,baseline_source_zip_sha256=b.a.sha(old_archive),candidate_binary_sha256=binding['binary_sha256'],
    candidate_source_zip_sha256=b.a.sha(out/'source.zip'),patch_sha256=b.a.sha(out/'changes.patch'),files=len(names),modified=modified,
    patch_applies_and_reproduces_archive_with_newline_restoration=True,apply_command=[*git,str(out/'changes.patch')],
    prepare_command=['python','prepare-baseline-newlines.py','<absolute-frozen-baseline-root>'],baseline_newline_preparation=preparation,
    restore_command=['python','restore-newlines.py','<absolute-patched-source-root>'],newline_only_restoration=eol,
    full_checks=binding['full_checks'],race_receipt=binding['race_check'],
    scope='Complete cache-task source; experimental eviction/query_memo default off. Not a separately isolated warm-only change. Enabled candidate health must be checked separately.'))
print(json.dumps(dict(version=version,source_files=len(names),changed=len(modified),patch_verified=True,source_sha256=b.a.sha(out/'source.zip'))))
