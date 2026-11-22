from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from reserve_witness import BYTES_PER_ROW, check_startup, observe_growth


def boot(preallocate):
    fields = {"n_batch": 512, "n_ubatch": 512, "n_seq_max": 16, "n_ctx_seq": 512, "n_ctx": 8192, "causal_attn": 0}
    mode = int(preallocate)
    rows = 512 if preallocate else 16
    physical = "489.79" if preallocate else "15.31"
    return ("print_info: n_vocab          = 250002\n"
            "print_info: n_embd           = 768\n"
            "load_tensors: offloaded 13/13 layers to GPU\n"
            "llama_init_from_model: model default pooling_type is [-1], but [4] was specified\n"
            + "".join(f"llama_context: {key} = {value}\n" for key, value in fields.items())
            + f"llama_context: routecache_rerank_output_prealloc: requested={mode} rank=1 enabled={mode} "
            + f"n_batch=512 initial_rows=16 requested_rows={rows} reserved_rows={rows} bytes={rows * BYTES_PER_ROW} buffer=CUDA_Host\n"
            + f"llama_context:  CUDA_Host  output buffer size =    {physical} MiB\n"
            + "srv    load_model: initializing slots, n_slots = 16\n"
            + "".join(f"slot   load_model: id {slot:2} | task -1 | new slot, n_ctx = 512\n" for slot in range(16))
            + "main: server is listening on http://127.0.0.1:18193\n").encode("ascii")


class ReserveWitnessTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "reranker.log"

    def test_startup_matches_exact_pinned_bytes_and_two_decimal_report(self):
        a, b = boot(False), boot(True)
        for preallocate, data, size, reported in (
            (False, a, 16_049_280, "15.31"), (True, b, 513_576_960, "489.79"),
        ):
            self.path.write_bytes(data + b"later lines\n")
            proof = check_startup(self.path, preallocate=preallocate)
            self.assertEqual(proof["output_buffer_bytes"], size)
            self.assertEqual(proof["output_buffer_type"], "CUDA_Host")
            self.assertEqual(proof["output_buffer_mib_reported"], reported)
            self.assertEqual(proof["startup_bytes"], len(data))
            self.assertEqual(proof["n_ctx_seq"], 512)

    def test_rejects_cpu_fallback_wrong_bytes_wrong_mode_or_changed_slots(self):
        cases = (
            (b"CUDA_Host  output buffer", b"CPU  output buffer", "pinned CUDA_Host"),
            (b"489.79 MiB", b"489.78 MiB", "Rounded"),
            (b"bytes=513576960", b"bytes=513576959", "exact buffer capacity"),
            (b"requested=1 rank=1 enabled=1", b"requested=0 rank=1 enabled=0", "reserve mode"),
            (b"id 15 | task -1 | new slot, n_ctx = 512", b"id  0 | task -1 | new slot, n_ctx = 512", "slots"),
            (b"n_ubatch = 512", b"n_ubatch = 384", "n_ubatch"),
        )
        for source, target, reason in cases:
            with self.subTest(reason=reason):
                self.path.write_bytes(boot(True).replace(source, target))
                with self.assertRaisesRegex(ValueError, reason):
                    check_startup(self.path, preallocate=True)

    def test_growth_reports_visible_events_and_distinguishes_missing_telemetry(self):
        prior = boot(False)
        log = (b"output_reserve: reallocating output buffer from size 15.31 MiB to 489.79 MiB\n"
               b"output_reserve: failed to allocate output buffer of size 489.79 MiB\n")
        all_logs = prior + log + b"other\n"
        self.path.write_bytes(all_logs)
        proof = observe_growth(self.path, len(prior), len(prior + log))
        self.assertEqual(proof["observed_growth_mib"], [{"before": "15.31", "after": "489.79"}])
        self.assertEqual(proof["observed_allocation_failures_mib"], ["489.79"])
        absent = observe_growth(self.path, len(prior + log), len(all_logs))
        self.assertFalse(absent["growth_telemetry_seen"])
        self.assertEqual(absent["observed_growth_count"], 0)
        with self.assertRaisesRegex(ValueError, "partial line"):
            observe_growth(self.path, len(prior), len(prior + log) - 1)


if __name__ == "__main__":
    unittest.main()
