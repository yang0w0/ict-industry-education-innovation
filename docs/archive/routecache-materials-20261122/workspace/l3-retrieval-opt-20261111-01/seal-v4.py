"""Verify the frozen source and checksum the current delivery, after owned cleanup."""
import datetime as dt
import json
import subprocess
import sys
import harness as h

source_freeze=json.loads((h.OUT/'V4-SOURCE-FROZEN.json').read_text(encoding='utf-8'))
result=subprocess.run([sys.executable,'snapshot.py','after','--root',str(h.ROOT),'--output',str(h.OUT)],cwd=h.OUT,capture_output=True,text=True,encoding='utf-8')
(h.OUT/'final-source-snapshot-console.log').write_text(result.stdout+result.stderr,encoding='utf-8')
assert result.returncode==0
assert h.sha(h.OUT/'source-after.json')==source_freeze['source_inventory_sha256'],'source drift'
assert h.sha(h.OUT/'bin/candidate-gateway.exe')==source_freeze['binary_sha256']
h.save(h.OUT/'source-final-verification.json',dict(source_unchanged_since_freeze=True,
    source_inventory_sha256=h.sha(h.OUT/'source-after.json'),binary_sha256=h.sha(h.OUT/'bin/candidate-gateway.exe')))
prefix=json.loads((h.OUT/'FINAL-V4-RESULT.json').read_text(encoding='utf-8'))['validation_prefix']
v=json.loads((h.OUT/(prefix+'-summary.json')).read_text(encoding='utf-8'))
a=json.loads((h.OUT/'aiperf-final-v4-01/summary.json').read_text(encoding='utf-8'))
bank=json.loads((h.OUT/'post-aiperf-v4-bank-fingerprint.json').read_text(encoding='utf-8'))
closed=json.loads((h.OUT/'owned-final-closure.json').read_text(encoding='utf-8'))
assert v['safety_qualified'] and a['all_checks_pass'] and bank['unchanged']
assert closed['all_owned_ports_free']
for name in ['awake-run-prepare-v4.json','awake-run-calibration-v4.json','awake-run-refresh-v4.json','awake-run-measurement-v4.json']:
    value=json.loads((h.OUT/name).read_text(encoding='utf-8'))
    assert value['released'] and not value['clock_gaps'] and value['exit_code']==0
files=set()
for folder in ['aiperf-final-v4-01',prefix+'-c64',prefix+'-c1',prefix+'-fence',prefix+'-revision',
               'bank-backup-v4','fresh-v4','v4-33k']:
    files.update(p for p in (h.OUT/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
for pattern in ['final-v4-*.json','PARAMETERS-LOCK-V4.json','EPOCH-V4*.json','PROTOCOL*.json',
                'selected-profile-v4*.json','CALIBRATION-GATE-V4*.json','best-config-v4*.json',
                'calibration-v4-*.json','refresh-v4-*.json','awake-run-*.json','*-v4-execution.json','*v4-exec2*.json',
                'EXECUTION-AMENDMENT-V4-*.json','FINAL-V4-RESULT.json']:
    files.update(h.OUT.glob(pattern))
for name in ['REPORT.md','metrics-v4.csv','changes-v4.patch','changed-files-v4.json','source-v4-after.json',
    'V4-SOURCE-FROZEN.json','source-final-verification.json','owned-final-closure.json',
    'post-aiperf-v4-bank-fingerprint.json','full-validation.json','prepare-v4-receipt.json',
    'measurement-header-offline-checks.json','validate-v4-static-checks.json','validate-v4-USAGE.txt',
    'harness.py','experiment.py','aiperf_compare.py','calibrate_v4.py','calibrate_refresh_v4.py',
    'validate_v4.py','validate_v4_offline_checks.py','measure_v4.py','report_v4.py','seal_v4.py',
    'validate_v4.executed-attempt1.py','measure_v4.executed-attempt1.py',
    'fresh-validation-v4-console.log','fresh-validation-v4-execution.json','measurement-v4-console.log',
    'archive_bank.py','reopen.py','awake_run.py','bin/candidate-gateway.exe',
    'opt_n11000_v4_hnsw32-points.json','opt_n11000_v4_hnsw32-import-audit.json']:
    files.add(h.OUT/name)
files.update(p for p in (h.OUT/'race-m8-v4-taskview').rglob('*') if p.is_file())
manifest={p.relative_to(h.OUT).as_posix():dict(bytes=p.stat().st_size,sha256=h.sha(p)) for p in sorted(files) if p.is_file()}
h.save(h.OUT/'delivery-sha256.json',dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),files=manifest,
    safety_qualified=True,recall_latency_target_reached=v['target_reached'],aiperf_checks_pass=True,
    source_and_bank_unchanged=True,all_owned_ports_free=True))
print(json.dumps(dict(sealed_files=len(manifest),target_reached=v['target_reached'])))
