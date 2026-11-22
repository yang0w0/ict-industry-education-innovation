"""Seal the built source/patch/binary without changing the checkout."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess


def sha(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--round', type=Path, required=True)
    parser.add_argument('--go', type=Path, required=True)
    parser.add_argument('--revision', type=int, default=1)
    parser.add_argument('--owned-file', action='append', default=[])
    parser.add_argument('--patch-name')
    parser.add_argument('--parent-receipt', type=Path)
    args = parser.parse_args()
    source, output = args.source.resolve(strict=True), args.round.resolve(strict=True)
    def git(*argv):
        return subprocess.check_output(['git', *argv], cwd=source).decode('utf-8').strip()
    files = ('internal/cache/semantic.go', 'internal/cache/semantic_cache_layer_test.go',
             'internal/cache/semantic_strict5050_diagnostic_test.go', 'docs/interfaces/cache.md')
    if args.revision >= 3:
        files += ('internal/cache/semantic_question_fact.go',)
    files = tuple(dict.fromkeys((*files, *args.owned_file)))
    changed = set(git('diff', '--name-only').splitlines()) | set(git('ls-files', '--others', '--exclude-standard').splitlines())
    if changed != set(files):
        raise RuntimeError(f'Unexpected ownership/source change: {changed}')
    suffix = '' if args.revision == 1 else f'-v{args.revision}'
    binary = output / f'gateway-cgo0{suffix}.exe'
    patch = output / (args.patch_name or f'm8-patch{suffix}.diff')
    buildinfo = subprocess.check_output([str(args.go), 'version', '-m', str(binary)]).decode('utf-8')
    if 'CGO_ENABLED=0' not in buildinfo or 'vcs.revision=' + git('rev-parse', 'HEAD') not in buildinfo:
        raise RuntimeError('Build identity mismatch')
    receipt = {'schema': 'routecache_candidate_seal_v1', 'at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'source_root': str(source), 'source_commit': git('rev-parse', 'HEAD'), 'source_dirty': True,
        'base_tested_source_commit': '136f31b8668c94ea3577b39ded7758ebaaf6747b',
        'source_files': {name: sha(source / name) for name in files},
        'patch': {'path': str(patch), 'sha256': sha(patch)},
        'binary': {'path': str(binary), 'sha256': sha(binary), 'bytes': binary.stat().st_size},
        'build': {'command': f'go build -trimpath -buildvcs=true -o <round>/{binary.name} ./cmd/gateway',
                  'environment': {'CGO_ENABLED': '0', 'GOMAXPROCS': '4'}, 'buildinfo': buildinfo, 'exit_code': 0},
        'configuration_difference': {}, 'main_hypothesis': 'Bind explicit cardinal Chinese cache names to cache_layer rather than approval tier.',
        'proposed_inherited_complete_candidate_slot': 3, 'slot_admitted': False,
        'performance_measured': False, 'formal_correctness_measured': False,
        'revision': args.revision}
    if (output / 'gateway.exe').is_file():
        receipt['discarded_build'] = {'path': str(output / 'gateway.exe'), 'sha256': sha(output / 'gateway.exe'),
                                     'reason': 'CGO_ENABLED=1 differed from the frozen old binary; never launched or measured'}
    if args.parent_receipt:
        parent_path = args.parent_receipt.resolve(strict=True)
        parent = json.loads(parent_path.read_text(encoding='utf-8'))
        if parent['source_commit'] != receipt['source_commit'] or sha(parent['patch']['path']) != parent['patch']['sha256']:
            raise RuntimeError('Parent patch/commit identity mismatch')
        receipt['parent_candidate_receipt'] = {'path': str(parent_path), 'sha256': sha(parent_path)}
        receipt['patch_chain'] = [*parent.get('patch_chain', [parent['patch']]), receipt['patch']]
        receipt['main_hypothesis'] = 'Reuse real embedding calculation only for fully covered equivalent configuration questions; retain raw identity, rerank input, real vector search and decision gates.'
    (output / f'candidate{suffix}.json').write_text(json.dumps(receipt, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'candidate_sha256': receipt['binary']['sha256'], 'source_commit': receipt['source_commit']}))
