"""Hash and archive reviewed delivery files, excluding live runtime state."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path


def main():
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);a=p.parse_args()
    root=a.folder.resolve();hashes={}
    for file in sorted(root.rglob('*')):
        relative=file.relative_to(root)
        if not file.is_file() or file.name=='SHA256SUMS.json' or set(relative.parts)&{'tmp','__pycache__'}:continue
        digest=hashlib.sha256()
        with file.open('rb') as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
        hashes[str(relative).replace('\\','/')]=digest.hexdigest()
    manifest=root/'SHA256SUMS.json';manifest.write_text(json.dumps(hashes,indent=2),encoding='utf-8')
    output=root.with_suffix('.zip')
    with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED,compresslevel=5) as archive:
        for name in [*hashes,'SHA256SUMS.json']:archive.write(root/name,root.name+'/'+name)
    with zipfile.ZipFile(output) as archive:
        bad=archive.testzip()
        if bad:raise RuntimeError('corrupt archive: '+bad)
    print(json.dumps({'folder':str(root),'zip':str(output),'files':len(hashes)+1,'bytes':output.stat().st_size,'crc_valid':True}))


if __name__=='__main__':main()
