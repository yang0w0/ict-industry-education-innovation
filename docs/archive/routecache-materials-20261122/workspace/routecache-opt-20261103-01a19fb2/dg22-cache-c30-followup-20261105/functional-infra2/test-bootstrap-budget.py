"""Unchanged quota tests with only the newly explicit reused-build-root hook."""
from pathlib import Path
import hashlib
_PIN=Path(__file__).resolve().parent.parent/'functional/test_bootstrap_budget.py'
if hashlib.sha256(_PIN.read_bytes()).hexdigest()!='7c54d9f2989d1369b83e8c3cfb82e691f1ebf3647c8044f3df7a594ac0b52f66':
    raise RuntimeError('Preserved no-service tests changed')
_SOURCE=_PIN.read_text('utf-8')
_BEFORE="with patch.object(boot,'HERE',root),patch.object(boot,'PARSER',parser):"
if _SOURCE.count(_BEFORE)!=1:raise RuntimeError('Build-root test hook drift')
_SOURCE=_SOURCE.replace(_BEFORE,"with patch.object(boot,'HERE',root),patch.object(boot,'PARSER',parser),patch.object(boot,'BUILDS_ROOT',builds):")
exec(compile(_SOURCE,str(_PIN)+'::reused-build-root-fixture-only','exec'),globals())
