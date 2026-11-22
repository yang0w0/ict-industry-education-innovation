"""Single-writer fixed evidence slots; no truncate, append, retry or deletion.

Payload is written/fsynced before a length+SHA header is committed. Any short or
inconsistent slot is invalid evidence; raw bytes stay available for diagnosis.
This does not establish that the filesystem has enough capacity to create slots.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import threading

HEADER = struct.Struct('<16sQ32s8s')
MAGIC = b'RC_FINAL_SLOT_1'.ljust(16, b'\0')
COMMIT = b'COMMIT01'


class FixedSlots:
    def __init__(self, directory, count=4, slot_bytes=256*1024):
        if type(count) is not int or not 1 <= count <= 4:
            raise ValueError('One to four fixed slots required')
        if type(slot_bytes) is not int or not HEADER.size < slot_bytes <= 256*1024:
            raise ValueError('Slot must fit original256KiB terminal cap')
        self.directory = Path(directory)
        self.count, self.slot_bytes = count, slot_bytes
        self.lock = threading.Lock()

    def path(self, index):
        if type(index) is not int or not 0 <= index < self.count:raise ValueError('Slot index')
        return self.directory / ('terminal-%02d.slot' % index)

    def create(self):
        self.directory.mkdir(parents=False, exist_ok=False)
        for index in range(self.count):
            with self.path(index).open('xb') as stream:
                # Write every byte rather than creating a sparse logical hole.
                stream.write(bytes(self.slot_bytes));stream.flush();os.fsync(stream.fileno())
                if os.fstat(stream.fileno()).st_size != self.slot_bytes:
                    raise RuntimeError('Fixed slot preallocation length mismatch')
        return dict(files=self.count, logical_bytes=self.count*self.slot_bytes,
                    physical_allocation='Must be bound from actual same-handle metadata before admission')

    def write_once(self, index, record):
        payload = json.dumps(record, ensure_ascii=False, separators=(',', ':'),allow_nan=False).encode('utf8')
        if len(payload)>self.slot_bytes-HEADER.size:raise ValueError('Terminal record exceeds fixed slot capacity')
        with self.lock, self.path(index).open('r+b') as stream:
            if os.fstat(stream.fileno()).st_size != self.slot_bytes:
                raise RuntimeError('Slot length drift')
            if stream.read(HEADER.size) != bytes(HEADER.size):
                raise RuntimeError('Slot consumed or partial header; never overwrite')
            stream.seek(HEADER.size)
            # Reject a partially written, uncommitted previous payload too.
            if stream.read() != bytes(self.slot_bytes-HEADER.size):
                raise RuntimeError('Uncommitted partial slot; preserve without retry')
            stream.seek(HEADER.size);stream.write(payload);stream.flush();os.fsync(stream.fileno())
            stream.seek(0)
            stream.write(HEADER.pack(MAGIC,len(payload),hashlib.sha256(payload).digest(),COMMIT))
            stream.flush();os.fsync(stream.fileno())
            if os.fstat(stream.fileno()).st_size != self.slot_bytes:
                raise RuntimeError('Slot grew during in-place commit')
        return self.read(index)

    def read(self, index):
        with self.path(index).open('rb') as stream:
            if os.fstat(stream.fileno()).st_size != self.slot_bytes:raise RuntimeError('Slot length drift')
            magic,size,digest,commit = HEADER.unpack(stream.read(HEADER.size))
            if magic!=MAGIC or commit!=COMMIT or not 0<size<=self.slot_bytes-HEADER.size:
                raise RuntimeError('No valid committed terminal record')
            payload=stream.read(size)
            if len(payload)!=size or hashlib.sha256(payload).digest()!=digest:
                raise RuntimeError('Terminal payload missing or corrupt')
            if stream.read()!=bytes(self.slot_bytes-HEADER.size-size):
                raise RuntimeError('Nonzero trailing data in fixed slot')
        return json.loads(payload)
