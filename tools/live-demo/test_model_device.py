import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import threading
import unittest
from unittest.mock import Mock

import server


class ModelDeviceTests(unittest.TestCase):
    def demo(self, root, mode='auto', cuda=True, devices='CUDA0: NVIDIA RTX 4060'):
        demo=server.Demo.__new__(server.Demo)
        demo.args=SimpleNamespace(model_device=mode)
        demo.root=demo.native=Path(root)
        demo.cpu_llama=demo.llama=demo.native/'llamacpp'/('llama-server'+server.SUFFIX)
        demo.llama.parent.mkdir()
        demo.llama.write_bytes(b'cpu')
        if cuda:
            path=demo.native/'llamacpp-cuda'/demo.llama.name
            path.parent.mkdir()
            path.write_bytes(b'cuda')
        (demo.root/'model-devices.log').write_text(devices,encoding='utf-8')
        demo.spawn=Mock(return_value=Mock(wait=Mock(return_value=0)))
        demo.event=Mock()
        demo.model_backend='CPU'
        demo.lock=threading.RLock()
        demo.state={}
        return demo

    def test_auto_selects_detected_cuda_and_records_actual_runtime(self):
        with tempfile.TemporaryDirectory() as root:
            demo=self.demo(root)
            demo.configure_model_device()
            actual=json.loads((demo.root/'model-runtime.json').read_text())
            self.assertEqual((actual['backend'],actual['gpu_layers']),('CUDA',99))
            self.assertEqual(demo.llama.parent.name,'llamacpp-cuda')

    def test_cpu_and_unavailable_cuda_keep_cpu(self):
        for mode,cuda,devices in [('cpu',True,'CUDA0: GPU'),('auto',False,''),('auto',True,'Available devices:\n (none)')]:
            with self.subTest(mode=mode,cuda=cuda,devices=devices),tempfile.TemporaryDirectory() as root:
                demo=self.demo(root,mode,cuda,devices)
                demo.configure_model_device()
                self.assertEqual(demo.model_runtime['backend'],'CPU')
                self.assertEqual(demo.llama,demo.cpu_llama)

    def test_explicit_cuda_does_not_silently_fall_back(self):
        with tempfile.TemporaryDirectory() as root:
            demo=self.demo(root,'cuda',devices='(none)')
            with self.assertRaisesRegex(RuntimeError,'CUDA'):
                demo.configure_model_device()

    def test_auto_start_failure_releases_gpu_processes_before_cpu_retry(self):
        with tempfile.TemporaryDirectory() as root:
            demo=self.demo(root)
            demo.configure_model_device()
            process=Mock()
            events=[]
            demo.models=[]
            demo.stop_process=lambda p:events.append(('stop',p))
            def start(label):
                events.append(('start',label,demo.model_backend))
                if demo.model_backend=='CUDA':
                    demo.models.append(process)
                    raise RuntimeError('out of memory')
            demo.start_model_pair=start
            demo.start_models('initial')
            self.assertEqual(events,[('start','initial','CUDA'),('stop',process),('start','initial-cpu','CPU')])
            self.assertEqual(demo.state['native_l3'],'CPU BGE + Qdrant')


if __name__=='__main__':unittest.main()
