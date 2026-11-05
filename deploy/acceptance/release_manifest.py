#!/usr/bin/env python3
"""Build-host only. Describe actual payload; never fabricate package or test status."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from source_integrity import describe_source


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--payload', required=True, type=Path)
    parser.add_argument('--platform', required=True, choices=('win-x64', 'linux-x64'))
    parser.add_argument('--trusted-manifest-sha256')
    args = parser.parse_args()
    source, payload = args.source.resolve(strict=True), args.payload.resolve(strict=True)
    lock = json.loads((source / 'deploy/acceptance/tools.lock.json').read_text(encoding='utf-8-sig'))
    source_manifest = describe_source(source,args.trusted_manifest_sha256)
    commit=source_manifest['base_commit']
    dirty=source_manifest['git_status_dirty']
    source_manifest_bytes = (json.dumps(source_manifest, ensure_ascii=False, indent=2)+'\n').encode()
    (payload / 'build-source-manifest.json').write_bytes(source_manifest_bytes)
    files = []
    forbidden_path = re.compile(r'[A-Za-z]:[\\/](?:Users|竞赛)[\\/]|/home/runner/work/', re.I)
    for path in sorted(payload.rglob('*')):
        if not path.is_file() or path.name == 'release-manifest.json':
            continue
        if path.is_symlink():
            raise SystemExit('Payload symlink refused: ' + str(path.relative_to(payload)))
        relative = path.relative_to(payload).as_posix()
        if path.suffix.lower() in ('.pdb', '.key', '.pem') or path.name.endswith('.env'):
            raise SystemExit('Private/development file refused: ' + relative)
        if path.suffix.lower() in ('.json', '.yaml', '.yml', '.md', '.txt', '.ps1', '.sh'):
            if forbidden_path.search(path.read_text(encoding='utf-8-sig', errors='replace')):
                raise SystemExit('Machine-specific path found: ' + relative)
        files.append({'path': relative, 'bytes': path.stat().st_size, 'sha256': sha(path)})
    manifest = {
        'schema': 'routecache_release_payload_v1',
        'version': lock['product_version'], 'status': lock['release_status'],
        'platform': args.platform, 'source_commit': commit, 'source_dirty': dirty,
        'source_origin':source_manifest['origin'],'source_tree_sha256':source_manifest['source_tree_sha256'],
        'build_source_manifest_sha256':hashlib.sha256(source_manifest_bytes).hexdigest(),
        'source_provenance': json.loads((source / 'docs/desktop-acceptance/source-provenance.json').read_text(encoding='utf-8-sig')),
        'build_tools': lock, 'files': files,
        'validation': 'not inferred from build; see separate actual execution receipt',
        'redistribution': 'project license missing; internal review only until rights are resolved'
    }
    (payload / 'release-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
