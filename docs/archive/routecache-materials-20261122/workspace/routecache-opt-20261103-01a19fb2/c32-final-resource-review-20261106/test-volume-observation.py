"""New adapter boundaries only. No real disks, services, sockets or prior suite."""
import hashlib
import ctypes
from pathlib import Path
import struct
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import volume_observation as v

GEOMETRY = dict(serial=7, clusters=10, cluster_bytes=4096, volume_bytes=40960)
RAW = struct.pack('<qq', 0, 10) + bytes([0b10101010, 0b11111101])


class Backend:
    def __init__(self):
        self.calls = 0
        self.geometry_calls = 0
        self.raw = RAW
        self.after = GEOMETRY
    def geometry(self):
        self.geometry_calls += 1
        return GEOMETRY if self.geometry_calls == 1 else self.after
    def bitmap(self, unused):
        self.calls += 1
        return self.raw


class Cases(unittest.TestCase):
    def controller(self):
        self.closed = threading.Event()
        end = time.monotonic() + 2
        deadline = SimpleNamespace(end=end, remaining=lambda **kw: max(.001, end-time.monotonic()))
        self.control = v.bind_stop_control()(self.closed.set, deadline)
        return self.control
    def tearDown(self):
        if hasattr(self, 'control'):
            self.control.finish()
            self.assertFalse(self.control.snapshot()['close_thread_alive'])
    def test_geometry_native_layout(self):
        raw = struct.pack('<5q4I5q', 7, 80, 10, 3, 1, 512, 4096, 1024, 1, 1, 1, 1, 1, 1)
        self.assertEqual(v.decode_geometry(raw), GEOMETRY)
        with self.assertRaises(ValueError):v.decode_geometry(raw[:95])
    def test_full_bitmap_masks_padding_and_no_fabricated_logical_or_peak(self):
        out = v.decode_bitmap(RAW, GEOMETRY, 40960)
        self.assertEqual(out['allocated_bytes'], 5*4096)
        self.assertIsNone(out['logical_bytes'])
        self.assertIsNone(out['continuous_upper_bound_bytes'])
        self.assertEqual(out['live_acceptance'], 'UNVERIFIED')
    def test_partial_or_concatenated_buffers_rejected(self):
        for raw in (RAW[:15], RAW[:-1], RAW+RAW, struct.pack('<qq', 1, 9)+b'\x00\x00'):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):v.decode_bitmap(raw, GEOMETRY, 40960)
    def test_cap_checked_before_native_bitmap(self):
        b = Backend();control = self.controller()
        with self.assertRaises(ValueError):v.observe(b, control, GEOMETRY, 40959)
        self.assertEqual(b.calls, 0)
        self.assertTrue(self.closed.wait(1))
    def test_single_bitmap_success_and_stop_source_binding(self):
        b = Backend();out = v.observe(b, self.controller(), GEOMETRY, 40960)
        self.assertEqual(b.calls, 1);self.assertEqual(b.geometry_calls, 2)
        self.assertEqual(out['bitmap_calls'], 1)
        self.assertEqual(hashlib.sha256(Path(v.__file__).with_name('stop_control.py').read_bytes()).hexdigest(), v.STOP_SHA256)
    def test_volume_change_rejected_without_retry(self):
        b = Backend();b.after = dict(GEOMETRY, serial=8)
        with self.assertRaises(ValueError):v.observe(b, self.controller(), GEOMETRY, 40960)
        self.assertEqual(b.calls, 1);self.assertTrue(self.closed.wait(1))
    def test_native_error_preserved_and_closes_before_return(self):
        b = Backend();original = PermissionError('native access denied')
        def fail(unused):raise original
        b.bitmap = fail;control = self.controller()
        with self.assertRaises(PermissionError) as caught:v.observe(b, control, GEOMETRY, 40960)
        self.assertIs(caught.exception, original);self.assertIs(control.first_exception, original)
        self.assertTrue(self.closed.wait(1))
    def test_cancel_during_native_query_discards_result(self):
        b = Backend();control = self.controller();original = RuntimeError('main first failure')
        def cancel(unused):
            b.calls += 1;control.fail('main', original);return RAW
        b.bitmap = cancel
        with self.assertRaises(RuntimeError):v.observe(b, control, GEOMETRY, 40960)
        self.assertEqual(b.geometry_calls, 1)
        self.assertIs(control.first_exception, original)
        self.assertTrue(self.closed.wait(1))
    def test_preexisting_cancel_prevents_native_query(self):
        b = Backend();control = self.controller();control.fail('main', RuntimeError('first'))
        with self.assertRaises(RuntimeError):v.observe(b, control, GEOMETRY, 40960)
        self.assertEqual(b.geometry_calls, 0);self.assertEqual(b.calls, 0)
    def test_native_more_data_is_one_call_failure(self):
        backend = object.__new__(v.WindowsVolume)
        backend.handle = 1
        calls = []
        def ioctl(*args):calls.append(args[1]);return 0
        backend.kernel = SimpleNamespace(DeviceIoControl=ioctl)
        with patch.object(ctypes, 'get_last_error', return_value=234):
            with self.assertRaises(OSError):backend.bitmap(GEOMETRY)
        self.assertEqual(calls, [v.FSCTL_GET_VOLUME_BITMAP])
    def test_native_success_honors_exact_byte_count(self):
        backend = object.__new__(v.WindowsVolume)
        backend.handle = 1
        def ioctl(handle, code, source, input_size, output, size, count, overlap):
            self.assertEqual(struct.unpack('<q', source.raw[:input_size]), (0,))
            self.assertEqual(size, len(RAW))
            ctypes.memmove(output, RAW, len(RAW))
            ctypes.cast(count, ctypes.POINTER(v.wintypes.DWORD))[0] = len(RAW)
            return 1
        backend.kernel = SimpleNamespace(DeviceIoControl=ioctl)
        self.assertEqual(backend.bitmap(GEOMETRY), RAW)
    def test_bound_bytes_override_unrelated_cached_module(self):
        with patch.dict(sys.modules, {'stop_control': SimpleNamespace(StopControl=object)}):
            bound = v.bind_stop_control()
            self.assertNotEqual(bound, object)
            self.assertEqual(bound.__module__, '_bound_resource_stop_control')


if __name__ == '__main__':unittest.main(verbosity=2)
