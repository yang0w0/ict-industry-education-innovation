"""Fresh1500-second infra2 executor; first-attempt receipt is never reused."""
from pathlib import Path
import hashlib
_PIN=Path(__file__).resolve().parent.parent/'functional/execute-approved.py'
if hashlib.sha256(_PIN.read_bytes()).hexdigest()!='11b2cddcdb33c61aab5dd558f9851f7b9d14dec04b22ebda5064f30bb156cbf9':
    raise RuntimeError('Preserved root executor changed')
exec(compile(_PIN.read_text('utf-8'),str(_PIN)+'::fresh-short-namespace-executor','exec'),globals())
