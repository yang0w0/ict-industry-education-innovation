"""Exact-plan, sequential Windows archive/restore. No path unlink or cache action.

Real mutation requires the pinned current authorization and --execute. Tests use
only explicit synthetic entries under this tool's fixture directory.
"""
from __future__ import annotations
import argparse, ctypes, gzip, hashlib, json, msvcrt, os, platform, shutil, sys, time, uuid, zlib
from ctypes import wintypes as W
from pathlib import Path
from contextlib import ExitStack
from collections import deque

HERE = Path(__file__).resolve().parent
EXECUTION = HERE.parent
ROOT = EXECUTION.parent
APPROVED_PLAN_SHA = '665d72da8d2f683b73e052bfb9a96a759182d706b3dc5e26b7e9f50b46f55e69'
APPROVED_INDEX_SHA = 'f9a7a89df73bfdc613232949f88e07535898996ed1b79a83ef23adde760922e9'
CHUNK = 1024 * 1024
EPOCH_TICKS = 116444736000000000
INVALID = ctypes.c_void_p(-1).value
GR, GW, DELETE = 0x80000000, 0x40000000, 0x10000
FILE_READ = 0x120089
K = ctypes.WinDLL('kernel32', use_last_error=True)
K.CreateFileW.argtypes = [W.LPCWSTR,W.DWORD,W.DWORD,ctypes.c_void_p,W.DWORD,W.DWORD,W.HANDLE]; K.CreateFileW.restype=W.HANDLE
K.CloseHandle.argtypes=[W.HANDLE]; K.CloseHandle.restype=W.BOOL
K.GetFinalPathNameByHandleW.argtypes=[W.HANDLE,W.LPWSTR,W.DWORD,W.DWORD]; K.GetFinalPathNameByHandleW.restype=W.DWORD
K.GetFileInformationByHandleEx.argtypes=[W.HANDLE,ctypes.c_int,ctypes.c_void_p,W.DWORD]; K.GetFileInformationByHandleEx.restype=W.BOOL
K.SetFileInformationByHandle.argtypes=[W.HANDLE,ctypes.c_int,ctypes.c_void_p,W.DWORD]; K.SetFileInformationByHandle.restype=W.BOOL
K.MoveFileExW.argtypes=[W.LPCWSTR,W.LPCWSTR,W.DWORD]; K.MoveFileExW.restype=W.BOOL
K.GetCurrentProcess.restype=W.HANDLE
K.DuplicateHandle.argtypes=[W.HANDLE,W.HANDLE,W.HANDLE,ctypes.POINTER(W.HANDLE),W.DWORD,W.BOOL,W.DWORD]; K.DuplicateHandle.restype=W.BOOL
K.SetFileTime.argtypes=[W.HANDLE,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p]; K.SetFileTime.restype=W.BOOL

class Info(ctypes.Structure):
    _fields_=[('attributes',W.DWORD),('created',W.FILETIME),('accessed',W.FILETIME),('modified',W.FILETIME),('volume',W.DWORD),('sizeHigh',W.DWORD),('sizeLow',W.DWORD),('links',W.DWORD),('indexHigh',W.DWORD),('indexLow',W.DWORD)]
class Standard(ctypes.Structure):
    _fields_=[('allocation',ctypes.c_longlong),('end',ctypes.c_longlong),('links',W.DWORD),('delete_pending',W.BOOLEAN),('directory',W.BOOLEAN)]
K.GetFileInformationByHandle.argtypes=[W.HANDLE,ctypes.POINTER(Info)]; K.GetFileInformationByHandle.restype=W.BOOL
class MemoryStatus(ctypes.Structure):
    _fields_=[('length',W.DWORD),('load',W.DWORD),('total',ctypes.c_ulonglong),('available',ctypes.c_ulonglong),('page_total',ctypes.c_ulonglong),('page_available',ctypes.c_ulonglong),('virtual_total',ctypes.c_ulonglong),('virtual_available',ctypes.c_ulonglong),('extended_available',ctypes.c_ulonglong)]
