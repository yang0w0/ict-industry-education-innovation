import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import yaml

from server import Demo


class VectorRetirementTests(unittest.TestCase):
    def demo(self,root):
        demo=Demo.__new__(Demo)
        demo.root=root
        demo.collections=['owned-old']
        demo.vector_retirements=[]
        demo.qport=26890
        demo.qbin=Path('qdrant.exe')
        demo.qdrant=Mock()
        demo.stop_process=Mock()
        demo.spawn=Mock(return_value=Mock())
        demo.ready=Mock()
        config={'storage':{'storage_path':'old','snapshots_path':'old-snaps','temp_path':'old-temp',
                          'performance':{'max_search_threads':4,'max_optimization_threads':2}},
                'service':{'http_port':26890}}
        (root/'qdrant.yaml').write_text(yaml.safe_dump(config),encoding='utf-8')
        return demo

    def test_success_retires_only_owned_collections_without_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            demo=self.demo(root)
            with patch('server.request') as request:
                demo.retire_collections('round-2')
                request.assert_called_once_with('http://127.0.0.1:26890/collections/owned-old',method='DELETE',timeout=15)
            self.assertEqual(demo.collections,[])
            demo.stop_process.assert_not_called()
            demo.spawn.assert_not_called()
            report=json.loads((root/'vector-retirements.json').read_text(encoding='utf-8'))
            self.assertFalse(report[0]['owned_vector_store_restarted'])

    def test_mapping_failure_restarts_owned_handle_and_retains_old_storage(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            old_storage=root/'old'
            old_storage.mkdir()
            (old_storage/'evidence.txt').write_text('keep',encoding='utf-8')
            demo=self.demo(root)
            previous=demo.qdrant
            with patch('server.request',side_effect=OSError('mapped segment')):
                demo.retire_collections('round-2')
            demo.stop_process.assert_called_once_with(previous)
            self.assertIs(demo.qdrant,demo.spawn.return_value)
            command,label=demo.spawn.call_args.args
            config=yaml.safe_load(Path(command[2]).read_text(encoding='utf-8'))
            self.assertTrue(Path(config['storage']['storage_path']).is_relative_to(root))
            self.assertEqual(config['storage']['performance']['max_search_threads'],4)
            self.assertEqual(config['service']['http_port'],26890)
            self.assertEqual((old_storage/'evidence.txt').read_text(encoding='utf-8'),'keep')
            self.assertEqual(demo.collections,[])
            self.assertTrue(demo.vector_retirements[0]['owned_vector_store_restarted'])
            self.assertIn('mapped segment',demo.vector_retirements[0]['errors'][0]['error'])


if __name__=='__main__':unittest.main()
