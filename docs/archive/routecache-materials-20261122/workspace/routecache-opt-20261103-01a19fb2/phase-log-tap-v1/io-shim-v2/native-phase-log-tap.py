"""Opt-in stdlib LogRecordFactory tap. Same record returned; native handlers untouched."""
from pathlib import Path
import ctypes,json,logging,os,stat,threading,time
from ctypes import wintypes

ENV='ROUTECACHE_NATIVE_PHASE_LOG_V1'
TASK_BASE=Path(__file__).resolve().parents[2]
MAX_RECORDS=3
MAX_BYTES=65536
MAX_LINE=8192
MAX_STATUS=4096
EVENTS=('started','sending_complete','complete')
PREFIXES=('Phase profiling (profiling) started |','Phase profiling (profiling) sending complete |','Phase profiling (profiling) complete |')
_installed=None

def reject_reparse(path):
 for p in (Path(path),*Path(path).parents):
  if p.exists() and getattr(p.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:raise ValueError('Reparse tap path')

def identity():
 if os.name!='nt':raise RuntimeError('This collector is qualified only on Windows')
 kernel=ctypes.WinDLL('kernel32',use_last_error=True)
 kernel.GetCurrentProcess.restype=wintypes.HANDLE
 kernel.GetProcessTimes.argtypes=[wintypes.HANDLE,*([ctypes.POINTER(wintypes.FILETIME)]*4)]
 kernel.GetProcessTimes.restype=wintypes.BOOL
 values=[wintypes.FILETIME() for _ in range(4)]
 if not kernel.GetProcessTimes(kernel.GetCurrentProcess(),*[ctypes.byref(v) for v in values]):raise OSError(ctypes.get_last_error(),'Process creation identity unavailable')
 ticks=(values[0].dwHighDateTime<<32)|values[0].dwLowDateTime
 return os.getpid(),ticks,(ticks-116444736000000000)/10000000

class Tap:
 def __init__(self,artifact_root,previous):
  root=Path(artifact_root)
  if not root.is_absolute():raise ValueError('Absolute owned artifact root required')
  reject_reparse(root);root=root.resolve()
  if not root.is_relative_to(TASK_BASE.resolve()) or root.name!='artifacts':raise ValueError('Only task-owned artifact directory')
  self.root=root;self.directory=root/'native-phase-log-v1';self.previous=previous
  self.pid,self.creation_filetime,self.create_time=identity();self.path=self.directory/f'phase-log-{self.pid}-{self.creation_filetime}.jsonl';self.status_path=self.path.with_suffix('.status.json')
  self.stream=self.status_stream=None;self.seen=self.written=self.bytes_written=0;self.events=[];self.errors=[];self.overhead_sum=self.overhead_max=0;self.lock=threading.Lock();self.factory=None
 def error(self,code):
  if code not in self.errors and len(self.errors)<8:self.errors.append(code)
 def failure_witness(self):
  # Only on failure; the parent's dedicated-directory allowlist rejects this extra file.
  try:
   reject_reparse(self.directory)
   with self.path.with_suffix('.invalid').open('xb',buffering=0) as f:f.write(b'invalid\n');f.flush();os.fsync(f.fileno())
  except BaseException:pass
 def invalidate(self):
  if self.status_stream is None:return
  try:self.status_stream.seek(0);self.status_stream.truncate(0);self.status_stream.flush();os.fsync(self.status_stream.fileno())
  except BaseException:
   try:self.status_stream.seek(0);self.status_stream.truncate(0);self.status_stream.flush()
   except BaseException:self.failure_witness()
   raise
 def ensure_files(self):
  if self.stream is not None:return
  reject_reparse(self.root)
  if not self.root.is_dir():raise ValueError('Native artifact root does not yet exist')
  reject_reparse(self.directory);self.directory.mkdir(exist_ok=True)
  self.stream=self.path.open('xb',buffering=0)
  self.status_stream=self.status_path.open('x+b',buffering=0)
 def save_status(self):
  value={'v':1,'pid':self.pid,'create_time':self.create_time,'creation_filetime':self.creation_filetime,'records_seen':self.seen,'records_written':self.written,'bytes_written':self.bytes_written,'errors':list(self.errors),'ready_for_parent_closed_gate':self.seen==self.written==3 and self.events==list(EVENTS) and not self.errors,'factory_is_current':logging.getLogRecordFactory() is self.factory,'overhead_ns_sum':self.overhead_sum,'overhead_ns_max':self.overhead_max,'overhead_scope':'collector row/validation through pre-status save; external fixture measures whole logging call including status fsync','caps':{'records':MAX_RECORDS,'bytes':MAX_BYTES,'line':MAX_LINE}}
  encoded=(json.dumps(value,ensure_ascii=True,separators=(',',':'))+'\n').encode('ascii')
  if len(encoded)>MAX_STATUS:raise ValueError('Status cap')
  try:
   self.status_stream.seek(0)
   if self.status_stream.write(encoded)!=len(encoded):raise OSError('Short status write')
   self.status_stream.truncate();self.status_stream.flush();os.fsync(self.status_stream.fileno())
  except BaseException:
   self.error('status_io_error')
   try:self.invalidate()
   except BaseException:self.failure_witness()
   raise
 def capture(self,record,event):
  begin=time.perf_counter_ns()
  with self.lock:
   self.seen+=1
   try:
    self.ensure_files();self.invalidate()
    if self.seen>MAX_RECORDS:self.error('record_cap')
    if self.seen<=3 and event!=EVENTS[self.seen-1]:self.error('duplicate_or_order')
    if record.args:self.error('unexpected_native_message_args')
    if self.seen<=MAX_RECORDS:
     row={'v':1,'pid':self.pid,'create_time':self.create_time,'creation_filetime':self.creation_filetime,'logger':record.name,'levelno':record.levelno,'msg':record.msg,'seq':self.seen,'event':event}
     encoded=(json.dumps(row,ensure_ascii=True,separators=(',',':'))+'\n').encode('ascii')
     if len(encoded)>MAX_LINE:self.error('line_cap')
     elif self.bytes_written+len(encoded)>MAX_BYTES:self.error('byte_cap')
     else:
      if self.stream.write(encoded)!=len(encoded):raise OSError('Short row write')
      self.stream.flush();os.fsync(self.stream.fileno());self.written+=1;self.bytes_written+=len(encoded);self.events.append(event)
   except BaseException:
    self.error('capture_io_error')
    try:self.invalidate()
    except BaseException:self.failure_witness()
   elapsed=time.perf_counter_ns()-begin;self.overhead_sum+=elapsed;self.overhead_max=max(self.overhead_max,elapsed)
   try:
    if self.status_stream is not None:self.save_status()
    else:self.failure_witness()
   except BaseException:pass

def install(artifact_root):
 global _installed
 if os.environ.get(ENV)!='1':return None
 if _installed is not None:
  if _installed.root!=Path(artifact_root).resolve() or logging.getLogRecordFactory() is not _installed.factory:raise RuntimeError('Tap reinstallation/factory identity drift')
  return _installed
 previous=logging.getLogRecordFactory();tap=Tap(artifact_root,previous)
 def factory(*args,**kwargs):
  record=previous(*args,**kwargs)
  # Filtering costs no file I/O; normal logging/filter/handler behavior is untouched.
  if record.name=='PhaseRunner' and record.levelno==25 and type(record.msg) is str:
   for event,prefix in zip(EVENTS,PREFIXES):
    if record.msg.startswith(prefix):
     try:tap.capture(record,event)
     except BaseException:
      tap.error('tap_internal_error')
      try:tap.invalidate()
      except BaseException:tap.failure_witness()
     break
  return record
 tap.factory=factory;logging.setLogRecordFactory(factory);_installed=tap
 return tap
