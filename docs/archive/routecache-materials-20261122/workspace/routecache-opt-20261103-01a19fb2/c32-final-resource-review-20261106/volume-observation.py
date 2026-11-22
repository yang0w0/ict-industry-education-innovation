"""Candidate whole-volume allocation observation; never certifies a live run.

Provisioning/contract approval and all live validation remain external gates.
One bitmap query only: ERROR_MORE_DATA or incomplete buffers fail closed.
"""
import ctypes
from ctypes import wintypes
import hashlib
import os
from pathlib import Path
import re
import struct
import time

STOP_SHA256 = '7e60e49c78893ac92b17115352bbcfd33521986d9a56330c98404c5d1181eb8a'
FSCTL_GET_NTFS_VOLUME_DATA = 0x00090064
FSCTL_GET_VOLUME_BITMAP = 0x0009006F
MAX_BITMAP_BYTES = 8 * 1024**2


def bind_stop_control():
    path = Path(__file__).with_name('stop_control.py')
    source = path.read_bytes()
    if hashlib.sha256(source).hexdigest() != STOP_SHA256:
        raise RuntimeError('Unaccepted stop-control source identity')
    # Execute exactly the hashed bytes, even if an unrelated module of the same
    # name is already cached in this Python process. No path-based import race.
    namespace = {'__name__': '_bound_resource_stop_control', '__file__': str(path)}
    exec(compile(source, str(path), 'exec'), namespace)
    return namespace['StopControl']


def decode_geometry(raw):
    if len(raw) < 96:
        raise ValueError('Truncated NTFS_VOLUME_DATA_BUFFER')
    values = struct.unpack_from('<5q4I5q', raw)
    serial, sectors, clusters = values[:3]
    sector_bytes, cluster_bytes = values[5:7]
    if sectors <= 0 or clusters <= 0 or sector_bytes <= 0 or cluster_bytes <= 0:
        raise ValueError('Invalid volume geometry')
    if cluster_bytes % sector_bytes or cluster_bytes & (cluster_bytes - 1):
        raise ValueError('Invalid NTFS cluster alignment')
    if clusters * cluster_bytes > sectors * sector_bytes:
        raise ValueError('Clusters exceed volume sectors')
    return dict(serial=serial & (2**64 - 1), clusters=clusters,
                cluster_bytes=cluster_bytes, volume_bytes=sectors * sector_bytes)


def decode_bitmap(raw, geometry, cap_bytes):
    if type(cap_bytes) is not int or cap_bytes <= 0:
        raise ValueError('Positive integer capacity required')
    if geometry['volume_bytes'] > cap_bytes:
        raise ValueError('Volume exceeds frozen capacity')
    if len(raw) < 16:
        raise ValueError('Truncated VOLUME_BITMAP_BUFFER')
    start, clusters = struct.unpack_from('<qq', raw)
    size = (geometry['clusters'] + 7) // 8
    if size > MAX_BITMAP_BYTES or len(raw) != 16 + size:
        raise ValueError('Incomplete, oversized or concatenated bitmap')
    if start != 0 or clusters != geometry['clusters']:
        raise ValueError('Whole volume from LCN zero required; no stitched pages')
    bitmap = raw[16:]
    whole, tail = divmod(clusters, 8)
    occupied = sum(byte.bit_count() for byte in bitmap[:whole])
    if tail:
        occupied += (bitmap[whole] & ((1 << tail) - 1)).bit_count()
    return dict(schema='whole_NTFS_volume_allocation_candidate_v1',
                volume_serial=geometry['serial'], volume_bytes=geometry['volume_bytes'],
                complete_allocation_bitmap=True,
                allocated_bytes=occupied * geometry['cluster_bytes'],
                logical_bytes=None, continuous_upper_bound_bytes=None,
                bitmap_sha256=hashlib.sha256(raw).hexdigest(),
                scope='Entire volume, including metadata and unlinked allocated clusters',
                interpretation='Point-in-time allocation only; not a continuous peak proof',
                live_acceptance='UNVERIFIED')


class WindowsVolume:
    """Read-only native backend. Caller supplies one provisioned volume GUID.

    No disk creation, mounting, resizing, snapshots, writer pause or elevation.
    Volume data and bitmap use the same open handle. Geometry is compared before
    and after; actual fixed-VHD identity and write confinement need separate audit.
    """
    def __init__(self, device):
        if os.name != 'nt':
            raise RuntimeError('Windows required')
        guid = r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'
        if not re.fullmatch(r'\\\\\?\\Volume\{' + guid + r'\}', device):
            raise ValueError('Exact volume GUID device without trailing slash required')
        self.device = device
        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.kernel.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
        self.kernel.CreateFileW.restype = wintypes.HANDLE
        self.kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        self.kernel.CloseHandle.restype = wintypes.BOOL
        self.kernel.DeviceIoControl.argtypes = (wintypes.HANDLE, wintypes.DWORD,
            ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p)
        self.kernel.DeviceIoControl.restype = wintypes.BOOL
        self.handle = self.kernel.CreateFileW(device, 0, 7, None, 3, 0, None)
        if self.handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())

    def _query(self, code, input_bytes, size):
        output = ctypes.create_string_buffer(size)
        source = ctypes.create_string_buffer(input_bytes) if input_bytes else None
        count = wintypes.DWORD()
        if not self.kernel.DeviceIoControl(self.handle, code, source,
                len(input_bytes), output, size, ctypes.byref(count), None):
            # Includes ERROR_MORE_DATA. No second bitmap call or buffer stitching.
            raise ctypes.WinError(ctypes.get_last_error())
        if count.value > size:
            raise ValueError('Native byte count exceeds query buffer')
        return output.raw[:count.value]

    def geometry(self):
        return decode_geometry(self._query(FSCTL_GET_NTFS_VOLUME_DATA, b'', 96))

    def bitmap(self, geometry):
        size = (geometry['clusters'] + 7) // 8
        if size > MAX_BITMAP_BYTES:
            raise ValueError('Bitmap exceeds frozen 8MiB bound')
        return self._query(FSCTL_GET_VOLUME_BITMAP, struct.pack('<q', 0), 16 + size)

    def close(self):
        if self.handle is not None:
            if not self.kernel.CloseHandle(self.handle):
                raise ctypes.WinError(ctypes.get_last_error())
            self.handle = None


def observe(backend, control, expected_geometry, cap_bytes):
    """Use the already accepted cooperative stop controller at native boundaries."""
    try:
        control.check('volume_before_geometry')
        before = backend.geometry()
        if before != expected_geometry:
            raise ValueError('Provisioned volume identity/geometry changed')
        if before['volume_bytes'] > cap_bytes:
            raise ValueError('Volume capacity exceeds frozen cap')
        control.check('volume_before_bitmap')
        started = time.monotonic()
        raw = backend.bitmap(before)  # Exactly one allocation bitmap call.
        ended = time.monotonic()
        control.check('volume_after_bitmap')
        after = backend.geometry()
        control.check('volume_after_geometry')
        if after != before:
            raise ValueError('Volume changed during query')
        sample = decode_bitmap(raw, before, cap_bytes)
        sample.update(query_start_monotonic=started, query_end_monotonic=ended,
                      bitmap_calls=1, native_sample_instant='Within query interval')
        return sample
    except BaseException as error:
        control.fail('volume_observation', error)
        raise
