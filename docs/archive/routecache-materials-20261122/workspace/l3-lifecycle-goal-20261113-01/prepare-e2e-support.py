"""Recover actual structure-support files from the original frozen v1 workspace."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
from urllib.parse import unquote, urlsplit
import zipfile

root=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
sha=lambda raw:hashlib.sha256(raw).hexdigest()
v1=root/'qualified/v1'
old=read(v1/'QUALIFIED.json')
archive=v1/'tested-source.zip'
assert sha(archive.read_bytes())==old['source_zip_sha256']
native=set(read(root/'qualified/v6-publication-wait/QUALIFIED.json')['source_sha256'])
raw=(root/'repository-e2e-02/run-all.log').read_bytes()
log=raw.decode('utf-8',errors='replace')
needed=set(re.findall(r'缺少 agent 入口文件[：:]\s*([^\r\n]+)',log))
needed.update(re.findall(r'解析后为 ([^\r\n]+?)。',log))
needed={name.replace('\\','/').strip() for name in needed}
assert len(needed)==18,needed  # 25 errors include repeated references to these 18 targets.
support={}
unresolved=set()
with zipfile.ZipFile(archive) as frozen:
    available=set(frozen.namelist())
    queue=list(needed)
    visited=set()
    while queue:
        name=queue.pop()
        if name in visited or name in native:continue
        visited.add(name)
        if name not in available:
            if not any(p.startswith(name.rstrip('/')+'/') for p in available):unresolved.add(name)
            continue
        data=frozen.read(name)
        assert sha(data)==old['source_sha256'][name]
        support[name]=data
        if name.endswith(('.md','.mdc')):
            body=data.decode('utf-8-sig')
            for target in re.findall(r'!?\[[^\]]*\]\(([^\s)]+)',body):
                target=target.strip('<>')
                parts=urlsplit(target)
                if parts.scheme or parts.netloc or not parts.path or parts.path.startswith('/'):continue
                resolved=posixpath.normpath(str(PurePosixPath(name).parent/unquote(parts.path)))
                if resolved=='..' or resolved.startswith('../'):continue
                # Only real files in the original frozen workspace are added.
                if resolved in available:queue.append(resolved)
                elif not any(p.startswith(resolved.rstrip('/')+'/') for p in available):unresolved.add(resolved)
out=root/'handoff/v6-structure-support-01'
out.mkdir(exist_ok=False)
with zipfile.ZipFile(out/'source-support.zip','x',compression=zipfile.ZIP_DEFLATED) as target:
    for name,data in sorted(support.items()):target.writestr(name,data)
receipt=dict(original_v1_source_zip_sha256=old['source_zip_sha256'],v6_native_files_unchanged=True,
    files_sha256={name:sha(data) for name,data in sorted(support.items())},initial_missing_targets=sorted(needed),
    unresolved_link_targets=sorted(unresolved),support_zip_sha256=sha((out/'source-support.zip').read_bytes()),
    scope='Real unchanged support files only, recovered from frozen initial 1219-file workspace; does not replace any v6 native-source byte. NOT yet structure-tested.')
(out/'SUPPORT.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(dict(initial_missing=len(needed),support_files=len(support),unresolved=sorted(unresolved))))
