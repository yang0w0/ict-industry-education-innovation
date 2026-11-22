"""Create a new private combination version from the sealed answer/routing delivery."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile
from prepare import ROOT, read, save, sha, copy_verified, extract_verified


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--delivery', type=Path, required=True)
    parser.add_argument('--binary-dir', type=Path, required=True)
    parser.add_argument('--out', default='versions/combined-answer-01')
    args = parser.parse_args()
    delivery = args.delivery.resolve()
    target = (ROOT / args.out).resolve()
    assert target.is_relative_to(ROOT) and target != ROOT
    assert not target.exists(), 'Never overwrite a prior version'
    seal = read(delivery / 'SEALED.json')
    assert seal['source_zip_sha256'] == '603362b119fc5b620e40009c4c5f5d0f35242573eafa22fe6107e82a6f0b66e4'
    assert seal['gateway_sha256'] == '909d475b76a16017fd8ac45b65b715c80f8d78bb05a721f6c307bcd93fd2f3d0'
    assert sha(delivery / 'FILES-SHA256.json') == seal['source_map_sha256']
    files = read(delivery / 'FILES-SHA256.json')
    assert len(files) == seal['files'] == 881
    build = read(delivery / 'BUILD.json')
    race = read(delivery / 'RACE.json')
    assert build['source_unchanged_during_checks'] and all(x['exit_code'] == 0 for x in build['commands'])
    assert {'test-all', 'build-all', 'structure'} <= {x['name'] for x in build['commands']}
    go = {n.replace('\\', '/'): h for n, h in build['source_sha256'].items()}
    assert go == {n: h for n, h in files.items() if n.endswith('.go') or n in ('go.mod', 'go.sum')}
    assert race['exit_code'] == 0 and race['samefile_verified'] and race['alias_removed']
    assert {n.replace('\\', '/'): h for n, h in race['source_sha256'].items()} == {
        n: h for n, h in go.items() if n.endswith('.go')}
    target.mkdir(parents=True)
    source_zip = target / 'inputs/combined-baseline.zip'
    copy_verified(delivery / 'source.zip', source_zip, seal['source_zip_sha256'])
    extract_verified(source_zip, target / 'source', files)
    origins = {}
    for original, name in [
        (delivery / 'SEALED.json', 'combined/SEALED.json'),
        (delivery / 'BUILD.json', 'integration-build.json'),
        (delivery / 'RACE.json', 'integration-race.json'),
        (delivery / 'FILES-SHA256.json', 'combined/FILES-SHA256.json'),
        (delivery / 'INTEGRATION.json', 'combined/INTEGRATION.json'),
        (ROOT / 'evidence/config.fixture.json', 'config.fixture.json'),
        (ROOT / 'evidence/sdk/FROZEN.json', 'sdk/FROZEN.json'),
        (ROOT / 'evidence/sdk/FILES-SHA256.json', 'sdk/FILES-SHA256.json'),
        (ROOT / 'evidence/sdk/VERSIONS.json', 'sdk/VERSIONS.json'),
    ]:
        expected = sha(original)
        copy_verified(original, target / 'evidence' / name, expected)
        origins[name] = {'original': str(original), 'sha256': expected}
    for name, expected in build['binaries'].items():
        copy_verified(args.binary_dir / name, target / 'bin' / name, expected)
    assert build['binaries']['gateway.exe'] == seal['gateway_sha256']
    frozen = read(target / 'evidence/sdk/FROZEN.json')
    copy_verified(ROOT / 'inputs/sdk-packages.zip', target / 'inputs/sdk-packages.zip', frozen['zip_sha256'])
    extract_verified(target / 'inputs/sdk-packages.zip', target / 'runtime/sdk',
                     read(target / 'evidence/sdk/FILES-SHA256.json'))
    # Modules are identical; reusing this line's own cache requires no write to an owner.
    old_go = read(ROOT / 'GO-SHA256.json')
    assert all(go[n] == old_go[n] for n in ('go.mod', 'go.sum'))
    for name in ('temp', 'gotmp', 'gocache', 'gopath'):
        (target / 'runtime' / name).mkdir(exist_ok=True)
    assert files['AGENTS.md'] == read(ROOT / 'FILES-SHA256.json')['AGENTS.md']
    for name in ('prepare.py', 'sdk_probe.py', 'gate.py', 'probe_fixture.ps1'):
        shutil.copyfile(ROOT / name, target / name)
    gate = (target / 'gate.py').read_text('utf-8')
    gate = gate.replace('INTEGRATION_V7_SEALED_ADAPTIVE_P1', 'COMBINED_ANSWER_SEALED_ADAPTIVE_P1')
    gate = gate.replace("'INTEGRATION-v7 + sealed adaptive P1'", "'combined-answer-909d + cache-sealed adaptive P1'")
    gate = gate.replace('runs/integration-v7-adaptive-01', 'runs/combined-answer-adaptive-01')
    gate = gate.replace("GOMODCACHE=str(runtime / 'modcache')", "GOMODCACHE=str((ROOT / '../../runtime/modcache').resolve())")
    (target / 'gate.py').write_text(gate, encoding='utf-8')
    save(target / 'FILES-SHA256.json', files)
    save(target / 'GO-SHA256.json', go)
    local_probe = read(ROOT / 'evidence/probe/PROBE-SEALED.json')
    compatible = all(files[n] == d['before'] for n, d in local_probe['changed_files'].items())
    save(target / 'PROBE-COMPATIBILITY.json', {
        'old_private_probe_byte_applicable': compatible,
        'old_probe_source': str(ROOT / 'evidence/probe/PROBE-SEALED.json'),
        'status': 'WAIT_FOR_CACHE_OWNER_SEAL; no local or active-tree probe applied',
        'expected_delta': ['tests/p1-routing.ps1', 'docs/interfaces/tests.md']})
    save(target / 'BINDING.json', {
        'version': 'combined-answer-01', 'stage': 'COMBINED_ANSWER_BASELINE_WAIT_CACHE_P1',
        'baseline_source_zip_sha256': seal['source_zip_sha256'],
        'source_manifest_sha256': sha(target / 'FILES-SHA256.json'),
        'go_manifest_sha256': sha(target / 'GO-SHA256.json'),
        'binaries': build['binaries'], 'origins': origins,
        'module_cache': '../../runtime/modcache',
        'inherited_checks': 'evidence/integration-build.json + integration-race.json; exact Go/module map matches',
        'SDK_files': frozen['files'], 'own_native_e2e': 'NOT_RUN',
        'scope': 'Original public functional run-all; test-only trusted loopback fixture, L3 disabled. No performance/formal admission claim.'})
    save(target / 'TASK-STATE.json', {
        'stage': 'BASELINE_VERIFIED_WAIT_CACHE_P1_SEAL_AND_WINDOW', 'source_files': len(files),
        'Go_and_module_files': len(go), 'Go_files': len(go) - 2,
        'native_e2e': 'NOT_RUN', 'old_version_preserved': True,
        'runtime_portability': 'Copy entire E2E bundle; module cache is shared only between private versions of this line',
        'next': 'Ingest only cache owner sealed two-file M16 repair; freeze effective source; wait explicit per-version window'})
    print(json.dumps({'target': str(target), 'files': len(files), 'Go_and_module_files': len(go),
                      'gateway_sha256': seal['gateway_sha256'], 'native_e2e': 'NOT_RUN'}, ensure_ascii=True))


if __name__ == '__main__':
    main()
