"""Windows synthetic fixtures only; never loads the real approved16 plan."""
import gzip, hashlib, io, json, os, shutil, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import archive_exact as a

FIXTURES=a.HERE/'synthetic-fixtures'

class Interrupted(BaseException):pass

class ArchiveTests(unittest.TestCase):
    def setUp(self):
        FIXTURES.mkdir(exist_ok=True)
        self.root=Path(tempfile.mkdtemp(prefix='fixture-',dir=FIXTURES)).resolve()
        self.source_dir=self.root/'sources';self.source_dir.mkdir()
        self.archive_dir=self.root/'archives';self.archive_dir.mkdir()
        self.state=self.root/'state';self.entries=[]
    def tearDown(self):
        # The only recursive cleanup is synthetic data created by this test.
        root=self.root.resolve();self.assertEqual(root.parent,FIXTURES.resolve());self.assertTrue(root.name.startswith('fixture-'))
        shutil.rmtree(root)
    def entry(self,rank=1):
        body=(b'RouteCache synthetic evidence only\r\n'*1500)+bytes(range(256))
        source=self.source_dir/f'{rank}.jsonl';source.write_bytes(body)
        ns=1700000000123456700+rank*100
        os.utime(source,ns=(ns,ns))
        with a.Locked(source,'archive') as f:info=f.info()
        compressed=io.BytesIO()
        with gzip.GzipFile(filename='',fileobj=compressed,mode='wb',compresslevel=6,mtime=0) as g:g.write(body)
        raw=compressed.getvalue()
        e={'rank':rank,'source':str(source),'archive':str(self.archive_dir/f'{rank}.gz'),'source_sha256':hashlib.sha256(body).hexdigest(),
            'archive_sha256':hashlib.sha256(raw).hexdigest(),'archive_bytes':len(raw),**{k:info[k] for k in ('volume_serial','file_index','hardlink_count','source_bytes','mtime_ns')}}
        self.entries.append(e);return e,body
    def batch(self,entries=None,fault=lambda stage,e:None,guard=lambda:None):
        return a.Batch(entries or self.entries,self.state,'synthetic-plan',guard=guard,fault=fault).run()
    def assert_original(self,e,body):self.assertEqual(Path(e['source']).read_bytes(),body)

    def test_normal_restore_mtime_and_repeat_no_clobber(self):
        e,body=self.entry()
        with patch('os.unlink',side_effect=AssertionError('Production must not unlink a pathname')):
            self.assertTrue(self.batch()['passed'])
        self.assertFalse(a.exists(e['source']))
        self.assertEqual(gzip.decompress(Path(e['archive']).read_bytes()),body)
        self.assertTrue(self.batch()['passed']) # verified idempotence; no new deletion
        receipt=a.restore_entry(e,self.state,'synthetic-plan')
        self.assertFalse(receipt['original_file_id_preserved'])
        self.assert_original(e,body);self.assertEqual(Path(e['source']).stat().st_mtime_ns,e['mtime_ns'])
        with self.assertRaises(RuntimeError):a.restore_entry(e,self.state,'synthetic-plan')
        with self.assertRaises(RuntimeError):self.batch()
        self.assert_original(e,body)

    def test_existing_target_never_clobbered(self):
        e,body=self.entry();target=Path(e['archive']);target.write_bytes(b'pre-existing sentinel')
        with self.assertRaises(RuntimeError):self.batch()
        self.assertEqual(target.read_bytes(),b'pre-existing sentinel');self.assert_original(e,body)

    def test_source_sha_corruption_preserves_source(self):
        e,body=self.entry();changed=b'!'+body[1:];source=Path(e['source']);source.write_bytes(changed);os.utime(source,ns=(e['mtime_ns'],e['mtime_ns']))
        with self.assertRaises(RuntimeError):self.batch()
        self.assert_original(e,changed);self.assertFalse(Path(e['archive']).exists())

    def test_corrupt_archive_resume_preserves_original(self):
        e,body=self.entry()
        def stop(stage,_):
            if stage=='ARCHIVE_FSYNCED':raise Interrupted()
        with self.assertRaises(Interrupted):self.batch(fault=stop)
        target=Path(e['archive']);raw=bytearray(target.read_bytes());raw[len(raw)//2]^=1;target.write_bytes(raw)
        with self.assertRaises(RuntimeError):self.batch()
        self.assert_original(e,body);self.assertEqual(target.read_bytes(),raw)

    def test_partial_target_retained_and_resume_stops(self):
        e,body=self.entry()
        def stop(stage,_):
            if stage=='ARCHIVE_CREATED':raise Interrupted()
        with self.assertRaises(Interrupted):self.batch(fault=stop)
        target=Path(e['archive']);partial=target.read_bytes()
        with self.assertRaises(RuntimeError):self.batch()
        self.assertEqual(target.read_bytes(),partial);self.assert_original(e,body)

    def test_interruption_every_durable_boundary(self):
        stages=['SOURCE_VERIFIED','ARCHIVE_CREATING','target_created_before_record','ARCHIVE_CREATED','ARCHIVE_FSYNCED','ARCHIVE_VERIFIED',
            'map_fsynced','ready_receipt_fsynced','READY_TO_DELETE','before_disposition','DELETE_MARKED','source_closed','COMMITTED','batch_receipt_fsynced']
        for index,stage in enumerate(stages,1):
            with self.subTest(stage=stage):
                e,body=self.entry(index);state=self.root/f'state-{index}'
                def fail(now,_,target=stage):
                    if now==target:raise Interrupted(target)
                with self.assertRaises(Interrupted):a.Batch([e],state,'synthetic-plan',fault=fail).run()
                if stage in ('target_created_before_record','ARCHIVE_CREATED'):
                    with self.assertRaises(RuntimeError):a.Batch([e],state,'synthetic-plan').run()
                    self.assert_original(e,body);self.assertTrue(Path(e['archive']).exists())
                else:
                    self.assertTrue(a.Batch([e],state,'synthetic-plan').run()['passed'])
                    self.assertFalse(a.exists(e['source']));self.assertEqual(gzip.decompress(Path(e['archive']).read_bytes()),body)

    def test_source_and_archive_writer_guards(self):
        e,body=self.entry()
        def probe(stage,_):
            if stage=='SOURCE_VERIFIED':
                with self.assertRaises(OSError):open(e['source'],'ab')
                with self.assertRaises(OSError):Path(e['source']).rename(self.source_dir/'unexpected')
            if stage=='ARCHIVE_VERIFIED':
                with self.assertRaises(OSError):open(e['archive'],'ab')
                with self.assertRaises(OSError):Path(e['archive']).unlink()
        self.assertTrue(self.batch(fault=probe)['passed'])

    def test_committed_archive_protected_for_later_files_and_resume(self):
        first,_=self.entry(1);second,_=self.entry(2)
        def interrupt(stage,e):
            if stage=='COMMITTED' and e['rank']==1:raise Interrupted()
        with self.assertRaises(Interrupted):self.batch(fault=interrupt)
        def probe(stage,e):
            if stage=='SOURCE_VERIFIED' and e['rank']==2:
                with self.assertRaises(OSError):open(first['archive'],'ab')
                with self.assertRaises(OSError):Path(first['archive']).unlink()
        self.assertTrue(self.batch(fault=probe)['passed'])

    def test_durable_map_and_ready_receipt_precede_disposition(self):
        e,_=self.entry();original=a.Locked.mark_delete
        def observe(handle):
            folder=self.state/'01';j=json.loads((folder/'journal.json').read_text())
            self.assertEqual(j['stage'],'READY_TO_DELETE')
            self.assertEqual(a.file_sha(folder/'restore-map.json'),j['restore_map_sha256'])
            self.assertEqual(a.file_sha(folder/'delete-ready.json'),j['ready_receipt_sha256'])
            original(handle)
        with patch.object(a.Locked,'mark_delete',observe):self.assertTrue(self.batch()['passed'])

    def test_corrupt_map_before_disposition_preserves_source(self):
        e,body=self.entry()
        def corrupt(stage,_):
            if stage=='map_fsynced':(self.state/'01/restore-map.json').write_text('corrupt')
        with self.assertRaises(RuntimeError):self.batch(fault=corrupt)
        self.assert_original(e,body)

    def test_ready_journal_fsync_failure_preserves_source(self):
        e,body=self.entry();original=a.atomic_json
        def fail(path,value):
            if Path(path).name=='journal.json' and value.get('stage')=='READY_TO_DELETE':raise OSError('synthetic fsync failure')
            return original(path,value)
        with patch.object(a,'atomic_json',fail):
            with self.assertRaises(OSError):self.batch()
        self.assert_original(e,body);self.assertTrue(self.batch()['passed'])

    def test_reappeared_source_is_never_deleted_on_resume(self):
        e,_=self.entry();replacement=b'new unrelated path owner'
        def recreate(stage,_):
            if stage=='source_closed':Path(e['source']).write_bytes(replacement)
        with self.assertRaises(RuntimeError):self.batch(fault=recreate)
        with self.assertRaises(RuntimeError):self.batch()
        self.assertEqual(Path(e['source']).read_bytes(),replacement)

    def test_changed_archive_file_id_is_refused(self):
        e,body=self.entry()
        def stop(stage,_):
            if stage=='READY_TO_DELETE':raise Interrupted()
        with self.assertRaises(Interrupted):self.batch(fault=stop)
        target=Path(e['archive']);target.rename(self.archive_dir/'retained-original.gz');target.write_bytes((self.archive_dir/'retained-original.gz').read_bytes())
        with self.assertRaises(RuntimeError):self.batch()
        self.assert_original(e,body)

    def test_restore_existing_unrelated_file_never_overwrites(self):
        e,_=self.entry();self.batch();Path(e['source']).write_bytes(b'unrelated')
        with self.assertRaises(RuntimeError):a.restore_entry(e,self.state,'synthetic-plan')
        self.assertEqual(Path(e['source']).read_bytes(),b'unrelated')

    def test_resource_failure_before_archive_keeps_original(self):
        e,body=self.entry()
        def denied():raise RuntimeError('synthetic host resource denial')
        with self.assertRaises(RuntimeError):self.batch(guard=denied)
        self.assert_original(e,body);self.assertFalse(Path(e['archive']).exists())

    def test_failure_evidence_is_append_only(self):
        e,body=self.entry();Path(e['archive']).write_bytes(b'existing target')
        with self.assertRaises(RuntimeError):self.batch()
        first=list(self.state.glob('batch-failure-*.json'));self.assertEqual(len(first),1);before=first[0].read_bytes()
        with self.assertRaises(RuntimeError):self.batch()
        self.assertEqual(len(list(self.state.glob('batch-failure-*.json'))),2)
        self.assertEqual(first[0].read_bytes(),before);self.assert_original(e,body)

    def test_pinned_json_parses_only_the_hashed_snapshot(self):
        p=self.root/'pinned.json';p.write_bytes(b'{"approved":true}\n');h=a.file_sha(p)
        with patch.object(Path,'read_text',side_effect=AssertionError('No second unbound text read')):
            self.assertEqual(a.pinned_json(p,h),{'approved':True})
        p.write_bytes(b'{"approved":false}\n')
        with self.assertRaises(RuntimeError):a.pinned_json(p,h)

    def test_actual_source_and_archive_geometry_recorded(self):
        e,_=self.entry()
        with a.Locked(e['source'],'archive') as source:before=source.info()
        # A stale planning allocation is informational, never substituted for
        # the actual handle observation used by the execution receipt.
        e['original_allocated_bytes']=before['allocated_bytes']+4096
        row=self.batch()['files'][0]
        self.assertEqual(row['source_identity_actual']['allocated_bytes'],before['allocated_bytes'])
        self.assertEqual(row['source_identity_actual']['source_bytes'],e['source_bytes'])
        self.assertNotEqual(row['source_identity_actual']['allocated_bytes'],e['original_allocated_bytes'])
        self.assertEqual(row['archive_identity_actual']['source_bytes'],e['archive_bytes'])
        self.assertGreaterEqual(row['archive_identity_actual']['allocated_bytes'],0)

if __name__=='__main__':unittest.main(verbosity=2)
