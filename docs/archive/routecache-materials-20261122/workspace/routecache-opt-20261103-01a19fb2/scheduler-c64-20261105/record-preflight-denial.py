import datetime, hashlib, json, pathlib, shutil
here = pathlib.Path(__file__).resolve().parent
base = here.parent
out = here / 'preflight-denied-01'
out.mkdir(exist_ok=False)
paths = [base/'sc64/a01/admission.json', base/'sc64/a01/stable-headroom.json', here/'arm-01.log', base/'dispatch-owner.json']
files = []
for path in paths:
    target = out / path.name
    shutil.copy2(path, target)
    files.append({'path': str(target), 'sha256': hashlib.sha256(target.read_bytes()).hexdigest()})
assert not (base/'sc64/a01/dispatch.json').exists()
receipt = {'event': 'PREFLIGHT_DENIED_BEFORE_ACTIVATION', 'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
           'phase': 'native_C64_scheduler_disabled_ABBA_v1', 'reason': 'aggregate_early_gate',
           'services_started': 0, 'business_requests_issued': 0, 'charged_seconds': 0,
           'charged_total_seconds': 48262, 'rule': 'preflight refused before activation; activated failed starts still charge 250',
           'receipt': str(out), 'files': files}
(out/'receipt.json').write_text(json.dumps(receipt, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
with (base/'load-ledger.jsonl').open('a', encoding='utf-8') as f:
    f.write(json.dumps(receipt, ensure_ascii=False)+'\n')
print(json.dumps({'preserved':str(out),'charged_seconds':0}))
