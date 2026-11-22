"""Freeze v16: the sole source change must be the M11 API contract correction."""
import difflib
import json
from pathlib import Path
import subprocess
from prepare_candidate_v14 import BASE, ROUND, SOURCE, digest, git


def main():
    owner = BASE / 'm11-v16-auth-contract-review.json'
    review = json.loads(owner.read_text(encoding='utf-8'))
    if digest(owner.read_bytes()) != 'de608f5771ad57ce23902852949fb19602f5bb8884171ac11338f4476cf61ef6':
        raise RuntimeError('M11 owner receipt changed')
    if (review.get('only_candidate_source_change') != 'docs/interfaces/api.md'
            or review.get('candidate15_manifest', {}).get('all_candidate_go_bytes_match') is not True
            or review.get('new_failures') != []
            or any(item.get('exit_code') != 0 for item in review.get('validation', []))
            or len(review.get('validation', [])) != 3):
        raise RuntimeError('M11 contract validation is incomplete')
    parent_path = ROUND / 'candidate-v15.json'
    parent = json.loads(parent_path.read_text(encoding='utf-8'))
    expected = set(parent['source_files'])
    changed = set(git('diff', '--name-only').decode().splitlines())
    changed |= set(git('ls-files', '--others', '--exclude-standard').decode().splitlines())
    if changed != expected or git('rev-parse', 'HEAD').decode().strip() != parent['source_commit']:
        raise RuntimeError('Source ownership or HEAD changed')
    old, current = {}, {}
    for name, old_hash in parent['source_files'].items():
        old[name] = (ROUND / 'source-v15' / name).read_bytes()
        current[name] = (SOURCE / name).read_bytes()
        if digest(old[name]) != old_hash:
            raise RuntimeError('Parent snapshot changed: ' + name)
    delta = [name for name in expected if old[name] != current[name]]
    if delta != ['docs/interfaces/api.md']:
        raise RuntimeError('Expected only the API contract change: ' + str(delta))
    if digest(current[delta[0]]) != review['document']['after_sha256']:
        raise RuntimeError('M11 document hash mismatch')
    patch = ''.join(difflib.unified_diff(old[delta[0]].decode('utf-8').splitlines(keepends=True),
        current[delta[0]].decode('utf-8').splitlines(keepends=True),
        fromfile='a/' + delta[0], tofile='b/' + delta[0])).encode('utf-8')
    patch_path = ROUND / 'candidate-v16.diff'
    with patch_path.open('xb') as stream:
        stream.write(patch)
    subprocess.run(['git', 'apply', '--check', '--reverse', str(patch_path)], cwd=SOURCE, check=True)
    snapshot = ROUND / 'source-v16'
    snapshot.mkdir(exist_ok=False)
    for name, raw in current.items():
        path = snapshot / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(raw)
    result = {'source_root': str(SOURCE), 'source_commit': parent['source_commit'],
        'parent_candidate_sha256': digest(parent_path.read_bytes()),
        'm8_owner_freeze_sha256': parent['m8_owner_freeze_sha256'],
        'm11_owner_review_sha256': digest(owner.read_bytes()),
        'source_before': {name: digest(raw) for name, raw in current.items()},
        'patch': {'path': str(patch_path), 'sha256': digest(patch)},
        'snapshot': str(snapshot), 'reverse_patch_check': True,
        'only_changed_source': delta, 'go_source_same_as_v15': True}
    with (ROUND / 'source-before-v16.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=True, indent=2)
        stream.write('\n')
    print(json.dumps({'revision': 16, 'source_files': len(current), 'delta': delta}))


if __name__ == '__main__':
    main()
