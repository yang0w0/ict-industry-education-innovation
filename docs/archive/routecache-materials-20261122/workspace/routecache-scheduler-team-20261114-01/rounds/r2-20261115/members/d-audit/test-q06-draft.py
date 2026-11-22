"""Pure config/AST/draft guard checks; no native, HTTP or fabricated runtime logs."""
import ast
import copy
import io
import sys
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

import q06_functional_draft as q06

class DraftTests(unittest.TestCase):
    def test_config_bindings_and_original_functional_flow(self):
        plan, bindings, cfg = q06.load_plan()
        self.assertEqual(len(bindings), 15)
        base = q06.read(q06.HERE / "q05-observed-config-v1.json")
        expected = copy.deepcopy(base)
        expected["routing"]["service_curve"].update(window_samples=1024, decode_exposure_training=True)
        self.assertEqual(cfg, expected)
        self.assertIs(cfg["routing"]["service_curve"]["decode_exposure_training"], True)
        self.assertEqual(plan["waves"], [128,8])
        self.assertEqual(plan["generation_primes"], 0)
        self.assertEqual(plan["max_wall_seconds"], 120)
        old = ast.parse((q06.HERE / "q05_functional.py").read_text(encoding="utf-8-sig"))
        new = ast.parse((q06.HERE / "q06_functional_draft.py").read_text(encoding="utf-8-sig"))
        def node(tree,name):
            return next(x for x in ast.walk(tree) if isinstance(x,ast.FunctionDef) and x.name==name)
        for name in ["default_evidence","finite_pressure","scalar_evidence","wave_evidence","prefix136","business_phases","run","group","snapshots","watchdog","admin"]:
            self.assertEqual(ast.dump(node(old,name)),ast.dump(node(new,name)),name)

    def test_execute_blocked_before_plan_or_runner(self):
        with patch.object(sys,"argv",["q06_functional_draft.py","--execute"]), patch.object(q06,"load_plan") as load, patch.object(q06,"Runner") as runner, patch.object(q06,"OwnedJob") as job, redirect_stderr(io.StringIO()) as stderr:
            with self.assertRaises(SystemExit) as error:
                q06.main()
            self.assertEqual(error.exception.code,2)
            self.assertIn("Q06_DRAFT_ONLY",stderr.getvalue())
            load.assert_not_called()
            runner.assert_not_called()
            job.assert_not_called()

if __name__=="__main__":
    unittest.main()
