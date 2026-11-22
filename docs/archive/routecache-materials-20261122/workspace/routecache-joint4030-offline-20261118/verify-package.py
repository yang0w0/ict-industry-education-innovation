import hashlib,json,pathlib
r=pathlib.Path(__file__).resolve().parent
manifest=json.loads((r/'package-manifest.json').read_text())
for name,digest in manifest['files'].items():
 path=(r/name).resolve();assert path.is_relative_to(r.resolve()) and path.is_file(),name
 assert hashlib.sha256(path.read_bytes()).hexdigest()==digest,name
print(json.dumps({'verified_files':len(manifest['files']),'started_services':False,'real_performance_verified':False}))
