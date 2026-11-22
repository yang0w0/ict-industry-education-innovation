from contextlib import nullcontext
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from batch_stage import BUILD, D52_JOB, GATEWAY_SHA, JOB, PREFLIGHT, SERVER, stage, verify
from batch_runtime import split_witness, start_witness
from batch_trial import GATE, probe_before_pressure
from planning_policy_trial import sha


class BatchStageTests(unittest.TestCase):
    def test_one_context_object_and_original_http_queue(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work) / JOB
            self.assertEqual(stage(root), verify(root))
            self.assertEqual(sha(root / "candidate.bin"), GATEWAY_SHA)
            module = {"__name__": "dry_build", "__file__": str(root / BUILD)}
            exec(compile((root / BUILD).read_bytes(), str(root / BUILD), "exec"), module)
            recipe = module["load_receipt"](root / PREFLIGHT)["recipe"]
            self.assertEqual(list(recipe["compile_argv"]), ["server-context.cpp"])
            self.assertTrue(any("/llama-server.dir/server-http.cpp.o" in arg for arg in recipe["link_argv"]))
            self.assertTrue(any("/server-context.dir/server-queue.cpp.o" in arg for arg in recipe["archive_argv"]))
            self.assertEqual(str(module["JOB"] / module["SERVER_NAME"]), str(D52_JOB / SERVER))
            for script in root.glob("*.py"):
                compile(script.read_bytes(), str(script), "exec")
        names = ("dataset_manager_proxy_backend.ipc", "dataset_manager_proxy_frontend.ipc")
        self.assertEqual([len(str(D52_JOB / "tmp/tmpaaaaaaaa/aiperf" / name).encode()) for name in names], [101, 102])

    def test_startup_and_split_scope(self):
        prefix = (b"llama_context: n_ctx_seq     = 512\nllama_context: causal_attn = 0\n"
                  b"llama_init_from_model: model default pooling_type is [-1], but [4] was specified\n"
                  b"system_info: CUDA : ARCHS = 1200 | USE_GRAPHS = 1\n")
        prefix += b"".join(f"slot   load_model: id {i:2d} | task -1 | new slot, n_ctx = 512\n".encode() for i in range(16))
        active = prefix + b"routecache_rerank_coalesce_384: enabled=1 n_batch=512 n_ubatch=512\n"
        self.assertEqual(start_witness(active, True)["per_slot_context"], 512)
        with self.assertRaises(ValueError):
            start_witness(active.replace(b"n_ubatch=512", b"n_ubatch=384"), True)
        with self.assertRaises(ValueError):
            start_witness(active, False)
        self.assertFalse(split_witness(active, enabled=True))
        self.assertIsNone(split_witness(active, enabled=False))
        evidence = active + b"routecache_rerank_coalesce_384: first_split tokens=453 slices=2 first=302\n"
        self.assertEqual(split_witness(evidence, enabled=True)["first_slice_tokens"], 302)

    def test_equal_probe_scores_without_an_actual_split_still_block_pressure(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            log = root / "candidate.log"
            log.write_bytes(b"no split")
            extra = SimpleNamespace(campaign=object(), log=log)
            save = Mock()
            launch = Mock(side_effect=lambda _: nullcontext(extra))
            snapshot = Mock(return_value={"identity": {"signature": "same"}})
            with patch("batch_probe.run_probes", return_value={"warm": []}), \
                    patch("batch_probe.compare_probes", return_value={"passed": True}), \
                    patch("batch_trial.compare_warm", return_value={"pass_": True}), \
                    patch("batch_runtime.preserve_launch"):
                with self.assertRaisesRegex(ValueError, "failed before either C64"):
                    probe_before_pressure(root, "http://127.0.0.1:18193/rerank", [], [], save, Mock(), launch, snapshot)
            self.assertEqual([call.args[0] for call in launch.call_args_list], [False, True])
            self.assertEqual(save.call_args.args[0], GATE)
            self.assertFalse(save.call_args.args[1]["passed"])


if __name__ == "__main__":
    unittest.main()
