"""Reuse frozen actual execute/constructor fixture with original direct/gateway roles."""
from pathlib import Path
import types

HERE=Path(__file__).resolve().parent
path=HERE/'oo-freshness-execution-fixture.py'
source=path.read_text('utf-8')
changes={"VERSION = os.environ.get('OO_FRESHNESS_VERSION', 'v3')":"VERSION = 'do-v1'",
    "if VERSION not in ('v2', 'v3'):":"if VERSION != 'do-v1':",
    "importlib.import_module('overlap_oo_controller_' + VERSION)":"importlib.import_module('overlap_do_controller_v1')",
    "('control', 'treatment')[len(requested)]":"('direct', 'gateway')[len(requested)]",
    "expected = {'control': 'nc', 'treatment': 'nt'}":"expected = {'direct': 'nc', 'gateway': 'nt'}",
    "actual_OO_execute_constructor_freshness_fixture_v1":"actual_DO_execute_constructor_freshness_fixture_v1",
    "(c, '_VERIFY_CONFIG', lambda *args, **kwargs: {'fixture_only': True})":"(c, '_VERIFY_CONFIG', lambda acquire,batch,role: {'fixture_only': True, 'gateway_role_checked': {'gateway': True}[role]})"}
for old,new in changes.items():
    if source.count(old)!=1:raise RuntimeError('Frozen original role fixture changed: '+old)
    source=source.replace(old,new)
module=types.ModuleType('_same_original_D_O_constructor_fixture');module.__file__=__file__
exec(compile(source,str(path)+'::direct-gateway-role-only', 'exec'),module.__dict__)
if __name__=='__main__':raise SystemExit(module.main())
