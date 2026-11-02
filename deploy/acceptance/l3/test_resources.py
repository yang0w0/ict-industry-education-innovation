import hashlib
import importlib.util
import io
import json
from pathlib import Path
import struct
import sys
import tarfile
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import build_resources as B
import install_resources as I
import l3ctl as L
import online_install as O


class ResourceTests(unittest.TestCase):
    def test_locked_downloads_are_immutable_and_no_generation_default(self):
        lock=json.loads((HERE/'resources.lock.json').read_text())
        self.assertEqual(len(lock['assets']),5)
        for asset in lock['assets']:
            self.assertRegex(asset['sha256'],r'^[0-9a-f]{64}$')
            self.assertNotIn('/main/',asset['url'])
            self.assertNotIn('/latest/',asset['url'])
        self.assertTrue(next(a for a in lock['assets'] if a['id']=='generation-fixture')['optional_ci_only'])

    def test_online_install_requires_explicit_dedicated_server(self):
        with self.assertRaises(ValueError):O.require_dedicated(False)

    def test_archive_traversal_rejected_before_write(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);archive=root/'asset.tar.gz'
            with tarfile.open(archive,'w:gz') as bundle:
                member=tarfile.TarInfo('../outside');member.size=1;bundle.addfile(member,io.BytesIO(b'x'))
            with self.assertRaises(ValueError):B.safe_unpack(archive,root/'extract')
            self.assertFalse((root/'outside').exists())

    def test_install_hash_anchor_and_modified_file_preservation(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/'source';source.mkdir();(source/'program').write_bytes(b'original')
            manifest={'schema':'routecache_l3_resource_manifest_v1','version':'0.2.0','platform':'linux-x64','files':[{'path':'program','bytes':8,'sha256':hashlib.sha256(b'original').hexdigest()}]}
            (source/'RESOURCE-MANIFEST.json').write_text(json.dumps(manifest))
            anchor=I.digest(source/'RESOURCE-MANIFEST.json')
            with self.assertRaises(ValueError):I.verify(source,'0'*64)
            dest=root/'install';I.install(source,dest,anchor);(dest/'program').write_text('user edited');(dest/'unlisted').write_text('user file')
            state=root/'state';state.mkdir();(state/'user-data').write_text('retained')
            receipt=I.uninstall(dest,state)
            self.assertEqual(receipt['retained_modified_files'],['program'])
            self.assertTrue((dest/'unlisted').exists());self.assertTrue((state/'user-data').exists())

    def test_gguf_architecture_is_read_from_bounded_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'model.gguf';key=b'general.architecture';value=b'bert'
            path.write_bytes(b'GGUF'+struct.pack('<IQQ',3,0,1)+struct.pack('<Q',len(key))+key+struct.pack('<IQ',8,len(value))+value)
            self.assertEqual(B.gguf_architecture(path),'bert')
            path.write_bytes(b'GGUF'+struct.pack('<IQQ',3,0,10001))
            with self.assertRaises(ValueError):B.gguf_architecture(path)

    def test_recycled_pid_is_not_owned(self):
        import unittest.mock
        record={'pid':7,'start_ticks':'1','executable':'/owned/program'}
        with unittest.mock.patch.object(L,'process_identity',return_value={'start_ticks':'2','executable':'/owned/program','process_group':7}):
            self.assertFalse(L.owned(record))

    def test_cpu_configuration_preserves_safe_score_and_existing_query_budget(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/'source';source.mkdir();program=source/'program';program.write_bytes(b'x')
            manifest={'schema':'routecache_l3_resource_manifest_v1','version':'0.2.0','platform':'linux-x64','source_commit':'a'*40,'profile':'cpu-l3',
                'assets':[{'id':name,'sha256':'a'*64} for name in ('embedding','reranker')],
                'files':[{'path':'program','bytes':1,'sha256':I.digest(program)}]}
            (source/'RESOURCE-MANIFEST.json').write_text(json.dumps(manifest))
            state=root/'state';anchor=I.digest(source/'RESOURCE-MANIFEST.json');L.configure(source,state,anchor,18890)
            overlay=json.loads((state/'gateway-l3-overlay.json').read_text())['cache']['l3']
            self.assertEqual((overlay['score']['threshold'],overlay['score']['margin'],overlay['query_budget_ms']),(.92,.08,45))
            self.assertEqual(overlay['vector_store']['collection'],json.loads((state/'instance.json').read_text())['collection'])
            # A stopped, matching-model program upgrade keeps collection and data.
            (state/'user-data').write_text('retained')
            dest=root/'upgrade';I.install(source,dest,anchor,upgrade_state=state)
            updated=json.loads((state/'instance.json').read_text())
            self.assertEqual(updated['resources'],str(dest));self.assertTrue((state/'user-data').exists())
            manifest['assets'][0]['sha256']='b'*64
            (source/'RESOURCE-MANIFEST.json').write_text(json.dumps(manifest));changed=I.digest(source/'RESOURCE-MANIFEST.json')
            with self.assertRaises(ValueError):I.install(source,root/'incompatible',changed,upgrade_state=state)
            self.assertFalse((root/'incompatible').exists())


if __name__=='__main__':unittest.main()
