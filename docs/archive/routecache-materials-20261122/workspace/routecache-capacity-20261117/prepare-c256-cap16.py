"""Prepare only the user-authorized C256, 60-second direct/gateway pair."""
import json
from pathlib import Path
import subprocess
import sys

R=Path(__file__).resolve().parent
out=R.parent/'rc4030-perf/c256-cap16-17'
out.mkdir(exist_ok=False)
source=(R.parent/'rc4030-perf/capacity17/campaign.py').read_text(encoding='utf-8')
def change(old,new):
    global source
    assert source.count(old)==1,(old,source.count(old))
    source=source.replace(old,new)
change('"""C64 direct-RR versus current gateway; frozen truth workload and native AIPerf."""',
    '"""C256 direct/gateway, 60 seconds each; selected per-node16 profile."""')
change("[(256,'A'),(256,'B'),(1024,'B')]", "[(256,'A'),(256,'B')]")
change("    arms=[]\n", "    policy=read(CURRENT/'benchmark-policy.json')\n    overlay=read(CURRENT/'selected-capacity-overlay.json')\n    assert policy['max_load_concurrency']==256 and overlay['routing']['max_concurrency_per_instance']==16\n    arms=[]\n")
change("        name=f'C{concurrency}{letter}'", "        assert concurrency<=policy['max_load_concurrency']\n        name=f'C{concurrency}{letter}'")
change("            config['routing']['max_concurrency_per_instance']=64\n            config['routing']['queue'].update(enabled=True,short_capacity=4096,long_capacity=1024,max_wait_ms=60000,\n                retry_interval_ms=10,aging_ms=1000,max_redispatch_attempts=0)\n            config['rate_limit'].update(default_burst=8192,global_burst=8192)",
    "            for section,values in overlay.items():\n                for key,value in values.items():\n                    if isinstance(value,dict): config[section].setdefault(key,{}).update(value)\n                    else: config[section][key]=value\n            assert config['routing']['max_concurrency_per_instance']==16\n            assert config['rate_limit']['global_burst']==256")
change("pair_id='C256_CAPACITY_60S' if concurrency==256 else 'C1024_CAPACITY_60S'", "pair_id='C256_CAP16_CURRENT_60S'")
change("gateway='Current M7 queue fixes; first_token; per-node execution cap64; bounded waiting4096 short/1024 long; max wait60s; global/tenant burst8192; adaptive controller remains disabled'",
    "gateway='Selected first_token profile: per-node16 (four nodes total64); bounded short/long waiting256/64; max wait60s; global/tenant burst256; adaptive remains disabled'")
change("scaling='C1024 gateway is a standalone capacity test, not a paired C1024 baseline comparison'",
    "scaling='Only C256; no higher concurrency run is permitted'")
change("authorization='User requested high gateway concurrency and capacity; retain agreed 60-second short-test windows'",
    "authorization='User explicitly requested C256 after capping test concurrency at256; baseline and selected gateway each60s'")
change("    paths+=list((R/'configs').glob('*.json'))", "    paths += [CURRENT/'selected-capacity-overlay.json',CURRENT/'benchmark-policy.json']\n    paths+=list((R/'configs').glob('*.json'))")
change("    verify(manifest)\n    assert not any((R/'runs').iterdir())", "    verify(manifest)\n    assert all(a['concurrency']==256 for a in manifest['arms']+manifest['quality_arms'])\n    assert read(R/'configs/C256B.json')['routing']['max_concurrency_per_instance']==16\n    assert not any((R/'runs').iterdir())")
change('WINDOW {index}/3', 'WINDOW {index}/2')
(out/'campaign.py').write_text(source,encoding='utf-8')
subprocess.run([sys.executable,str(out/'campaign.py'),'prepare'],check=True)
cfg=json.loads((out/'configs/C256B.json').read_text(encoding='utf-8'))
selected=json.loads((R/'validation-config-c256.json').read_text(encoding='utf-8'))
assert cfg==selected,'Timed candidate must exactly match the validated selected config'
print('C256 only; selected config matched exactly; per-node16 execution cap.',flush=True)
