"""Four owned gzip log streams: live pending, strict closed capture acceptance.

LogCapture has no live gzip/raw flush. Only already visible records can be
rejected at cadence; complete content acceptance requires original close.
"""
from pathlib import Path
import ctypes,hashlib,json,os,re,zlib
import msvcrt
import storage_inventory_v4 as win

CHUNK=65536
MAX_COMPRESSED=64*1024**2
MAX_DECODED=256*1024**2
MAX_LINE=1024**2
MAX_RECEIPT=1024**2
_ERROR=re.compile(r'(?<![A-Za-z0-9_])(ERROR|FATAL|PANIC|CRITICAL)(?![A-Za-z0-9_])',re.I)
_STORAGE_FAILURE=re.compile(r'os error (?:5|32)\b|permission denied|access denied|sharing violation|sharing conflict|storage error|failed to (?:flush|write|read|save|open|create|rename|remove)',re.I)
_ANSI=re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')

class LogGateError(RuntimeError):pass

def _meta(path):
    value=win.path_witness(path)
    if value['reparse'] or value['kind']!='directory':raise LogGateError('Nonplain log parent: '+str(path))
    return tuple(value['identity'])
def _open(path):
    kernel=win._kernel()
    handle=kernel.CreateFileW(win.layout._native_path(path),0x80000080,7,None,3,0x00200000|0x02000000,None)
    if handle==win.layout._INVALID:raise ctypes.WinError(ctypes.get_last_error())
    try:fd=msvcrt.open_osfhandle(int(handle),os.O_RDONLY|os.O_BINARY)
    except BaseException:kernel.CloseHandle(handle);raise
    return os.fdopen(fd,'rb',buffering=0)

class Reader:
    def __init__(self,path,role):
        self.path=Path(path);self.role=role
        if not self.path.is_absolute() or '..' in self.path.parts:raise LogGateError('Explicit absolute owned log path required')
        self.parents=[(p,_meta(p)) for p in reversed((self.path.parent,*self.path.parent.parents))]
        self.file_id=None;self.offset=0;self.decoded=0;self.lines=0;self.polls=0
        self.pending=bytearray();self.gzip=zlib.decompressobj(31)
        self.raw_hash=hashlib.sha256();self.plain_hash=hashlib.sha256();self.failure=None
        self.terminal_verified=False
    def reject(self,reason):
        self.failure=reason
        self.terminal_verified=False
        raise LogGateError(self.role+': '+reason)
    def parents_ok(self):
        if any(_meta(p)!=prior for p,prior in self.parents):self.reject('Log parent identity changed')
    def line(self,data):
        self.lines+=1
        try:text=data.rstrip(b'\r').decode('utf8',errors='strict')
        except UnicodeDecodeError:self.reject('Invalid UTF8 record')
        clean=_ANSI.sub('',text)
        if _STORAGE_FAILURE.search(clean):self.reject('Storage/permission/sharing failure at line'+str(self.lines)+' sha256='+hashlib.sha256(data).hexdigest())
        if clean.lstrip().startswith('{'):
            try:record=json.loads(clean)
            except (ValueError,TypeError):self.reject('Incomplete or invalid JSON log record')
            if not isinstance(record,dict):self.reject('Invalid structured log record')
            for key,value in record.items():
                if key.lower() in ('level','severity','levelname'):
                    if not isinstance(value,str):self.reject('Invalid severity record')
                    if value.strip().upper() in ('ERROR','FATAL','PANIC','CRITICAL'):self.reject('ERROR severity at line'+str(self.lines)+' sha256='+hashlib.sha256(data).hexdigest())
                if key.lower() in ('msg','message'):
                    if not isinstance(value,str):self.reject('Invalid message record')
                    if _STORAGE_FAILURE.search(value):self.reject('Storage failure in structured message at line'+str(self.lines))
                if key.lower() in ('error','err','errors') and value not in (None,'',False,0,[],{}):
                    self.reject('Nonempty error field at line'+str(self.lines)+' sha256='+hashlib.sha256(data).hexdigest())
        elif _ERROR.search(clean):self.reject('ERROR record at line'+str(self.lines)+' sha256='+hashlib.sha256(data).hexdigest())
    def consume(self,data):
        self.decoded+=len(data)
        if self.decoded>MAX_DECODED:self.reject('Decoded log cap exceeded')
        self.plain_hash.update(data);self.pending.extend(data)
        start=0
        while True:
            end=self.pending.find(b'\n',start)
            if end<0:break
            if end-start>MAX_LINE:self.reject('Log line cap exceeded')
            self.line(bytes(self.pending[start:end]));start=end+1
        if start:del self.pending[:start]
        if len(self.pending)>MAX_LINE:self.reject('Incomplete log line cap exceeded')
    def poll(self,final=False):
        if self.failure:raise LogGateError(self.role+': '+self.failure)
        try:
            self.parents_ok();self.polls+=1
            with _open(self.path) as stream:
                meta=win._metadata(win._kernel(),msvcrt.get_osfhandle(stream.fileno()),self.path)
                if meta['kind']!='file' or meta['reparse'] or meta.get('delete_pending'):self.reject('Nonplain/deleted required gzip log')
                current=tuple(meta['identity'])
                if self.file_id is None:self.file_id=current
                if self.file_id!=current:self.reject('Gzip log identity replaced')
                size=meta['logical_bytes']
                if size<self.offset:self.reject('Gzip log truncated')
                if size>MAX_COMPRESSED:self.reject('Compressed log cap exceeded')
                stream.seek(self.offset)
                remaining=size-self.offset
                while remaining:
                    raw=stream.read(min(CHUNK,remaining))
                    if not raw:self.reject('Gzip shortened while reading')
                    self.offset+=len(raw);remaining-=len(raw);self.raw_hash.update(raw);tail=raw
                    while tail:
                        previous=len(tail);plain=self.gzip.decompress(tail,CHUNK);self.consume(plain)
                        if self.gzip.unused_data:self.reject('Unexpected trailing gzip bytes/member')
                        tail=self.gzip.unconsumed_tail
                        if tail and len(tail)==previous and not plain:self.reject('Gzip decoder made no progress')
                if final:
                    if not self.gzip.eof:self.reject('Closed gzip EOF/footer incomplete')
                    if self.pending:self.reject('Closed log has incomplete unterminated record')
            fresh=win.path_witness(self.path)
            if fresh['kind']!='file' or fresh['reparse'] or tuple(fresh['identity'])!=self.file_id:self.reject('Gzip path changed during read')
            self.parents_ok()
        except LogGateError:raise
        except BaseException as error:self.reject('Required gzip read/decode failed: '+repr(error)+' winerror='+str(getattr(error,'winerror',None)))
        return self.summary()
    def finish(self,status):
        self.poll(final=True)
        if (not {'path','alive','error','encoding','decoded_bytes','decoded_sha256'}.issubset(status)
                or Path(status['path'])!=self.path or status.get('alive') is not False or status.get('error') is not None
                or status.get('encoding')!='gzip' or status.get('decoded_bytes')!=self.decoded
                or status.get('decoded_sha256')!=self.plain_hash.hexdigest()):self.reject('Closed LogCapture status/bytes/SHA mismatch')
        self.terminal_verified=True
        return self.summary()
    def summary(self):
        return dict(path=str(self.path),role=self.role,file_id=self.file_id,compressed_bytes_read=self.offset,
            compressed_sha256=self.raw_hash.hexdigest(),decoded_bytes_read=self.decoded,decoded_sha256=self.plain_hash.hexdigest(),
            complete_lines=self.lines,pending_line_bytes=len(self.pending),gzip_eof=self.gzip.eof,polls=self.polls,failure=self.failure)

