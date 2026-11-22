"""Seal the isolated candidate patch, source identities and offline receipts."""
from pathlib import Path
from datetime import datetime, timezone
import difflib
import hashlib
import json
import os
import subprocess

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return {'path': str(path), 'bytes': path.stat().st_size, 'sha256': digest}


def main():
    baseline = read(HERE / 'baseline-identity.json')
    worktree = Path(baseline['worktree'])
    expected = {record['relative_path']: record for record in baseline['baseline_files']}
    new_paths = subprocess.check_output(['git', '-C', str(worktree), 'ls-files', '--others', '--exclude-standard']).decode('utf-8').splitlines()
    names = sorted(set(expected) | {p for p in new_paths if p.startswith(('internal/', 'cmd/', 'config/', 'docs/'))})
    changes = []
    patch = []
    sources = []
    allowed = ('internal/routing/', 'internal/config/', 'internal/api/', 'cmd/gateway/', 'docs/interfaces/')
    for relative in names:
        current = worktree / relative
        original = HERE / 'baseline' / relative
        before = original.read_bytes() if original.exists() else b''
        after = current.read_bytes() if current.exists() else b''
        if original.exists():
            assert identity(original)['sha256'] == expected[relative]['sha256'], relative
        if current.is_file():
            sources.append({'relative_path': relative, **identity(current)})
        if before == after:
            continue
        assert relative.startswith(allowed) or relative == 'config/config.example.yaml', f'Unexpected candidate edit: {relative}'
        changes.append({'relative_path': relative, 'before_sha256': hashlib.sha256(before).hexdigest() if original.exists() else None,
                        'after_sha256': hashlib.sha256(after).hexdigest() if current.exists() else None,
                        'bytes': len(after)})
        patch.append(f'diff --git a/{relative} b/{relative}\n')
        if not original.exists():
            patch.append('new file mode 100644\n')
        elif not current.exists():
            patch.append('deleted file mode 100644\n')
        patch.extend(difflib.unified_diff(before.decode('utf-8').splitlines(keepends=True), after.decode('utf-8').splitlines(keepends=True),
                                         fromfile='a/' + relative if original.exists() else '/dev/null',
                                         tofile='b/' + relative if current.exists() else '/dev/null', n=3))
    # In particular, no S1 scoring, parser, Mock, dependency or baseline changes.
    forbidden = {'internal/routing/scheduler.go', 'internal/cache/semantic_question_fact.go',
                 'internal/cache/semantic_embedding_question.go', 'services/mock-backend/main.go', 'go.mod', 'go.sum'}
    assert not forbidden.intersection(x['relative_path'] for x in changes)
    (HERE / 'candidate.patch').write_bytes(''.join(patch).encode('utf-8'))
    patch_command = ['git', '-C', str(HERE / 'baseline'), 'apply', '--check', str(HERE / 'candidate.patch')]
    patch_check = subprocess.run(patch_command, capture_output=True, env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(HERE)), timeout=30)
    (HERE / 'validation/patch-check.log').write_bytes(patch_check.stdout + patch_check.stderr)
    (HERE / 'validation/patch-check.json').write_text(json.dumps({'command': patch_command,
        'exit_code': patch_check.returncode, 'read_only': True, 'patch': identity(HERE / 'candidate.patch')},
        ensure_ascii=False, indent=2), encoding='utf-8')
    assert patch_check.returncode == 0, patch_check.stderr.decode('utf-8', errors='replace')
    manifest = {'at_utc': datetime.now(timezone.utc).isoformat(), 'worktree': str(worktree),
                'patch_base': 'Frozen DG22+P materialized in baseline/, not raw Git HEAD',
                'base_revision_for_unchanged_files': baseline['base_revision'], 'changes': changes,
                'source_inputs': sources, 'patch': identity(HERE / 'candidate.patch')}
    binary = HERE / 'build/gateway-online-epochs.exe'
    manifest['binary'] = identity(binary)
    (HERE / 'source-identity.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    for name in ('unit-all', 'build-all', 'build-candidate', 'structure', 'check-config'):
        assert read(HERE / 'validation' / (name + '.json'))['exit_code'] == 0, name
    race = read(HERE / 'validation/race-routing.json')
    race_log = (HERE / 'validation/race-routing.log').read_text(encoding='utf-8')
    race_state = 'PASS' if race['exit_code'] == 0 else 'NOT_PASSED'
    if race_state != 'PASS':
        assert '0xc0000139' in race_log, 'Review unexpected race failure before sealing'
        race_state = 'BLOCKED_ENV_0xc0000139'
    config = read(HERE / 'candidate-config-redacted.json')
    original_config = read(HERE.parent / 'l32fx/a02/batches/c032-gateway/native/gateway-config-redacted.json')
    for key in ('mode', 'maximum_cells', 'samples_per_cell'):
        config['routing']['decode_guard'].pop(key)
    assert config == original_config
    replay = read(HERE / 'replay/replay-test-receipt.json')
    assert replay.get('passed') and replay.get('inputs_unchanged'), replay
    resources = read(HERE / 'validation/resources.json')
    assert resources['passed'] and resources['memory']['persistent_total_bytes'] <= 4 * 1024 * 1024
    assert all(value == 0 for value in resources['allocations'].values())
    for record in replay['input_identities'] + resources['source_bindings']:
        actual = identity(record['path'])
        assert actual['bytes'] == record['bytes'] and actual['sha256'] == record['sha256'], record['path']
    frozen = read(HERE / 'frozen-input-verification.json')
    assert frozen['passed'] and frozen['new_performance_charge_seconds'] == 0
    decision = {'at_utc': manifest['at_utc'], 'implementation': 'COMPLETE', 'performance': 'NOT_RUN',
                'TTFT_gain': 'UNKNOWN', 'TPOT_gain': 'UNKNOWN', 'RPS_gain': 'UNKNOWN', 'P50_repair': 'NOT_PROVEN',
                'race': race_state, 'new_performance_charge_seconds': 0, 'B24_retained': True,
                'next_step': 'Review fixed-Mock ABBA plan; user approval and fresh admission required. Race coverage remains incomplete.',
                'source_changed_files': len(changes)}
    (HERE / 'delivery-status.json').write_text(json.dumps(decision, ensure_ascii=False, indent=2), encoding='utf-8')
    artifacts = [identity(path) for path in sorted(HERE.rglob('*')) if path.is_file() and path.name != 'evidence-index.json'
                 and 'scratch' not in path.relative_to(HERE).parts and '__pycache__' not in path.relative_to(HERE).parts]
    index = {'schema': 'RouteCache_bounded_online_epochs_offline_candidate_v1', 'at_utc': manifest['at_utc'],
             'entrypoint': str(HERE / 'IMPLEMENTATION.md'), 'status': decision,
             'baseline_identity': identity(HERE / 'baseline-identity.json'), 'candidate_source_identity': identity(HERE / 'source-identity.json'),
             'historical_verification': frozen, 'artifacts': artifacts,
             'artifact_count_excluding_self': len(artifacts), 'artifact_bytes_excluding_self': sum(x['bytes'] for x in artifacts),
             'self_excluded': True, 'regenerable_cache_excluded': True}
    (HERE / 'evidence-index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'changed_files': [x['relative_path'] for x in changes], 'binary': manifest['binary'], 'status': decision,
                      'artifacts': len(artifacts), 'artifact_bytes': index['artifact_bytes_excluding_self']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