K.GlobalMemoryStatusEx.argtypes=[ctypes.POINTER(MemoryStatus)];K.GlobalMemoryStatusEx.restype=W.BOOL

class ResourceGuard:
    """Read-only host checks; never reruns the full evidence inventory."""
    def __init__(self):self.last=-1e100;self.samples=deque(maxlen=128);self.failed=None
    def __call__(self):
        if self.failed:raise RuntimeError(self.failed)
        now=time.monotonic()
        if now-self.last<1:return
        state=MemoryStatus();state.length=ctypes.sizeof(state)
        wincheck(K.GlobalMemoryStatusEx(ctypes.byref(state)),'GlobalMemoryStatusEx')
        free=shutil.disk_usage(ROOT).free
        self.samples.append({'at_unix_ns':time.time_ns(),'available_memory_bytes':state.available,'free_disk_bytes':free})
        self.last=now
        if state.available<7*1024**3 or free<32*1024**3:
            self.failed='Live resource guard denied: '+str(self.samples[-1]);raise RuntimeError(self.failed)

def check(ok, message):
    if not ok: raise RuntimeError(message)
def wincheck(ok, message):
    if not ok: raise OSError(ctypes.get_last_error(),message)
def canonical(path): return os.path.normcase(str(Path(path).resolve(strict=True)))
def exists(path):return os.path.lexists(path)
def digest(stream, guard=lambda:None):
    h=hashlib.sha256();n=0
    for block in iter(lambda:stream.read(CHUNK),b''):
        guard();h.update(block);n+=len(block)
    return h.hexdigest(),n
def file_sha(path):
    with Path(path).open('rb') as f:return digest(f)[0]
def pinned_json(path,expected):
    raw=Path(path).read_bytes()
    check(hashlib.sha256(raw).hexdigest()==expected,'Pinned JSON identity changed: '+str(path))
    return json.loads(raw)
def encode(value): return (json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':'))+'\n').encode()
def reject_reparse(path):
    for p in (Path(path),*Path(path).parents):
        if p.exists(): check(not (p.stat(follow_symlinks=False).st_file_attributes&0x400),'Reparse path refused: '+str(p))
def final_path(handle):
    b=ctypes.create_unicode_buffer(32768);n=K.GetFinalPathNameByHandleW(handle,b,len(b),0)
    wincheck(n and n<len(b),'GetFinalPathNameByHandleW')
    return b.value.removeprefix('\\\\?\\')
def handle_info(handle):
    a=Info();b=Standard()
    wincheck(K.GetFileInformationByHandle(handle,ctypes.byref(a)),'GetFileInformationByHandle')
    wincheck(K.GetFileInformationByHandleEx(handle,1,ctypes.byref(b),ctypes.sizeof(b)),'FILE_STANDARD_INFO')
    return {'volume_serial':a.volume,'file_index':(a.indexHigh<<32)|a.indexLow,'hardlink_count':a.links,'source_bytes':(a.sizeHigh<<32)|a.sizeLow,
        'allocated_bytes':b.allocation,'mtime_ns':(((a.modified.dwHighDateTime<<32)|a.modified.dwLowDateTime)-EPOCH_TICKS)*100,
        'delete_pending':bool(b.delete_pending),'directory':bool(b.directory),'attributes':a.attributes}

class ParentGuard:
    """Allow directory use, deny rename/delete of each existing ancestor."""
    def __init__(self,path):self.path=Path(path);self.handles=[]
    def __enter__(self):
        try:
            for p in reversed((self.path,*self.path.parents)):
                reject_reparse(p)
                h=K.CreateFileW(str(p),0x80,3,None,3,0x02000000|0x00200000,None)
                if h==INVALID:raise OSError(ctypes.get_last_error(),'Parent directory guard',str(p))
                self.handles.append(h)
                check(os.path.normcase(str(Path(final_path(h))))==canonical(p),'Parent handle path changed')
            return self
        except BaseException:self.__exit__();raise
    def __exit__(self,*exc):
        for h in reversed(self.handles):K.CloseHandle(h)
        self.handles=[]

