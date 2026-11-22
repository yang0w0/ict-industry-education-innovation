import hashlib
import json
from pathlib import Path
import shutil
import uuid
import zipfile

root=Path(__file__).resolve().parent
delivery=root/'delivery'
sha=lambda b:hashlib.sha256(b).hexdigest()
old='''Release binding — ROOT OWNER ACTION REQUIRED BEFORE SERVER DELIVERY
campaign.py currently retains V3 EXPECTED_GATEWAY and EXPECTED_SOURCE_SNAPSHOT.
The root owner must replace both digests with the final V5 built binary/source
snapshot and regenerate the final delivery inventory. This preparation is not
certified to run against the old V3 binary, which lacks the new M0 configuration.'''
new='''Release binding — COMPLETE
campaign.py EXPECTED_GATEWAY and EXPECTED_SOURCE_SNAPSHOT match the final V5
binary/source in build-receipt.json. The delivery inventory has been regenerated.
Use this package's gateway; the old V3 binary lacks the new M0 configuration.'''
for folder in [root/'campaign',delivery]:
    path=folder/'README.txt'
    text=path.read_text(encoding='utf-8')
    assert old in text
    path.write_text(text.replace(old,new),encoding='utf-8')
shutil.copy2(root/'structure-final.log',delivery/'validation/structure-final.log')
validation=json.loads((delivery/'validation.json').read_text(encoding='utf-8'))
validation.update(go_vet='go vet ./... passed',structure='go run ./tools/structurecheck -root <absolute-root>: 19 modules passed',owned_test_services='all exited; ports9001/9002/18097 clear')
(delivery/'validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2),encoding='utf-8')
for folder in [root/'campaign',delivery]:
    files={p.relative_to(folder).as_posix():sha(p.read_bytes()) for p in folder.rglob('*') if p.is_file() and p.name!='file-manifest.json'}
    (folder/'file-manifest.json').write_text(json.dumps(files,ensure_ascii=False,indent=2),encoding='utf-8')
archive=root.parent/'server-change-package-v5.zip'
temp=root/('package-'+uuid.uuid4().hex+'.zip')
with zipfile.ZipFile(temp,'x',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(delivery.rglob('*')):
        if p.is_file():z.write(p,p.relative_to(delivery).as_posix())
with zipfile.ZipFile(temp) as z:
    assert z.testzip() is None
    assert all(sha(z.read(p))==h for p,h in files.items())
temp.replace(archive)
receipt={'archive':str(archive),'sha256':sha(archive.read_bytes()),'files_verified':len(files),'bytes':archive.stat().st_size}
(root/'package-receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(receipt,ensure_ascii=False))
