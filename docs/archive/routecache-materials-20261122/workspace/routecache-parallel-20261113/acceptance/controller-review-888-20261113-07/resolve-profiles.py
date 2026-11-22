"""Resolve copied legacy profile definitions offline; does not start AIPerf."""
import argparse
import json
from pathlib import Path
import sys

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bundle',type=Path,required=True)
p.add_argument('--actual-input',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
sys.path.insert(0,str(a.bundle/'legacy/executor'))
import profiles
plan=json.loads((a.bundle/'PLAN.json').read_text('utf8'));rows=[]
for phase in plan['phases']:
    if phase['role']=='DIAG':continue
    role=phase['role'];urls=plan['topology']['direct_urls'] if role=='D' else [plan['topology']['gateway_url']]
    args=profiles.command(sys.executable,role,urls,a.actual_input,a.bundle/'NOT-CREATED-native-artifacts'/phase['phase_id'],phase['concurrency'])
    resolved=profiles.resolve(args,phase['concurrency'])
    rows.append(dict(phase=phase['phase_id'],command_redacted=args,resolved=resolved,execute=False))
with a.out.open('x',encoding='utf8') as f:json.dump(dict(status='OFFLINE_PARSE_ONLY_NO_REQUESTS',profiles=rows),f,indent=2)
print(json.dumps(dict(parsed=len(rows),HTTP=0,native_processes=0)))
