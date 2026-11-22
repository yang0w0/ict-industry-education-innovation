"""Same closed-request/export/configuration/resource audit atC64."""
import hashlib
import json
from pathlib import Path
path=Path(__file__).resolve().parent.parent/'heterogeneous-c30-20261105/finish.py'
plan=json.loads(path.parent.parent.joinpath('heterogeneous-c64-20261105/plan.json').read_text('utf-8'))
assert hashlib.sha256(path.read_bytes()).hexdigest()==plan['files'][str(path)]
source=path.read_text('utf-8')
source=source.replace('C30 plus a new two-node topology is not a controlled C30-versus-C64 comparison',
    'Same C30 topology; across-round concurrency effects are not separately ABBA paired')
source=source.replace('C30','C64').replace('h30/','h64/').replace('c030','c064')
source=source.replace("['peak']==30","['peak']==64").replace("'actual_concurrency_peak':30","'actual_concurrency_peak':64")
source=source.replace('actual_peak\":30','actual_peak\":64').replace("'actual_peak':30","'actual_peak':64")
source=source.replace('47262','48262').replace('24498','23498').replace('峰值30','峰值64')
exec(compile(source,str(path)+'::same-final-audit-C64','exec'),globals())
