"""Reuse only the already-pinned three public request archives; no new load."""
from pathlib import Path
import json,sys,hashlib
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'controller'))
sys.path.insert(0,str(ROOT/'controller/controller-kernel'))
from partition_metrics import partition_metrics
from analyze_existing import read,save

def main():
    refs=read(ROOT/'evidence/INPUTS-SHA256.json');out={}
    for arm in ('01-G-R0','04-G-R0','05-G-R0'):
        ref=next(v for v in refs.values() if v['path'].endswith(arm+'\\gateway\\requests-audited.json'))
        path=Path(ref['path']);assert hashlib.sha256(path.read_bytes()).hexdigest()==ref['sha256']
        out[arm]=partition_metrics(read(path))
    target=ROOT/'evidence/INITIAL32-STEADY.json';assert not target.exists(),'preserve previous evidence'
    save(target,{'state':'HISTORICAL_READONLY_PARTITION_RECOMPUTE','arms':out,'new_native':0,
        'late_correct_hit_cases':'CORRECT-HIT-RISK2.jsonl, exact per-case evidence; no candidate result inferred'})
    print(json.dumps({k:{n:{f:s[f] for f in ('requests_started','REPEAT_all','NEW_all','correct_L3_hits','wrong_reuse','HTTP_failures')}
        for n,s in v['partitions'].items()} for k,v in out.items()}))

if __name__=='__main__':main()
