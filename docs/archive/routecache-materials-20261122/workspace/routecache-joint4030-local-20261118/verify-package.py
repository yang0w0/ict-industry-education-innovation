"""Verify the sealed local candidate before any server operation."""
import hashlib,json,pathlib

root=pathlib.Path(__file__).resolve().parent
manifest=json.loads((root/'package-manifest.json').read_text())
for name,digest in manifest['files'].items():
 path=(root/name).resolve()
 assert path.is_relative_to(root), 'Path outside package'
 assert hashlib.sha256(path.read_bytes()).hexdigest()==digest, name
receipt=json.loads((root/'build-receipt.json').read_text())
assert manifest['files']['gateway-candidate']==receipt['binary_sha256']
data=(root/'gateway-candidate').read_bytes()[:20]
assert data[:6]==b'\x7fELF\x02\x01' and int.from_bytes(data[18:20],'little')==62
print(json.dumps({'passed':True,'verified_files':len(manifest['files']),'binary_sha256':receipt['binary_sha256'],'server_started':False,'real_model_performance':False}))
