"""Independently verify exact closed DB copies without replacing originals."""
from pathlib import Path
import argparse
import datetime
import gzip
import hashlib
import json
import sys


def digest_file(path):
    h, size = hashlib.sha256(), 0
    with Path(path).open('rb') as stream:
        while chunk := stream.read(1024 * 1024):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.base))
    from archive_replace import original_process_state, stat_identity, reject_reparse
    ledger = digest_file(args.base / 'load-ledger.jsonl')[0]
    groups, issues = [], []
    allowed = {(args.base / 't-01a1a60b/b3/c064' / arm / 'dependencies/qdrant-storage').resolve() for arm in ('nc', 'nt')}
    allowed.add((args.base / 't-01a1a514/d1/c064/nt/dependencies/qdrant-storage').resolve())
    for manifest_path in args.manifest:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        source = Path(manifest['source_root']).resolve(strict=True)
        assert source in allowed and Path(manifest['restore_root']).resolve(strict=True) == source
        closure = Path(manifest['closure_source'])
        assert digest_file(closure)[0] == manifest['closure_sha256']
        closed = json.loads(closure.read_text(encoding='utf-8'))
        assert closed['closed'] and not closed.get('surviving_owned_pids') and not closed.get('error')
        owner = source.parent.parent
        lifecycle = [json.loads(l) for l in (owner / 'lifecycle.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
        states = []
        for process in closed['processes']:
            assert process['stopped'] and process['create_time'] is not None
            starts = [e for e in lifecycle if e.get('event') == 'PROCESS_STARTED' and e.get('name') == process['name'] and e.get('pid') == process['pid'] and e.get('create_time') == process['create_time']]
            assert len(starts) == 1
            state = original_process_state(process['pid'], process['create_time'])
            assert state['state'] in ('original_exited', 'pid_absent_original_exited', 'pid_reused_original_exited'), state
            states.append({'name': process['name'], 'pid': process['pid'], 'create_time': process['create_time'], 'current': state})
        paths = [line.partition(':')[2].strip() for line in (source.parent / 'qdrant.yaml').read_text(encoding='utf-8').splitlines() if line.strip().startswith('storage_path:')]
        assert paths == [str(source)], paths
        files = []
        for path in sorted(source.rglob('*')):
            reject_reparse(path)
            if path.is_file():
                assert path.stat().st_nlink == 1
                files.append(path)
        assert set(files) == {Path(e['source']) for e in manifest['entries']}
        assert len(files) == manifest['files']
        directories = sorted(path.relative_to(source).as_posix() for path in source.rglob('*') if path.is_dir())
        assert directories == sorted(manifest['directories'])
        logical, archive_bytes = 0, 0
        for entry in manifest['entries']:
            original, archive, restore = map(Path, (entry['source'], entry['archive'], entry['restore']))
            assert original.resolve().is_relative_to(source) and restore == original
            assert original.relative_to(source).as_posix() == entry['relative']
            assert archive.resolve().is_relative_to(manifest_path.parent.resolve()) and archive.name.endswith('.gz')
            before = stat_identity(original)
            assert before == entry['source_identity']
            assert digest_file(original) == (entry['source_sha256'], entry['source_bytes'])
            assert digest_file(archive) == (entry['archive_sha256'], entry['archive_bytes'])
            h, size = hashlib.sha256(), 0
            with gzip.open(archive, 'rb') as stream:
                while chunk := stream.read(1024 * 1024):
                    h.update(chunk)
                    size += len(chunk)
            assert (h.hexdigest(), size) == (entry['source_sha256'], entry['source_bytes'])
            assert stat_identity(original) == before
            logical += size
            archive_bytes += entry['archive_bytes']
        assert logical == manifest['original_logical_bytes'] and archive_bytes == manifest['archive_bytes']
        groups.append({'source_root': str(source), 'manifest': str(manifest_path), 'manifest_sha256': digest_file(manifest_path)[0], 'files': len(files), 'original_bytes': logical, 'archive_bytes': archive_bytes, 'original_producer_states': states, 'semantic_drained': closed.get('semantic_drained', 'unverified'), 'complete_byte_roundtrips_verified': True, 'restore_paths_and_mtime_identity_preserved': True})
    assert digest_file(args.base / 'load-ledger.jsonl')[0] == ledger
    result = {'schema': 'independent_exact_closed_db_copy_review_v1', 'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'accepted': not issues, 'review_scope': 'Full original/gzip/decompressed byte hashes, restore mapping/mtime, exact closed producer identities; no original replacement and no live resource admission.', 'groups': groups, 'files': sum(g['files'] for g in groups), 'original_bytes': sum(g['original_bytes'] for g in groups), 'archive_bytes': sum(g['archive_bytes'] for g in groups), 'issues': issues, 'ledger_sha256': ledger, 'ledger_changed': False, 'originals_modified_or_removed': False, 'real_resource_admission': False, 'Minecraft_untouched': True}
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=True, indent=2)
    print(json.dumps({k: result[k] for k in ('accepted', 'files', 'original_bytes', 'archive_bytes')}))


if __name__ == '__main__':
    main()
