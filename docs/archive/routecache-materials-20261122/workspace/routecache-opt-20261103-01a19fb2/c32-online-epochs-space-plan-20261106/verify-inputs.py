"""Read-only identity/budget capture. Never reserves, charges or starts services."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import psutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=sha)


def main():
    previous = ROOT / 'c32-online-epochs-abba-20261106'
    candidate = ROOT / 'c32-online-epochs-candidate-20261106'
    source = read(candidate / 'source-identity.json')
    checked = source['source_inputs'] + [source['binary']]
    for record in checked:
        actual = identity(record['path'])
        assert actual['sha256'] == record['sha256'], record['path']
        assert actual['bytes'] == record['bytes'], record['path']
    ledger = identity(ROOT / 'load-ledger.jsonl')
    assert ledger == read(previous / 'budget-receipt.json')['ledger']
    entries = [json.loads(line) for line in (ROOT / 'load-ledger.jsonl').read_text(encoding='utf-8-sig').splitlines() if line]
    charged = [row['charged_total_seconds'] for row in entries if 'charged_total_seconds' in row][-1]
    assert charged == 61562
    inputs = [previous / 'RESULT.md', previous / 'resource-admission-result.json',
              previous / 'final-resource/stock-current.json', previous / 'adjudication/RULES-v2.md',
              previous / 'adjudication/freeze-v2.json', previous / 'race/race-result.json',
              candidate / 'source-identity.json', ROOT / 'c32-toolchain-fixed-20261106/reporting/forecast-audit.json']
    processes = []
    inaccessible = 0
    for proc in psutil.process_iter(['pid', 'name', 'create_time']):
        try:
            if (proc.info['name'] or '').lower() in {'go.exe', 'compile.exe', 'link.exe', 'aiperf.exe', 'gateway.exe', 'gateway-online-epochs.exe', 'mock-backend.exe'}:
                processes.append(proc.info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            inaccessible += 1
    result = dict(at_utc=datetime.now(timezone.utc).isoformat(), scope='read-only space plan; no admission',
                  input_identities=[identity(p) for p in inputs], source_inputs_checked=len(source['source_inputs']),
                  candidate_normal_binary=identity(source['binary']['path']), source_unchanged=True,
                  race='REUSED_PASS; no detector rerun', ledger=ledger, charged_total_seconds=charged,
                  protected_seconds=14640, C64_reserved_seconds=1000, unreserved_seconds=86400-charged-14640-1000,
                  new_reservation_seconds=0, new_charge_seconds=0, performance='NOT_RUN',
                  named_process_snapshot=processes, inaccessible_processes=inaccessible,
                  process_probe_limit='Point-in-time named processes; per-file exclusive probes separately record current use. No process stopped.')
    (HERE / 'input-budget-receipt.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ['source_inputs_checked', 'source_unchanged', 'charged_total_seconds', 'unreserved_seconds', 'new_reservation_seconds', 'new_charge_seconds', 'named_process_snapshot']}))


if __name__ == '__main__':
    main()
