"""Review receipts and re-run the external numerical audit without altering inputs."""
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent

def sha(path):
    with Path(path).open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()

def main():
    output = ROOT / 'checks' / 'build-and-numeric-audit.json'
    assert not output.exists(), 'receipt already exists'
    seal_path = ROOT / 'source-seal/receipt.json'
    seal = json.loads(seal_path.read_text(encoding='utf-8'))
    repo = Path(seal['repo'])
    drift = [name for name, info in seal['files'].items()
             if not (repo/name).is_file() or sha(repo/name) != info['sha256']]
    stages = ['m4-focus', 'm7-focus', 'm3-focus', 'm8-focus', 'm8-package',
              'm11-focus-fixed', 'repository-tests', 'repository-vet',
              'repository-build', 'gateway-candidate-build']
    checks = {stage: json.loads((ROOT/'logs'/f'{stage}-receipt.json').read_text(encoding='utf-8'))
              for stage in stages}
    audit = ROOT / 'minimax-numeric-audit/audit.py'
    inputs = [ROOT.parent/'routecache-rigorous-vector16-20261115-01/paired-analysis.json',
              ROOT/'contract-freeze-v1.json']
    before = {str(path): sha(path) for path in inputs}
    start = time.perf_counter()
    result = subprocess.run([sys.executable, str(audit)], cwd=audit.parent,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    elapsed = time.perf_counter()-start
    (ROOT/'logs/numeric-audit-root.log').write_bytes(result.stdout)
    after = {str(path): sha(path) for path in inputs}
    report = audit.with_name('report.md')
    record = dict(timestamp=datetime.datetime.now().astimezone().isoformat(),
        source_seal_sha256=sha(seal_path), source_files=len(seal['files']), source_drift=drift,
        candidate=str(ROOT/'bin/gateway.exe'), candidate_sha256=sha(ROOT/'bin/gateway.exe'),
        stages=checks, numerical_audit=dict(script=str(audit), script_sha256=sha(audit),
            report_sha256=sha(report), exit_code=result.returncode, elapsed_seconds=elapsed,
            input_sha256=after, inputs_unchanged=before==after,
            stdout_log=str(ROOT/'logs/numeric-audit-root.log')),
        first_m11_failure_preserved=str(ROOT/'logs/m11-focus-receipt.json'))
    record['pass'] = not drift and all(check['exit_code']==0 for check in checks.values()) and result.returncode==0 and before==after
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(record, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({key:record[key] for key in ['pass','source_files','source_drift','candidate','candidate_sha256','numerical_audit']},ensure_ascii=False))
    return 0 if record['pass'] else 1

if __name__ == '__main__':
    sys.exit(main())
