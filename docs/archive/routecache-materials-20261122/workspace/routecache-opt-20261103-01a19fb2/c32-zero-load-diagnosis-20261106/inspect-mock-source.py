"""Bind the measured Mock executable to its packaged source manifest, read-only."""
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    plan = json.loads((ROOT / 'c32-toolchain-fixed-20261106/runner-src/plan.json').read_text(encoding='utf-8-sig'))
    binary = Path(plan['runtime']['mock']['path'])
    package = binary.parent.parent
    release_path = package / 'release-manifest.json'
    source_path = package / 'build-source-manifest.json'
    release = json.loads(release_path.read_text(encoding='utf-8-sig'))
    source = json.loads(source_path.read_text(encoding='utf-8-sig'))
    receipt = json.loads((ROOT / 'dg22-parser-pair-20261105/prepare/build-receipt.json').read_text(encoding='utf-8-sig'))
    repository = receipt['source_before']['source_root']
    commit = source['base_commit']
    relative = 'services/mock-backend/main.go'
    expected = next(x for x in source['files'] if x['path'] == relative)
    payload = next(x for x in release['files'] if x['path'].replace('\\', '/') == 'local-demo/mock-backend.exe')
    blob = subprocess.check_output(['git', '-C', repository, 'show', f'{commit}:{relative}'])
    binary_sha = sha(binary.read_bytes())
    assert binary_sha == plan['runtime']['mock']['sha256'] == payload['sha256']
    assert sha(source_path.read_bytes()) == release['build_source_manifest_sha256']
    assert sha(blob) == expected['sha256'] and len(blob) == expected['bytes']
    assert release['source_commit'] == commit and not source['git_status_dirty']
    (HERE / 'mock-main.frozen.go.txt').write_bytes(blob)
    result = {
        'scope': 'Packaged frozen Mock source; not current working-tree source',
        'binary': {'path': str(binary), 'sha256': binary_sha},
        'release_manifest': {'path': str(release_path), 'sha256': sha(release_path.read_bytes())},
        'source_manifest': {'path': str(source_path), 'sha256': sha(source_path.read_bytes())},
        'source_repository_read_only': repository, 'source_commit': commit,
        'source': expected, 'all_assertions_passed': True,
    }
    (HERE / 'mock-source-identity.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