class Locked:
    def __init__(self,path,kind):self.path=Path(path);self.kind=kind;self.stream=None;self.handle=None
    def __enter__(self):
        reject_reparse(self.path)
        access,share,create=(GR|DELETE,0,3) if self.kind=='source' else ((GR|GW,1,1) if self.kind=='new_archive' else ((GR|GW,0,1) if self.kind=='new_restore' else ((GR|GW,0,4) if self.kind=='lock' else (GR,1,3))))
        h=K.CreateFileW(str(self.path),access,share,None,create,0x08000000|0x00200000,None)
        if h==INVALID:raise OSError(ctypes.get_last_error(),'Exact protected file handle unavailable',str(self.path))
        self.handle=h
        try:
            check(os.path.normcase(str(Path(final_path(h))))==canonical(self.path),'Handle path mismatch')
            i=handle_info(h);check(not i['directory'] and not (i['attributes']&0x400) and i['hardlink_count']==1 and not i['delete_pending'],'Nonordinary, linked or pending file refused')
            writable=self.kind in ('new_archive','new_restore','lock')
            fd=msvcrt.open_osfhandle(h,(os.O_RDWR if writable else os.O_RDONLY)|os.O_BINARY)
            self.stream=os.fdopen(fd,'r+b' if writable else 'rb',buffering=0)
            return self
        except BaseException:K.CloseHandle(h);self.handle=None;raise
    def info(self):return handle_info(self.handle)
    def sync(self):self.stream.flush();os.fsync(self.stream.fileno())
    def readonly(self):
        """Duplicate with fewer rights before closing writer: no protection gap."""
        duplicate=W.HANDLE();process=K.GetCurrentProcess()
        wincheck(K.DuplicateHandle(process,self.handle,process,ctypes.byref(duplicate),FILE_READ,False,0),'Read-only archive handle duplicate')
        try:
            fd=msvcrt.open_osfhandle(duplicate.value,os.O_RDONLY|os.O_BINARY);reader=os.fdopen(fd,'rb',buffering=0)
        except BaseException:K.CloseHandle(duplicate);raise
        self.stream.close();self.stream=reader;self.handle=duplicate.value;self.kind='archive'
    def mark_delete(self):
        check(self.kind=='source','DELETE is allowed only on the verified original handle')
        flag=W.BOOLEAN(1)
        wincheck(K.SetFileInformationByHandle(self.handle,4,ctypes.byref(flag),ctypes.sizeof(flag)),'Exact handle disposition')
    def set_mtime(self,ns):
        ticks=ns//100+EPOCH_TICKS;value=W.FILETIME(ticks&0xffffffff,ticks>>32)
        wincheck(K.SetFileTime(self.handle,None,None,ctypes.byref(value)),'Restore original mtime')
    def __exit__(self,*exc):
        if self.stream is not None:self.stream.close();self.stream=None;self.handle=None

def atomic_json(path,value):
    """New temp, fsync bytes, atomic write-through rename, then readback."""
    path=Path(path);reject_reparse(path.parent);raw=encode(value)
    temp=path.with_name(path.name+'.writing-'+uuid.uuid4().hex)
    with temp.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    wincheck(K.MoveFileExW(str(temp),str(path),1|8),'Durable metadata replace')
    check(path.read_bytes()==raw,'Durable metadata readback mismatch')
    return hashlib.sha256(raw).hexdigest()
def immutable_json(path,value):
    raw=encode(value);path=Path(path)
    if path.exists():
        with Locked(path,'archive') as f:check(f.stream.read()==raw,'Immutable recovery record conflict')
    else:
        with path.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    return hashlib.sha256(raw).hexdigest()
