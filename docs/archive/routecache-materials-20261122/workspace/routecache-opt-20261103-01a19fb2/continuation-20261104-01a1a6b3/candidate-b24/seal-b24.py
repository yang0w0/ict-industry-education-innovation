"""Seal a new candidate from the inherited source checkout; never starts services."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
PARENT = BASE / 'dual-track-20261104-01a1a60b/route-b23/candidate-v23.json'
old = json.loads(PARENT.read_text('utf-8'))
SOURCE = Path(old['source_root'])
GO = BASE.parent / 'tools/go127/bin/go.exe'

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=True, indent=2)
        stream.write('\n')

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.quotepath=false', *args], cwd=SOURCE)

def artifact(path):
    return {'path': str(path), 'sha256': sha(path), 'bytes': path.stat().st_size}

if (HERE / 'candidate-v24.json').exists() or (HERE / 'build-receipt-v24.json').exists():
    raise FileExistsError('Never overwrite a sealed candidate')
files = sorted(set(old['source_files']) | set(git('ls-files', '--modified', '--others', '--exclude-standard').decode('utf-8').splitlines()))
before = {name: sha(SOURCE / name) for name in files}
commit = git('rev-parse', 'HEAD').decode().strip()
snapshot = HERE / 'source-v24'
snapshot.mkdir()
for name in files:
    target = snapshot / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as stream:
        stream.write((SOURCE / name).read_bytes())
patch = HERE / 'source-v24.patch'
with patch.open('xb') as stream:
    stream.write(git('diff', '--binary', 'HEAD', '--'))
    for name in git('ls-files', '--others', '--exclude-standard').decode('utf-8').splitlines():
        result = subprocess.run(['git', 'diff', '--no-index', '--binary', '--', '/dev/null', name], cwd=SOURCE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode not in (0, 1):
            raise RuntimeError(result.stderr.decode('utf-8', errors='replace'))
        stream.write(result.stdout)
environment = dict(os.environ, CGO_ENABLED='0', GOMAXPROCS='4',
                   GOTMPDIR=str(HERE / 'go-tmp-v24'), MAAS_GATEWAY_PROJECT_ROOT=str(SOURCE))
Path(environment['GOTMPDIR']).mkdir()
checks = []

def run(name, args):
    logfile = HERE / (name + '-v24.log')
    began = time.monotonic()
    with logfile.open('xb') as log:
        result = subprocess.run([str(GO), *args], cwd=SOURCE, env=environment, stdout=log, stderr=subprocess.STDOUT)
    row = {'name': name, 'argv': [str(GO), *args], 'exit_code': result.returncode,
           'seconds': time.monotonic() - began, 'log': artifact(logfile)}
    checks.append(row)
    print(json.dumps({k: row[k] for k in ('name', 'exit_code', 'seconds')}), flush=True)
    if result.returncode:
        write(HERE / 'engineering-failure-v24.json', {'checks': checks, 'load_started': False})
        raise RuntimeError('Engineering check failed: ' + name)
    return row

run('affected-packages', ['test', '-json', '-p', '4', './internal/api', './internal/cache', './internal/config', '-count=1'])
run('build-all', ['build', '-p', '4', './...'])
run('structure', ['run', './tools/structurecheck', '-root', str(SOURCE)])
binary = HERE / 'gateway-cgo0-v24.exe'
build = run('build', ['build', '-trimpath', '-buildvcs=true', '-p', '4', '-o', str(binary), './cmd/gateway'])
build['command'] = subprocess.list2cmdline(build['argv'])
build['environment'] = {name: environment[name] for name in ('CGO_ENABLED', 'GOMAXPROCS', 'GOTMPDIR', 'MAAS_GATEWAY_PROJECT_ROOT')}
after = {name: sha(SOURCE / name) for name in files}
if before != after or git('rev-parse', 'HEAD').decode().strip() != commit:
    raise RuntimeError('Source changed during candidate build')
metadata = subprocess.check_output([str(GO), 'version', '-m', str(binary)], cwd=SOURCE, env=environment)
with (HERE / 'buildinfo-v24.txt').open('xb') as stream:
    stream.write(metadata)
if b'CGO_ENABLED=0' not in metadata or commit.encode() not in metadata:
    raise RuntimeError('Actual build metadata does not bind source/CGO')
candidate = {'schema': 'routecache_candidate_seal_v1', 'implementation_revision': 'stage1-event-dispatch-v1',
             'revision': 24, 'runtime_revision': 24,
             'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
             'source_root': str(SOURCE), 'source_commit': commit, 'source_dirty': bool(git('status', '--porcelain')),
             'source_files': before, 'source_before': before, 'source_after': after,
             'parent_candidate_receipt': artifact(PARENT), 'patch': artifact(patch), 'binary': artifact(binary),
             'build': build, 'checks': checks, 'passed': True,
             'configuration_difference': 'cache.l3.execution_core=staged; overlap_upstream=false; all existing resources/safety/workload unchanged',
             'scope': 'M8 actual Stage1 progress + M11 conditional lookup-first dispatch + M0 staged enum',
             'performance_measured': False, 'formal_correctness_measured': False, 'formal_pairs_completed': 0,
             'proposed_inherited_complete_candidate_slot': 3, 'slot_admitted': False,
             'current_authorization': 'user authorized bounded C64 native60 screening, subject to fresh independent/resource/budget admission'}
candidate_path = HERE / 'candidate-v24.json'
write(candidate_path, candidate)
write(HERE / 'build-receipt-v24.json', {'schema': 'routecache_canonical_build_receipt_v1', 'revision': 24,
      'source_root': str(SOURCE), 'source_commit': commit, 'source_files': before, 'source_before': before,
      'source_after': after, 'candidate_receipt_sha256': sha(candidate_path), 'candidate_receipt': str(candidate_path),
      'binary': artifact(binary), 'build': build, 'checks': checks, 'passed': True,
      'owned_build_tmp_remaining': list(Path(environment['GOTMPDIR']).iterdir()), 'new_load_started': False})
print(json.dumps({'sealed': True, 'source_files': len(files), 'binary_sha256': sha(binary)}), flush=True)
