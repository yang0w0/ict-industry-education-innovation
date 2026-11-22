"""CPU reference for one dense target FFN call in one packed forward."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Row:
    phase: str
    prefix_position: int | None = None  # Trusted scheduler span and prefix match.
    tenant: str = ""
    adapter: str | None = None  # Effective adapter identity. None means base weights.
    enabled: bool = False


@dataclass(frozen=True)
class Plan:
    representatives: tuple[int, ...]
    restore: tuple[int, ...]
    capacity: int


def plan_rows(
    rows: tuple[bytes, ...],
    metadata: Sequence[Row],
    buckets: Sequence[int],
    *,
    fingerprint: Callable[[bytes], int] = hash,
) -> Plan:
    """Group exact bytes at the same verified prefix position within this call."""
    count = len(rows)
    if count != len(metadata):
        raise ValueError("every FFN row must have scheduler metadata")
    if any(size <= 0 for size in buckets):
        raise ValueError("bucket capacities must be positive")
    if rows and (not rows[0] or any(len(row) != len(rows[0]) for row in rows)):
        raise ValueError("expected nonempty, uniform rows of one dtype")

    indices = tuple(range(count))
    native = Plan(indices, indices, count)
    if not rows:
        return native
    tenant = metadata[0].tenant
    if not tenant or any(
        item.phase != "target_prefill" or not item.enabled
        or item.tenant != tenant or item.adapter is not None
        for item in metadata
    ):
        return native

    # An outer fingerprint hit still requires inner byte equality.
    matches: dict[tuple[int, int], dict[bytes, int]] = {}
    representatives = []
    restore = []
    for index, (row, item) in enumerate(zip(rows, metadata, strict=True)):
        slot = len(representatives)
        position = item.prefix_position
        if position is not None and 0 <= position < 118:
            candidates = matches.setdefault((position, fingerprint(row)), {})
            slot = candidates.setdefault(row, slot)
        if slot == len(representatives):
            representatives.append(index)
        restore.append(slot)

    used = len(representatives)
    capacity = min((size for size in buckets if used <= size < count), default=count)
    if capacity == count:
        return native
    return Plan(tuple(representatives), tuple(restore), capacity)


def project(
    rows: tuple[bytes, ...],
    plan: Plan,
    ffn: Callable[[tuple[bytes, ...]], tuple[bytes, ...]],
) -> tuple[bytes, ...]:
    """Apply a row-independent FFN and restore the full packed row order."""
    if not rows:
        return ()
    packed = tuple(rows[index] for index in plan.representatives)
    packed += (bytes(len(rows[0])),) * (plan.capacity - len(packed))
    projected = ffn(packed)
    if len(projected) != plan.capacity:
        raise ValueError("FFN must return one output per input row")
    return tuple(projected[slot] for slot in plan.restore)
