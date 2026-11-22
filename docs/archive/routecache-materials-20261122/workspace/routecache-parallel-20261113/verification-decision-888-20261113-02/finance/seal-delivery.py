"""Hash only this finance delivery; never alter its evidence owners."""
from pathlib import Path
import json
import hashlib
from catalog import ROOT,write_json

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    result=json.loads((ROOT/'RESULT.json').read_text(encoding='utf-8'))
    validation=json.loads((ROOT/'VALIDATION.json').read_text(encoding='utf-8'))
    assert validation['status']=='PASS_OFFLINE_AUDIT_ONLY'
    excluded={'FILES-SHA256.json','DELIVERY.json'}
    files={p.relative_to(ROOT).as_posix():sha(p) for p in sorted(ROOT.rglob('*')) if p.is_file() and p.name not in excluded and '__pycache__' not in p.parts}
    write_json(ROOT/'FILES-SHA256.json',files)
    delivery={'status':result['status'],'work_event_cutoff_asia_shanghai':result['work_event_cutoff_asia_shanghai'],'source_acquisition_end_asia_shanghai':result['source_acquisition_end_asia_shanghai'],'manifest':'FILES-SHA256.json','manifest_sha256':sha(ROOT/'FILES-SHA256.json'),'files':len(files),'key_files':{n:sha(ROOT/n) for n in ['HANDOFF.md','RESULT.json','FINAL-DECISION-TABLE.json','PRECISE-GAPS-AND-OWNERS.json','CANONICAL-REPLAY.json','NEXT-EXECUTION-PROMPT.txt','VALIDATION.json','IMMUTABLE-SOURCE-PROOF.json']},'currency_amount':None,'canonical_charged_quota_seconds':66072,'current_spendable_balance':None,'ledger_writer_actions':0,'new_machine_execution':False,'old_holdout_and_792_modified':False}
    write_json(ROOT/'DELIVERY.json',delivery)
    for n,w in files.items():assert sha(ROOT/n)==w,n
    print(json.dumps({'status':delivery['status'],'files':len(files),'delivery_sha256':sha(ROOT/'DELIVERY.json'),'manifest_sha256':delivery['manifest_sha256']},ensure_ascii=True))

if __name__=='__main__':main()
