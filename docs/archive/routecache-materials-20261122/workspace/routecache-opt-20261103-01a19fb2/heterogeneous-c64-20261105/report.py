"""All original native fields, cohorts and per-node results atC64."""
import hashlib
from pathlib import Path
path=Path(__file__).resolve().parent.parent/'heterogeneous-c30-20261105/report.py'
assert hashlib.sha256(path.read_bytes()).hexdigest()=='029d49b854d7a52f52b9c75dbecd2c57e0f04fe14ee2ce3c5aac01756dc72469'
source=path.read_text('utf-8').replace('h30/','h64/').replace('c030','c064').replace('C30','C64').replace('46262','47262')
exec(compile(source,str(path)+'::same-tables-C64','exec'),globals())
