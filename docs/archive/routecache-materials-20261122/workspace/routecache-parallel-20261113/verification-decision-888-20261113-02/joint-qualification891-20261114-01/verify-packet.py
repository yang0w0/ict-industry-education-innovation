from pathlib import Path
import hashlib,json,sys,zipfile
root=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
manifest=json.loads((root/'MANIFEST-SHA256.json').read_text(encoding='utf-8'))
for name,row in manifest['files'].items():
 p=(root/name).resolve();assert p.is_relative_to(root) and p.stat().st_size==row['bytes'] and sha(p)==row['sha256'],name
seal=json.loads((root/'SEALED-RECEIPT.json').read_text(encoding='utf-8'));assert sha(root/'MANIFEST-SHA256.json')==seal['manifest_sha256']
refs=json.loads((root/'SOURCE-AND-EVIDENCE-INDEX.json').read_text(encoding='utf-8'))['references']
if '--external' in sys.argv:
 for row in refs:
  p=Path(row['path']);assert p.is_file() and p.stat().st_size==row['bytes'] and sha(p)==row['sha256'],row['label']
print(json.dumps({'status':'PASS_JOINT_PACKET_INTEGRITY_ONLY','payload_files':len(manifest['files']),'external_references_verified':len(refs) if '--external' in sys.argv else 0,'native_reexecution':False}))
