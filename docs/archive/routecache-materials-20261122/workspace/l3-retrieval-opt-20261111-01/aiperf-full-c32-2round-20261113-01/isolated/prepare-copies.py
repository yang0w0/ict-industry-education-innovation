"""Copy closed Qdrant data into two independent owned stores; never start it."""
import copy
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import time

import psutil

ISOLATED = Path(__file__).resolve().parent
RUN = ISOLATED.parent
OLD = RUN.parent
START = time.monotonic()


def save(path, value):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def assert_idle():
    active = []
    for process in psutil.process_iter(['name']):
        try:
            if 'qdrant' in (process.info['name'] or '').lower():
                active.append(process.pid)
        except psutil.NoSuchProcess:
            pass
    assert not active, dict(qdrant_processes=active)
    listeners = [c.pid for c in psutil.net_connections(kind='tcp')
                 if c.status == 'LISTEN' and c.laddr.port in (28333, 28334)]
    assert not listeners, dict(listeners=listeners)


def inventory(paths):
    files, directories = {}, {}
    for role, folder in paths.items():
        assert folder.is_dir(), str(folder)
        assert not (folder.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        directories[role] = []
        for base, subdirs, names in os.walk(folder, followlinks=False):
            root = Path(base)
            directories[role].append(root.relative_to(folder).as_posix())
            for name in subdirs + names:
                assert not ((root / name).lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT), str(root / name)
            for name in names:
                path = root / name
                files[role + '/' + path.relative_to(folder).as_posix()] = dict(bytes=path.stat().st_size, sha256=sha(path))
    return dict(files=files, directories=directories,
                total_files=len(files), total_bytes=sum(item['bytes'] for item in files.values()))


assert not (ISOLATED / 'PREPARED.json').exists()
assert not any((ISOLATED / name).exists() for name in ('G1', 'G2', 'source-before.json', 'source-after.json'))
dependencies = json.loads((OLD / 'dependencies/processes.json').read_text(encoding='utf-8-sig'))
original_command = next(item['command'] for item in dependencies if item['role'] == 'qdrant')
original_config = Path(original_command[original_command.index('--config-path') + 1]).resolve()
original = json.loads(original_config.read_text(encoding='utf-8-sig'))
source_paths = {role: Path(original['storage'][role]).resolve()
                for role in ('storage_path', 'snapshots_path', 'temp_path')}
assert all(not source.is_relative_to(RUN.resolve()) and not RUN.resolve().is_relative_to(source)
           for source in source_paths.values())
assert_idle()
save(ISOLATED / 'OWNERSHIP.json', dict(owner='audit_benchmark', purpose='two independent closed-source Qdrant clones',
    original_config=str(original_config), source_paths={key: str(value) for key, value in source_paths.items()},
    services_started=False, hardlinks_forbidden=True, status='PREPARING'))

try:
    config_before = dict(path=str(original_config), bytes=original_config.stat().st_size, sha256=sha(original_config))
    scan_start = time.monotonic()
    before = inventory(source_paths)
    before_seconds = time.monotonic() - scan_start
    assert before['total_bytes'] <= 10 * 2 ** 30, 'source exceeds authorized direct-copy size threshold'
    assert psutil.disk_usage(str(RUN)).free >= 2 * before['total_bytes'] + 8 * 2 ** 30
    save(ISOLATED / 'source-before.json', dict(config=config_before,
        paths={key: str(value) for key, value in source_paths.items()}, inventory=before))
    results = {}
    target_inodes = set()
    for name in ('G1', 'G2'):
        assert_idle()
        folder = ISOLATED / name
        folder.mkdir(exist_ok=False)
        paths = {role: folder / role for role in source_paths}
        copy_start = time.monotonic()
        for role, source in source_paths.items():
            for relative in before['directories'][role]:
                (paths[role] / relative).mkdir(parents=True, exist_ok=True)
            for identity in before['files']:
                prefix = role + '/'
                if not identity.startswith(prefix):
                    continue
                relative = identity[len(prefix):]
                src, target = source / relative, paths[role] / relative
                shutil.copy2(src, target, follow_symlinks=False)
                st = target.stat()
                inode = st.st_dev, st.st_ino
                assert not os.path.samefile(src, target) and st.st_nlink == 1 and inode not in target_inodes
                target_inodes.add(inode)
        copied_seconds = time.monotonic() - copy_start
        verify_start = time.monotonic()
        actual = inventory(paths)
        assert actual == before, name + ' bytes/SHA/directory copy mismatch'
        cfg = copy.deepcopy(original)
        cfg['storage'].update({key: str(value.resolve()) for key, value in paths.items()})
        cfg['service'].update(host='127.0.0.1', http_port=28333, grpc_port=28334)
        config = folder / 'qdrant.yaml'
        save(config, cfg)
        command = list(original_command)
        command[command.index('--config-path') + 1] = str(config)
        results[name] = dict(all_checks_pass=True, copied_files=actual['total_files'], copied_bytes=actual['total_bytes'],
            copy_seconds=copied_seconds, verify_seconds=time.monotonic() - verify_start,
            files=actual['files'], directories=actual['directories'], independent_files_no_hardlinks=True,
            config_path=str(config), config_sha256=sha(config), command=command,
            data_paths={key: str(value) for key, value in paths.items()})
        print(json.dumps(dict(copy=name, files=actual['total_files'], bytes=actual['total_bytes'],
                              copy_seconds=copied_seconds, verified=True)), flush=True)
    assert_idle()
    scan_start = time.monotonic()
    after = inventory(source_paths)
    after_seconds = time.monotonic() - scan_start
    config_after = dict(path=str(original_config), bytes=original_config.stat().st_size, sha256=sha(original_config))
    save(ISOLATED / 'source-after.json', dict(config=config_after,
        paths={key: str(value) for key, value in source_paths.items()}, inventory=after))
    assert before == after and config_before == config_after, 'original files/config changed during preparation'
    for name, result in results.items():
        result['source_stable_before_after'] = True
        save(ISOLATED / name / 'copy-manifest.json', result)
    receipt = dict(all_checks_pass=True, state='PREPARED_NOT_STARTED',
        completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), source_files=before['total_files'],
        source_bytes=before['total_bytes'], total_copied_bytes=2 * before['total_bytes'],
        source_scan_before_seconds=before_seconds, source_scan_after_seconds=after_seconds,
        total_seconds=time.monotonic() - START, source_and_original_config_unchanged=True,
        ordinary_independent_copies=True, no_hardlinks=True, services_started=False,
        sequential_same_ports_only=[28333, 28334],
        source_before_sha256=sha(ISOLATED / 'source-before.json'), source_after_sha256=sha(ISOLATED / 'source-after.json'),
        copies={name: {key: value for key, value in result.items() if key not in ('files', 'directories')}
                for name, result in results.items()})
    save(ISOLATED / 'PREPARED.json', receipt)
    print(json.dumps({key: value for key, value in receipt.items() if key != 'copies'}), flush=True)
except BaseException as error:
    save(ISOLATED / 'FAILED.json', dict(state='FAILED_RETAIN_PARTIAL', error=repr(error),
        elapsed_seconds=time.monotonic() - START, services_started=False))
    raise
