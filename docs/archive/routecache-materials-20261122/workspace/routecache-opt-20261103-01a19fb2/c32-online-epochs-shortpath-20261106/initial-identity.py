"""Validate old evidence and frozen candidate; read current budget only."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def identity(p):
    p=Path(p)
    with p.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=digest)
def check(row):
    actual=identity(row['path'])
    assert actual['bytes']==row['bytes'] and actual['sha256']==row['sha256'],row['path']

def main():
    old=ROOT/'c32-online-epochs-execution-20261106';index=read(old/'evidence-index.json')
    for row in index['artifacts']+index['references']:check(row)
    source=read(ROOT/'c32-online-epochs-candidate-20261106/source-identity.json')
    for row in source['source_inputs']+[source['binary']]:check(row)
    ledger=ROOT/'load-ledger.jsonl';data=ledger.read_bytes()
    rows=[json.loads(line) for line in data.decode('utf-8').splitlines() if line]
    charged=[row['charged_total_seconds'] for row in rows if 'charged_total_seconds' in row][-1]
    assert charged==62862,'Current ledger drift requires reconciliation before activation'
    assert read(old/'group-reservation.json')['remaining_reserved_seconds']==0
    result=dict(at_utc=datetime.now(timezone.utc).isoformat(),old_evidence_verified=len(index['artifacts'])+len(index['references']),
        old_failed_A1_preserved=True,source_inputs_verified=len(source['source_inputs']),
        normal_candidate_binary=identity(source['binary']['path']),race_reused=True,race_rerun=False,
        ledger=identity(ledger),charged_total_seconds=charged,protected_seconds=14640,C64_reserved_seconds=1000,
        unreserved_seconds=86400-charged-14640-1000,new_reservation_seconds=0,new_charge_seconds=0)
    (HERE/'initial-identity.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ['old_evidence_verified','source_inputs_verified','charged_total_seconds','unreserved_seconds']}))

if __name__=='__main__':main()
