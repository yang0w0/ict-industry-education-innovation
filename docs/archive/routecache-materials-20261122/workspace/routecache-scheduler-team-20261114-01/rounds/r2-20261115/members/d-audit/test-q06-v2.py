"""Narrow offline config, description and failed-snapshot preservation checks."""
import ast
import tempfile
import unittest
from pathlib import Path
import q06_functional_v2 as q06

class Q06Tests(unittest.TestCase):
    def test_config_bindings_and_reused_flow(self):
        plan, bindings, config=q06.load_plan()
        self.assertEqual(len(bindings),16)
        expected=q06.read(q06.HERE/"q05-observed-config-v1.json")
        expected["routing"]["service_curve"].update(window_samples=1024,decode_exposure_training=True)
        self.assertEqual(config,expected)
        self.assertEqual(config["routing"]["service_curve"].get("decode_load_mode","legacy"),"legacy")
        self.assertEqual((plan["waves"],plan["generation_primes"],plan["max_wall_seconds"]),([128,8],0,120))
        old=ast.parse((q06.HERE/"q05_functional.py").read_text(encoding="utf-8-sig"))
        new=ast.parse((q06.HERE/"q06_functional_v2.py").read_text(encoding="utf-8-sig"))
        def node(tree,name):return next(x for x in ast.walk(tree) if isinstance(x,ast.FunctionDef) and x.name==name)
        for name in ["finite_pressure","scalar_evidence","wave_evidence","prefix136","business_phases","run","group","watchdog","admin"]:
            self.assertEqual(ast.dump(node(old,name)),ast.dump(node(new,name)),name)
        self.assertNotIn("decode_exposure_evidence",(q06.HERE/"q06_functional_v2.py").read_text(encoding="utf-8"))

    def test_runtime_window_without_exposurebool_requirement(self):
        expected={"TTL_ms":60000,"amplification_slope":.08,"tie_epsilon":.02,"window_samples":1024}
        description="on(window=1024, ttl=60000ms, slope=0.080, tie_epsilon=0.02)"
        snapshot={"explain":{"service_curve":{"description":description}}}
        self.assertEqual(q06.default_evidence(snapshot,expected)["status"],"PROVEN_RUNTIME_DESCRIPTION")
        snapshot["explain"]["service_curve"]["description"]=description.replace("window=1024","window=64")
        self.assertFalse(q06.default_evidence(snapshot,expected)["checks"]["window_samples"])

    def test_failed_runtime_description_keeps_original_snapshot(self):
        runner=q06.Runner.__new__(q06.Runner)
        runner.plan={"admin":{"explain":{"path":"/debug/instances?explain=Qwen3.8-27B","auth":"business"}},"expected_runtime_defaults":{"TTL_ms":60000,"amplification_slope":.08,"tie_epsilon":.02,"window_samples":1024}}
        runner.records={q06.ARM:[]};runner.runtime_defaults={}
        wrong={"service_curve":{"description":"on(window=64, ttl=60000ms, slope=0.080, tie_epsilon=0.02)"},"untouched":[1,2,3]}
        def admin(arm,port,path,*args):
            if "?explain=" in path:return wrong
            if path=="/admin/status":return {"inflight":0}
            return {}
        runner.admin=admin
        with tempfile.TemporaryDirectory(dir=q06.HERE) as temp:
            folder=Path(temp)
            with self.assertRaisesRegex(RuntimeError,"runtime window/default"):
                runner.snapshots(folder,"before0")
            saved=q06.read(folder/"before0.json")
            self.assertEqual(saved["explain"],wrong)
            self.assertFalse(saved["default_evidence"]["checks"]["window_samples"])

if __name__=="__main__":unittest.main()
