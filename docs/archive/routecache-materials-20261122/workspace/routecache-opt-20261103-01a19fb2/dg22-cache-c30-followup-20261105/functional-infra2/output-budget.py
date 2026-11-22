"""Unchanged encoded-output policy from the retained first functional attempt."""
from pathlib import Path
import hashlib
_PIN=Path(__file__).resolve().parent.parent/'functional/output_budget.py'
if hashlib.sha256(_PIN.read_bytes()).hexdigest()!='11dc0b4a7e9299767c50d3617bd932da6677dfcdceb485f0ee7d3e3cf9fbdf20':
    raise RuntimeError('Preserved encoded-output implementation changed')
exec(compile(_PIN.read_text('utf-8'),str(_PIN)+'::unchanged-infra2-output-policy','exec'),globals())
