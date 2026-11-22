from pathlib import Path
import os
import subprocess
import sys
import types
import unittest

root=Path(__file__).resolve().parents[2]
tests=root/'tests/l3-acceptance'
sys.path.insert(0,str(tests))
source=subprocess.run(['git','show',':tests/l3-acceptance/semantic_perf.py'],cwd=root,capture_output=True,check=True).stdout
module=types.ModuleType('semantic_perf')
module.__file__=str(tests/'semantic_perf.py')
sys.modules['semantic_perf']=module
exec(compile(source,module.__file__,'exec'),module.__dict__)
blocked=root/'tmp/control-chain-20261031/blocked-performance'
assert not blocked.exists()
sys.argv=['semantic_perf.py','--out',str(blocked),'--loadgen',os.environ['LOADGEN_CONTROL_BIN']]
try:module.main()
except RuntimeError as exc:assert 'storage budget remains unresolved' in str(exc)
else:raise AssertionError('performance gate opened')
assert not blocked.exists()
suite=unittest.defaultTestLoader.loadTestsFromName('test_client_control.ControlIntegration.test_f_runner_simulated_budget')
result=unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
