"""Prepare an explicitly frozen M8-only follow-up to a sealed observation candidate."""
import argparse
import difflib
import json
from prepare_candidate_v14 import BASE, ROUND, SOURCE, digest, git


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--revision', type=int, required=True)
    parser.add_argument('--parent', type=int, required=True)
    parser.add_argument('--owner-sha256', required=True)
    args = parser.parse_args()
    owner_path = ROUND / f'm8-observer-freeze-v{args.revision}.json'
    if digest(owner_path.read_bytes()) != args.owner_sha256:
        raise RuntimeError('Owner freeze changed')
    owner = json.loads(owner_path.read_text(encoding='utf-8'))
    owner_files = owner['complete_m8_source21_sha256']
    parent_path = ROUND / f'candidate-v{args.parent}.json'
    parent = json.loads(parent_path.read_text(encoding='utf-8'))
    expected = set(parent['source_files'])
    changed = set(git('diff', '--name-only').decode().splitlines())
    changed |= set(git('ls-files', '--others', '--exclude-standard').decode().splitlines())
    if changed != expected or not set(owner_files) <= expected:
        raise RuntimeError('Source ownership changed')
    if git('rev-parse', 'HEAD').decode().strip() != parent['source_commit']:
        raise RuntimeError('Source HEAD changed')
    baseline, current = {}, {}
    for name, old_hash in parent['source_files'].items():
        old = (ROUND / f'source-v{args.parent}' / name).read_bytes()
        new = (SOURCE / name).read_bytes()
        if digest(old) != old_hash:
            raise RuntimeError('Parent source snapshot changed: ' + name)
        required_hash = owner_files.get(name, old_hash)
        if digest(new) != required_hash:
            raise RuntimeError('Owner or untouched source mismatch: ' + name)
        baseline[name], current[name] = old, new
    patch = ''.join(''.join(difflib.unified_diff(baseline[name].decode('utf-8').splitlines(keepends=True),
        raw.decode('utf-8').splitlines(keepends=True), fromfile='a/' + name, tofile='b/' + name))
        for name, raw in sorted(current.items())).encode('utf-8')
    patch_path = ROUND / f'candidate-v{args.revision}.diff'
    with patch_path.open('xb') as out:
        out.write(patch)
    import subprocess
    subprocess.run(['git', 'apply', '--check', '--reverse', str(patch_path)], cwd=SOURCE, check=True)
    snapshot = ROUND / f'source-v{args.revision}'
    snapshot.mkdir(exist_ok=False)
    for name, raw in current.items():
        destination = snapshot / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open('xb') as out:
            out.write(raw)
    result = {'source_root': str(SOURCE), 'source_commit': parent['source_commit'],
        'parent_candidate_sha256': digest(parent_path.read_bytes()),
        'm8_owner_freeze_sha256': args.owner_sha256,
        'm11_owner_review_sha256': parent['m11_owner_review_sha256'],
        'source_before': {name: digest(raw) for name, raw in current.items()},
        'patch': {'path': str(patch_path), 'sha256': digest(patch)},
        'snapshot': str(snapshot), 'reverse_patch_check': True}
    with (ROUND / f'source-before-v{args.revision}.json').open('x', encoding='utf-8') as out:
        json.dump(result, out, ensure_ascii=True, indent=2)
        out.write('\n')
    print(json.dumps({'revision': args.revision, 'source_files': len(current), 'reverse_patch_check': True}))


if __name__ == '__main__':
    main()
