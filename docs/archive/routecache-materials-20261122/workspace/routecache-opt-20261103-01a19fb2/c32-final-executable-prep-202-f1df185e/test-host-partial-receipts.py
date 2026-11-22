"""One changed retained-partial directory boundary; no inventory or APIs."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import hashlib
import unittest
import host_controller as host


ROOT=Path(__file__).resolve().parents[1]/'revision-20261107-finance-quota'


class RetainedPartialReceipts(unittest.TestCase):
    def test_exact_raw_partial_allowed_but_changed_unknown_reparse_directory_or_oversize_rejected(self):
        for index in range(1,1000):
            root=ROOT/('host-partial-fixtures-run%02d'%index)
            try:root.mkdir();break
            except FileExistsError:continue
        else:raise RuntimeError('No fresh retained fixture slot')
        def case(name):
            path=root/name;path.mkdir();(path/'precharge-input.json').write_bytes(b'{}\n');(path/'ledger-snapshot.jsonl').write_bytes(b'{}\n');return path
        good=case('valid')
        for prefix in ('ledger-snapshot.jsonl','precharge-input.json'):
            raw=b'{"retained incomplete';name=prefix+'.pending.interrupted-'+hashlib.sha256(raw).hexdigest()
            (good/name).write_bytes(raw)
        host.validate_prearm_directory(good)
        changed=case('changed');raw=b'partial-before';digest=hashlib.sha256(raw).hexdigest()
        target=changed/('precharge-input.json.pending.interrupted-'+digest)
        target.write_bytes(b'partial-after')
        with self.assertRaisesRegex(RuntimeError,'named identity'):host.validate_prearm_directory(changed)
        for name in ('prearm-stock.json','ledger-snapshot.jsonl.pending','unrelated.pending.interrupted-'+'a'*64,
                     'ledger-snapshot.jsonl.pending.interrupted-'+'a'*63):
            with self.subTest(name=name):
                unknown=case('unknown-'+str(len(list(root.iterdir()))));(unknown/name).write_bytes(b'partial')
                with self.assertRaisesRegex(RuntimeError,'cannot be reused'):host.validate_prearm_directory(unknown)
        notfile=case('directory');(notfile/('precharge-input.json.pending.interrupted-'+'a'*64)).mkdir()
        with self.assertRaisesRegex(RuntimeError,'plain file'):host.validate_prearm_directory(notfile)
        oversized=case('oversized');raw=b'x'*(256*1024+1)
        (oversized/('ledger-snapshot.jsonl.pending.interrupted-'+hashlib.sha256(raw).hexdigest())).write_bytes(raw)
        with self.assertRaisesRegex(RuntimeError,'exceeds256KiB'):host.validate_prearm_directory(oversized)
        original=Path.lstat
        def reparse(path,*args,**kwargs):
            if path.parent==good and '.pending.interrupted-' in path.name:return SimpleNamespace(st_file_attributes=0x400,st_size=20)
            return original(path,*args,**kwargs)
        with patch.object(Path,'lstat',reparse),patch('ctypes.WinDLL',side_effect=AssertionError('No API')):
            with self.assertRaisesRegex(RuntimeError,'plain file'):host.validate_prearm_directory(good)


if __name__=='__main__':unittest.main(verbosity=2)
