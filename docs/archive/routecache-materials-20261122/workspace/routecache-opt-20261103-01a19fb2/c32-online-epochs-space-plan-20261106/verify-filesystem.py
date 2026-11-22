"""Read-only compression-runtime and archive volume allocation-unit witness."""
from pathlib import Path
import ctypes
from ctypes import wintypes
import hashlib
import json
import platform
import sys
import zlib

HERE = Path(__file__).resolve().parent


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def main():
    per_cluster = wintypes.DWORD()
    per_sector = wintypes.DWORD()
    free_clusters = wintypes.DWORD()
    total_clusters = wintypes.DWORD()
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    fn = kernel.GetDiskFreeSpaceW
    fn.argtypes = [wintypes.LPCWSTR] + [ctypes.POINTER(wintypes.DWORD)] * 4
    fn.restype = wintypes.BOOL
    if not fn(HERE.anchor, ctypes.byref(per_cluster), ctypes.byref(per_sector), ctypes.byref(free_clusters), ctypes.byref(total_clusters)):
        raise ctypes.WinError(ctypes.get_last_error())
    unit = per_cluster.value * per_sector.value
    counters = json.loads((HERE / 'historical/gzip-candidates.json').read_text(encoding='utf-8'))
    assert unit == 4096, 'Recompute gzip allocation before using this plan'
    assert platform.python_version() == counters['recipe']['python']
    assert zlib.ZLIB_RUNTIME_VERSION == counters['recipe']['zlib']
    result = dict(volume=HERE.anchor, bytes_per_sector=per_sector.value, sectors_per_cluster=per_cluster.value,
        bytes_per_allocation_unit=unit, gzip_allocation_rounding_matches=True,
        python_version=platform.python_version(), zlib_version=zlib.ZLIB_RUNTIME_VERSION,
        compression_runtime=identity(sys.executable), compression_module_origin=zlib.__spec__.origin,
        compression_extension=identity(zlib.__file__) if hasattr(zlib, '__file__') else None,
        python_runtime_dll=identity(Path(sys.base_prefix) / f'python{sys.version_info.major}{sys.version_info.minor}.dll'),
        recipe=counters['recipe'], no_files_archived_or_removed=True)
    (HERE / 'filesystem-and-runtime.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k:result[k] for k in ['bytes_per_allocation_unit','gzip_allocation_rounding_matches','python_version','zlib_version']}))


if __name__ == '__main__':
    main()
