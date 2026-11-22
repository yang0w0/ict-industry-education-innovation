import json
import shlex
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from build_provider import COMPILER, LIBRARY, compile_recipe, link_recipe
from reserve_stage import D52_JOB, GATEWAY_SHA, stage, verify
from reserve_runtime import pre_native_batches
from planning_policy_trial import sha


class ReserveStageTests(unittest.TestCase):
    def test_staging_keeps_gateway_and_no_profiling_launch(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary) / D52_JOB.name
            self.assertEqual(stage(root), verify(root))
            self.assertEqual(sha(root / "candidate.bin"), GATEWAY_SHA)
            for script in root.glob("*.py"):
                compile(script.read_bytes(), str(script), "exec")
            trial = (root / "reserve_trial.py").read_text()
            adapter = (root / "extra_reranker.py").read_text()
            self.assertIn('--library-sha256', trial)
            self.assertIn('reserve=dict(enabled=mode, library_sha256=library_sha)', trial)
            self.assertIn('RESERVE_TRAMPOLINE', adapter)
            self.assertIn('LD_PRELOAD=os.environ[\'ROUTECACHE_RERANK_OUTPUT_PROVIDER\']', adapter)
            self.assertNotIn("rb1=", trial)
            self.assertFalse((root / LIBRARY).exists())
        names = ("dataset_manager_proxy_backend.ipc", "dataset_manager_proxy_frontend.ipc")
        self.assertEqual([len(str(D52_JOB / "tmp/tmpaaaaaaaa/aiperf" / name).encode()) for name in names], [101, 102])

    def test_reuse_exact_link_inputs_without_other_writes(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            cwd = root / "src"
            target = cwd / "CMakeFiles/llama.dir"
            target.mkdir(parents=True)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            context_source = cwd / "llama-context.cpp"
            context_source.touch()
            obj = target / "llama-context.cpp.o"
            ggml = bin_dir / "libggml.so.0.9.5"
            provider = bin_dir / LIBRARY
            for path in (obj, ggml, provider):
                path.write_bytes(path.name.encode())
            db = root / "compile_commands.json"
            args = [COMPILER, "-fPIC", "-o", "CMakeFiles/llama.dir/llama-context.cpp.o", "-c", str(context_source)]
            db.write_text(json.dumps([dict(file=str(context_source), directory=str(cwd), command=shlex.join(args))]))
            self.assertEqual(compile_recipe(db, context_source, root), (cwd, args, obj))
            link = target / "link.txt"
            line = f"{COMPILER} -fPIC -shared -Wl,-soname,libllama.so.0 -o ../bin/{LIBRARY} " \
                   f"CMakeFiles/llama.dir/llama-context.cpp.o ../bin/{ggml.name}"
            link.write_text(line)
            argv, output_at, context_at, inputs = link_recipe(link, cwd, obj, provider, {ggml: sha(ggml)})
            self.assertEqual(argv[output_at], f"../bin/{LIBRARY}")
            self.assertTrue(argv[context_at].endswith("llama-context.cpp.o"))
            self.assertEqual(set(inputs), {obj, ggml})
            link.write_text(line + " -Wl,-Map,original.map")
            with self.assertRaisesRegex(ValueError, "Unreviewed libllama linker argument"):
                link_recipe(link, cwd, obj, provider, {ggml: sha(ggml)})

    def test_control_must_not_reach_512_before_native(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "ranker.log"
            base = b"slot update_slots: id 0 | task 5 | prompt done, n_tokens = 151, batch.n_tokens = 461\n"
            path.write_bytes(base)
            self.assertTrue(pre_native_batches(path, len(base))["passed"])
            longer = base + base.replace(b"461", b"512")
            path.write_bytes(longer)
            self.assertEqual(pre_native_batches(path, len(longer))["max_observed_assembled_tokens"], 512)
            self.assertFalse(pre_native_batches(path, len(longer))["passed"])


if __name__ == "__main__":
    unittest.main()
