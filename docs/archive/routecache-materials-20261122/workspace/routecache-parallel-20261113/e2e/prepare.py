"""Read owning receipts; copy verified immutable inputs into this private bundle."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def copy_verified(src, dst, expected):
    assert sha(src) == expected, str(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    assert sha(dst) == expected, str(dst)


def safe_path(root, name):
    path = (root / name).resolve()
    assert path.is_relative_to(root.resolve()) and path != root.resolve(), name
    return path


def extract_verified(archive, target, hashes):
    with zipfile.ZipFile(archive) as bundle:
        assert set(bundle.namelist()) == set(hashes), str(archive)
        for name, expected in hashes.items():
            path = safe_path(target, name)
            content = bundle.read(name)
            assert hashlib.sha256(content).hexdigest() == expected, name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--routing', type=Path, required=True)
    args = parser.parse_args()
    assert not (ROOT / 'BINDING.json').exists(), 'Already prepared; preserve prior bundle'
    route, cache = args.routing.resolve(), args.cache.resolve()
    integration_path = route / 'INTEGRATION-v7.json'
    integration = read(integration_path)
    build_path = route / 'build-integrated-v7-v1/RECEIPT.json'
    build = read(build_path)
    assert build['source_unchanged_during_checks']
    assert all(step['exit_code'] == 0 for step in build['commands'])
    source = ROOT / 'source'
    hashes = {n.replace('\\', '/'): h for n, h in integration['output_sha256'].items()}
    original = route / 'integration-v7-source'
    for name, expected in hashes.items():
        copy_verified(safe_path(original, name), safe_path(source, name), expected)
    go_map = {n.replace('\\', '/'): h for n, h in build['source_sha256'].items()}
    assert go_map == {n: h for n, h in hashes.items() if n.endswith('.go') or n in ('go.mod', 'go.sum')}
    binaries = build['binaries']
    for name, expected in binaries.items():
        copy_verified(route / 'build-integrated-v7-v1' / name, ROOT / 'bin' / name, expected)
    evidence = ROOT / 'evidence'
    pointers = [
        (integration_path, 'INTEGRATION-v7.json'), (build_path, 'integration-build.json'),
        (route / 'build-integrated-v7-v1/race-integration-v7.json', 'integration-race.json'),
        (cache / 'handoff/v7-functional-gate-repro-02/EXPORT.json', 'cache-v7-export.json'),
        (cache / 'repository-e2e-03/RESULT.json', 'original-e2e-03/RESULT.json'),
        (cache / 'repository-e2e-03/run-all.log', 'original-e2e-03/run-all.log'),
        (cache / 'repository-e2e-03/config.json', 'config.fixture.json'),
        (cache / 'e2e-dependencies-03/FROZEN.json', 'sdk/FROZEN.json'),
        (cache / 'e2e-dependencies-03/FILES-SHA256.json', 'sdk/FILES-SHA256.json'),
        (cache / 'e2e-dependencies-03/VERSIONS.json', 'sdk/VERSIONS.json'),
    ]
    origins = {}
    for src, name in pointers:
        expected = sha(src)
        copy_verified(src, evidence / name, expected)
        origins[name] = {'original': str(src), 'sha256': expected}
    previous = read(evidence / 'original-e2e-03/RESULT.json')
    assert sha(evidence / 'config.fixture.json') == previous['config_sha256']
    frozen = read(evidence / 'sdk/FROZEN.json')
    assert sha(evidence / 'sdk/FILES-SHA256.json') == frozen['manifest_sha256']
    assert sha(evidence / 'sdk/VERSIONS.json') == frozen['versions_sha256']
    sdk_zip = ROOT / 'inputs/sdk-packages.zip'
    copy_verified(cache / 'e2e-dependencies-03/sdk-packages.zip', sdk_zip, frozen['zip_sha256'])
    extract_verified(sdk_zip, ROOT / 'runtime/sdk', read(evidence / 'sdk/FILES-SHA256.json'))
    # A private writable module cache; no test process can mutate the owners' caches.
    shutil.copytree(route / 'runtime/modcache', ROOT / 'runtime/modcache', dirs_exist_ok=False)
    for name in ('temp', 'gotmp', 'gocache', 'gopath'):
        (ROOT / 'runtime' / name).mkdir(exist_ok=True)
    save(ROOT / 'FILES-SHA256.json', hashes)
    save(ROOT / 'GO-SHA256.json', go_map)
    save(ROOT / 'BINDING.json', {
        'stage': 'INTEGRATION_V7_P1_ADAPTIVE_NOT_YET_INGESTED',
        'integration_sha256': sha(integration_path), 'origins': origins,
        'source_manifest_sha256': sha(ROOT / 'FILES-SHA256.json'),
        'go_manifest_sha256': sha(ROOT / 'GO-SHA256.json'), 'binaries': binaries,
        'inherited_checks': 'evidence/integration-build.json + integration-race.json',
        'own_native_e2e': 'NOT_RUN', 'sdk_files': frozen['files'],
        'scope': 'Engineering functional gate only; L3 disabled. No performance or formal acceptance claim.'})
    print(json.dumps({'files': len(hashes), 'go_files': len(go_map), 'sdk_files': frozen['files'],
                      'binaries': binaries, 'native_e2e': 'NOT_RUN'}))


if __name__ == '__main__':
    main()
