"""Narrow pure Q07 fixed264/config/wave order checks; no native/HTTP."""
import ast
import copy
import unittest
from pathlib import Path
from unittest.mock import patch
import q07_functional as q07

class Q07Tests(unittest.TestCase):
    def test_config_prefix_bindings_and_reused_fixture(self):
        plan, bindings, cfg=q07.load_plan();self.assertEqual(len(bindings),16)
        expected=q07.read(q07.HERE/"s09-visible-guard-config-v1.json")
        expected["logging"]={"level":"info","access_log":True};expected["routing"]["log_decisions"]=True
        self.assertEqual(cfg,expected);self.assertFalse(cfg["routing"]["service_curve"].get("decode_exposure_training",False))
        self.assertEqual(plan["waves"],[128,128,8]);self.assertNotIn("warmup_samples",plan)
        prefix=q07.prefix264(Path(plan["files"]["inputs"]["path"]),Path(plan["files"]["labels"]["path"]))
        self.assertEqual([x["sequence"] for x in prefix],list(range(264)))
        self.assertTrue(all(x["payload"]["max_tokens"]==128 for x in prefix))
        old=ast.parse((q07.HERE/"q06_functional_v2.py").read_text(encoding="utf-8-sig"));new=ast.parse((q07.HERE/"q07_functional.py").read_text(encoding="utf-8-sig").replace("Onlyfrozen128/128/8 worker caps permitted","Onlyfrozen128then8worker caps permitted"))
        def node(tree,name):return next(x for x in ast.walk(tree) if isinstance(x,ast.FunctionDef) and x.name==name)
        for name in ["default_evidence","finite_pressure","scalar_evidence","group","watchdog","admin"]:
            self.assertEqual(ast.dump(node(old,name)),ast.dump(node(new,name)),name)
        original_read=q07.read;cfgp=Path(plan["files"]["config"]["path"])
        for kind in ["exposure","lowguard"]:
            bad=copy.deepcopy(cfg)
            if kind=="exposure":bad["routing"]["service_curve"]["decode_exposure_training"]=True
            else:bad["routing"]["prediction_guard"]["min_samples"]=1
            def read(path):return bad if Path(path)==cfgp else original_read(path)
            with self.subTest(kind=kind),patch.object(q07,"read",side_effect=read):
                with self.assertRaisesRegex(ValueError,"Only frozen S09"):q07.load_plan()

    def test_exact_wave_snapshot_order(self):
        runner=q07.Runner.__new__(q07.Runner);runner.prefix=list(range(264));events=[]
        runner.snapshots=lambda folder,name:events.append(("snapshot",name))
        runner.group=lambda folder,items,c:events.append(("wave",len(items),c,items[0],items[-1]))
        runner.business_phases(None)
        self.assertEqual(events,[("snapshot","before0"),("wave",128,128,0,127),("snapshot","after128fullydrained"),("wave",128,128,128,255),("snapshot","after256fullydrained"),("wave",8,8,256,263),("snapshot","after264fullydrained")])

    def test_all_three_peaks_and_both_barriers(self):
        records=[{"start_perf_ns":1,"end_perf_ns":4} for _ in range(128)]+[{"start_perf_ns":5,"end_perf_ns":8} for _ in range(128)]+[{"start_perf_ns":9,"end_perf_ns":11} for _ in range(8)]
        v=q07.wave_evidence(records)
        self.assertEqual([v[k]["peak"] for k in ["first128","second128","last8"]],[128,128,8]);self.assertTrue(v["barrier_no_overlap"])
        records[256]["start_perf_ns"]=7
        self.assertFalse(q07.wave_evidence(records)["barrier_second_to_last8"])
        records[256]["start_perf_ns"]=9;records[128]["start_perf_ns"]=3
        self.assertFalse(q07.wave_evidence(records)["barrier_first_to_second"])

if __name__=="__main__":unittest.main()
