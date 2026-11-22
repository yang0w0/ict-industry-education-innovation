"""Recover only sampled inflight aggregates from normally closed gateway arms."""
import csv
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
ROUTE=ROOT.parents[2]/'routecache-origin-routing-goal-20261113-01'


def main():
    rows=[];fingerprints={}
    for batch in sorted((ROUTE/'runs').iterdir()):
        if not batch.is_dir():continue
        for arm in sorted(batch.iterdir()):
            folder=arm/'gateway';receipt=folder/'receipt.json';telemetry=folder/'telemetry.jsonl'
            if not receipt.exists() or not telemetry.exists():continue
            raw=receipt.read_bytes();r=json.loads(raw.decode('utf-8-sig'))
            if r.get('state')!='finished' or r.get('all_arm_processes_closed_normally') is not True:continue
            data=telemetry.read_bytes();samples=[json.loads(l) for l in data.decode('utf-8-sig').splitlines() if l.strip()]
            vals=[sum(n['inflight'] for n in s['nodes']) for s in samples if len(s.get('nodes',[]))==4]
            if not vals:continue
            rows.append(dict(batch=batch.name,arm=arm.name,http_concurrency=r.get('concurrency'),
                samples=len(vals),sampled_nonatomic_sum_max=max(vals),gateway_sha256=r.get('gateway_sha256')))
            fingerprints[str(receipt)]=hashlib.sha256(raw).hexdigest()
            fingerprints[str(telemetry)]=hashlib.sha256(data).hexdigest()
    out=ROOT/'evidence/closed-alignment';out.mkdir(parents=True,exist_ok=True)
    with (out/'ALL-CLOSED-SAMPLED-PEAKS.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    (out/'PEAK-INPUTS-SHA256.json').write_text(json.dumps(fingerprints,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(arms=len(rows),max_sampled_sum=max(r['sampled_nonatomic_sum_max'] for r in rows),
        peak38_arms=[r for r in rows if r['sampled_nonatomic_sum_max']==38]),ensure_ascii=False))


if __name__=='__main__':main()
