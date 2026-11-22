"""Read-only verification of inherited evidence, source identities and budget."""
import datetime, hashlib, json, pathlib

HERE=pathlib.Path(__file__).resolve().parent
BASE=HERE.parent
OLD=BASE/'scheduler-s2-20261105'
def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(pathlib.Path(p).read_text('utf-8'))

manifest=read(OLD/'publication-manifest.json')
checks={str(pathlib.Path('scheduler-s2-20261105')/p):sha(OLD/p)==v for p,v in manifest['files'].items()}
source=read(OLD/'source-candidate.json')
root=pathlib.Path(source['source_root'])
source_checks={p:sha(root/p)==v for p,v in source['source_files'].items()}
runtime=read(BASE/'scheduler-c64-20261105/source-candidate.json')['runtime']
binary_checks={k:sha(v['path'])==v['sha256'] for k,v in runtime.items()}
assert all(checks.values()) and all(source_checks.values()) and all(binary_checks.values())
ledger=BASE/'load-ledger.jsonl'
entries=[json.loads(s) for s in ledger.read_text('utf-8').splitlines() if s.strip()]
last=next(e for e in reversed(entries) if 'charged_total_seconds' in e)
charged=last['charged_total_seconds']
receipt={'schema':'followup_frozen_input_verification_v1','at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
         'status':'PASS','old_manifest_sha256':sha(OLD/'publication-manifest.json'),'old_evidence_checks':checks,
         'source_root':str(root),'source_checks':source_checks,'binary_checks':binary_checks,
         'ledger_sha256':sha(ledger),'latest_budget_event':last,
         'budget':{'charged_seconds':charged,'limit_seconds':86400,'protected_seconds':14640,
                   'available_seconds':86400-charged-14640,'new_charge_seconds':0},
         'no_load_or_ownership_acquisition':True}
(HERE/'input-verification.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n','utf-8')
print(json.dumps({'pass':True,'old_evidence_files':len(checks),'source_files':len(source_checks),'budget':receipt['budget']}))
