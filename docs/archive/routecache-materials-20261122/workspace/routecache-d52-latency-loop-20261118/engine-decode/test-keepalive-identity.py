import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "runner"))
with patch.dict(sys.modules, fcntl=Mock(), state=Mock(MANAGER=HERE)):
    import run_pair


class KeepaliveIdentityTest(unittest.TestCase):
    def test_preserves_campaign_identity_and_records_each_process_environment(self):
        ports = (19011, 19012, 19013, 19014)
        cards = ["gpu0", "gpu1"]
        engines, services, processes, attached, live = [], [], [], [], {}
        for i,port in enumerate(ports):
            node, card = f"vllm-{port}", i//2
            args = ["vllm","serve","model","--port",str(port)]
            engines.append({"port":port,"pid":port,"gpu":str(card),"args":args,"create_time":5})
            services.append({"name":node,"port":port,"args":args,"env":{
                "CUDA_VISIBLE_DEVICES":str(card),"VLLM_HTTP_TIMEOUT_KEEP_ALIVE":"120"}})
            processes.append({"name":node,"pid":port,"created":5})
            attached.append(f"{cards[card]}, {port}, model, 100")
            proc=Mock(pid=port)
            proc.create_time.return_value=5
            proc.children.return_value=[]
            proc.environ.return_value={"VLLM_HTTP_TIMEOUT_KEEP_ALIVE":"120"}
            live[port]=proc
        campaign=Mock()
        campaign.engines.return_value=engines
        frozen=copy.deepcopy(engines)
        with patch.object(run_pair,"load",return_value=processes), \
             patch.object(run_pair,"snapshot",return_value={"gpu_clients":{"exit":0,"rows":attached}}), \
             patch.object(run_pair.psutil,"Process",side_effect=live.__getitem__):
            observed={}
            self.assertEqual(run_pair.engine_guard(campaign,{"services":services},cards,observed),frozen)
            self.assertEqual(engines,frozen)
            self.assertEqual(observed,{str(p):120 for p in ports})
            live[19014].environ.return_value={"VLLM_HTTP_TIMEOUT_KEEP_ALIVE":"5"}
            with self.assertRaises(AssertionError):
                run_pair.engine_guard(campaign,{"services":services},cards,{})
