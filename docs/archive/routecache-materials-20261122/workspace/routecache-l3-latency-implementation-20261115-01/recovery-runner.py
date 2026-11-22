"""Coordinator-only recovery of one pre-profile startup failure and three new groups.

No frozen harness or original failed attempt is modified. --prepare and --validate
are offline; only --execute can start the original Arm service/load lifecycle.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BENCH = ROOT / 'bench'
PROTOCOL = ROOT / 'recovery-protocol.json'
RECOVERY = ROOT / 'runs-recovery-01'
FAILED = 'C128_CAND_FEEDBACK_ONLY'
PENDING = [FAILED, 'C128_CAND_BUDGET_ONLY', 'C128_CAND_BOUNDED_OVERLAP', 'C128_FULL_NO_L3_END']
ENV_NAME = 'AIPERF_SERVICE_REGISTRATION_TIMEOUT'
ENV_VALUE = '120'
CLIENT_SOURCE = ROOT.parent / 'aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Lib/site-packages/aiperf'

def read(path):
    return json.loads(Path(path).read_text('utf-8-sig'))

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def write_new(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')

def log_records(path):
    with Path(path).open(encoding='utf-8', errors='replace') as stream:
        for line in stream:
            at = line.find('{')
            if at < 0:
                continue
            try:
                record = json.loads(line[at:])
            except ValueError:
                continue
            if isinstance(record, dict):
                yield record

def source_evidence():
    files = ['common/environment.py', 'controller/multiprocess_service_manager.py',
             'controller/system_controller.py', 'common/base_component_service.py']
    env = (CLIENT_SOURCE / files[0]).read_text('utf-8')
    assert 'env_prefix="AIPERF_SERVICE_"' in env
    declaration = env[env.index('    REGISTRATION_TIMEOUT: float = Field('):]
    assert 'default=30.0' in declaration.split('    )', 1)[0]
    return dict(variable=ENV_NAME, default_seconds=30.0, override_seconds=120.0,
                file_sha256={str(CLIENT_SOURCE / f): sha(CLIENT_SOURCE / f) for f in files},
                pointers=[
                    dict(file='common/environment.py', lines='1584-1593', meaning='BaseSettings prefix AIPERF_SERVICE_'),
                    dict(file='common/environment.py', lines='1675-1679', meaning='REGISTRATION_TIMEOUT float default 30 seconds'),
                    dict(file='controller/multiprocess_service_manager.py', lines='156-159,188-215,224-232', meaning='wait for every spawned service replica; asyncio.wait_for uses registration timeout; exact failure text'),
                    dict(file='controller/system_controller.py', lines='526-546', meaning='registration gate precedes CONFIGURING, READY and profile start'),
                    dict(file='common/base_component_service.py', lines='191-196,205-265', meaning='component registration ack loop uses same overall timeout')],
                stage='initial service registration before profile configuration or dispatch; also component re-registration if triggered',
                unchanged='workers, record processors, concurrency, dispatch/grace windows, request timeout, model/Mock/gateway settings and outer 260-second execution cap')

def failed_startup_evidence():
    folder = BENCH / 'runs' / FAILED
    receipt = read(folder / 'receipt.json')
    assert receipt['state'] == 'failed' and receipt['aiperf_exit_code'] == 1
    assert not (folder / 'aiperf/profile_export_aiperf.json').exists()
    assert not [p for p in (folder / 'aiperf/raw_records').rglob('*') if p.is_file()]
    log = (folder / 'aiperf.log').read_text('utf-8', errors='replace')
    assert 'failed to fully register within timeout' in log and 'Some services failed to register within timeout' in log
    primes = read(folder / 'primes.json')
    prime_ids = {value for row in primes for key, value in row['headers'].items() if key.lower() == 'x-request-id'}
    assert len(prime_ids) == len(primes) == 4
    gateway = [r for r in log_records(folder / 'gateway.log') if r.get('request_id') and r.get('path') == '/v1/chat/completions']
    terminal = [r for p in folder.glob('mock-*.log') for r in log_records(p) if r.get('event') == 'mock_request_stages']
    assert len(gateway) == 4 and {r['request_id'] for r in gateway} == prime_ids
    assert len(terminal) == 4 and {r['request_id'] for r in terminal} == prime_ids
    assert all(r.get('status') == 'completed' for r in terminal)
    pins = {str(p): sha(p) for p in sorted(folder.rglob('*')) if p.is_file()}
    return dict(original_failed_directory=str(folder), original_failed_files_sha256=pins,
                formal_dispatch_evidence='no profile export, no raw-record files; all four gateway/Mock requests match four explicit warmup IDs',
                warmup_request_ids=sorted(prime_ids), observed_formal_business_requests=0,
                aiperf_exit_code=1, classification='AIPerf service-registration startup failure; not a gateway business error')

def assert_frozen(manifest):
    for path, digest in manifest['artifacts'].items():
        assert sha(path) == digest, ('artifact changed', path)
    for path_key, digest_key in [('inputs_path', 'inputs_sha256'), ('labels_path', 'labels_sha256'), ('primes_path', 'prime_sha256')]:
        assert sha(manifest[path_key]) == manifest[digest_key], path_key
    assert sha(manifest['source_snapshot_path']) == manifest['source_snapshot_sha256']
    for name, digest in manifest['harness_sha256'].items():
        assert sha(BENCH / name) == digest, ('frozen harness changed', name)
    for arm in manifest['arms']:
        assert sha(BENCH / 'configs' / (arm['name'] + '.json')) == manifest['config_sha256'][arm['name']]

def prepare_protocol():
    assert not PROTOCOL.exists(), 'protocol already exists; do not replace it'
    manifest = read(BENCH / 'manifest.json')
    assert_frozen(manifest)
    assert [a['name'] for a in manifest['arms'][-4:]] == PENDING
    assert not (BENCH / 'runtime.lock.json').exists(), 'original run is still active'
    completed = {}
    for arm in manifest['arms'][:-4]:
        folder = BENCH / 'runs' / arm['name']
        receipt = read(folder / 'receipt.json')
        assert receipt['state'] == 'complete' and receipt['export_complete']
        for name in ['receipt.json', 'aiperf/profile_export_aiperf.json', 'aiperf/profile_export.jsonl', 'aiperf/profile_export_raw.jsonl']:
            completed[str(folder / name)] = sha(folder / name)
    for name in PENDING[1:]:
        assert not (BENCH / 'runs' / name).exists(), ('new group already has an attempt', name)
    assert not (RECOVERY / FAILED).exists(), 'recovery attempt already exists'
    failed = failed_startup_evidence()
    targets = {name: str(RECOVERY / name if name == FAILED else BENCH / 'runs' / name) for name in PENDING}
    protocol = dict(schema='aiperf-bootstrap-recovery-v1', created_unix=time.time(),
                    manifest_path=str(BENCH / 'manifest.json'), manifest_sha256=sha(BENCH / 'manifest.json'),
                    recovery_runner_sha256=sha(Path(__file__)), client_evidence=source_evidence(),
                    completed_group_names=[a['name'] for a in manifest['arms'][:-4]],
                    original_completed_files_sha256=completed,
                    failed_startup=failed, ordered_groups=PENDING, target_directories=targets,
                    bootstrap_environment_override={name: {ENV_NAME: ENV_VALUE} for name in PENDING},
                    rationale='120-second startup registration gate only, applied consistently to all four remaining groups after one pre-profile failure',
                    original_failed_attempt_preserved=True, completed_14_must_not_rerun=True,
                    execution_owner='integration coordinator only; exact original Arm execute and assert_manifest are reused',
                    locks=[str(BENCH / 'runtime.lock.json'), str(ROOT / 'recovery-runtime.lock.json')],
                    analysis_mapping=dict(original_failed=str(BENCH / 'runs' / FAILED), successful_replacement=str(RECOVERY / FAILED)),
                    limitations=['failure attempt and recovery remain separate evidence',
                                 'bootstrap environment differs from the first 14 groups, although profile load settings are unchanged',
                                 'remote cancellation and release limits remain those of the frozen main protocol'])
    write_new(PROTOCOL, protocol)
    print('PREPARED_OFFLINE', PROTOCOL)

def validate_protocol():
    protocol = read(PROTOCOL)
    assert sha(Path(__file__)) == protocol['recovery_runner_sha256'], 'recovery runner changed after protocol freeze'
    assert sha(BENCH / 'manifest.json') == protocol['manifest_sha256']
    manifest = read(BENCH / 'manifest.json')
    assert_frozen(manifest)
    for collection in [protocol['original_completed_files_sha256'], protocol['failed_startup']['original_failed_files_sha256'],
                       protocol['client_evidence']['file_sha256']]:
        for path, digest in collection.items():
            assert sha(path) == digest, ('preserved evidence changed', path)
    return protocol, manifest

def load_original():
    # A fresh process imports the exact frozen scripts from their real directory.
    # Their R remains BENCH; config/input lookup is never redirected.
    sys.path.insert(0, str(BENCH))
    spec = importlib.util.spec_from_file_location('frozen_l3_bench_run', BENCH / 'run.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.R.resolve() == BENCH.resolve()
    assert Path(sys.modules['prepare'].__file__).resolve() == (BENCH / 'prepare.py').resolve()
    return module

def without_artifact_path(command):
    result = list(command)
    index = result.index('--artifact-dir')
    result[index + 1] = '<ATTEMPT_ARTIFACT_DIRECTORY>'
    return result

def execute(only):
    protocol, manifest = validate_protocol()
    original = load_original()
    original.assert_manifest(manifest)
    selected = [n for n in PENDING if not only or n in only]
    assert selected and (not only or set(only) <= set(PENDING)), 'only the approved four groups may run'
    protocol_sha = sha(PROTOCOL)
    original_command = read(BENCH / 'runs' / FAILED / 'receipt.json')['aiperf_command']

    class RecoveryArm(original.Arm):
        @property
        def folder(self):
            return self._folder

        @folder.setter
        def folder(self, requested):
            assert self.arm['name'] in PENDING
            assert Path(requested).resolve() == (BENCH / 'runs' / self.arm['name']).resolve()
            self._folder = Path(protocol['target_directories'][self.arm['name']])

        def __init__(self, arm):
            super().__init__(arm)
            before = dict(self.env)
            previous = self.env.get(ENV_NAME)
            self.env[ENV_NAME] = ENV_VALUE
            assert {k for k in set(before) | set(self.env) if before.get(k) != self.env.get(k)} <= {ENV_NAME}
            self.receipt.update(recovery_protocol_sha256=protocol_sha,
                                bootstrap_environment_override={ENV_NAME: ENV_VALUE},
                                prior_registration_environment_value=previous,
                                original_failed_attempt=str(BENCH / 'runs' / FAILED) if arm['name'] == FAILED else None,
                                attempt_directory=str(self.folder))
            self.write('receipt.json', self.receipt)

    locks, token = [], f'{os.getpid()}-{time.time_ns()}'
    started = time.monotonic()
    status = dict(state='starting', pid=os.getpid(), token=token, protocol_sha256=protocol_sha,
                  selected=selected, started_unix=time.time(), completed=[])
    status_path = ROOT / ('recovery-execution-' + token + '.json')
    write_new(status_path, status)
    try:
        for path in [ROOT / 'recovery-runtime.lock.json', BENCH / 'runtime.lock.json']:
            write_new(path, dict(pid=os.getpid(), token=token, started_unix=time.time(), protocol_sha256=protocol_sha))
            locks.append(path)
        assert original.free_ports() == original.PORTS, 'owned experiment ports occupied; external processes untouched'
        indexed = {a['name']: a for a in manifest['arms']}
        for name in selected:
            validate_protocol()
            original.assert_manifest(manifest)
            target = Path(protocol['target_directories'][name])
            if target.exists():
                receipt = read(target / 'receipt.json')
                assert receipt['state'] == 'complete' and receipt.get('recovery_protocol_sha256') == protocol_sha, 'existing attempt is retained; cannot rerun/replace it'
                assert receipt['bootstrap_environment_override'] == {ENV_NAME: ENV_VALUE}
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                if not RecoveryArm(indexed[name]).execute():
                    raise RuntimeError('recovery/new group failed; attempt retained: ' + name)
                receipt = read(target / 'receipt.json')
            assert without_artifact_path(receipt['aiperf_command']) == without_artifact_path(original_command), 'profile flags changed'
            assert receipt['aiperf_exit_code'] == 0 and receipt['export_complete']
            status['completed'].append(dict(name=name, directory=str(target), receipt_sha256=sha(target / 'receipt.json')))
            status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        status.update(state='complete', all_ports_free=original.free_ports() == original.PORTS)
    except BaseException:
        status.update(state='failed', error=traceback.format_exc())
        raise
    finally:
        status.update(finished_unix=time.time(), total_seconds=time.monotonic() - started)
        status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        for path in reversed(locks):
            if path.exists() and read(path).get('token') == token:
                path.unlink()
    print('RECOVERY_COMPLETE', status_path)

def main():
    parser = argparse.ArgumentParser()
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--prepare', action='store_true')
    actions.add_argument('--validate', action='store_true')
    actions.add_argument('--execute', action='store_true')
    parser.add_argument('--only', nargs='*')
    args = parser.parse_args()
    if args.prepare:
        prepare_protocol()
    elif args.validate:
        validate_protocol()
        print('VALIDATED_OFFLINE: frozen harness/source/binaries/inputs/configs/client code and all retained evidence')
    elif args.execute:
        execute(args.only)
    else:
        parser.print_help()

if __name__ == '__main__':
    main()