def verify_source(source,e,guard):
    info=source.info()
    for key in ('volume_serial','file_index','hardlink_count','source_bytes','mtime_ns'):
        check(info[key]==e[key],'Source identity changed: '+key)
    check(info['hardlink_count']==1 and not info['delete_pending'],'Source no longer exclusive ordinary input')
    source.stream.seek(0);check(digest(source.stream,guard)==(e['source_sha256'],e['source_bytes']),'Source SHA/length changed')
    source.stream.seek(0)
    return info
def verify_archive(archive,e,guard):
    archive.stream.seek(0);check(digest(archive.stream,guard)==(e['archive_sha256'],e['archive_bytes']),'Archive compressed SHA/length mismatch')
    archive.stream.seek(0)
    with gzip.GzipFile(fileobj=archive.stream,mode='rb') as decoded:
        check(digest(decoded,guard)==(e['source_sha256'],e['source_bytes']),'Archive full roundtrip SHA/length mismatch')
    archive.stream.seek(0)

def identity(handle):
    info=handle.info()
    return {key:info[key] for key in ('volume_serial','file_index','hardlink_count')}

class CappedWriter:
    def __init__(self,stream,maximum,guard):self.stream=stream;self.maximum=maximum;self.n=0;self.guard=guard
    def write(self,raw):
        self.guard();check(self.n+len(raw)<=self.maximum,'Archive output exceeds exact approved byte count')
        view=memoryview(raw);done=0
        while done<len(raw):
            n=self.stream.write(view[done:]);check(n and n>0,'Short archive write made no progress');done+=n
        self.n+=done;return done
    def flush(self):self.stream.flush()

