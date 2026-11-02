import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import build_resources as B
import install_resources as I
import l3ctl as L
import online_install as O
import verify_l3 as V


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

    def test_runtime_paths_cannot_depend_on_current_directory(self):
        with self.assertRaises(ValueError):L.configure(Path('relative'),Path('state'),'unused',18890)
        with self.assertRaises(ValueError):I.uninstall(Path('relative'),Path('state'))

    def test_sse_correctness_requires_nontruncated_terminal(self):
        self.assertTrue(V.complete_stream(b'data: {"choices":[]}\n\ndata: [DONE]\n\n'))
        self.assertFalse(V.complete_stream(b'data: [DONE]'))
        self.assertFalse(V.complete_stream(b'data: [DONE]\n\ndata: {}\n\n'))
        self.assertFalse(V.complete_stream(b'data: [DONE]\n\ndata: [DONE]\n\n'))

    def test_port_reservation_rejects_live_listener_without_adopting_it(self):
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            listener.bind(('127.0.0.1',0));listener.listen()
            port=listener.getsockname()[1]
            with self.assertRaises(ValueError):L.reserve_ports([port])
            self.assertEqual(listener.getsockname()[1],port)

    @unittest.skipUnless(sys.platform.startswith('linux'),'Linux TCP TIME_WAIT and native-server bind policy')
    def test_owned_server_port_can_be_reserved_after_tcp_active_close(self):
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            listener.bind(('127.0.0.1',0));listener.listen()
            port=listener.getsockname()[1]
            with socket.create_connection(('127.0.0.1',port),timeout=2) as client:
                connection,_=listener.accept();connection.close()
                self.assertEqual(client.recv(1),b'')
        reservations=L.reserve_ports([port])
        try:
            self.assertEqual(reservations[0].getsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR),1)
        finally:
            for item in reservations:item.close()

    def test_time_wait_requires_this_instance_confirmed_stop(self):
        snapshot={'entries':[{'state':'06'}],'owners':[],'errors':[]}
        fake=mock.Mock();fake.bind.side_effect=OSError(98,'address in use')
        with mock.patch.object(L.socket,'socket',return_value=fake),mock.patch.object(L,'socket_snapshot',return_value=snapshot),mock.patch.object(L.time,'sleep') as sleep:
            with self.assertRaises(ValueError):L.reserve_ports([12345])
            sleep.assert_not_called();fake.close.assert_called_once()

    def test_confirmed_time_wait_is_bounded_and_records_actual_wait(self):
        snapshot={'entries':[{'state':'06'}],'owners':[],'errors':[]}
        with tempfile.TemporaryDirectory() as temp:
            state=Path(temp);config={'instance_id':'owned','ports':{'embedding':12345}}
            fake=mock.Mock();fake.bind.side_effect=[OSError(98,'address in use'),None]
            with mock.patch.object(L.socket,'socket',return_value=fake),mock.patch.object(L,'socket_snapshot',return_value=snapshot),mock.patch.object(L,'confirmed_stop',return_value=True),mock.patch.object(L.time,'sleep') as sleep:
                sockets=L.reserve_ports([12345],config,state)
                self.assertEqual(sockets,[fake]);self.assertEqual(sleep.call_count,1)
            evidence=json.loads((state/'port-evidence.json').read_text())[0]
            self.assertEqual(evidence['total_wait_bound_seconds'],90)
            self.assertEqual(evidence['events'][0]['outcome'],'reserved_after_confirmed_stop_TIME_WAIT')
            fake.close()
            blocked=mock.Mock();blocked.bind.side_effect=OSError(98,'address in use')
            with mock.patch.object(L.socket,'socket',return_value=blocked),mock.patch.object(L,'socket_snapshot',return_value=snapshot),mock.patch.object(L,'confirmed_stop',return_value=True),mock.patch.object(L.time,'monotonic',side_effect=[0,0,91,91]),mock.patch.object(L.time,'sleep') as sleep:
                with self.assertRaises(ValueError):L.reserve_ports([12345],config,state)
                sleep.assert_not_called();blocked.close.assert_called_once()

    def test_confirmed_stop_is_bound_to_instance_ports_boot_and_exited_group(self):
        with tempfile.TemporaryDirectory() as temp:
            state=Path(temp);config={'instance_id':'owned','ports':{'embedding':12345},'resources':'/verified/old',
                                     'resource_manifest_sha256':'a'*64,'model_asset_sha256':{'embedding':'1','reranker':'2'}}
            marker={'schema':'routecache_l3_confirmed_stop_v1','instance_id':'owned','ports':config['ports'],
                    'processes':[{'pid':7}],'boot_id':'boot-a','stopped_monotonic':90,'owned_listener_ports':[12345],
                    'resources':config['resources'],'resource_manifest_sha256':config['resource_manifest_sha256'],
                    'model_asset_sha256':config['model_asset_sha256']}
            L.save(state/'confirmed-stop.json',marker)
            with mock.patch.object(L,'boot_identity',return_value='boot-a'),mock.patch.object(L.time,'monotonic',return_value=100),mock.patch.object(L,'owned',return_value=False),mock.patch.object(L,'group_snapshot',return_value=[]):
                self.assertTrue(L.confirmed_stop(config,state))
                self.assertFalse(L.confirmed_stop({**config,'instance_id':'different'},state))
                self.assertFalse(L.confirmed_stop({**config,'ports':{'embedding':12346}},state))
                self.assertTrue(L.confirmed_stop(config,state,12345))
                self.assertFalse(L.confirmed_stop(config,state,12346))
                self.assertTrue(L.confirmed_stop({**config,'resources':'/verified/identical-payload'},state,12345))
                upgraded={**config,'resources':'/verified/new','resource_manifest_sha256':'b'*64}
                self.assertFalse(L.confirmed_stop(upgraded,state,12345))
                transition={'schema':'routecache_l3_upgrade_transition_v1','instance_id':config['instance_id'],'ports':config['ports'],
                            'from_resources':config['resources'],'from_manifest_sha256':config['resource_manifest_sha256'],
                            'to_resources':upgraded['resources'],'to_manifest_sha256':upgraded['resource_manifest_sha256'],
                            'model_asset_sha256':config['model_asset_sha256']}
                L.save(state/'upgrade-transition.json',transition)
                self.assertTrue(L.confirmed_stop(upgraded,state,12345))
                self.assertFalse(L.confirmed_stop({**upgraded,'resources':'/unknown/replacement'},state,12345))
            with mock.patch.object(L,'boot_identity',return_value='boot-a'),mock.patch.object(L.time,'monotonic',return_value=100),mock.patch.object(L,'owned',return_value=False),mock.patch.object(L,'group_snapshot',return_value=[{'state':'S'}]):
                self.assertFalse(L.confirmed_stop(config,state))
            with mock.patch.object(L,'boot_identity',return_value='boot-b'):
                self.assertFalse(L.confirmed_stop(config,state))

    def test_gitless_cli_imports_do_not_modify_verified_payload(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);payload=root/'payload';payload.mkdir()
            for name in ('online_install.py','build_resources.py','install_resources.py','l3ctl.py'):
                shutil.copy2(HERE/name,payload/name)
            manifest={'schema':'routecache_l3_resource_manifest_v1','version':'0.2.0','platform':'linux-x64','files':B.files_manifest(payload)}
            (payload/'RESOURCE-MANIFEST.json').write_text(json.dumps(manifest))
            anchor=I.digest(payload/'RESOURCE-MANIFEST.json')
            env=os.environ.copy();env.pop('PYTHONDONTWRITEBYTECODE',None);env['PATH']=''
            # No -B or external environment fix: shipped entrypoints themselves
            # must keep their trusted, Gitless directory byte-for-byte intact.
            for name in ('online_install.py','build_resources.py','install_resources.py','l3ctl.py'):
                result=subprocess.run([sys.executable,str(payload/name),'--help'],cwd=root,env=env,capture_output=True,text=True,timeout=10)
                self.assertEqual(result.returncode,0,result.stderr)
                I.verify(payload,anchor)
            self.assertFalse((payload/'__pycache__').exists())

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
            qdrant=json.loads((state/'qdrant.yaml').read_text())
            self.assertEqual(qdrant['storage']['performance']['optimizer_cpu_budget'],1)
            self.assertEqual(qdrant['storage']['optimizers']['max_optimization_threads'],1)
            self.assertEqual(overlay['vector_store']['collection'],json.loads((state/'instance.json').read_text())['collection'])
            # A stopped, matching-model program upgrade keeps collection and data.
            (state/'user-data').write_text('retained')
            dest=root/'upgrade';I.install(source,dest,anchor,upgrade_state=state)
            updated=json.loads((state/'instance.json').read_text())
            self.assertEqual(updated['resources'],str(dest));self.assertTrue((state/'user-data').exists())
            transition=json.loads((state/'upgrade-transition.json').read_text())
            self.assertEqual((transition['from_resources'],transition['to_resources']),(str(source),str(dest)))
            self.assertEqual((transition['from_manifest_sha256'],transition['to_manifest_sha256']),(anchor,anchor))
            manifest['assets'][0]['sha256']='b'*64
            (source/'RESOURCE-MANIFEST.json').write_text(json.dumps(manifest));changed=I.digest(source/'RESOURCE-MANIFEST.json')
            with self.assertRaises(ValueError):I.install(source,root/'incompatible',changed,upgrade_state=state)
            self.assertFalse((root/'incompatible').exists())


if __name__=='__main__':unittest.main()
