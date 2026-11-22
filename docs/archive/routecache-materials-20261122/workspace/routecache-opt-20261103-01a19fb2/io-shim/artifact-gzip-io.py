"""Lossless storage for native AIPerf JSONL bytes; native serializers/metrics stay unchanged.

Native filenames remain stable for native glob/merge operations. Encoding is
declared by storage-shim metadata and gzip magic; external readers must decode.
Only aiofiles' filesystem opener under one owned artifact root is adapted.
"""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import time


class OwnedGzip(gzip.GzipFile):
    def __init__(self, raw, mode):
        self.owned_raw = raw
        super().__init__(filename='', fileobj=raw, mode=mode, compresslevel=1, mtime=0)

    def close(self):
        try:
            super().close()
        finally:
            self.owned_raw.close()

    def fileno(self):
        raise io.UnsupportedOperation('gzip storage has no decoded filesystem descriptor')


def make_opener(original, root):
    if not Path(root).is_absolute():
        raise ValueError('Artifact root must be absolute')
    root = Path(root).resolve()
    def storage_open(file, mode='r', buffering=-1, encoding=None, errors=None, newline=None,
                     closefd=True, opener=None):
        if isinstance(file, int):
            return original(file, mode, buffering, encoding, errors, newline, closefd, opener)
        path = Path(file).resolve()
        relative = path.relative_to(root) if root in path.parents else None
        selected = relative is not None and (str(relative) in ('profile_export.jsonl', 'profile_export_raw.jsonl')
                    or (relative.parent == Path('raw_records') and relative.name.startswith('raw_records_') and relative.suffix == '.jsonl'))
        if not selected:
            return original(file, mode, buffering, encoding, errors, newline, closefd, opener)
        if mode not in {'r', 'rb', 'rt', 'w', 'wb', 'wt', 'a', 'ab', 'at', 'x', 'xb', 'xt'} or not closefd or opener is not None:
            raise ValueError('Unsupported native JSONL mode; refuse storage ambiguity: ' + mode)
        raw = original(file, mode[0] + 'b', buffering)
        try:
            compressed = OwnedGzip(raw, 'rb' if mode[0] == 'r' else 'wb')
            if 'b' in mode:
                return compressed
            return io.TextIOWrapper(compressed, encoding=encoding, errors=errors, newline=newline)
        except BaseException:
            raw.close()
            raise
    return storage_open


def install(root):
    import aiofiles.threadpool
    if not Path(root).is_absolute():
        raise ValueError('Artifact root must be absolute')
    root = Path(root).resolve()
    if not root.is_absolute() or not root.is_dir():
        raise ValueError('Artifact root must exist before installing lossless storage')
    marker = root / 'storage-shim'
    marker.mkdir(exist_ok=True)
    metadata = {'pid': os.getpid(), 'storage': 'gzip level1; native JSONL filenames preserved',
                'scope': str(root), 'native_serialization_metrics_trace': 'unchanged',
                'adapter_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    with (marker / f'{os.getpid()}-{time.time_ns()}.json').open('x', encoding='utf-8') as stream:
        json.dump(metadata, stream)
    aiofiles.threadpool.sync_open = make_opener(aiofiles.threadpool.sync_open, root)
