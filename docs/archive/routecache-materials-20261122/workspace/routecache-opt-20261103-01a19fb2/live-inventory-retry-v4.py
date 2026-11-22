"""Scoped Qdrant lifecycle policy over the unchanged bounded v3 retry engine.

Every lifecycle observation invalidates that scan. Only a fresh complete scan
can return. Stable roots, collection/shard containers and their identities are
never relaxed. No filenames are used to authorize ordinary file replacement.
"""
from pathlib import Path
import re

import storage_inventory_v4 as scanner
import live_inventory_retry_v3 as engine

LiveInventoryFailure = engine.LiveInventoryFailure
MAX_ATTEMPTS = engine.MAX_ATTEMPTS
MAX_ELAPSED_SECONDS = engine.MAX_ELAPSED_SECONDS
MAX_HISTORY_BYTES = engine.MAX_HISTORY_BYTES
QDRANT_COMMIT = 'af7ab5b192f01c9d9cd7fff119eab2ae73755cc0'
_UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?:\.deleted)?\Z')


def _path(value):
    path = Path(value)
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('Explicit absolute scope paths required')
    return path


def _identity(witness, path, kind):
    return engine._witness(witness, path, kind)


def _plain(path):
    return _identity(scanner.path_witness(path), path, 'directory')


def _chain(path):
    return tuple((p, _plain(p)) for p in reversed((path, *path.parents)))


def _table(rows):
    if not isinstance(rows, list):
        raise ValueError('Complete parent facts required')
    result = {}
    for row in rows:
        path = _path(row['path'])
        if path in result:
            raise ValueError('Duplicate parent witness')
        result[path] = _identity(row, path, 'directory')
    return result


def _same_handle(witness, path, kind):
    identity = _identity(witness, path, kind)
    if (witness.get('same_handle_verified') is not True or witness.get('metadata_source') != 'same_handle'
            or witness.get('share_flags') != 7):
        raise ValueError('Consistent share7 same-handle object evidence required; writer interference is assessed separately')
    return identity


