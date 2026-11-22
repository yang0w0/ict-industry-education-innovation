"""Live-only bounded re-inventory; frozen closed inventory and all gates stay intact."""
import json
import os
from pathlib import Path
import time

import storage_inventory as frozen

MAX_ATTEMPTS = 3
MAX_ELAPSED_SECONDS = 45


class LiveInventoryFailure(RuntimeError):
    def __init__(self, reason, attempts, high_water, last_snapshot=None):
        self.reason, self.attempts = reason, attempts
        self.high_water, self.last_snapshot = dict(high_water), last_snapshot
        super().__init__(reason)


class LiveInventory:
    def __init__(self, roots, history_path, *, scan=None, clock=None,
                 max_attempts=MAX_ATTEMPTS, max_elapsed_seconds=MAX_ELAPSED_SECONDS):
        if type(max_attempts) is not int or not 1 <= max_attempts <= MAX_ATTEMPTS:
            raise ValueError('Live inventory attempts must be bounded by3')
        if not 0 < max_elapsed_seconds <= MAX_ELAPSED_SECONDS:
            raise ValueError('Live inventory retry elapsed budget must be bounded by45s')
        self.roots = tuple(Path(root).resolve(strict=True) for root in roots)
        if not self.roots or any(not root.is_dir() for root in self.roots):
            raise ValueError('Explicit inventory directories must exist')
        self.history_path = Path(history_path).resolve()
        if not any(self.history_path.is_relative_to(root) for root in self.roots):
            raise ValueError('Retry history must be inside a declared inventoried root')
        self.scan, self.clock = scan or frozen.inventory, clock or time.monotonic
        self.max_attempts, self.max_elapsed_seconds = max_attempts, max_elapsed_seconds
        self.high_water = {'logical_bytes': 0, 'allocated_bytes': 0}
        self.poll = 0
        self._append({'event': 'policy', 'schema': 'live_inventory_retry_v1',
            'roots': [str(root) for root in self.roots], 'max_attempts': max_attempts,
            'max_elapsed_seconds': max_elapsed_seconds, 'closed_inventory_unchanged': True,
            'deadline_semantics': 'Check before and after each synchronous frozen scan; never use a result after deadline. Does not interrupt an in-flight OS call.'}, create=True)

    def _append(self, value, create=False):
        with self.history_path.open('x' if create else 'a', encoding='utf-8') as stream:
            stream.write(json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n')
            stream.flush()
            os.fsync(stream.fileno())  # Original error is durable before another attempt.

    def _only_disappeared_children(self, errors):
        if not errors or any(not root.is_dir() for root in self.roots):
            return False
        for error in errors:
            path = Path(error.get('path', ''))
            if (not str(error.get('error', '')).startswith('FileNotFoundError(')
                    or not path.is_absolute() or path in self.roots
                    or not any(path.is_relative_to(root) for root in self.roots)):
                return False
            try:
                path.lstat()
            except FileNotFoundError:
                continue
            except OSError:
                return False
            return False  # Reappearance/another failure is unverified, so fail closed.
        return True

    def collect(self):
        self.poll += 1
        started = self.clock()
        last = None
        for attempt in range(1, self.max_attempts + 1):
            if self.clock() - started >= self.max_elapsed_seconds:
                raise LiveInventoryFailure('live_inventory_elapsed_budget', attempt - 1, self.high_water, last)
            try:
                last = self.scan(self.roots)
            except Exception as error:
                self._append({'event': 'scan_exception', 'poll': self.poll, 'attempt': attempt,
                              'elapsed_seconds': self.clock() - started, 'error': repr(error)})
                raise LiveInventoryFailure('live_inventory_scan_exception', attempt, self.high_water) from error
            elapsed = self.clock() - started
            # Preserve the entire original result, including errors and None, first.
            self._append({'event': 'scan', 'poll': self.poll, 'attempt': attempt,
                          'elapsed_seconds': elapsed, 'original_inventory': last})
            elapsed = self.clock() - started
            errors = last.get('errors')
            complete = errors == []
            names = ('logical_bytes', 'allocated_bytes') if complete else ('partial_logical_bytes', 'partial_allocated_bytes')
            values = [last.get(name) for name in names]
            if any(type(value) is not int or value < 0 for value in values):
                raise LiveInventoryFailure('live_inventory_invalid_byte_fields', attempt, self.high_water, last)
            for name, value in zip(self.high_water, values):
                self.high_water[name] = max(self.high_water[name], value)
            if elapsed >= self.max_elapsed_seconds:
                raise LiveInventoryFailure('live_inventory_elapsed_budget', attempt, self.high_water, last)
            if complete:
                if last.get('gate_bytes') != max(values):
                    raise LiveInventoryFailure('live_inventory_invalid_gate', attempt, self.high_water, last)
                result = dict(last)
                result.update(gate_bytes=max(self.high_water.values()),
                    fresh_inventory_gate_bytes=last['gate_bytes'], high_water_bytes=dict(self.high_water),
                    retry_history_path=str(self.history_path), retry_attempts=attempt,
                    retry_elapsed_seconds=elapsed, poll=self.poll,
                    gate_measure='max of prior complete, failed partial lower bounds, and fresh complete bytes; no missing byte fields replaced')
                self._append({'event': 'complete', 'poll': self.poll, 'attempts': attempt,
                              'gate_bytes': result['gate_bytes'], 'fresh_gate_bytes': last['gate_bytes'],
                              'high_water_bytes': self.high_water})
                if self.clock() - started >= self.max_elapsed_seconds:
                    raise LiveInventoryFailure('live_inventory_elapsed_budget', attempt, self.high_water, last)
                return result  # Caller must sample RAM/disk now and apply every existing gate.
            if not self._only_disappeared_children(errors or []):
                raise LiveInventoryFailure('live_inventory_nonretryable_error', attempt, self.high_water, last)
        raise LiveInventoryFailure('live_inventory_attempt_budget', self.max_attempts, self.high_water, last)
