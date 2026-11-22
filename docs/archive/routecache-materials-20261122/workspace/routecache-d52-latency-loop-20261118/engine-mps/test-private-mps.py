import contextlib
import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import private_mps as m

UUIDS = ["GPU-99f61334-20f8-98ba-9d34-0652775d31df","GPU-7b195135-ddad-2206-ed75-0d99e677e086"]
HEADER = "PID ID SERVER DEVICE NAMESPACE COMMAND"


def base():
    services = []
    for n,idx in m.CARD.items():
        args = ["model","--max-num-seqs","32","--max-model-len","32768","--max-num-batched-tokens","8192"] if n.startswith("vllm") else ["service"]
        port = int(n[5:]) if n.startswith("vllm") else (18191 if idx==0 else 18192)
        services.append({"name":n,"args":args,"port":port,"env":{"CUDA_VISIBLE_DEVICES":str(idx)},"wave":1,"health":"/health","cwd":"."})
    services.append({"name":"qdrant","args":["qdrant"],"port":6333,"env":{},"wave":1,"health":"/health","cwd":"."})
    return {"gpu_uuids":UUIDS,"hostname":"test","services":services}


class Checks(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.cfg = m.runtime_for_job(base(),self.root,UUIDS,"mps")

    def test_control_identity_and_mps_single_variable(self):
        orig = base()
        self.assertEqual(m.runtime_for_job(orig,self.root,UUIDS,"control"),orig)
        for s,prior in zip(self.cfg["services"],orig["services"]):
            actual = copy.deepcopy(s)
            if s["name"] in m.CARD:
                idx=m.CARD[s["name"]]
                self.assertEqual(actual["env"]["CUDA_VISIBLE_DEVICES"],str(idx) if s["name"].startswith("vllm-") else UUIDS[idx])
                actual["env"].pop("CUDA_MPS_PIPE_DIRECTORY")
                actual["env"].pop("CUDA_MPS_LOG_DIRECTORY")
                actual["env"]["CUDA_VISIBLE_DEVICES"]=prior["env"]["CUDA_VISIBLE_DEVICES"]
            self.assertEqual(actual,prior)
        for mode in ["mps","control"]:
            wrong = base()
            wrong["services"][0]["args"][2]="16"
            with self.assertRaisesRegex(RuntimeError,"Native"):
                m.runtime_for_job(wrong,self.root,UUIDS,mode)

    def test_actual_sealed_manager_delivers_env_to_subprocess(self):
        # Exercise the real manager's wave loop while replacing every OS launch/health probe.
        with patch.dict(sys.modules, fcntl=Mock()), m.lifecycle(self.cfg,self.root) as (mgr, guard), contextlib.ExitStack() as stack:
            (self.root/"runtime.json").write_text(json.dumps(self.cfg))
            calls = []
            def launch(args, **kwargs):
                calls.append(kwargs["env"])
                p=Mock(pid=100+len(calls)); p.poll.return_value=None
                return p
            for obj,name,kwargs in [(mgr.socket,"gethostname",{"return_value":"test"}),
                    (mgr.subprocess,"check_output",{"return_value":"\n".join(UUIDS)}),
                    (mgr.psutil,"net_connections",{"return_value":[]}), (mgr.subprocess,"Popen",{"side_effect":launch}),
                    (mgr,"healthy",{"return_value":True}), (mgr,"status",{"return_value":{}}),
                    (guard,"start",{"return_value":None}), (guard,"verify",{"return_value":{}})]:
                stack.enter_context(patch.object(obj,name,**kwargs))
            proc = Mock(); proc.create_time.return_value=2.0
            stack.enter_context(patch.object(mgr.psutil,"Process",return_value=proc))
            with contextlib.redirect_stdout(io.StringIO()):
                mgr.start()
            self.assertEqual(len(calls),7)
            for service,env in zip(self.cfg["services"],calls):
                if service["name"] in m.CARD:
                    self.assertEqual(env["CUDA_MPS_PIPE_DIRECTORY"],self.cfg["mps"]["pipe"])
                    self.assertEqual(env["CUDA_VISIBLE_DEVICES"],service["env"]["CUDA_VISIBLE_DEVICES"])
                else:
                    self.assertNotIn("CUDA_MPS_PIPE_DIRECTORY",env)

    def test_mps_smi_server_on_both_cards(self):
        bindings = m.parse_ps(HEADER+"\n20 0 10 "+UUIDS[0][:17]+" 77 worker --arg\n21 1 10 "+UUIDS[1][:17]+" 77 worker",UUIDS)
        alias = lambda n:{n, n+10000}
        rows = [UUIDS[0]+", 10010, server",UUIDS[1]+", 10010, server"]
        m.verify_compute_rows({"exit":0,"rows":rows},[10],bindings,UUIDS,alias)
        for line in [UUIDS[0]+", 999, external",UUIDS[0]+", 21, wrong"]:
            with self.assertRaises(RuntimeError):
                m.verify_compute_rows({"exit":0,"rows":rows+[line]},[10],bindings,UUIDS,alias)
        with self.assertRaises(RuntimeError):
            m.parse_ps(HEADER+"\n20 0 10 GPU- 77 cmd",UUIDS)

    def prepare_guard(self, count=6):
        base_mps = Mock()
        guard=m.JobMPS(self.root,self.cfg,base_mps)
        ctrl=Mock(pid=11);ctrl.create_time.return_value=1.0
        guard.controller=Mock(return_value=ctrl)
        rows=[{"name":name,"pid":i+100,"created":2} for i,name in enumerate(m.CARD)]
        private=self.cfg["mps"]["pipe"]
        table=[(10,r["pid"]+200) for r in rows[:count]]
        def process(pid):
            p=Mock(pid=pid);p.create_time.return_value=float(pid);p.status.return_value=m.psutil.STATUS_RUNNING
            p.cmdline.return_value=["/usr/bin/nvidia-cuda-mps-server" if pid==10 else "/opt/worker"]
            visible=next(s["env"]["CUDA_VISIBLE_DEVICES"] for s in self.cfg["services"] if s["name"]==rows[pid-300]["name"]) if 300<=pid<306 else UUIDS[0]
            p.environ.return_value={"CUDA_MPS_PIPE_DIRECTORY":private,"CUDA_VISIBLE_DEVICES":visible}
            return p
        def control(cfg,command):
            if command=="get_server_list":return "10"
            if command=="ps":
                def device(pid):
                    return UUIDS[m.CARD[rows[pid-300]["name"]]] if 300<=pid<306 else UUIDS[0]
                return HEADER+"\n"+"\n".join(f"{pid} 1 {server} "+device(pid)[:17]+" 77 worker" for server,pid in table)
            if "percentage" in command:return "100"
            if command.startswith("terminate_client "):return "0"
            raise AssertionError(command)
        base_mps.control.side_effect=control
        base_mps.pids.side_effect=lambda text: list(map(int,text.split()))
        base_mps.owned_pids.side_effect=lambda rs:{r["pid"]+200 for r in rs}
        base_mps.clients.side_effect=lambda cfg:list(table)
        patchers=[patch.object(m,"namespace",return_value=77),patch.object(m.psutil,"Process",side_effect=process)]
        for pt in patchers:pt.start();self.addCleanup(pt.stop)
        return guard,rows,table

    def test_foreign_client_blocks_all_termination(self):
        guard,rows,table=self.prepare_guard()
        table.append((10,980))
        with self.assertRaisesRegex(RuntimeError,"Foreign"):
            guard.terminate_owned(self.cfg,rows)
        self.assertFalse(any("terminate_client " in c.args[1] for c in guard.base.control.call_args_list))

    def test_known_orphan_retry_duplicate_termination_and_empty_quit(self):
        guard,rows,table=self.prepare_guard()
        proof=guard.verify(self.cfg,rows)
        self.assertEqual(len(proof["services"]),6)
        guard.terminate_owned(self.cfg,[])  # launcher died; use cached worker births and controller identity
        guard.terminate_owned(self.cfg,[])
        terminated=[c.args[1] for c in guard.base.control.call_args_list if c.args[1].startswith("terminate_client")]
        self.assertEqual(len(terminated),6)
        table.clear()
        guard.base.stop.side_effect=lambda cfg:setattr(guard.controller,"return_value",None)
        guard.stop(self.cfg)
        guard.base.stop.assert_called_once()

    def test_live_known_wrong_card_blocks_pair_but_can_clean_up(self):
        guard,rows,table=self.prepare_guard()
        wrong = [dict(rows[0],name="vllm-19013"),*rows[1:2],dict(rows[2],name="vllm-19011"),*rows[3:]]
        with self.assertRaisesRegex(RuntimeError,"wrong physical GPU"):
            guard.verify(self.cfg,wrong)
        guard.terminate_owned(self.cfg,wrong)
        self.assertEqual(sum(c.args[1].startswith("terminate_client") for c in guard.base.control.call_args_list),6)

    def test_empty_enginecore_environ_uses_verified_launch_parent(self):
        guard,rows,_=self.prepare_guard()
        original=m.psutil.Process.side_effect
        parent=rows[0]
        client=parent["pid"]+200
        child_env={}
        def process(pid):
            proc=original(pid)
            if pid==client:
                proc.environ.return_value=child_env
            if pid==parent["pid"]:
                proc.create_time.return_value=parent["created"]
                proc.environ.return_value={"CUDA_MPS_PIPE_DIRECTORY":self.cfg["mps"]["pipe"],"CUDA_VISIBLE_DEVICES":"0"}
            return proc
        with patch.object(m.psutil,"Process",side_effect=process):
            proof=guard.verify(self.cfg,rows)
            self.assertEqual(proof["services"][parent["name"]][0]["environment_source"],"service_parent")
            child_env["CUDA_MPS_PIPE_DIRECTORY"]="unrelated"
            with self.assertRaisesRegex(RuntimeError,"outside private pipe"):
                guard.verify(self.cfg,rows)

    def test_compare_uses_each_modes_direct_denominator(self):
        required = ("same_engine_processes","complete_records","valid_measurements","full_concurrency",
                    "zero_transport_failures","seed_and_reuse_quality","all_reuse_measured")
        req={"concurrency":32,"repeat":1,"protocol_id":"historic","checks":dict({k:True for k in required},
             ttft_p99_40pct=False,origin_tpot_mean_30pct=False,origin_tpot_p99_not_worse=True,rps_not_worse=True)}
        def metrics(ttft,tpot):return dict(ttft_p99_ms=ttft,origin_tpot_mean_ms=tpot,origin_tpot_p99_ms=60,rps=40)
        a=dict(req,D=metrics(100,50),G=metrics(80,40))
        b=dict(req,D=metrics(80,30),G=metrics(60,28))
        plan=dict(input_sha256="i",input_hashes={"a":"b"},gateway_sha256="g",protocol_id="historic",
                  seed_protocol="historical",levels=[32],repeats=1,seconds=60,overlay={})
        summary=m.compare_pairs(a,b,plan,plan,base(),self.cfg,self.root)
        self.assertAlmostEqual(summary["control"]["origin_tpot_mean_gain"],.2)
        self.assertAlmostEqual(summary["mps"]["origin_tpot_mean_gain"],1-28/30)
        with self.assertRaisesRegex(RuntimeError,"Different campaign"):
            m.compare_pairs(a,b,plan,dict(plan,seconds=59),base(),self.cfg,self.root)

if __name__=="__main__":
    unittest.main()
