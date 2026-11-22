import hashlib,json,pathlib,sys,tarfile
for raw in sys.argv[1:]:
 R=pathlib.Path(raw);receipt=json.loads((R/'archive-receipt.json').read_text());archive=R/'c64-evidence.tar.gz'
 assert hashlib.sha256(archive.read_bytes()).hexdigest()==receipt['archive_sha256']
 with tarfile.open(archive) as t:
  manifest=json.load(t.extractfile('file-manifest.json'))
  for name,expected in manifest.items():
   data=t.extractfile(name).read()
   assert len(data)==expected['bytes'] and hashlib.sha256(data).hexdigest()==expected['sha256'],name
 result={'archive_sha256_matched':True,'file_hashes_verified':len(manifest),'all_matched':True}
 (R/'archive-validation.json').write_text(json.dumps(result,indent=2));print(R.name,json.dumps(result))
