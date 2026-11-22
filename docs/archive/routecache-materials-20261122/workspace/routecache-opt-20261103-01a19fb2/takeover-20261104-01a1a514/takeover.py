"""Read-only takeover checks and append-only receipt; no load activation."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
SOURCE = BASE.parent / 'routecache-main-integration-20261102-5c07abf'
sys.path.insert(0, str(BASE))
from storage_inventory import frozen_roots, inventory, resource_observation

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def main():
    candidate = json.loads((BASE/'round-004/candidate-v16.json').read_text('utf-8'))
    checks = {p: sha(SOURCE/p) == digest for p, digest in candidate['source_files'].items()}
    dirty = subprocess.check_output(['git', 'status', '--porcelain=v1', '-uall'], cwd=SOURCE).decode('utf-8')
    (ROOT/'source-before.status.txt').write_text(dirty, encoding='utf-8')
    with (ROOT/'source-before.patch').open('xb') as out:
        subprocess.run(['git', 'diff', '--binary', 'HEAD'], cwd=SOURCE, stdout=out, check=True)
    untracked = subprocess.check_output(['git', 'ls-files', '--others', '--exclude-standard'], cwd=SOURCE).decode('utf-8').splitlines()
    for name in untracked:
        dest = ROOT/'source-before-untracked'/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as out:
            out.write((SOURCE/name).read_bytes())
    snap = inventory(frozen_roots(BASE/'constraints-audit.json'))
    value = {'at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'thread_id':'01a1a514-8ec2-7e30-8bb9-f6e4b6d292a3',
        'source':str(SOURCE), 'parent_candidate':'round-004/candidate-v16.json',
        'source_checks': checks, 'all_parent_source_exact':all(checks.values()),
        'parent_binary_exact':sha(candidate['binary']['path']) == candidate['binary']['sha256'],
        'untracked_preserved':untracked,
        'ledger_sha256_before':sha(BASE/'load-ledger.jsonl'),
        'inventory':snap, 'host':resource_observation(BASE),
        'charged_seconds':37512, 'protected_hold_seconds':14640,
        'source_ownership':{'M8':'miss_mechanism','M11':'root, no changes yet','M14_WIP':'unclaimed preserved'},
        'old_thread':'completed/inactive; latest correction separates missing PPU from local optimization scope',
        'new_load_started':False}
    with (ROOT/'takeover-receipt.json').open('x', encoding='utf-8') as f:
        json.dump(value,f,indent=2,ensure_ascii=True)
    if not all(checks.values()) or snap['errors'] or not value['parent_binary_exact']:
        raise RuntimeError('Takeover source/evidence mismatch; inspect receipt')
    with (BASE/'load-ledger.jsonl').open('a', encoding='utf-8') as f:
        f.write(json.dumps({'at_utc':value['at_utc'],'event':'TAKEOVER_REGISTERED',
            'thread_id':value['thread_id'],'path':str(ROOT),'charged_total_seconds':37512,
            'new_charge_seconds':0,'formal_hold_seconds':14640,
            'receipt_sha256':sha(ROOT/'takeover-receipt.json')})+'\n')
    print(json.dumps({'source_files_matched':len(checks),'binary_exact':True,
        'inventory_gate_bytes':snap['gate_bytes'],'host':value['host'],'charged_seconds':37512}))

if __name__ == '__main__':
    main()
