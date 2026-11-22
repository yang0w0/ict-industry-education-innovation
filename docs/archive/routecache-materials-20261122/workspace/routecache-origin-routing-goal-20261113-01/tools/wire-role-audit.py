"""Strict delta-role audit, separate from native transport/JSON terminal errors."""
import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser();ap.add_argument('--history-only',action='store_true');args=ap.parse_args()
history=ROOT.parent/'l3-retrieval-opt-20261111-01/aiperf-full-c32-2round-20261113-03'
if args.history_only:
    s=json.loads((ROOT/'analysis/historical/summary.json').read_text('utf-8-sig'))
    arms=[dict(batch=history.name,arm=r,face=f,n=s[r][f]['n']) for r in ('r1','r2') for f in ('baseline','gateway')]
else:arms=list(csv.DictReader((ROOT/'analysis/ARMS.csv').open(encoding='utf-8-sig')))
result=[];bad=[]
for arm in arms:
    folder=history/arm['arm'] if args.history_only else ROOT/'runs'/arm['batch']/arm['arm']
    p=folder/arm['face']/'aiperf/profile_export_raw.jsonl';h=hashlib.sha256();n=requests=packets=0
    for line in p.open('rb'):
        h.update(line);r=json.loads(line);n+=1;count=0;values=collections.Counter()
        for response in r.get('responses',[]):
            for packet in response.get('packets',[]):
                try:obj=json.loads(packet.get('value',''))
                except (ValueError,TypeError):continue
                if not isinstance(obj,dict):continue
                for c in obj.get('choices') or []:
                    d=c.get('delta') or {}
                    if 'role' in d and d['role']!='assistant':
                        count+=1;values[repr(d['role'])]+=1
        if count:
            requests+=1;packets+=count;bad.append(dict(batch=arm['batch'],arm=arm['arm'],face=arm['face'],client_id=r['metadata']['x_request_id'],invalid_role_packets=count,role_values=dict(values)))
    assert n==int(float(arm['n']))
    result.append(dict(batch=arm['batch'],arm=arm['arm'],face=arm['face'],n=n,requests_with_explicit_invalid_delta_role=requests,invalid_role_packets=packets,raw_sha256=h.hexdigest()))
out=ROOT/('analysis/historical' if args.history_only else 'analysis')
summary=dict(status='STRICT_ROLE_VIOLATIONS_PRESENT' if bad else 'PASS',n=sum(x['n'] for x in result),requests_with_explicit_invalid_delta_role=sum(x['requests_with_explicit_invalid_delta_role'] for x in result),invalid_role_packets=sum(x['invalid_role_packets'] for x in result),arms=result,limit='Native HTTP/JSON/DONE error audit is a distinct contract. Empty role can violate strict cache envelope while native client still reports HTTP200/stop. TTFT samples are not removed or rewritten.')
(out/'wire-role-audit.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
with (out/'wire-role-violations.csv').open('w',encoding='utf-8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(bad[0]) if bad else ['NONE']);w.writeheader();w.writerows(bad)
print(json.dumps({k:v for k,v in summary.items() if k not in ('arms','limit')}))
