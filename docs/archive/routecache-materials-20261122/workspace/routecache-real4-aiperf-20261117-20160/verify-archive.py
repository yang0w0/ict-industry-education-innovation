import hashlib,json,pathlib,tarfile,time
R=pathlib.Path(__file__).resolve().parent;p=R/'原始证据.tar.gz';receipt=json.loads((R/'archive-receipt.json').read_text())
with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
assert h==receipt['sha256'];assert p.stat().st_size==receipt['bytes']
found={};manifest=None
with tarfile.open(p,mode='r|gz') as archive:
 for entry in archive:
  parts=pathlib.PurePosixPath(entry.name).parts
  assert entry.isfile() and parts[0]==R.name and '..' not in parts and not entry.name.startswith('/')
  rel='/'.join(parts[1:]);assert not any(x.startswith('private-') or x=='.env' for x in parts)
  stream=archive.extractfile(entry)
  if rel=='file-manifest.json':manifest=json.load(stream);continue
  digest=hashlib.sha256()
  while b:=stream.read(1024*1024):digest.update(b)
  found[rel]={'bytes':entry.size,'sha256':digest.hexdigest()}
assert manifest is not None
expected={x['path']:{k:x[k] for k in ['bytes','sha256']} for x in manifest['files']}
assert found==expected
report=R/'完整报告.txt'
assert hashlib.sha256(report.read_bytes()).hexdigest()==found['完整报告.txt']['sha256']
result={'verified_unix':time.time(),'archive_sha256':h,'archive_bytes':p.stat().st_size,'file_count':len(found),'all_file_hashes_verified':True,'standalone_report_matches_archive':True,'private_process_environments_excluded':True,'remote_receipt':receipt['archive']}
(R/'本地证据校验.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False))
