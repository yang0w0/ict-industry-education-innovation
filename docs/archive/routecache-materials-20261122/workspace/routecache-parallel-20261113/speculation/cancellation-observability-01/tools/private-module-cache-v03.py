"""Clone an owned immutable seed into a fresh per-run cache, never overwrite it."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import time


def _reparse(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, 'st_file_attributes', 0) & 0x400)


def owned_path(root, path):
    root = Path(os.path.abspath(root))
    path = Path(os.path.abspath(path))
    if not path.is_relative_to(root):
        raise ValueError('cache path outside owned root')
    if _reparse(root.lstat()):
        raise ValueError('owned root is a reparse point')
    current = root
    for part in path.relative_to(root).parts:
        current = current / part
        if os.path.lexists(current) and _reparse(current.lstat()):
            raise ValueError('reparse point in cache path')
    return path


def stage_private_cache(root, seed, destination, manifest_path, deadline_unix=None):
    def check_time():
        if deadline_unix is not None and time.time() >= deadline_unix:
            raise TimeoutError('private cache staging deadline reached before Go')
    check_time()
    seed = owned_path(root, seed)
    destination = owned_path(root, destination)
    manifest_path = owned_path(root, manifest_path)
    if not seed.is_dir():
        raise ValueError('private seed cache missing')
    if destination.is_relative_to(seed) or seed.is_relative_to(destination):
        raise ValueError('cache seed/destination overlap')
    if os.path.lexists(destination) or os.path.lexists(manifest_path):
        raise FileExistsError('per-run cache/manifest must be new; no overwrite or retry')
    destination.mkdir(parents=True, exist_ok=False)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    files = {}
    total = 0

    def clone(source_dir, target_dir):
        nonlocal total
        check_time()
        with os.scandir(source_dir) as entries:
            children = sorted(entries, key=lambda e: e.name)
        for entry in children:
            check_time()
            source = Path(entry.path)
            target = target_dir / entry.name
            before = source.lstat()
            if _reparse(before):
                raise ValueError('reparse point inside private seed')
            if stat.S_ISDIR(before.st_mode):
                target.mkdir(exist_ok=False)
                clone(source, target)
            elif stat.S_ISREG(before.st_mode):
                digest = hashlib.sha256()
                with source.open('rb') as src, target.open('xb') as dst:
                    while block := src.read(128 * 1024):
                        check_time()
                        dst.write(block)
                        digest.update(block)
                after = source.lstat()
                if _reparse(after) or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
                    raise ValueError('private seed changed during copy')
                expected = digest.hexdigest()
                copied = hashlib.sha256()
                with target.open('rb') as copied_file:
                    while block := copied_file.read(128 * 1024):
                        check_time()
                        copied.update(block)
                if copied.hexdigest() != expected:
                    raise ValueError('private cache copy hash mismatch')
                shutil.copystat(source, target, follow_symlinks=False)
                files[source.relative_to(seed).as_posix()] = dict(sha256=expected, bytes=before.st_size)
                total += before.st_size
            else:
                raise ValueError('non-regular object inside private seed')

    # Failure preserves the partial destination; it is never deleted or reused.
    clone(seed, destination)
    tree_hash = hashlib.sha256(json.dumps(files, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    manifest = dict(seed=str(seed), destination=str(destination), files=files, tree_sha256=tree_hash,
                    bytes=total, source_read_only=True, source_upstream_not_revisited=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return dict(seed=str(seed), destination=str(destination), files=len(files), bytes=total,
                tree_sha256=tree_hash, manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest())
