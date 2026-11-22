"""Five bounded real gzip-file cases. No service, group or writer change."""
from pathlib import Path
from ctypes import wintypes
import ctypes,gzip,hashlib,importlib.util,json,os,sys,threading,unittest,uuid,zlib

HERE=Path(__file__).resolve().parent;BASE=HERE.parent
sys.path.insert(0,str(BASE));sys.path.insert(0,str(HERE/'runner'))
import formal_logs as logs
from log_capture import LogCapture


class FormalLogTests(unittest.TestCase):
    def setUp(self):
        self.root=HERE/'formal-log-fixtures'/('case-'+uuid.uuid4().hex);self.root.mkdir(parents=True)
        self.observations=[]
    def tearDown(self):
        failed=any(getattr(test,'test_case',test) is self for test,_ in self._outcome.result.failures+self._outcome.result.errors)
        (self.root/'case-result.json').write_text(json.dumps(dict(passed=not failed,test=self.id(),observations=self.observations,
            raw_gzip_retained=True,no_services=True,no_ledger=True)),encoding='utf8')
    def path(self,name):return self.root/(name+'.log.gz')
    def write(self,name,data):
        self.assertLessEqual(len(data),65536);p=self.path(name);p.write_bytes(gzip.compress(data,compresslevel=6,mtime=0));return p
    def status(self,path,data,**changed):
        value=dict(path=str(path),decoded_bytes=len(data),decoded_sha256=hashlib.sha256(data).hexdigest(),alive=False,error=None,
            encoding='gzip',compression_level=6,buffer_bytes=65536);value.update(changed);return value
    def test_visible_ERROR_across_chunks_and_WARN_storage_JSON_rejection(self):
        p=self.path('chunks')
        with p.open('xb') as raw:
            with gzip.GzipFile(filename='',fileobj=raw,mode='wb',compresslevel=6,mtime=0) as writer:
                writer.write(b'INFO normal\nER');writer.flush(zlib.Z_SYNC_FLUSH);raw.flush();os.fsync(raw.fileno())
                reader=logs.Reader(p,'fixture/chunks');reader.poll();self.assertFalse(reader.gzip.eof)
                writer.write(b'ROR backend storage failure\n');writer.flush(zlib.Z_SYNC_FLUSH);raw.flush();os.fsync(raw.fileno())
                with self.assertRaises(logs.LogGateError):reader.poll()
        for n,data in enumerate((b'WARN failed to write cache: permission denied (os error 5)\n',
                                 b'{"level":"WARN","msg":"sharing conflict, os error 32"}\n')):
            with self.subTest(data=data):
                path=self.write('warn'+str(n),data)
                with self.assertRaises(logs.LogGateError):logs.Reader(path,'fixture/warn').poll()
        self.observations.append('Real incremental gzip chunks retain ER then reject completed ERROR; WARN and JSON WARN permissions/sharing are rejected without causal exemption.')
    def test_original_unflushed_LogCapture_stays_pending_until_close(self):
        data=b'INFO buffered content remains pending until original close\n'
        class Source:
            def __init__(self):self.calls=0;self.ready=threading.Event();self.release=threading.Event();self.closed=False
            def read(self,count):
                if self.calls==0:self.calls+=1;return data
                self.ready.set()
                if not self.release.wait(5):raise TimeoutError('Bounded fixture source release')
                return b''
            def close(self):self.closed=True
        source=Source();p=self.path('actual-original-capture');capture=LogCapture(source,p)
        try:
            self.assertTrue(source.ready.wait(5));reader=logs.Reader(p,'fixture/original-capture');reader.poll()
            self.assertGreater(capture.status()['decoded_bytes'],reader.decoded)
            self.assertFalse(reader.terminal_verified)
            self.observations.append(dict(live_capture_decoded=capture.status()['decoded_bytes'],live_visible_decoded=reader.decoded,
                live_observation_complete=False,timely_live_detection_guaranteed=False))
        finally:source.release.set();capture.finish()
        result=reader.finish(capture.status());self.assertTrue(reader.terminal_verified);self.assertEqual(result['decoded_bytes_read'],len(data))
    def test_valid_terminal_and_missing_SHA_UTF8_or_record_closure_rejection(self):
        data=b'{"level":"INFO","msg":"ok","error":null}\n'+('INFO 普通日志\n').encode('utf8')
        p=self.write('valid',data);reader=logs.Reader(p,'fixture/valid');reader.finish(self.status(p,data));self.assertTrue(reader.terminal_verified)
        for change in (dict(decoded_sha256='0'*64),dict(decoded_bytes=len(data)+1),dict(alive=True),dict(error='capture failure')):
            with self.subTest(change=change),self.assertRaises(logs.LogGateError):logs.Reader(p,'fixture/mismatch').finish(self.status(p,data,**change))
        for name,body in [('utf8',b'\xff\n'),('unterminated',b'INFO unfinished record')]:
            with self.subTest(name=name):
                path=self.write(name,body)
                with self.assertRaises(logs.LogGateError):logs.Reader(path,'fixture/record').finish(self.status(path,body))
    def test_truncated_replaced_type_and_reparse_logs_are_not_accepted(self):
        data=b'INFO valid record\n';p=self.path('truncated');p.write_bytes(gzip.compress(data,mtime=0)[:-4])
        reader=logs.Reader(p,'fixture/truncated');reader.poll()
        with self.assertRaises(logs.LogGateError):reader.finish(self.status(p,data))
        p=self.write('replacement',data);reader=logs.Reader(p,'fixture/replacement');reader.poll()
        new=self.write('new-identity',data);os.replace(new,p)
        with self.assertRaises(logs.LogGateError):reader.poll()
        p=self.write('type',data);reader=logs.Reader(p,'fixture/type');reader.poll();p.unlink();p.mkdir()
        with self.assertRaises(logs.LogGateError):reader.poll()
        import _winapi
        p=self.write('reparse',data);reader=logs.Reader(p,'fixture/reparse');reader.poll()
        retained=self.path('reparse-original-retained')
        self.assertEqual(p.parent.resolve(),self.root.resolve());p.rename(retained)
        target=self.root/'junction-target';target.mkdir();marker=target/'retained-marker';marker.write_bytes(b'target tree retained')
        _winapi.CreateJunction(str(target),str(p))
        try:
            with self.assertRaises(logs.LogGateError):reader.poll()
        finally:
            stat=p.lstat()
            self.observations.append(dict(expected_reparse_rejection=reader.failure,path=str(p),
                lstat_inode=stat.st_ino,lstat_device=stat.st_dev,attributes=stat.st_file_attributes,
                retained_original_gzip=str(retained),junction_reset_only=True))
            self.assertEqual(p.parent.resolve(),self.root.resolve());self.assertTrue(os.path.isjunction(p))
            self.assertTrue(stat.st_file_attributes&1024)
            os.rmdir(p)  # Remove only this verified private junction, never its target tree.
            self.assertTrue(marker.is_file());self.assertEqual(marker.read_bytes(),b'target tree retained')
    def test_actual_sharing_and_DACL_read_failures_stop_the_log_gate(self):
        data=b'INFO closed record\n';p=self.write('sharing',data);reader=logs.Reader(p,'fixture/sharing');kernel=logs.win._kernel()
        handle=kernel.CreateFileW(logs.win.layout._native_path(p),0x80000000,0,None,3,0,None)
        self.assertNotEqual(handle,logs.win.layout._INVALID)
        try:
            with self.assertRaises(logs.LogGateError):reader.poll()
        finally:kernel.CloseHandle(handle)
        p=self.write('permission',data);reader=logs.Reader(p,'fixture/permission')
        adv=ctypes.WinDLL('advapi32',use_last_error=True);k=ctypes.WinDLL('kernel32',use_last_error=True)
        adv.GetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)];adv.GetFileSecurityW.restype=wintypes.BOOL
        adv.SetFileSecurityW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.c_void_p];adv.SetFileSecurityW.restype=wintypes.BOOL
        adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(wintypes.DWORD)];adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype=wintypes.BOOL
        k.LocalFree.argtypes=[ctypes.c_void_p];needed=wintypes.DWORD();adv.GetFileSecurityW(str(p),4,None,0,ctypes.byref(needed));saved=ctypes.create_string_buffer(needed.value)
        self.assertTrue(adv.GetFileSecurityW(str(p),4,saved,len(saved),ctypes.byref(needed)));descriptor=ctypes.c_void_p()
        self.assertTrue(adv.ConvertStringSecurityDescriptorToSecurityDescriptorW('D:P(D;;GR;;;WD)',1,ctypes.byref(descriptor),None))
        try:
            self.assertTrue(adv.SetFileSecurityW(str(p),4|0x80000000,descriptor))
            with self.assertRaises(logs.LogGateError):reader.poll()
        finally:
            restored=adv.SetFileSecurityW(str(p),4|0x20000000,saved);k.LocalFree(descriptor)
            if not restored:raise ctypes.WinError(ctypes.get_last_error())


if __name__=='__main__':unittest.main(verbosity=2)
