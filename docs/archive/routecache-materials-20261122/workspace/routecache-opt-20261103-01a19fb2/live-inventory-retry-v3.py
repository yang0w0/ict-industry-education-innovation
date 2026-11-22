"""Default-deny bounded retries over typed, witnessed Windows inventory errors."""
import json
import math
import os
from pathlib import Path
import re
import time

import storage_inventory_v3 as scanner

MAX_ATTEMPTS = 3
MAX_ELAPSED_SECONDS = 45
MAX_HISTORY_BYTES = 8 * 1024 ** 2
_SEGMENT = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z')
_PAYLOAD = re.compile(r'[0-9]{6}\.(?:sst|log)\Z')
_SHARD = re.compile(r'[0-9]+\Z')


class LiveInventoryFailure(RuntimeError):
    def __init__(self, reason, attempts, high_water, last_snapshot=None):
        self.reason, self.attempts = reason, attempts
        self.high_water, self.last_snapshot = dict(high_water), last_snapshot
        super().__init__(reason)


def _absolute(path):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('Inventory and retry paths must be explicit absolute paths')
    return path


def _witness(value, path, kind):
    if (not isinstance(value, dict) or Path(value.get('path', '')) != path
            or value.get('kind') != kind or value.get('reparse') is not False):
        raise ValueError('Plain path witness required')
    identity = value.get('identity')
    if (not isinstance(identity, (tuple, list)) or len(identity) != 2
            or any(type(part) is not int or part < 0 for part in identity) or identity[1] == 0):
        raise ValueError('Actual Windows volume/file identity required')
    return tuple(identity)


def _plain(path, kind):
    return _witness(scanner.path_witness(path), path, kind)


def _chain(path):
    return tuple((parent, _plain(parent, 'directory'))
                 for parent in reversed((path, *path.parents)))


def _missing(error):
    return isinstance(error, FileNotFoundError) or getattr(error, 'winerror', None) in (2, 3) or getattr(error, 'errno', None) in (2, 3)


