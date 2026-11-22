"""Metadata-only path repair from this script's actual filesystem location."""
from pathlib import Path, PureWindowsPath
import datetime
import hashlib
import json
import shutil

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
ROOT = BASE.parent
NAMES = ('runner-freeze.json', 'runner-validation.json', 'budget-reservation.json', 'native-admission.json')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(name):
    return json.loads((HERE/name).read_text(encoding='utf-8'))


def write(name, value):
    path = HERE/name
    path.write_text(json.dumps(value, ensure_ascii=True, indent=2)+'\n', encoding='utf-8')


repairs = []


def actual_path(value):
    if not isinstance(value, str):
        return value
    parsed = PureWindowsPath(value)
    if not parsed.is_absolute():
        return value
    if Path(value).exists():
        return str(Path(value).resolve())
    parts = parsed.parts
    if len(parts) >= 3 and parts[0].lower() == ROOT.anchor.lower():
        candidate = ROOT.joinpath(*parts[2:])
        if candidate.exists():
            repairs.append({'old': value, 'new': str(candidate.resolve())})
            return str(candidate.resolve())
    raise FileNotFoundError('Metadata absolute path has no actual owning file: '+ascii(value))


def fix(value):
    if isinstance(value, dict):
        result = {}
        for key, child in value.items():
            key = actual_path(key)
            if key in result:
                raise ValueError('Path repair would collide')
            result[key] = fix(child)
        return result
    if isinstance(value, list):
        return [fix(child) for child in value]
    return actual_path(value)


out = HERE/'metadata-invalid-v1'
out.mkdir(exist_ok=False)
before = {name: sha(HERE/name) for name in NAMES}
for name in NAMES:
    shutil.copyfile(HERE/name, out/name)
    assert sha(out/name) == before[name]
old_freeze = read('runner-freeze.json')
budget = fix(read('budget-reservation.json'))
assert sha(budget['old_C30_plan_stop']) == budget['old_C30_plan_stop_sha256']
write('budget-reservation.json', budget)
admission = fix(read('native-admission.json'))
assert Path(admission['budget_receipt']) == HERE/'budget-reservation.json'
admission['budget_receipt_sha256'] = sha(HERE/'budget-reservation.json')
write('native-admission.json', admission)
validation = fix(read('runner-validation.json'))
write('runner-validation.json', validation)
freeze = fix(old_freeze)
changed_metadata = {str(HERE/name) for name in NAMES}
for path, digest in freeze['files'].items():
    assert Path(path).is_file(), ascii(path)
    if path not in changed_metadata:
        assert sha(path) == digest, 'Immutable source/artifact changed: '+ascii(path)
freeze['files'] = {path: sha(path) for path in freeze['files']}
assert len(freeze['files']) == 21
for path, digest in validation['fixtures'].items():
    assert sha(path) == digest, 'Original failed-arm evidence changed'
write('runner-freeze.json', freeze)
for name in NAMES:
    fix(read(name))
receipt = {'schema': 'C30_infra2_metadata_path_repair_v1', 'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
           'scope': 'native_C30_w4_RP2_DG22_ABBA_infra2_v1', 'metadata_only': True,
           'preserved_invalid_directory': str(out), 'old_sha256': before,
           'new_sha256': {name: sha(HERE/name) for name in NAMES}, 'path_repairs': repairs,
           'frozen_files_exist_and_sha_match': 21, 'original_fixture_paths_sha_match': 5,
           'business_source_changed': False, 'load_started': False}
write('metadata-repair-receipt.json', receipt)
print(json.dumps({'passed': True, 'hashes': receipt['new_sha256'], 'repairs': len(repairs)}, ensure_ascii=True))
