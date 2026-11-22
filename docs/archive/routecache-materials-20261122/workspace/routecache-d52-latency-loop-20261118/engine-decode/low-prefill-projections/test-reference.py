import math
import struct
import unittest
from dataclasses import replace

from reference import Plan, Row, plan_rows, project


def encode(a, b):
    return struct.pack("<ff", a, b)


def dense_ffn(rows):
    """Toy gate/up, SiLU and multiply, then down projection."""
    result = []
    for row in rows:
        a, b = struct.unpack("<ff", row)
        gate = a + 2 * b
        up = 3 * a - b
        activation = gate / (1 + math.exp(-gate)) * up
        result.append(encode(2 * activation, -activation))
    return tuple(result)


def prefill(position=None):
    return Row("target_prefill", position, "tenant-a", enabled=True)


class ProjectionTest(unittest.TestCase):
    def test_hash_collision_tail_and_restore_order_with_static_padding(self):
        a, b = encode(1, 2), encode(2, 1)
        rows = (a, b, a, b, a, a, a, a)
        metadata = [prefill(pos) for pos in (0, 0, 0, 0, 117, 118, None, 0)]
        plan = plan_rows(rows, metadata, (8, 6, 4), fingerprint=lambda _: 0)
        self.assertEqual(plan, Plan((0, 1, 4, 5, 6), (0, 1, 0, 1, 2, 3, 4, 0), 6))
        calls = []

        def record(packed):
            calls.append(packed)
            return dense_ffn(packed)

        self.assertEqual(project(rows, plan, record), dense_ffn(rows))
        self.assertEqual(calls, [(a, b, a, a, a, bytes(len(a)))])

    def test_zero_continuation_and_empty_call(self):
        a, b = encode(1, 2), encode(2, 1)
        rows = (a, b, a, b)  # Both requests end at the shared prefix boundary.
        metadata = [prefill(pos) for pos in (116, 117, 116, 117)]
        plan = plan_rows(rows, metadata, (2,))
        self.assertEqual(plan, Plan((0, 1), (0, 1, 0, 1), 2))
        self.assertEqual(project(rows, plan, dense_ffn), dense_ffn(rows))
        empty = plan_rows((), (), (2,))
        self.assertEqual(empty, Plan((), (), 0))
        self.assertEqual(project((), empty, lambda _: self.fail("empty FFN call")), ())

    def test_bitwise_equality_and_missing_smaller_bucket(self):
        positive, negative = encode(0, 1), encode(-0.0, 1)
        rows = (positive, negative, positive, negative)
        metadata = [prefill(0)] * len(rows)
        self.assertEqual(plan_rows(rows, metadata, (2,)), Plan((0, 1), (0, 1, 0, 1), 2))
        self.assertEqual(plan_rows(rows, metadata, (1, 4, 8)), Plan(tuple(range(4)), tuple(range(4)), 4))

    def test_policy_and_packed_nonprefill_bypass(self):
        rows = (encode(1, 2),) * 3
        eligible = prefill(0)
        for blocked in (
            replace(eligible, adapter="adapter-a"),
            replace(eligible, tenant="tenant-b"),
            replace(eligible, tenant=""),
            replace(eligible, enabled=False),
            replace(eligible, phase="decode"),
            replace(eligible, phase="draft"),
            replace(eligible, phase="recurrent"),
        ):
            with self.subTest(row=blocked):
                plan = plan_rows(rows, [eligible, eligible, blocked], (1, 2))
                self.assertEqual(plan, Plan((0, 1, 2), (0, 1, 2), 3))
                self.assertEqual(project(rows, plan, dense_ffn), dense_ffn(rows))


if __name__ == "__main__":
    unittest.main()
