"""Byte-exact, one-file-at-a-time archive of this closed four-arm campaign."""
from pathlib import Path
import gzip,hashlib,json,shutil,time,importlib.util
import psutil
import sys

HERE=Path(__file__).resolve().parent
SUITE=HERE.parent
sys.path.insert(0,str(SUITE))
_paths_spec=importlib.util.spec_from_file_location('_contract2_formal_paths',SUITE/'paths.py')
paths=importlib.util.module_from_spec(_paths_spec);sys.modules[_paths_spec.name]=paths;_paths_spec.loader.exec_module(paths)
CAMPAIGN=paths.FORMAL_ROOT
MAX_SOURCE=49152000  # preserved single-target forecast envelope

def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def inside(path,root):
    path=Path(path).resolve(strict=True)
    if not path.is_relative_to(root) or path.is_symlink():raise ValueError('Outside exact owned archive root')
    for parent in (path,*path.parents):
        if getattr(parent.stat(),'st_file_attributes',0)&1024:raise ValueError('Reparse archive path')
        if parent==root:break
    return path
def closed_producers(root,stackbase):
    row=read(stackbase/'role-closed.json')
    if row.get('closed') is not True or row.get('surviving_owned_pids') or row.get('error'):raise RuntimeError('Exact producer closure required')
    records=list(row['processes'])
    names={r.get('name') for r in records}
    if not {'mock','mock-slow','gateway','qdrant','embedding','reranker'}<=names:raise RuntimeError('All six owned roles required')
    for path in (root/'batches/c032-gateway/artifacts/native-service-identity-v1').glob('*.json'):
        records.append(read(path))
    for r in records:
        try:
            p=psutil.Process(r['pid'])
            if abs(p.create_time()-r['create_time'])<.001 and p.is_running():raise RuntimeError('Owned producer still live')
        except psutil.NoSuchProcess:pass
    return records
def archive(root,stackbase):
    root=Path(root).resolve(strict=True);stackbase=Path(stackbase).resolve(strict=True)
    if root.parent!=CAMPAIGN.resolve(strict=True) or root.name not in {'a01','a02','a03','a04'} or stackbase!=root/'c032/nt':raise ValueError('Four exact new campaign roots only')
    processes=closed_producers(root,stackbase)
    drain=read(root/'batches/c032-gateway/dual-backend-quiescence.json')
    if drain.get('passed') is not True or drain.get('before_stop') is not True:raise RuntimeError('No pre-stop dual drain')
    from archive_replace import LockedFile
    selected=[]
    selected.extend(p for p in (stackbase/'dependencies/qdrant-storage').rglob('*') if p.is_file())
    batch=root/'batches/c032-gateway'
    selected.extend(batch.glob('resources.jsonl'));selected.extend(batch.glob('*inventory*.jsonl'))
    selected.extend((batch/'artifacts/native-record-end-v1').glob('*.jsonl'))
    selected.extend((root/'c032').glob('*inventory*.jsonl'))
    entries=[];retained=[]
    for candidate in sorted(set(selected)):
        path=inside(candidate,root);stat=path.stat()
        if stat.st_nlink!=1:raise RuntimeError('Do not replace a shared physical file')
        with path.open('rb') as stream:
            if stream.read(2)==b'\x1f\x8b':continue
        if stat.st_size>MAX_SOURCE:
            retained.append({'path':str(path),'bytes':stat.st_size,'reason':'retain_original_above_single_archive_forecast_no_compression_credit'})
            continue
        target=path.with_name(path.name+'.gz')
        if target.exists():raise FileExistsError('Archive target already exists')
        with LockedFile(path,delete=True) as locked:
            rawsha=hashlib.file_digest(locked.stream,'sha256').hexdigest();locked.stream.seek(0)
            with target.open('xb') as output,gzip.GzipFile(filename='',fileobj=output,mode='wb',compresslevel=6,mtime=0) as compressed:
                shutil.copyfileobj(locked.stream,compressed,1024**2)
            with gzip.open(target,'rb') as recovered:restored=hashlib.file_digest(recovered,'sha256').hexdigest()
            if restored!=rawsha:raise RuntimeError('Closed archive byte roundtrip failed')
            entries.append({'source':str(path),'source_sha256':rawsha,'source_bytes':stat.st_size,'source_file_id':[stat.st_dev,stat.st_ino],
                'archive':str(target),'archive_sha256':sha(target),'archive_bytes':target.stat().st_size,'restored_sha256':restored})
            save(root/'tool-evidence-restore-map.json',{'scope':'this_new_closed_fourG_arm_only','entries':entries,'roundtrip_verified':True})
            locked.mark_delete()
    save(root/'closed-archive-receipt.json',{'passed':True,'scope':'new_closed_own_four_gateway_arm_only','process_identities':processes,
        'entries':entries,'retained_without_archive':retained,'single_source_cap_bytes':MAX_SOURCE,'future_compression_credit':0,'at_unix':time.time()})
    return entries