class Batch:
    """Bounded protected archives: at most the exact plan's 16 read handles."""
    def __init__(self,entries,state_dir,plan_sha,guard=lambda:None,fault=lambda stage,e:None):
        self.entries=entries;self.state_dir=Path(state_dir);self.plan_sha=plan_sha;self.guard=guard;self.fault=fault;self.protected={};self.parents=ExitStack()
    def stage(self,e,j,name,**more):
        j.update(stage=name,**more);atomic_json(self.state(e)/'journal.json',j);self.fault(name,e)
    def state(self,e):return self.state_dir/f"{e['rank']:02d}"
    def mapping(self,e,archive):
        return {'schema':'exact_archive_restore_entry_v1','plan_sha256':self.plan_sha,'entry':e,'archive_identity':identity(archive),'source_identity_not_preserved_on_restore':True}
    def ready_records(self,e,j,archive,create):
        folder=self.state(e);mapping=self.mapping(e,archive)
        map_path=folder/'restore-map.json';receipt=folder/'delete-ready.json'
        if create:
            mh=immutable_json(map_path,mapping);self.fault('map_fsynced',e)
            rh=immutable_json(receipt,{'plan_sha256':self.plan_sha,'rank':e['rank'],'restore_map_sha256':mh,'archive_identity':identity(archive),'source_sha256':e['source_sha256']})
            self.fault('ready_receipt_fsynced',e)
            self.stage(e,j,'READY_TO_DELETE',restore_map_sha256=mh,ready_receipt_sha256=rh)
        else:
            check(map_path.exists() and receipt.exists(),'Durable restore map/ready receipt missing')
            check(file_sha(map_path)==j['restore_map_sha256'] and file_sha(receipt)==j['ready_receipt_sha256'],'Durable restore record SHA mismatch')
            check(json.loads(map_path.read_text())==mapping,'Restore map binding mismatch')
        return map_path,receipt
    def open_existing(self,e,j):
        check('archive_identity' in j,'Existing target has no committed handle identity; retain and stop')
        archive=Locked(e['archive'],'archive').__enter__()
        try:
            info=archive.info()
            for key in ('volume_serial','file_index','hardlink_count'):
                check(info[key]==j['archive_identity'][key],'Recorded archive identity changed')
            verify_archive(archive,e,self.guard);self.protected[e['rank']]=archive;return archive
        except BaseException:archive.__exit__();raise
    def one(self,e):
        folder=self.state(e);folder.mkdir(exist_ok=True);journal=folder/'journal.json'
        j=json.loads(journal.read_text()) if journal.exists() else {'plan_sha256':self.plan_sha,'rank':e['rank'],'entry_sha256':hashlib.sha256(encode(e)).hexdigest(),'stage':'INITIAL'}
        check((j['plan_sha256'],j['rank'],j['entry_sha256'])==(self.plan_sha,e['rank'],hashlib.sha256(encode(e)).hexdigest()),'Journal plan/entry mismatch')
        with Locked(folder/'operation.lock','lock'),ParentGuard(Path(e['source']).parent):
            source_path=Path(e['source']);target=Path(e['archive'])
            if not exists(source_path):
                check(j['stage'] in ('READY_TO_DELETE','DELETE_MARKED','COMMITTED'),'Missing source before durable recovery point')
                archive=self.protected.get(e['rank']) or self.open_existing(e,j)
                self.ready_records(e,j,archive,False)
                self.stage(e,j,'COMMITTED',recovered_source_absent=True)
                return j
            if j['stage']=='COMMITTED':raise RuntimeError('Source path reappeared after commit; never delete it')
            with Locked(source_path,'source') as source:
                actual_source=verify_source(source,e,self.guard)
                self.stage(e,j,'SOURCE_VERIFIED',source_identity_actual=actual_source)
                if exists(target):
                    archive=self.protected.get(e['rank']) or self.open_existing(e,j)
                else:
                    check('archive_identity' not in j,'Recorded archive unexpectedly missing; retain source and stop')
                    self.stage(e,j,'ARCHIVE_CREATING')
                    archive=Locked(target,'new_archive').__enter__()
                    try:
                        self.fault('target_created_before_record',e)
                        self.stage(e,j,'ARCHIVE_CREATED',archive_identity=identity(archive))
                        source.stream.seek(0)
                        with gzip.GzipFile(filename='',fileobj=CappedWriter(archive.stream,e['archive_bytes'],self.guard),mode='wb',compresslevel=6,mtime=0) as output:
                            for block in iter(lambda:source.stream.read(CHUNK),b''):self.guard();output.write(block)
                        archive.sync();self.stage(e,j,'ARCHIVE_FSYNCED')
                        verify_archive(archive,e,self.guard);archive.readonly()
                        self.protected[e['rank']]=archive
                    except BaseException:
                        if e['rank'] not in self.protected:archive.__exit__()
                        raise
                verify_archive(archive,e,self.guard)
                self.stage(e,j,'ARCHIVE_VERIFIED',archive_identity_actual=archive.info())
                paths=self.ready_records(e,j,archive,True)
                with Locked(paths[0],'archive'),Locked(paths[1],'archive'):
                    self.ready_records(e,j,archive,False)
                    final_source=verify_source(source,e,self.guard)
                    check(all(final_source[key]==actual_source[key] for key in ('source_bytes','allocated_bytes','volume_serial','file_index','mtime_ns')),'Actual source geometry changed while exclusively held')
                    check(os.path.normcase(str(Path(final_path(source.handle))))==canonical(source_path),'Source final handle path changed')
                    self.fault('before_disposition',e)
                    source.mark_delete();self.stage(e,j,'DELETE_MARKED')
            self.fault('source_closed',e)
            check(not exists(source_path),'Source name reappeared after disposition; stop, never touch replacement')
            self.stage(e,j,'COMMITTED')
            return j
    def run(self):
        self.state_dir.mkdir(parents=True,exist_ok=True);reject_reparse(self.state_dir)
        try:
            self.parents.enter_context(ParentGuard(self.state_dir))
            for parent in sorted({str(Path(e['archive']).parent) for e in self.entries}):
                p=Path(parent);reject_reparse(p);p.mkdir(parents=True,exist_ok=True)
                self.parents.enter_context(ParentGuard(p))
            with Locked(self.state_dir/'batch.lock','lock'):
                # A resumed batch first protects and revalidates every already
                # committed archive before any remaining source can be removed.
                for e in self.entries:
                    jp=self.state(e)/'journal.json'
                    if jp.exists():
                        j=json.loads(jp.read_text())
                        if j.get('stage') in ('COMMITTED','DELETE_MARKED','READY_TO_DELETE') and not exists(e['source']):
                            a=self.open_existing(e,j);self.ready_records(e,j,a,False)
                rows=[self.one(e) for e in self.entries]
                for e in self.entries:verify_archive(self.protected[e['rank']],e,self.guard)
                result={'schema':'exact_archive_batch_result_v1','passed':True,'plan_sha256':self.plan_sha,'files':rows,'resource_samples':list(getattr(self.guard,'samples',[])),'all_archives_protected_until_this_fsynced_receipt':True,'source_deletion':'only verified original handle disposition; no pathname unlink'}
                atomic_json(self.state_dir/'batch-receipt.json',result);self.fault('batch_receipt_fsynced',{})
                return result
        except BaseException as exc:
            try:immutable_json(self.state_dir/f'batch-failure-{time.time_ns()}-{uuid.uuid4().hex}.json',{'passed':False,'plan_sha256':self.plan_sha,'error':repr(exc),'known_protected_archives':list(self.protected),'resource_samples':list(getattr(self.guard,'samples',[])),'action':'STOP; retain all targets and consult exact per-file durable journal/map'})
            except BaseException:pass
            raise
        finally:
            for a in self.protected.values():a.__exit__()
            self.protected.clear();self.parents.close()

