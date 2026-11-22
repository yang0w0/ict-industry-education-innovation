"""Capacity exploration within the unchanged Mock server's max_inflight=200."""
import json
from pathlib import Path
import subprocess
import sys

W=Path(__file__).resolve().parent.parent
previous=W/'rc4030-perf/capacity17'
out=W/'rc4030-perf/capacity192-17'
out.mkdir(exist_ok=False)
source=(previous/'campaign.py').read_text(encoding='utf-8')
def change(old,new):
    global source
    assert old in source,old
    source=source.replace(old,new)
change("[(256,'A'),(256,'B'),(1024,'B')]", "[(1024,'B'),(4096,'B')]")
change("for arm in arms[:2]:", "for arm in arms[:1]:")
change("name='Q256'+arm['arm'],reference='Q256A' if arm['arm']=='B' else None", "name='Q1024'+arm['arm'],reference=None")
change("pair_id='C256_CAPACITY_60S' if concurrency==256 else 'C1024_CAPACITY_60S'", "pair_id=f'C{concurrency}_CAP192_60S'")
change("config['routing']['max_concurrency_per_instance']=64", "config['routing']['max_concurrency_per_instance']=192")
change("baseline='Fresh C256 direct RR proxy, identical four truth Mock generation nodes'", "baseline='No new direct baseline; C1024 predecessor capacity64 is retained separately as sequential configuration exploration'")
change('per-node execution cap64', 'per-node execution cap192 within unchanged Mock max_inflight200')
change("scaling='C1024 gateway is a standalone capacity test, not a paired C1024 baseline comparison'", "scaling='C1024 and C4096 gateway capacity tests; predecessor cap64 C1024 is not a same-round baseline; no real-model acceptance'")
change('WINDOW {index}/3', 'WINDOW {index}/2')
change("paths+=list((R/'configs').glob('*.json'))", "paths += [W/'rc4030-perf/capacity17/manifest.json',W/'rc4030-perf/capacity17/comparison.json']\n    paths+=list((R/'configs').glob('*.json'))")
(out/'campaign.py').write_text(source,encoding='utf-8')
subprocess.run([sys.executable,str(out/'campaign.py'),'prepare'],check=True)
cfg=json.loads((out/'configs/C1024B.json').read_text(encoding='utf-8'))
overlay=dict(routing={k:cfg['routing'][k] for k in ['strategy','max_concurrency_per_instance','log_decisions','queue']},
    rate_limit={k:cfg['rate_limit'][k] for k in ['default_burst','global_burst']})
(W/'routecache-capacity-20261117/capacity192-overlay.json').write_text(json.dumps(overlay,indent=2)+'\n',encoding='utf-8')
