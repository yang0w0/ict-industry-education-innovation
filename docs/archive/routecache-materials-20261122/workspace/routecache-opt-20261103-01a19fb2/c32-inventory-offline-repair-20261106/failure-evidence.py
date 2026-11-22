"""Bounded offline failure evidence. Never changes a collector outcome."""
from pathlib import Path
import hashlib
import json
import os
import time
import uuid

DATA_FILE_CAP = 65536
HISTORY_CAP = 8 * 1024**2
FIXTURE_CAP = 16 * 1024**2
DELIVERY_CAP = 64 * 1024**2
FAILURE_RECEIPT_RESERVE = 4096


class EvidencePersistenceError(RuntimeError):
    fatal_evidence = True

    def __init__(self, record):
        self.record = record
        super().__init__('Required failure evidence could not be saved: ' + str(record))


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode('utf8')


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def tree_bytes(root):
    total = 0
    def reject(error):
        raise error
    for folder, dirs, names in os.walk(root, followlinks=False, onerror=reject):
        dirs[:] = [n for n in dirs if not os.path.islink(Path(folder)/n) and not os.path.isjunction(Path(folder)/n)]
        for name in names:
            total += (Path(folder)/name).lstat().st_size
    return total


def _inside(path, root):
    path, root = Path(path).resolve(), Path(root).resolve()
    if path == root or not path.is_relative_to(root):
        raise ValueError('Failure evidence target escaped its explicit budget root')


def _capacity(additional, budget_root, fixture_root):
    if tree_bytes(budget_root) + additional > DELIVERY_CAP:
        raise RuntimeError('offline_delivery_byte_budget')
    if fixture_root is not None and tree_bytes(fixture_root) + additional > FIXTURE_CAP:
        raise RuntimeError('offline_fixture_byte_budget')


def _durable_bytes(path, raw):
    with Path(path).open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    actual = identity(path)
    if actual['bytes'] != len(raw) or actual['sha256'] != hashlib.sha256(raw).hexdigest():
        raise OSError('Failure evidence readback bytes/SHA mismatch')
    return actual


def capture_failure(error, directory, *, budget_root, fixture_root=None, context=None,
                    returned_snapshot=None, writer=None):
    """Save actual facts first. Any persistence failure is fatal to the bundle.

    A separate bounded receipt reports the verified write result. Snapshot
    lengths are lengths of the snapshot itself, not an invented scan envelope.
    All files, including failed partial writes, count in the same delivery cap.
    """
    directory, budget_root = Path(directory), Path(budget_root)
    token = str(time.time_ns()) + '-' + uuid.uuid4().hex
    payload = directory/(token + '.json')
    receipt_path = directory/(token + '.receipt.json')
    failure_path = directory/(token + '.write-failure.json')
    snapshot = getattr(error, 'last_snapshot', None) if error is not None else None
    state = dict(actual_exception_type=type(error).__name__ if error is not None else None,
                 actual_exception_repr=repr(error) if error is not None else None,
                 actual_reason=getattr(error, 'reason', None), attempts=getattr(error, 'attempts', None),
                 last_snapshot_present=snapshot is not None,
                 last_snapshot_serialized_bytes=None, last_snapshot_sha256=None,
                 snapshot_length_semantics='Actual non-null snapshot compact JSON bytes including newline; absent snapshots retain unknown length/SHA and are never reconstructed.',
                 snapshot_saved=False, write_result='NOT_WRITTEN')
    eligible_directory = False
    try:
        _inside(directory, budget_root)
        if fixture_root is not None:
            _inside(directory, fixture_root)
        eligible_directory = True
        directory.mkdir(parents=True, exist_ok=True)
        if snapshot is not None:
            snapshot_raw = encoded(snapshot)
            state.update(last_snapshot_serialized_bytes=len(snapshot_raw),
                         last_snapshot_sha256=hashlib.sha256(snapshot_raw).hexdigest())
        record = dict(schema='offline_actual_failure_evidence_v1', **state,
                      raw_last_snapshot=snapshot, actual_returned_snapshot=returned_snapshot,
                      context=context or {})
        raw = encoded(record)
        _capacity(len(raw) + 2*FAILURE_RECEIPT_RESERVE, budget_root, fixture_root)
        actual = (writer or _durable_bytes)(payload, raw)
        # A custom writer is an explicit fault seam; never trust its return.
        actual = identity(payload)
        if actual['bytes'] != len(raw) or actual['sha256'] != hashlib.sha256(raw).hexdigest():
            raise OSError('Failure evidence write/readback mismatch')
        receipt = dict(schema='offline_failure_evidence_write_receipt_v1',
                       **dict(state, snapshot_saved=True, write_result='SUCCESS'),
                       record=actual, payload_serialized_bytes=len(raw),
                       delivery_bytes_before_receipt=tree_bytes(budget_root),
                       budget_root=str(budget_root), delivery_cap_bytes=DELIVERY_CAP,
                       fixture_cap_bytes=FIXTURE_CAP if fixture_root is not None else None)
        receipt_raw = encoded(receipt)
        if len(receipt_raw) > FAILURE_RECEIPT_RESERVE:
            raise RuntimeError('Failure evidence receipt exceeded reserved bytes')
        _capacity(len(receipt_raw) + FAILURE_RECEIPT_RESERVE, budget_root, fixture_root)
        receipt_id = _durable_bytes(receipt_path, receipt_raw)
        return dict(**dict(state, snapshot_saved=True, write_result='SUCCESS'),
                    record_identity=actual, receipt_identity=receipt_id)
    except BaseException as caught:
        failure = dict(schema='offline_failure_evidence_write_failure_v1', **state,
                       persistence_exception=repr(caught), payload_path=str(payload),
                       receipt_path=str(receipt_path), write_result_detail='FAILED_STOP_BUNDLE',
                       missing_evidence_not_reconstructed=True)
        try:
            if not eligible_directory:
                raise RuntimeError('Out-of-scope failure marker forbidden')
            if payload.exists():
                failure['partial_or_unconfirmed_payload'] = identity(payload)
            failure_raw = encoded(failure)
            if len(failure_raw) > FAILURE_RECEIPT_RESERVE:
                raise RuntimeError('Failure descriptor exceeds reserve')
            _capacity(len(failure_raw), budget_root, fixture_root)
            failure['failure_marker_identity'] = _durable_bytes(failure_path, failure_raw)
        except BaseException as marker_error:
            failure['failure_marker_error'] = repr(marker_error)
        raise EvidencePersistenceError(failure) from caught
