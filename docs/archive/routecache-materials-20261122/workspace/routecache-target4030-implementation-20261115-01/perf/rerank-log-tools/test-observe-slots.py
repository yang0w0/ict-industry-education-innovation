import unittest
from observe_slots import nr, observe, stamp_ns


def line(at, action, slot=1, task=2, text="processing task"):
    return f"{at} I slot {action}: id {slot} | task {task} | {text}"


class SlotObserverTests(unittest.TestCase):
    def test_explicit_clock_format_and_nr(self):
        self.assertEqual(stamp_ns("1.29.749.417"), 89_749_417_000)
        for invalid in ("1.60.000.000", "1.2.003.004", "2026-11-15", "-1.00.000.000"):
            self.assertIsNone(stamp_ns(invalid))
        self.assertEqual(nr([1_000_000, 2_000_000, 3_000_000, 4_000_000], 55), 3)
        self.assertEqual(nr([1_000_000, 2_000_000, 3_000_000, 4_000_000], 99), 4)
        self.assertIsNone(nr([], 99))

    def test_missing_clock_never_guesses_ms(self):
        text = "\n".join((line("0.01.000.000", "launch_slot_"), line("0.01.025.000", "release")))
        summary, spans, _, _ = observe(text)
        self.assertEqual(summary["states"], {"PAIRED_CLOCK_UNKNOWN": 1})
        self.assertIsNone(summary["slot_residency_ms_nearest_rank"]["p99"])
        self.assertIsNone(spans[0]["slot_residency_ms"])
        summary, spans, _, _ = observe(text, True)
        self.assertEqual(summary["duration_denominator"], 1)
        self.assertEqual(spans[0]["slot_residency_ms"], 25)

    def test_all_unmatched_duplicate_and_cancel_mentions_retained(self):
        text = "\n".join((line("0.00.001.000", "launch_slot_", task=1),
                          line("0.00.002.000", "launch_slot_", task=1),
                          line("0.00.003.000", "release", task=1),
                          line("0.00.004.000", "release", task=3),
                          line("0.00.005.000", "launch_slot_", task=4),
                          "0.00.006.000 I srv cancel task id = 4",
                          "0.00.007.000 I slot release: unsupported format"))
        summary, spans, cancels, malformed = observe(text, True)
        self.assertEqual(summary["launch_events"], 3)
        self.assertEqual(summary["release_events"], 2)
        self.assertEqual(summary["states"], {"AMBIGUOUS_DUPLICATE": 1, "UNMATCHED_RELEASE": 1, "UNMATCHED_LAUNCH": 1})
        self.assertEqual(summary["duplicate_launch_events_excess"], 1)
        self.assertEqual((len(cancels), len(malformed)), (1, 1))
        self.assertEqual(sum(len(row["launches"]) + len(row["releases"]) for row in spans), 5)
        self.assertEqual(summary["confirmed_cancellations"], "UNKNOWN")

    def test_clock_backwards_invalid_even_if_end_above_start(self):
        text = "\n".join((line("0.01.000.000", "launch_slot_"),
                          "0.00.999.000 I srv other message", line("0.01.020.000", "release")))
        summary, spans, _, _ = observe(text, True)
        self.assertEqual(summary["clock_backwards_lines"], [2])
        self.assertEqual(spans[0]["state"], "CLOCK_BACKWARDS_INVALID")
        self.assertEqual(summary["duration_denominator"], 0)
        self.assertIsNone(spans[0]["slot_residency_ms"])

    def test_negative_and_reversed_spans_not_clamped(self):
        text = "\n".join((line("0.02.000.000", "launch_slot_"), line("0.01.000.000", "release"),
                          line("0.02.001.000", "release", task=3), line("0.02.002.000", "launch_slot_", task=3)))
        summary, spans, _, _ = observe(text, True)
        self.assertEqual(summary["duration_denominator"], 0)
        self.assertEqual({row["state"] for row in spans}, {"CLOCK_BACKWARDS_INVALID", "RELEASE_BEFORE_LAUNCH"})


if __name__ == "__main__":
    unittest.main()