def restore_entry(e,state_dir,plan_sha,guard=lambda:None):
    folder=Path(state_dir)/f"{e['rank']:02d}";mapping=json.loads((folder/'restore-map.json').read_text())
    check(mapping['plan_sha256']==plan_sha and mapping['entry']==e,'Restore map plan mismatch')
    path=Path(e['source']);check(not exists(path),'Restore never overwrites an existing exact path')
    with ParentGuard(Path(state_dir)),Locked(Path(state_dir)/'batch.lock','lock'),ParentGuard(path.parent),ParentGuard(Path(e['archive']).parent),Locked(e['archive'],'archive') as archive:
        for key in ('volume_serial','file_index','hardlink_count'):check(archive.info()[key]==mapping['archive_identity'][key],'Restore archive identity changed')
        verify_archive(archive,e,guard)
        with Locked(path,'new_restore') as source:
            archive.stream.seek(0)
            with gzip.GzipFile(fileobj=archive.stream,mode='rb') as decoded:
                for block in iter(lambda:decoded.read(CHUNK),b''):guard();source.stream.write(block)
            source.sync();source.stream.seek(0)
            check(digest(source.stream,guard)==(e['source_sha256'],e['source_bytes']),'Restored full SHA/length mismatch; partial path retained')
            source.set_mtime(e['mtime_ns']);info=source.info()
            check(info['mtime_ns']==e['mtime_ns'],'Restore mtime mismatch')
            result={'passed':True,'plan_sha256':plan_sha,'rank':e['rank'],'restored_path':str(path),'restored_identity':info,'original_file_id_preserved':False,'source_sha256':e['source_sha256'],'source_bytes':e['source_bytes'],'mtime_ns':e['mtime_ns']}
            atomic_json(folder/'restore-receipt.json',result)
    check(path.stat().st_mtime_ns==e['mtime_ns'],'Closed restored mtime mismatch')
    return result