class LiveInventory:
    def __init__(self, roots, history_path, *, allowed_retry_roots=(), scan=None, clock=None,
                 max_attempts=MAX_ATTEMPTS, max_elapsed_seconds=MAX_ELAPSED_SECONDS,
                 max_history_bytes=MAX_HISTORY_BYTES):
        if type(max_attempts) is not int or not 1 <= max_attempts <= MAX_ATTEMPTS:
            raise ValueError('Attempts must be bounded by 3')
        if (type(max_elapsed_seconds) not in (int, float) or not math.isfinite(max_elapsed_seconds)
                or not 0 < max_elapsed_seconds <= MAX_ELAPSED_SECONDS):
            raise ValueError('Elapsed budget must be bounded by 45 seconds')
        if type(max_history_bytes) is not int or not 1 <= max_history_bytes <= MAX_HISTORY_BYTES:
            raise ValueError('History must be bounded by 8 MiB')
        self.roots = tuple(_absolute(root) for root in roots)
        if not self.roots:
            raise ValueError('Explicit inventory roots required')
        self.root_chains = tuple(_chain(root) for root in self.roots)
        self.history_path = _absolute(history_path)
        if not any(self.history_path.is_relative_to(root) for root in self.roots):
            raise ValueError('History must be inside an inventoried root')
        _chain(self.history_path.parent)
        self.scan, self.clock = scan or scanner.inventory, clock or time.monotonic
        self.max_attempts, self.max_elapsed_seconds = max_attempts, max_elapsed_seconds
        self.max_history_bytes = max_history_bytes
        self.high_water = {'logical_bytes': 0, 'allocated_bytes': 0}
        self.poll = 0
        self.allowed, self.allowed_chains = self._validate_retry_roots(allowed_retry_roots)
        self._append(dict(event='policy', schema='live_inventory_retry_v3', roots=[str(p) for p in self.roots],
            allowed_retry_roots=[str(p) for p in self.allowed], default_retry=False,
            max_attempts=max_attempts, max_elapsed_seconds=max_elapsed_seconds, max_history_bytes=max_history_bytes,
            patterns=['collections/<id>/<ASCII-shard>/wal/.atomicwrite<suffix>',
                      'collections/<id>/<ASCII-shard>/segments/<uuid>/payload_index/<6 ASCII digits>.sst|.log'],
            witness_semantics='Same enumeration record target identity and stable plain parent identities; no separate full-root witness pass',
            deadline_semantics='One absolute deadline passed to scanner; clock checks before/after scanning, witnesses and durable logging. In-flight OS calls cannot be interrupted.',
            observed_maximum_semantics='Maximum of sampled complete counts and partial lower bounds; not an upper bound on peaks between scans'), create=True)

    def _validate_retry_roots(self, supplied):
        allowed, chains = {}, {}
        for raw in supplied:
            root = _absolute(raw)
            if (root.name != 'qdrant-storage' or root in allowed
                    or not any(root.is_relative_to(parent) for parent in self.roots)):
                raise ValueError('Only an explicit inventoried active qdrant-storage directory may be authorized')
            chains[root] = _chain(root)
            allowed[root] = _plain(root, 'directory')
        if len(allowed) > 1:
            raise ValueError('At most the one current owned Qdrant storage root may be authorized')
        return allowed, chains

    def set_allowed_retry_roots(self, roots):
        allowed, chains = self._validate_retry_roots(roots)
        self._append(dict(event='retry_policy_change', poll=self.poll,
            previous_allowed_retry_roots=[str(p) for p in self.allowed],
            allowed_retry_roots=[str(p) for p in allowed], observed_maximum_bytes=dict(self.high_water)))
        self.allowed, self.allowed_chains = allowed, chains

    def _append(self, value, create=False):
        raw = (json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode('utf-8')
        current = 0 if create else self.history_path.stat().st_size
        if current + len(raw) > self.max_history_bytes:
            raise RuntimeError('live_inventory_history_byte_budget')
        with self.history_path.open('xb' if create else 'ab') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())

    def _stable_roots(self, retry_parents=None):
        for chain in (*self.root_chains, *self.allowed_chains.values()):
            for path, prior in chain:
                if _plain(path, 'directory') != prior:
                    raise ValueError('Inventory or authorized parent directory identity changed')
        for path, prior in (retry_parents or {}).items():
            if _plain(path, 'directory') != prior:
                raise ValueError('A witnessed retry parent directory identity changed between attempts')

    def _eligible_root(self, path):
        for root in self.allowed:
            if not path.is_relative_to(root):
                continue
            parts = path.relative_to(root).parts
            if len(parts) < 3 or parts[0] != 'collections' or not parts[1] or not _SHARD.fullmatch(parts[2]):
                continue
            if (len(parts) == 5 and parts[3] == 'wal' and parts[4].startswith('.atomicwrite')
                    and parts[4] != '.atomicwrite'):
                return root
            if (len(parts) == 7 and parts[3] == 'segments' and _SEGMENT.fullmatch(parts[4])
                    and parts[5] == 'payload_index' and _PAYLOAD.fullmatch(parts[6])):
                return root
        return None

    def _retryable(self, errors, deadline, retry_parents):
        if not errors or not isinstance(errors, list):
            return False
        try:
            self._stable_roots(retry_parents)
            pending = dict(retry_parents)
            for error in errors:
                if self.clock() >= deadline:
                    return False
                if (not isinstance(error, dict) or error.get('cause') != 'entry_disappeared'
                        or error.get('integrity') is not False or error.get('retryable_candidate') is not True
                        or error.get('os_error') not in (2, 3)):
                    return False
                path = _absolute(error['path'])
                root = self._eligible_root(path)
                if root is None:
                    return False
                _witness(error.get('target_witness'), path, 'file')
                parents = error.get('parents_witness')
                if not isinstance(parents, list) or not parents:
                    return False
                expected = {root}
                current = path.parent
                while current != root:
                    if current == current.parent:
                        return False
                    expected.add(current)
                    current = current.parent
                observed = {}
                for parent in parents:
                    parent_path = _absolute(parent['path'])
                    if parent_path not in path.parents or parent_path in observed:
                        return False
                    prior = _witness(parent, parent_path, 'directory')
                    if _plain(parent_path, 'directory') != prior:
                        return False
                    observed[parent_path] = prior
                    if parent_path in pending and pending[parent_path] != prior:
                        return False
                if not expected.issubset(observed):
                    return False
                try:
                    scanner.path_witness(path)
                except OSError as error_now:
                    if not _missing(error_now):
                        return False
                    # Recheck every parent after absence, distinguishing a missing target from a missing parent.
                    if any(_plain(parent, 'directory') != prior for parent, prior in observed.items()):
                        return False
                    self._stable_roots(retry_parents)
                    pending.update(observed)
                    continue
                return False  # A recreated or replaced target is not a witnessed disappearance.
            return pending if self.clock() < deadline else False
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def collect(self):
        self.poll += 1
        started = self.clock()
        deadline = started + self.max_elapsed_seconds
        last = None
        retry_parents = {}

        def fail(reason, attempts):
            raise LiveInventoryFailure(reason, attempts, self.high_water, last)

        def check_clock(attempts):
            if self.clock() >= deadline:
                fail('live_inventory_elapsed_budget', attempts)

        def record(value, attempts):
            check_clock(attempts)
            try:
                self._append(value)
            except Exception as error:
                reason = 'live_inventory_history_byte_budget' if str(error) == 'live_inventory_history_byte_budget' else 'live_inventory_history_write_failure'
                raise LiveInventoryFailure(reason, attempts, self.high_water, last) from error
            check_clock(attempts)

        for attempt in range(1, self.max_attempts + 1):
            check_clock(attempt - 1)
            try:
                self._stable_roots(retry_parents)
                check_clock(attempt - 1)
                last = self.scan(self.roots, deadline=deadline, clock=self.clock, witness_roots=tuple(self.allowed))
            except LiveInventoryFailure:
                raise
            except Exception as error:
                record(dict(event='scan_exception', poll=self.poll, attempt=attempt,
                            elapsed_seconds=self.clock() - started, error=repr(error)), attempt)
                raise LiveInventoryFailure('live_inventory_scan_exception', attempt, self.high_water, last) from error
            # Preserve the original whole error snapshot, including null full counters, without filtering.
            record(dict(event='scan', poll=self.poll, attempt=attempt,
                        elapsed_seconds=self.clock() - started, original_inventory=last), attempt)
            if not isinstance(last, dict) or not isinstance(last.get('errors'), list):
                fail('live_inventory_invalid_snapshot', attempt)
            complete = last['errors'] == []
            names = ('logical_bytes', 'allocated_bytes') if complete else ('partial_logical_bytes', 'partial_allocated_bytes')
            values = [last.get(name) for name in names]
            if any(type(value) is not int or value < 0 for value in values):
                fail('live_inventory_invalid_byte_fields', attempt)
            if not complete and any(last.get(name) is not None for name in ('logical_bytes', 'allocated_bytes', 'gate_bytes')):
                fail('live_inventory_incomplete_full_fields_not_null', attempt)
            for name, value in zip(self.high_water, values):
                self.high_water[name] = max(self.high_water[name], value)
            try:
                self._stable_roots(retry_parents)
            except (OSError, ValueError) as error:
                raise LiveInventoryFailure('live_inventory_directory_identity_changed', attempt, self.high_water, last) from error
            check_clock(attempt)
            if complete:
                if last.get('gate_bytes') != max(values):
                    fail('live_inventory_invalid_gate', attempt)
                result = dict(last)
                result.update(fresh_inventory_gate_bytes=last['gate_bytes'], conservative_guard_bytes=max(self.high_water.values()),
                    observed_maximum_bytes=dict(self.high_water), high_water_bytes=dict(self.high_water),
                    retry_history_path=str(self.history_path), retry_attempts=attempt,
                    retry_elapsed_seconds=self.clock() - started, poll=self.poll,
                    observed_maximum_semantics='Maximum of sampled complete counts and partial lower bounds; not an upper bound on peaks between scans')
                record(dict(event='complete', poll=self.poll, attempts=attempt, fresh_gate_bytes=last['gate_bytes'],
                            conservative_guard_bytes=result['conservative_guard_bytes'], observed_maximum_bytes=dict(self.high_water)), attempt)
                try:
                    self._stable_roots(retry_parents)
                except (OSError, ValueError) as error:
                    raise LiveInventoryFailure('live_inventory_directory_identity_changed', attempt, self.high_water, last) from error
                result['retry_elapsed_seconds'] = self.clock() - started
                check_clock(attempt)
                return result
            qualified_parents = self._retryable(last['errors'], deadline, retry_parents)
            if qualified_parents is False:
                check_clock(attempt)
                fail('live_inventory_nonretryable_error', attempt)
            retry_parents = qualified_parents
            check_clock(attempt)
        fail('live_inventory_attempt_budget', self.max_attempts)
