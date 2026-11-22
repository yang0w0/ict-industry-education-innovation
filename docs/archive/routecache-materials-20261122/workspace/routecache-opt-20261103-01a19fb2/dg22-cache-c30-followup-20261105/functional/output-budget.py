"""Functional-only encoded output quotas; no services/actions on import."""
from pathlib import Path
import gzip
import hashlib
import json
import msvcrt
import threading

MIB=1024**2
NATIVE_GZIP_BYTES=6*MIB
RESOURCE_LIFECYCLE_BYTES=2*MIB
FIXED_METADATA_BYTES=4*MIB
METADATA_CONTROL_RESERVE=128*1024
MAX_NATIVE_RECORD_BYTES=128*1024
NATIVE_FOOTER_RESERVE=16*64


class EncodedQuota:
    def __init__(self,limit,control_reserve=0,allowed_root=None):
        self.limit=limit;self.control_reserve=control_reserve
        self.allowed_root=Path(allowed_root).resolve() if allowed_root is not None else None
        self.paths=set();self.lock=threading.RLock()
        self._lease=None
    def close(self):
        if self._lease is not None:
            self._lease.seek(0);msvcrt.locking(self._lease.fileno(),msvcrt.LK_UNLCK,1)
            self._lease.close();self._lease=None
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def used(self):return sum(p.stat().st_size for p in self.paths if p.exists())
    def check(self,path,newbytes,replace=False,control=False):
        path=Path(path)
        if self.allowed_root is not None and not path.resolve().is_relative_to(self.allowed_root):
            raise RuntimeError('Functional output path outside owned live/analysis namespace')
        old=path.stat().st_size if replace and path.exists() else 0
        maximum=self.limit if control else self.limit-self.control_reserve
        if self.used()-old+newbytes>maximum:
            raise RuntimeError('functional encoded output quota exceeded; fail-stop, no truncated continuation')
        self.paths.add(path)
    def append(self,path,value):
        data=(json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode('utf-8')
        with self.lock:
            self.check(path,len(data))
            with Path(path).open('ab') as stream:stream.write(data);stream.flush()
    def write(self,path,value,exclusive=False,control=False):
        data=(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf-8')
        if len(data)>MIB:raise RuntimeError('functional single metadata record exceeds1MiB; fail-stop')
        with self.lock:
            self.check(path,len(data),replace=True,control=control)
            with Path(path).open('xb' if exclusive else 'wb') as stream:stream.write(data);stream.flush()
    def write_new_bytes(self,path,data):
        """Bounded exclusive JSON/CSV/Markdown writer for independent analysis."""
        path=Path(path)
        if not isinstance(data,bytes):raise TypeError('Encoded output bytes required')
        if len(data)>2*MIB:raise RuntimeError('Single independent analysis artifact exceeds2MiB')
        with self.lock:
            if path.exists():raise FileExistsError('Independent analysis must not overwrite old evidence')
            self.check(path,len(data))
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as stream:stream.write(data);stream.flush()
    def adopt_existing(self,path):
        """Charge the native supervisor's small direct source/YAML copies."""
        path=Path(path)
        with self.lock:
            if path in self.paths:return
            if not path.is_file():raise RuntimeError('Expected owned metadata file missing')
            self.check(path,path.stat().st_size)


class NativeCapture:
    def __init__(self,source,destination,quota):
        self.source=source;self.destination=Path(destination);self.quota=quota
        self.decoded_bytes=0;self.digest=hashlib.sha256();self.error=None
        self.unarchived_observed_bytes=0
        self.thread=threading.Thread(target=self._run,daemon=True);self.thread.start()
    def _record(self,compressed,raw,record):
        if len(record)>MAX_NATIVE_RECORD_BYTES:
            self.unarchived_observed_bytes+=len(record)
            raise RuntimeError('functional native record exceeds128KiB; prior complete records retained')
        # zlib compressBound terms plus ample sync-flush wrapper allowance;
        # never assume a favorable compression ratio for a complete record.
        size=len(record)
        bound=size+(size>>12)+(size>>14)+(size>>25)+128
        with self.quota.lock:
            if self.quota.used()+bound+NATIVE_FOOTER_RESERVE>NATIVE_GZIP_BYTES:
                self.unarchived_observed_bytes+=size
                raise RuntimeError('functional native gzip6MiB quota; prior complete records retained')
            compressed.write(record);compressed.flush();raw.flush()
            self.decoded_bytes+=size;self.digest.update(record)
    def _run(self):
        try:
            carry=bytearray()
            with self.quota.lock:self.quota.check(self.destination,64+NATIVE_FOOTER_RESERVE)
            with self.destination.open('xb') as raw:
                with self.quota.lock:
                    self.quota.paths.add(self.destination)
                    compressed=gzip.GzipFile(filename='',fileobj=raw,mode='wb',compresslevel=6,mtime=0)
                    raw.flush()
                try:
                    while chunk:=self.source.read1(65536):
                        carry.extend(chunk)
                        while b'\n' in carry:
                            line,_,rest=carry.partition(b'\n');carry=bytearray(rest)
                            self._record(compressed,raw,line+b'\n')
                        if len(carry)>MAX_NATIVE_RECORD_BYTES:
                            self.unarchived_observed_bytes+=len(carry)
                            raise RuntimeError('functional native unterminated record exceeds128KiB')
                    if carry:self._record(compressed,raw,bytes(carry))
                finally:
                    # Every accepted record was sync-flushed. This reserved
                    # footer closes a valid gzip containing that full prefix.
                    with self.quota.lock:compressed.close();raw.flush()
        except BaseException as error:self.error=repr(error)
        finally:self.source.close()
    def status(self):
        return {'path':str(self.destination),'decoded_bytes':self.decoded_bytes,'decoded_sha256':self.digest.hexdigest(),
          'alive':self.thread.is_alive(),'error':self.error,'encoding':'gzip','compression_level':6,
          'buffer_bytes':65536,'functional_native_gzip_budget_bytes':NATIVE_GZIP_BYTES,
          'max_complete_record_bytes':MAX_NATIVE_RECORD_BYTES,'unarchived_observed_bytes':self.unarchived_observed_bytes}
    def finish(self):
        self.thread.join(timeout=5)
        result=self.status()
        if result['alive'] or result['error']:raise RuntimeError('Functional capture incomplete/failed: '+repr(result))
        return result


class OutputBudget:
    def __init__(self,root):
        self.native=EncodedQuota(NATIVE_GZIP_BYTES,allowed_root=root)
        self.resource=EncodedQuota(RESOURCE_LIFECYCLE_BYTES,allowed_root=root)
        self.metadata=EncodedQuota(FIXED_METADATA_BYTES,METADATA_CONTROL_RESERVE,allowed_root=root)
    def capture(self,source,destination):return NativeCapture(source,destination,self.native)
    def snapshot(self):
        return {'native_encoded_bytes':self.native.used(),'native_limit_bytes':NATIVE_GZIP_BYTES,
          'resource_lifecycle_bytes':self.resource.used(),'resource_lifecycle_limit_bytes':RESOURCE_LIFECYCLE_BYTES,
          'bootstrap_metadata_bytes':self.metadata.used(),'metadata_with_independent_analysis_limit_bytes':FIXED_METADATA_BYTES,
          'metadata_control_reserve_bytes':METADATA_CONTROL_RESERVE,
          'metadata_paths':[str(p) for p in sorted(self.metadata.paths)],
          'Go_each_variant_limit_bytes':24*MIB,'inventory_history_each_limit_bytes':2*MIB,
          'whole_new_encoded_limit_bytes':64*MIB,'all_physical_files_still_in_global_inventory':True}


def restore_metadata_budget(manifest_path):
    """Recount actual prior files plus the manifest before new analysis writes."""
    manifest_path=Path(manifest_path).resolve(strict=True)
    manifest=json.loads(manifest_path.read_text('utf-8'))
    if manifest.get('metadata_with_independent_analysis_limit_bytes')!=FIXED_METADATA_BYTES:
        raise RuntimeError('Independent metadata budget identity mismatch')
    quota=EncodedQuota(FIXED_METADATA_BYTES,METADATA_CONTROL_RESERVE,manifest_path.parent)
    lockpath=manifest_path.parent/'analysis-output.lock'
    lease=lockpath.open('a+b')
    lease.seek(0,2)
    if lease.tell()==0:lease.write(b'0');lease.flush()
    lease.seek(0)
    try:msvcrt.locking(lease.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:
        lease.close();raise RuntimeError('Another independent report writer owns the shared4MiB quota; run reports serially')
    quota._lease=lease
    paths={Path(p).resolve(strict=True) for p in manifest['metadata_paths']}|{manifest_path,lockpath}
    for path in paths:
        if not path.is_file() or not path.is_relative_to(manifest_path.parent):
            quota.close();raise RuntimeError('Manifest metadata path not an owned regular file')
    analysis=manifest_path.parent/'analysis'
    if analysis.exists():
        paths|={p.resolve(strict=True) for p in analysis.rglob('*') if p.is_file()}
        if any(not p.is_relative_to(manifest_path.parent) for p in paths):
            quota.close();raise RuntimeError('Independent analysis path escaped the owned namespace')
    quota.paths=paths
    # All independently written reports share one recounted analysis subtree;
    # another verifier process cannot reset the four-MiB allowance.
    quota.allowed_root=analysis.resolve()
    if quota.used()>FIXED_METADATA_BYTES:
        quota.close();raise RuntimeError('Existing metadata already exceeds4MiB')
    return quota