def real_contract(auth_sha):
    plan_path=ROOT/'c32-online-epochs-space-plan-20261106/file-plan.json';auth_path=EXECUTION/'authorization.json'
    plan=pinned_json(plan_path,APPROVED_PLAN_SHA);auth=pinned_json(auth_path,auth_sha)
    index_path=plan_path.parent/'evidence-index.json';index=pinned_json(index_path,APPROVED_INDEX_SHA);map_path=plan_path.parent/'restore-map.json'
    mapped=[x for x in index['artifacts'] if Path(x['path']).resolve()==map_path.resolve()]
    check(len(mapped)==1,'Approved provided restore-map index entry absent')
    restore=pinned_json(map_path,mapped[0]['sha256'])['entries'];check(len(restore)==16,'Provided exact16 restore map changed')
    check(auth['file_plan_sha256']==APPROVED_PLAN_SHA and auth['exact_file_count']==16 and auth['allow_verified_archive_then_original_removal'] and auth['serial_execution_order_required'] and auth['restore_mapping_required'] and auth['no_cache_cleanup'] and auth['no_seventeenth_file'],'Current exact authorization absent')
    check(platform.python_version()==plan['recipe']['python'] and zlib.ZLIB_RUNTIME_VERSION==plan['recipe']['zlib'],'Compression runtime version drift')
    runtime_path=ROOT/'c32-online-epochs-space-plan-20261106/filesystem-and-runtime.json'
    runtime_record=[x for x in index['artifacts'] if Path(x['path']).resolve()==runtime_path.resolve()]
    check(len(runtime_record)==1,'Pinned compression runtime index absent')
    runtime=pinned_json(runtime_path,runtime_record[0]['sha256'])
    check(Path(sys.executable).resolve()==Path(runtime['compression_runtime']['path']).resolve() and file_sha(sys.executable)==runtime['compression_runtime']['sha256'],'Compression executable identity drift')
    dll=runtime['python_runtime_dll'];check(file_sha(dll['path'])==dll['sha256'],'Python runtime DLL identity drift')
    entries={e['rank']:e for e in plan['files']};check(len(entries)==16 and len(plan['execution_order'])==16,'Exact16 scope drift')
    check(len({e['source'] for e in restore})==16,'Repeated provided restore source')
    by_source={e['source']:e for e in restore}
    for entry in entries.values():
        check(entry['source'] in by_source,'Provided restore source absent')
        supplied=by_source[entry['source']]
        check(all(entry[key]==supplied[key] for key in ('source','source_bytes','source_sha256','archive','archive_bytes','archive_sha256')) and entry['mtime_ns']==supplied['original_mtime_ns'],'Provided restore-map bindings differ from approved file plan')
    ordered=[]
    for order in plan['execution_order']:
        e=entries[order['rank']];check(e['source']==order['source'] and e['archive']==order['archive'],'Execution order/path mismatch')
        check(Path(e['archive']).parent==ROOT/'evidence-archives/online-epochs-space-v1','Archive outside exact approved counted root')
        ordered.append(e)
    check(len({e['rank'] for e in ordered})==16,'Repeated approved entry')
    return ordered

def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['archive','restore','inspect']);parser.add_argument('--authorization-sha256',required=True);parser.add_argument('--rank',type=int);parser.add_argument('--execute',action='store_true');args=parser.parse_args()
    entries=real_contract(args.authorization_sha256)
    if args.action=='inspect':print(json.dumps({'passed':True,'exact_files':len(entries),'plan_sha256':APPROVED_PLAN_SHA,'no_mutation':True}));return
    check(args.execute,'Explicit --execute required')
    state=HERE/'state'
    if args.action=='archive':
        check(args.rank is None,'Only the whole exact sequential batch is supported')
        guard=ResourceGuard();guard()
        result=Batch(entries,state,APPROVED_PLAN_SHA,guard=guard).run()
    else:
        check(args.rank in {e['rank'] for e in entries},'Choose one exact approved restore rank')
        guard=ResourceGuard();guard()
        result=restore_entry(next(e for e in entries if e['rank']==args.rank),state,APPROVED_PLAN_SHA,guard=guard)
    print(json.dumps({'passed':result['passed'],'action':args.action,'plan_sha256':APPROVED_PLAN_SHA}))

if __name__=='__main__':main()
