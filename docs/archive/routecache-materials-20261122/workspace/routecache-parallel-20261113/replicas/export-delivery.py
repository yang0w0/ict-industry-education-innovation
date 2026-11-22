"""Freeze module patch and receipts without modifying any owning source."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import zipfile


ROOT = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
module_files = ['partition_deploy.py', 'test_partition_deploy.py', 'launcher_fixture.py', 'DEPLOYMENT.md', 'SHARED-BOUNDARY.md']
patch = []
for name in module_files:
    lines = (ROOT / name).read_text(encoding='utf-8').splitlines()
    target = 'deploy/replicas/' + name
    patch.extend(['diff --git a/' + target + ' b/' + target, 'new file mode 100644', '--- /dev/null', '+++ b/' + target,
                  '@@ -0,0 +1,' + str(len(lines)) + ' @@', *['+' + line for line in lines]])
(ROOT / 'module.patch').write_text('\n'.join(patch) + '\n', encoding='utf-8')
checked = subprocess.run(['git', 'apply', '--check', str(ROOT / 'module.patch')], cwd=ROOT / 'source', capture_output=True, text=True)
if checked.returncode:
    raise RuntimeError(checked.stderr)
tested_files = {name: sha(ROOT / name) for name in module_files if name.endswith('.py')}
previous = json.loads((ROOT / 'PYTHON-CHECKS.json').read_text(encoding='utf-8')) if (ROOT / 'PYTHON-CHECKS.json').exists() else {}
if not (previous.get('passed') and previous.get('file_sha256') == tested_files):
    tests = subprocess.run([sys.executable, '-B', '-m', 'unittest', '-v', 'test_partition_deploy'], cwd=ROOT, capture_output=True, text=True)
    (ROOT / 'python-tests.log').write_text(tests.stdout + tests.stderr, encoding='utf-8')
    if tests.returncode:
        raise RuntimeError('Python tests failed')
    (ROOT / 'PYTHON-CHECKS.json').write_text(json.dumps({
        'passed': True, 'command': [sys.executable, '-B', '-m', 'unittest', '-v', 'test_partition_deploy'],
        'tests': 7, 'native': 'NOT_RUN unless a separate native receipt is present',
        'scope': 'SQLite and actual Python child supervision only; not gateway/cache proof',
        'tested_unix': time.time(), 'file_sha256': tested_files
    }, indent=2), encoding='utf-8')
base = json.loads((ROOT / 'BASELINE.json').read_text(encoding='utf-8'))
with zipfile.ZipFile(base['source_zip']) as source:
    names = [name for name in source.namelist() if not name.endswith('/')]
    assert len(names) == base['files']
    assert all(sha(ROOT / 'source' / name) == hashlib.sha256(source.read(name)).hexdigest() for name in names)
native_runs = []
for result in sorted((ROOT / 'runs').glob('*/RESULT.json')):
    data = json.loads(result.read_text(encoding='utf-8'))
    native_runs.append({'path': str(result.relative_to(ROOT)), 'sha256': sha(result),
                        'passed': data['passed'], 'scope': data.get('scope')})
files = [*sorted(ROOT.glob('*.py')), *sorted(ROOT.glob('*.md')), ROOT / 'module.patch', ROOT / 'BASELINE.json',
         ROOT / 'READY-TO-RUN.json', ROOT / 'WINDOW-GATE-CHECKS.json', ROOT / 'python-tests.log',
         ROOT / 'PYTHON-CHECKS.json',
         ROOT / 'INHERITED.json', ROOT / 'TASK-STATE.json',
         *sorted((ROOT / 'inputs').glob('*')), *sorted(p for p in (ROOT / 'inherited').rglob('*') if p.is_file())]
files.extend(ROOT / name for name in ['NATIVE-BASELINE.json', 'INHERITED-v8-native.json', 'INHERITED-v8-checks.json', 'STORAGE-PROTOCOL-v8.json',
    'EFFECTIVE-CONFIG.json', 'COMPLETION-AUDIT.json', 'GRANT-CLAIM.json', 'NEXT-PROMPT.txt'] if (ROOT / name).exists())
files.extend(sorted((ROOT / 'claims').glob('*.json')))
files.extend(sorted((ROOT / 'runs').glob('*/*.json')))
files.extend(sorted((ROOT / 'runs').glob('*/*.log')))
files.extend(sorted((ROOT / 'runs').glob('*/driver-used.py')))
files.extend(sorted((ROOT / 'runs').glob('*/USED-native_probe.py')))
status = ('NATIVE_SUPPLEMENT_PASSED' if any(row['passed'] for row in native_runs) else
          'NATIVE_STARTUP_FAILED_AWAITING_NEW_GRANT' if native_runs else 'PREPARED_PENDING_NATIVE_WINDOW')
receipt = {'status': status,
           'baseline': base, 'source_unchanged_verified_files': len(names), 'python_tests_passed': True,
           'native_baseline': json.loads((ROOT / 'NATIVE-BASELINE.json').read_text(encoding='utf-8')) if (ROOT / 'NATIVE-BASELINE.json').exists() else None,
           'git_apply_check_passed': True, 'native_runs': native_runs, 'shared_supported': False,
           'performance_acceptance': 'NOT_RUN', 'exported_unix': time.time(),
           'files_sha256': {str(p.relative_to(ROOT)): sha(p) for p in files}}
(ROOT / 'RECEIPT.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
with zipfile.ZipFile(ROOT / 'replicas-module.zip', 'w', compression=zipfile.ZIP_STORED) as delivery:
    for p in files + [ROOT / 'RECEIPT.json']:
        delivery.write(p, p.relative_to(ROOT).as_posix())
(ROOT / 'FILES-SHA256.json').write_text(json.dumps({'module.patch': sha(ROOT / 'module.patch'),
    'replicas-module.zip': sha(ROOT / 'replicas-module.zip'), 'RECEIPT.json': sha(ROOT / 'RECEIPT.json')}, indent=2), encoding='utf-8')
print(json.dumps({k: v for k, v in receipt.items() if k not in ('baseline', 'files_sha256')}))
