"""Same strict resource tests plus independent8MiB and complete13 roots."""
from pathlib import Path
import hashlib

_PIN_META2=Path(__file__).resolve().parent.parent/'runner-v2/test-interim-reserve.py'
if hashlib.sha256(_PIN_META2.read_bytes()).hexdigest()!='b67755ed8ae732e1a2052da91b163f5d00924b91f38ef5035fb5f9ba2988d094':
    raise RuntimeError('Preserved metadata2 interim resource fixture changed')
_RAW=_PIN_META2.read_text('utf-8')
for _before,_after in (
    ("'interim_report_stop_bytes':28*r.run.MIB", "'interim_report_stop_bytes':28*r.run.MIB,'independent_verifier_reserve_bytes':8*r.run.MIB"),
    ("source_root=Path(r.run.read", "roots_manifest=r.run.read(HERE/'inventory-roots.json')\n    source_root=Path(r.run.read"),
    ("else plan", "else roots_manifest if Path(path)==HERE/'inventory-roots.json' else plan"),
    ("len(roots)==12", "len(roots)==13"),
    ("receipt['frozen_inventory_roots'])==12", "receipt['frozen_inventory_roots'])==13"),
    ("570*r.run.MIB", "578*r.run.MIB"),
    ("'initial_forecast_MiB':570", "'initial_forecast_MiB':578"),
    ("complete_inventory_root_count=12", "complete_inventory_root_count=13"),
):
    if _before not in _RAW:raise RuntimeError('Exact infra3 resource fixture anchor drift: '+_before)
    _RAW=_RAW.replace(_before,_after)
exec(compile(_RAW,str(_PIN_META2)+'::infra3-complete-roots-extra-reserve','exec'),globals())
