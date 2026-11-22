from pathlib import Path
import csv,ctypes,hashlib,json
OUT=Path(__file__).resolve().parent
original=OUT.parent/'routecache-stock/cache-files.csv'
with original.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
known={r['path'].casefold() for r in rows}
cache=OUT.parent.parent/'c32-online-epochs-candidate-20261106/scratch/go-cache'
paths=sorted(p for p in cache.rglob('*') if p.is_file() and str(p).casefold() not in known)
k=ctypes.WinDLL('kernel32',use_last_error=True)
k.CreateFileW.argtypes=[ctypes.c_wchar_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p]
k.CreateFileW.restype=ctypes.c_void_p
k.CloseHandle.argtypes=[ctypes.c_void_p]
class Standard(ctypes.Structure):_fields_=[('allocation',ctypes.c_int64),('end',ctypes.c_int64),('links',ctypes.c_uint32),('deleted',ctypes.c_ubyte),('directory',ctypes.c_ubyte)]
k.GetFileInformationByHandleEx.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_void_p,ctypes.c_uint32]
extra=[]
for p in paths:
    before=p.stat();h=k.CreateFileW(str(p),0x80,7,None,3,0,None)
    assert h not in (None,ctypes.c_void_p(-1).value),ctypes.get_last_error()
    info=Standard()
    try:assert k.GetFileInformationByHandleEx(h,1,ctypes.byref(info),ctypes.sizeof(info)),ctypes.get_last_error()
    finally:k.CloseHandle(h)
    digest=hashlib.sha256(p.read_bytes()).hexdigest();after=p.stat()
    stable=(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns)
    assert stable
    extra.append({'path':str(p),'logical_bytes':after.st_size,'allocated_bytes':info.allocation,'device':after.st_dev,'inode':after.st_ino,
        'links':after.st_nlink,'mtime_ns':after.st_mtime_ns,'attributes':after.st_file_attributes,'sha256':digest,'stable_during_hash':True,
        'classification':'rebuildable Go build/test result cache; not module source or runtime dependency'})
result={'existing_inventory':str(original),'existing_files':len(rows),'new_files':extra,'new_count':len(extra),
    'new_logical_bytes':sum(e['logical_bytes'] for e in extra),'new_allocated_bytes':sum(e['allocated_bytes'] for e in extra),
    'scope':'only targeted existing GOCACHE; no fullstock inventory','actions_performed':[]}
(OUT/'new-cache-files.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
if extra:
    with (OUT/'new-cache-files.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=extra[0].keys());writer.writeheader();writer.writerows(extra)
print(json.dumps({'existing_files':len(rows),'new_count':len(extra),'new_logical_bytes':result['new_logical_bytes'],'new_allocated_bytes':result['new_allocated_bytes']}))