class LiveInventory(engine.LiveInventory):
    def __init__(self, roots, history_path, *, active_scope=None, **kwargs):
        self.active_scope = dict(active_scope) if active_scope is not None else None
        if self.active_scope is not None:
            self.active_scope['storage_root'] = str(_path(self.active_scope['storage_root']))
        self.fixed = {}
        self.scope_root = self.collection = self.shard = self.segments = self.temp_segments = None
        super().__init__(roots, history_path, scan=kwargs.pop('scan', None) or scanner.inventory, **kwargs)

    def _validate_retry_roots(self, supplied):
        roots = tuple(_path(p) for p in supplied)
        if not roots:
            return {}, {}
        if len(roots) != 1 or self.active_scope is None:
            raise ValueError('One explicit initialized active scope required')
        scope = self.active_scope
        if set(scope) - {'storage_root', 'collection', 'shard', 'temp_segments'}:
            raise ValueError('Unknown active scope property')
        root = _path(scope['storage_root'])
        name = scope['collection']
        if (roots != (root,) or root.name != 'qdrant-storage'
                or not any(root.is_relative_to(p) for p in self.roots)
                or not isinstance(name, str) or Path(name).parts != (name,)
                or name in ('.', '..') or scope.get('shard') != '0'
                or type(scope.get('temp_segments', False)) is not bool):
            raise ValueError('Exact owned Qdrant root, collection and shard0 required')
        collection = root / 'collections' / name
        shard = collection / '0'
        segments = shard / 'segments'
        fixed = dict(_chain(segments))
        fixed[shard / 'wal'] = _plain(shard / 'wal')
        temp = shard / 'temp_segments' if scope.get('temp_segments', False) else None
        if temp is not None:
            fixed[temp] = _plain(temp)
        if self.fixed and self.fixed != fixed:
            raise ValueError('An existing scope cannot be rebound to changed anchors')
        self.scope_root, self.collection, self.shard, self.segments, self.temp_segments = root, collection, shard, segments, temp
        self.fixed = fixed
        return {root: _plain(root)}, {root: tuple(fixed.items())}

    def _append(self, value, create=False):
        if value.get('event') == 'policy':
            value = dict(value, schema='live_inventory_retry_v4', active_scope=self.active_scope,
                         layout_source_commit=QDRANT_COMMIT,
                         patterns=['ordinary file lifecycle within the exact owned scope',
                                   'segments/<UUID>[.deleted] ordinary subtrees',
                                   'explicit stable temp_segments/segment_builder_<suffix> subtrees',
                                   'atomicwrites0.4.4 .atomicwrite<suffix> temporary directories'],
                         witness_semantics='Typed original records and verified share7 same-handle new objects; all mixed errors must qualify. Share7 is not a writer noninterference guarantee.',
                         remaining_limitation='Non-atomic observations cannot detect a root/ancestor replaced and restored wholly between identity checks; no linearizable snapshot claim.')
        return super()._append(value, create=create)

    def _stable_roots(self, retry_parents=None):
        for chain in (*self.root_chains, *self.allowed_chains.values()):
            for path, prior in chain:
                if _plain(path) != prior:
                    raise ValueError('Stable inventory/scope anchor identity changed')
        for path, prior in (retry_parents or {}).items():
            if _plain(path) != prior:
                raise ValueError('Stable retry anchor identity changed')

    def _in_scope(self, path):
        if self.scope_root is None or not path.is_relative_to(self.scope_root) or path == self.scope_root:
            return False
        collections = self.scope_root / 'collections'
        if path.is_relative_to(collections) and not path.is_relative_to(self.collection):
            return False
        return True

    def _dynamic_directory(self, path):
        if not self._in_scope(path) or path in self.fixed:
            return False
        if path.is_relative_to(self.segments):
            parts = path.relative_to(self.segments).parts
            if parts and _UUID.fullmatch(parts[0]):
                return True
        if self.temp_segments is not None and path.is_relative_to(self.temp_segments):
            parts = path.relative_to(self.temp_segments).parts
            if parts and parts[0].startswith('segment_builder_') and parts[0] != 'segment_builder_':
                return True
        # AtomicFile creates a temporary directory at the target's parent.
        # Its only file is tmpfile.tmp; it is not a file-name allowlist.
        return path.name.startswith('.atomicwrite') and path.name != '.atomicwrite' and self._in_scope(path.parent)

    def _root_facts(self, error):
        if (error.get('integrity') is not False or error.get('active_scope_root') is None
                or _path(error['active_scope_root']) != self.scope_root
                or error.get('anchors_stable') is not True or error.get('anchor_errors') != []):
            raise ValueError('Stable active root proof missing')
        old, new = _table(error.get('root_anchor_witnesses')), _table(error.get('current_root_anchor_witnesses'))
        expected = dict(_chain(self.scope_root))
        if old != expected or new != expected:
            raise ValueError('Root/ancestor facts differ from exact current owned root')

    def _event(self, error):
        self._root_facts(error)
        path = _path(error['path'])
        if not self._in_scope(path):
            raise ValueError('Historical or out-of-scope lifecycle error')
        cause = error.get('cause')
        kind = 'directory' if cause in ('directory_added', 'directory_disappeared', 'directory_identity_mismatch') else 'file'
        if kind == 'directory' and not self._dynamic_directory(path):
            raise ValueError('Unsupported directory lifecycle')
        old, new = error.get('old_witness'), error.get('new_witness')
        if cause in ('entry_disappeared', 'directory_disappeared'):
            before = _identity(old, path, kind)
            if new is not None or error.get('os_error') not in (2, 3):
                raise ValueError('Missing object confused with replacement or access failure')
            return path, kind, before, None
        if cause in ('entry_added', 'directory_added'):
            if old is not None or error.get('new_witness_verified') is not True:
                raise ValueError('New object lacks complete positive evidence')
            after = _same_handle(new, path, kind)
            if _same_handle(error.get('new_same_handle'), path, kind) != after:
                raise ValueError('New object handle facts differ')
            return path, kind, None, after
        if cause in ('identity_mismatch', 'directory_identity_mismatch'):
            before = _identity(old, path, kind)
            if error.get('new_witness_verified') is not True:
                raise ValueError('Replacement lacks a verified new object')
            after = _same_handle(new, path, kind)
            if _same_handle(error.get('new_same_handle'), path, kind) != after or before == after:
                raise ValueError('Same-name replacement identity/type proof differs')
            return path, kind, before, after
        raise ValueError('Non-lifecycle, permission, reparse or unsupported error')

    def _parents(self, error, rotations):
        path = _path(error['path'])
        old = _table(error.get('parents_witness'))
        new = _table(error.get('current_parents_witness'))
        required = set(path.parents)
        if not set(old).issubset(required) or not set(new).issubset(required):
            raise ValueError('Parent evidence outside actual path chain')
        for parent in required:
            if parent not in old and parent not in new:
                raise ValueError('Incomplete parent chain')
        for anchor, identity in self.fixed.items():
            if anchor in required and (old.get(anchor) != identity or new.get(anchor) != identity):
                raise ValueError('Stable collection/shard/container anchor changed')
        def covered(parent):
            for directory, before, after in rotations:
                if parent != directory and not parent.is_relative_to(directory):
                    continue
                if before is not None and old.get(directory) != before:
                    continue
                if after is not None and new.get(directory) != after:
                    continue
                return True
            return False
        for parent in set(old) | set(new):
            if old.get(parent) != new.get(parent) and not covered(parent):
                raise ValueError('Unwitnessed or unsupported parent move/replacement')
        for failure in error.get('current_parents_errors', []):
            parent = _path(failure['path'])
            code = failure.get('os_error', failure.get('winerror', failure.get('errno')))
            if code not in (2, 3) or not covered(parent):
                raise ValueError('Parent access or unproved disappearance failure')

    def _retryable(self, errors, deadline, retry_parents):
        if not errors or not isinstance(errors, list) or not self.allowed:
            return False
        try:
            self._stable_roots(retry_parents)
            events = []
            for error in errors:
                if self.clock() >= deadline:
                    return False
                events.append(self._event(error))
            rotations = [(p, old, new) for p, kind, old, new in events if kind == 'directory']
            for error in errors:
                if self.clock() >= deadline:
                    return False
                self._parents(error, rotations)
            pending = dict(retry_parents)
            pending.update(self.fixed)
            # Preserve every nonrotating parent, including stable containers
            # outside the named anchors. Dynamic units retain lifecycle freedom.
            for error in errors:
                for field in ('parents_witness', 'current_parents_witness'):
                    for parent, identity in _table(error[field]).items():
                        if self._dynamic_directory(parent):
                            continue
                        if parent in pending and pending[parent] != identity:
                            return False
                        pending[parent] = identity
            self._stable_roots()
            return pending if self.clock() < deadline else False
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def collect(self):
        result = super().collect()
        # The shared engine already checks this override immediately before its
        # final deadline check and return; do not add I/O outside that deadline.
        result['lifecycle_policy'] = 'Qdrant1.15.1 scoped file lifecycle and documented dynamic directory units; fresh full scan required'
        result['active_scope'] = self.active_scope
        return result
