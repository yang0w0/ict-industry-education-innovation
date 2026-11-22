import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
STAGE=ROOT/"candidate/mps"
sys.path.insert(0,str(ROOT/"runner"))
sys.path.insert(0,str(ROOT.parent/"routecache-d52-tpot-sampling-20261118"))


def module(name):
    spec=importlib.util.spec_from_file_location("mps_stage_"+name,STAGE/(name+".py"))
    loaded=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


class Runner(unittest.TestCase):
    def setUp(self):
        self.local=module("pair")
        stub=Mock(BENCH=Path("b"),DEPLOY=Path("d"),LOCK=Path("l"),MANAGER=Path("m"))
        with patch.dict(sys.modules,fcntl=Mock(LOCK_EX=2,LOCK_NB=4),state=stub):
            self.remote=module("run_pair")
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=Path(td.name).resolve()

    def cli(self,*args):
        with patch.object(sys,"argv",["pair.py",*args]),contextlib.redirect_stderr(io.StringIO()):
            return self.local.arguments()

    def test_plan_one_variable_and_historical_defaults(self):
        default=self.local.spec(self.cli("plan","--id","historical"))
        self.assertNotIn("mps_mode",default)
        for mode in ("control","mps"):
            plan=self.local.spec(self.cli("plan","--id","historical","--mps-mode",mode))
            self.assertEqual(plan,dict(default,mps_mode=mode))
        for addon in (["--seed-protocol","matched"],["--engine-flag=--block-size","--engine-value","16"],
                      ["--candidate","extra"]):
            with self.assertRaises(SystemExit):self.cli("plan","--id","guard","--mps-mode","mps",*addon)
        with self.assertRaises(SystemExit):self.cli("recover","--id","mps-gone")

    def test_uploaded_modules_are_hash_bound(self):
        local=self.local
        local.HERE=self.root/"runner"
        local.HERE.mkdir()
        shutil.copy2(STAGE/"run_pair.py",local.HERE/"run_pair.py")
        shutil.copy2(ROOT/"runner/seed_protocol.py",local.HERE/"seed_protocol.py")
        (self.root/"engine-mps").mkdir()
        for name in ("private_mps.py","_sealed_manage_d52.py","_sealed_mps_control.py"):
            shutil.copy2(ROOT/"engine-mps"/name,self.root/"engine-mps"/name)
        local.STATE=ROOT.parent/"routecache-d52-opening-live-20261118/state.py"
        data={}
        class Output(io.BytesIO):
            def __init__(self,key):super().__init__();self.key=key
            def __exit__(self,*args):data[self.key]=self.getvalue();self.close()
        sftp=Mock()
        sftp.open.side_effect=lambda path,mode:Output(path.split("/")[-1])
        a=self.cli("plan","--id","test-mps","--mps-mode","mps")
        with patch.object(local.link,"command",return_value=b'{"pid":2,"birth":1}'):
            local.launch(Mock(),sftp,a,"/private/test",local.spec(a))
        hashes=json.loads(data["upload-sha256.json"])
        self.assertEqual(hashes["run_pair.py"],hashlib.sha256((STAGE/"run_pair.py").read_bytes()).hexdigest())
        for name in ("private_mps.py","_sealed_manage_d52.py","_sealed_mps_control.py"):
            self.assertEqual(hashes[name],hashlib.sha256((ROOT/"engine-mps"/name).read_bytes()).hexdigest())

    def test_mps_pair_stops_when_clients_change_during_direct_window(self):
        runner=self.remote
        runner.ROOT=self.root
        runner.snapshot=Mock(return_value={"gpu_clients":{"exit":0,"rows":[]}})
        runner.load=Mock(return_value=[])
        campaign=Mock()
        campaign.request.return_value=(200,b'{"result":{"collections":[]}}')
        def window(c,role,name,secs):
            (self.root/name).mkdir()
            return {}
        campaign.run_window.side_effect=window
        guard=Mock()
        first={"engines":[{"pid":2}],"controller":[5,8],"services":{"embedding":[1]}}
        guard.engine_receipt.side_effect=[first,first,dict(first,controller=[6,9])]
        with patch.dict(sys.modules,campaign=campaign,evaluate4030=Mock()),patch.object(runner,"engine_guard") as ordinary:
            with self.assertRaisesRegex(AssertionError,"changed during"):
                runner.run_pair({"id":"test-mps"},[],{},32,1,guard)
            ordinary.assert_not_called()
        receipt=json.loads((self.root/"C32-test-mps-r1-D/mps-ownership.json").read_bytes())
        self.assertNotEqual(receipt["before"],receipt["after"])
        self.assertEqual(campaign.run_window.call_count,1)
        campaign.stop_frontend.assert_called_once()

    def test_start_failure_cleanup_inside_private_lifecycle(self):
        import private_mps
        runner=self.remote
        runner.ROOT=self.root
        runner.LOCK=self.root/"lock"
        plan=self.local.spec(self.cli("plan","--id","start-fail","--mps-mode","mps"))
        before={"hashes":{},"performance_lock_busy":False,"gpu":{"rows":["0, RTX, a, 97000, 0, 0, Default",
                                                                         "1, RTX, b, 97000, 0, 0, Default"]}}
        runner.load=Mock(side_effect=lambda path,default=None:{"spec.json":plan,"upload-sha256.json":{},"processes.json":[]}[path.name])
        runner.inventory_guard=Mock(return_value=["a","b"])
        runner.snapshot=Mock(side_effect=[before,dict(before,performance_lock_busy=True),before])
        runner.runtime_config=Mock(return_value={"services":[]})
        manager=Mock()
        manager.start.side_effect=RuntimeError("simulated startup failure")
        with patch.object(sys,"argv",["run_pair.py","--execute"]),patch.object(runner,"prepare_assets"),patch.object(runner.os,"umask"),\
             patch.object(private_mps,"runtime_for_job",return_value={}),\
             patch.object(private_mps,"lifecycle",return_value=contextlib.nullcontext((manager,Mock()))):
            with self.assertRaisesRegex(RuntimeError,"simulated startup"):
                runner.main()
        manager.stop_rows.assert_called_once_with([])
        self.assertEqual(json.loads((self.root/"engine-mode-proof.json").read_bytes())["mode"],"mps")

    def test_recovery_refuses_live_launcher_before_accessing_services(self):
        runner=self.remote
        runner.ROOT=self.root/"latency-loop-y"
        runner.load=Mock(side_effect=[{},{"pid":17,"birth":5}])
        proc=Mock();proc.create_time.return_value=5;proc.status.return_value="running"
        with patch.object(runner.psutil,"Process",return_value=proc),patch.object(runner,"snapshot") as snap:
            with self.assertRaisesRegex(RuntimeError,"still alive"):runner.recover({"id":"y","mps_mode":"mps"})
            snap.assert_not_called()

if __name__=="__main__":
    unittest.main()