class Gate:
    def __init__(self,stack,out):
        self.streams=[];self.path=Path(out)/'observation-log-gate.json';self.polls=0;self.terminal=None;self.error=None
        for name in ('qdrant','gateway'):
            records=[r for r in stack.processes if r['name']==name]
            if len(records)!=1:raise LogGateError('Exactly one owned '+name+' process/log source required')
            record=records[0]
            expected={Path(record['directory'])/(name+'.'+suffix+'.log.gz') for suffix in ('stdout','stderr')}
            captures={Path(c.destination):c for c in record['captures']}
            if set(captures)!=expected:raise LogGateError('Required stdout/stderr capture identity missing: '+name)
            for path in sorted(expected):self.streams.append((Reader(path,name+'/'+path.name),captures[path],record))
    def summary(self,passed=False):
        return dict(passed=passed,state='TERMINAL_VERIFIED' if passed else 'FAILED' if self.error else 'LIVE_PENDING',
            live_observation_complete=passed,timely_live_detection_guaranteed=False,
            visibility='Original pipe read65536, gzip and raw buffers are unchanged. Live polls reject visible complete ERROR records; unseen/buffered records require strict terminal verification before arm acceptance.',
            polls=self.polls,error=self.error,streams=[dict(r.summary(),capture_status=c.status(),live_observation_complete=r.terminal_verified,timely_live_detection_guaranteed=False) for r,c,_ in self.streams],
            bounds=dict(compressed_per_stream=MAX_COMPRESSED,decoded_per_stream=MAX_DECODED,line_bytes=MAX_LINE,receipt_bytes=MAX_RECEIPT),
            original_gzip_preserved=True,decoded_log_copies_created=False)
    def persist(self,value):
        raw=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf8')
        if len(raw)>MAX_RECEIPT:raise LogGateError('Log gate receipt cap')
        with self.path.open('r+b' if self.path.exists() else 'xb') as f:f.seek(0);f.write(raw);f.truncate();f.flush();os.fsync(f.fileno())
    def poll(self):
        if self.error:raise LogGateError(self.error)
        self.polls+=1
        try:
            for reader,capture,record in self.streams:
                status=capture.status()
                if status.get('error') is not None:raise LogGateError('Original capture writer error: '+str(reader.path))
                if status.get('alive') is False and not record.get('stopped'):raise LogGateError('Required live capture ended before owned process closure: '+str(reader.path))
                reader.poll()
        except BaseException as error:
            self.error=repr(error);self.persist(self.summary());raise
        return self.summary()
    def finish(self):
        if self.terminal is not None:
            if not self.terminal['passed']:raise LogGateError(self.terminal['error'])
        try:
            for reader,capture,_ in self.streams:reader.finish(capture.status())
            if self.error:raise LogGateError(self.error)
            self.terminal=self.summary(passed=True)
        except BaseException as error:
            self.error=repr(error);self.terminal=self.summary()
        self.persist(self.terminal)
        if not self.terminal['passed']:raise LogGateError(self.terminal['error'])
        return self.terminal
