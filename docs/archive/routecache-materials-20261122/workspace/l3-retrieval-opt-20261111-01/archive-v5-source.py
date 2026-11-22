"""Preserve the exact measured V5 source before any later source work."""
import json
import hashlib
import zipfile
import harness as h

def main():
    inventory=json.loads((h.OUT/'epoch-v5/source-after.json').read_text(encoding='utf-8'))
    archive=h.OUT/'epoch-v5/source-v5-frozen.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as output:
        for name,item in sorted(inventory.items()):
            source=(h.ROOT/name).resolve();assert source.is_relative_to(h.ROOT.resolve())
            assert h.sha(source)==item['sha256'],name
            output.write(source,arcname=name)
    with zipfile.ZipFile(archive) as source:
        assert source.testzip() is None and set(source.namelist())==set(inventory)
        for name,item in inventory.items():assert hashlib.sha256(source.read(name)).hexdigest()==item['sha256'],name
    receipt=dict(source_inventory_sha256=h.sha(h.OUT/'epoch-v5/source-after.json'),
        archive=str(archive),archive_sha256=h.sha(archive),files=len(inventory),full_archive_content_exact=True)
    with (h.OUT/'epoch-v5/source-v5-frozen-archive.json').open('x',encoding='utf-8') as stream:json.dump(receipt,stream,indent=2)
    print(json.dumps(receipt))

if __name__=='__main__':main()
