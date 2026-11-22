"""Single offline S09 config/load/unchanged-flow check."""
import ast
import copy
import unittest
from pathlib import Path
from unittest.mock import patch
import s09_pair as pair

class S09Tests(unittest.TestCase):
    def test_guard_only_and_original_pair_flow(self):
        plan, bindings, rr=pair.load_plan()
        self.assertEqual(len(bindings),24)
        cfgp=Path(plan["files"]["service_curve_config"]["path"]);actual=pair.read(cfgp)
        before=pair.read(pair.HERE/"s07-observed-w1024-config-v1.json");expected=copy.deepcopy(before)
        expected["routing"]["prediction_guard"]={"enabled":True,"mode":"enforce"}
        self.assertEqual(actual,expected)
        self.assertEqual(actual["routing"]["service_curve"],before["routing"]["service_curve"])
        self.assertFalse(actual["routing"]["service_curve"].get("decode_exposure_training",False))
        self.assertEqual(actual["routing"]["service_curve"].get("decode_load_mode","legacy"),"legacy")
        self.assertEqual(plan["sequence"],["RR","service_curve"])
        self.assertEqual((plan["C"],plan["dispatch_seconds"],plan["grace_seconds"],plan["prime_count_per_arm"],plan["max_wall_seconds"]),(128,60,120,4,1200))
        self.assertEqual(plan["files"]["rr_config"],pair.read(pair.HERE/"s07-plan-v1.json")["files"]["rr_config"])
        old=ast.parse((pair.HERE/"s07_pair.py").read_text(encoding="utf-8-sig"));new=ast.parse((pair.HERE/"s09_pair.py").read_text(encoding="utf-8-sig"))
        def node(tree,name):return next(x for x in ast.walk(tree) if isinstance(x,ast.FunctionDef) and x.name==name)
        for name in ["aiperf_command","mock_command","environment","ready","request","snapshots","start","arm","run","post_run_model_state"]:
            self.assertEqual(ast.dump(node(old,name)),ast.dump(node(new,name)),name)
        original_read=pair.read
        for change in ["shadow","low_min","exposure","output_only"]:
            bad=copy.deepcopy(actual)
            if change=="shadow":bad["routing"]["prediction_guard"]["mode"]="shadow"
            elif change=="low_min":bad["routing"]["prediction_guard"]["min_samples"]=1
            elif change=="exposure":bad["routing"]["service_curve"]["decode_exposure_training"]=True
            else:bad["routing"]["service_curve"]["decode_load_mode"]="output_only"
            def read(path):return bad if Path(path)==cfgp else original_read(path)
            with self.subTest(change=change),patch.object(pair,"read",side_effect=read):
                with self.assertRaisesRegex(ValueError,"Candidate must only change"):pair.load_plan()

if __name__=="__main__":unittest.main()
