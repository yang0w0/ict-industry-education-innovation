"""Reuse frozen C256 client and lifecycle controls without editing originals."""
import hashlib,json,shutil
from pathlib import Path
R=Path(__file__).resolve().parent;TEAM=R.parent/'routecache-supervisor-20261114-01'
OLD=TEAM/'member-validation/int4-c256-user01-E02';H=R/'harness';H.mkdir(exist_ok=False)
pins={}
for name in ['base.py','helper.py','audit.py','capacity.py','owned_native.py','console_control_v5.py','mock_judge.py','sample_resources.py','B.json']:
    p=OLD/name;shutil.copy2(p,H/name);pins[name]=hashlib.sha256(p.read_bytes()).hexdigest()
shutil.copytree(OLD/'profile',H/'profile')
p=H/'base.py';s=p.read_text('utf-8');old="argv=[str(NATIVE/'bin/shared-gpu.exe'),'-profile',str(R/'profile/qwen38-27b-2xa100-int4.json'),'-mode','serve','-allow-estimated']";assert s.count(old)==1
s=s.replace(old,"argv=[str(SIM_BINARY),'-profile',str(R/'profile/qwen38-27b-2xa100-int4.json'),'-mode','serve','-allow-estimated',*SIM_EXTRA_ARGS]")
p.write_text(s,encoding='utf-8')
(R/'harness-parent-manifest.json').write_text(json.dumps(dict(parent=str(OLD),files=pins,adapter='only shared-GPU binary selection and optional diagnostic arguments'),indent=2)+'\n',encoding='utf-8')
print('Frozen C256 harness copied; shared-GPU executable/trace args only adapter')
