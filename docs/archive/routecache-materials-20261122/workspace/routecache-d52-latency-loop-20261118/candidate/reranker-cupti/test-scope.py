from io import StringIO
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

import scope


class ScopeTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.case = root / "c64"
        self.case.mkdir()
        binary, self.config = root / "gateway", self.case / "gateway.yaml"
        binary.write_bytes(b"frozen binary")
        self.config.write_text("cache: {l3: {reranker: {endpoint: 'http://127.0.0.1:18193/v1/rerank'}}}\n")
        self.log = self.case / "gateway.log"
        self.log.write_text(json.dumps(dict(version=1, msg="rerank_http_timing_start", pid=20,
                                           process_start_time_seconds=100.25)) + "\n")
        self.boot, self.namespace, self.token = "891f72df-9d63-3b98-9d26-48804b2d1cd0", "time:[203]", "ab" * 16
        trace = root / "trace.jsonl"
        library = root / "trace.so"
        library.write_bytes(b"profiler library")
        self.maps = f"0000-ffff r-xp 00000000 00:01 1 {library}\n"
        header = dict(event="start", pid=30, run_token=self.token, boot_id=self.boot, time_ns=self.namespace,
                      cupti_version=26, clock_step_guard=True, latency_requested=False, latency_enabled=False)
        clock = dict(event="clock", mono_before_ns=500, cupti_ns=501, mono_after_ns=502, wall_ns=1000)
        trace.write_text("\n".join(map(json.dumps, (header, clock))) + "\n")
        receipt = dict(pid=30, birth=99.25, cwd=str(root), cupti_library_sha256=scope.owned.sha(library),
                       work_env={"CUDA_INJECTION64_PATH": str(library), "ROUTECACHE_CUPTI_TOKEN": self.token,
                                 "ROUTECACHE_CUPTI_FILE": str(trace), "ROUTECACHE_CUPTI_LATENCY": "0"})
        registry = root / "extra.json"
        registry.write_text(json.dumps(receipt))
        self.server = dict(api_pid=30, birth=99.25, port=18193, gpu_index=1, processing=0, deferred=0,
                           startup=dict(n_batch=512, n_ubatch=512))
        self.extra = SimpleNamespace(receipt=receipt, drain=Mock(),
                                     verify=Mock(return_value=(None, None, {"extra_reranker": self.server})))
        args = [str(binary), "-config", str(self.config)]
        self.campaign = SimpleNamespace(FRONTEND=Mock(pid=20, args=args, poll=Mock(return_value=None)))
        gateway = Mock(pid=20, create_time=Mock(return_value=100.25), cmdline=Mock(return_value=args),
                       ppid=Mock(return_value=os.getpid()))
        gateway.environ.return_value = {scope.POLICY_ENV: scope.POLICY, scope.TIMING_ENV: "1",
                                       "ROUTECACHE_PLANNING_DEFER_RERANK": "1"}
        self.lock = object()
        self.lock_check = self.enterContext(patch.object(scope, "hold_performance_lock"))
        self.process = self.enterContext(patch.object(scope.resident, "process", return_value=gateway))
        self.enterContext(patch.object(scope.psutil, "Process", return_value=gateway))
        self.enterContext(patch.object(scope.owned, "REGISTRY", registry))
        self.enterContext(patch.object(scope, "GATEWAY_SHA", scope.owned.sha(binary)))
        self.enterContext(patch.object(Path, "samefile", return_value=True))
        real_open = Path.open

        def open_proc_map(path, *args, **kwargs):
            return StringIO(self.maps) if path == Path("/proc/30/maps") else real_open(path, *args, **kwargs)

        self.enterContext(patch.object(Path, "open", open_proc_map))
        self.enterContext(patch.object(Path, "read_text", return_value=self.boot + "\n"))
        self.enterContext(patch.object(os, "readlink", return_value=self.namespace))
        self.enterContext(patch.object(os, "O_NOFOLLOW", getattr(os, "O_NOFOLLOW", 0), create=True))
        self.enterContext(patch.object(scope.time, "CLOCK_MONOTONIC", 1, create=True))
        self.enterContext(patch.object(scope.time, "clock_gettime_ns", side_effect=(700, 900), create=True))

    def capture(self, ingress=True):
        return scope.capture_scope(self.campaign, self.extra, self.case, lock=self.lock, ingress_exclusive=ingress)

    def test_captures_owned_clock_window_after_drain(self):
        path = self.case / "scope.json"
        with self.capture():
            self.assertFalse(path.exists())
            self.extra.drain.assert_not_called()
        receipt = json.loads(path.read_bytes())
        self.assertEqual((receipt["gateway_pid"], receipt["server_pid"], receipt["run_token"]), (20, 30, self.token))
        self.assertEqual((receipt["start_mono_ns"], receipt["end_mono_ns"]), (700, 900))
        self.assertEqual(receipt["gateway_config_sha256"], scope.owned.sha(self.config))
        self.assertNotIn("launch_api_enabled", receipt)
        self.assertNotIn("max_bytes", receipt)
        self.assertTrue(receipt["server_idle_at_start"] and receipt["server_idle_at_end"])
        self.assertEqual(self.process.call_args_list, [call(20, 100.25)] * 2)
        self.assertEqual(self.lock_check.call_args_list, [call(self.lock)] * 2)
        self.extra.drain.assert_called_once_with()

    def test_rejects_foreign_endpoint_or_active_queue_before_entering(self):
        original = self.config.read_bytes()
        self.config.write_bytes(original.replace(b"18193", b"18192"))
        with self.assertRaisesRegex(RuntimeError, "does not use the owned"), self.capture():
            self.fail("admitted a different reranker endpoint")
        self.config.write_bytes(original)
        self.server["deferred"] = 1
        with self.assertRaisesRegex(RuntimeError, "is not idle"), self.capture():
            self.fail("admitted a busy GPU1 reranker")
        self.assertFalse((self.case / "scope.json").exists())

    def test_api_mode_needs_an_enabled_trace_header(self):
        environment = self.extra.receipt["work_env"]
        environment["ROUTECACHE_CUPTI_LAUNCH_API"] = "1"
        scope.owned.REGISTRY.write_text(json.dumps(self.extra.receipt))
        trace = Path(environment["ROUTECACHE_CUPTI_FILE"])
        header, clock = [json.loads(line) for line in trace.read_bytes().splitlines()]
        header.update(launch_api_requested=True, launch_api_enabled=False)
        trace.write_bytes((json.dumps(header) + "\n" + json.dumps(clock) + "\n").encode())
        with self.assertRaisesRegex(RuntimeError, "tracer identity"), self.capture():
            self.fail("admitted a failed API opt-in")
        header["launch_api_enabled"] = True
        trace.write_bytes((json.dumps(header) + "\n" + json.dumps(clock) + "\n").encode())
        with self.capture():
            pass
        self.assertIs(json.loads((self.case / "scope.json").read_bytes())["launch_api_enabled"], True)

    def test_cpu_mode_requires_pinned_provider_mapping(self):
        environment = self.extra.receipt["work_env"]
        trace = Path(environment["ROUTECACHE_CUPTI_FILE"])
        provider = trace.parent / scope.owned.CUPTI_LLAMA_PROVIDER
        provider.write_bytes(b"approved provider")
        self.extra.receipt["llama_cpu_provider"] = str(provider)
        environment.update(ROUTECACHE_CUPTI_LAUNCH_API="1", ROUTECACHE_CUPTI_LLAMA_CPU="1",
                           ROUTECACHE_CUPTI_LLAMA_PROVIDER=str(provider), LD_PRELOAD=environment["CUDA_INJECTION64_PATH"])
        scope.owned.REGISTRY.write_text(json.dumps(self.extra.receipt))
        header, clock = [json.loads(line) for line in trace.read_bytes().splitlines()]
        header.update(launch_api_requested=True, launch_api_enabled=True, llama_cpu_requested=True, llama_cpu_enabled=True)
        trace.write_bytes((json.dumps(header) + "\n" + json.dumps(clock) + "\n").encode())
        with patch.object(scope.owned, "CUPTI_LLAMA_PROVIDER_SHA", scope.owned.sha(provider)):
            with self.assertRaisesRegex(RuntimeError, "expected libllama provider"), self.capture():
                self.fail("admitted a missing provider mapping")
            self.maps += f"0000-ffff r-xp 00000000 00:01 1 {provider}\n"
            with self.capture():
                pass
        self.assertIs(json.loads((self.case / "scope.json").read_bytes())["llama_cpu_enabled"], True)

    def test_expanded_limit_needs_path_reserve_and_start_header_witnesses(self):
        environment = self.extra.receipt["work_env"]
        trace = Path(environment["ROUTECACHE_CUPTI_FILE"])
        limit = scope.owned.CUPTI_EXPANDED_MAX_BYTES
        environment["ROUTECACHE_CUPTI_MAX_BYTES"] = str(limit)
        capacity = dict(trace=str(trace), max_bytes=limit, output_reserve_bytes=scope.OUTPUT_RESERVE_BYTES,
                        output_free_bytes=scope.OUTPUT_RESERVE_BYTES + limit - 1)
        self.extra.receipt["cupti_output_capacity"] = capacity
        scope.owned.REGISTRY.write_text(json.dumps(self.extra.receipt))
        with self.assertRaisesRegex(RuntimeError, "output reserve witness"), self.capture():
            self.fail("admitted a trace which could consume the reserve")
        capacity["output_free_bytes"] += 1
        scope.owned.REGISTRY.write_text(json.dumps(self.extra.receipt))
        with self.assertRaisesRegex(RuntimeError, "header limit"), self.capture():
            self.fail("admitted an unbound header")
        header, clock = [json.loads(line) for line in trace.read_bytes().splitlines()]
        header["max_bytes"] = limit
        trace.write_bytes((json.dumps(header) + "\n" + json.dumps(clock) + "\n").encode())
        with self.capture():
            pass
        self.assertEqual(json.loads((self.case / "scope.json").read_bytes())["max_bytes"], limit)

    def test_requires_attestation_and_unchanged_gateway_marker(self):
        with self.assertRaisesRegex(RuntimeError, "confirm exclusive"), self.capture(ingress=False):
            self.fail("admitted a window without exclusive ingress")
        with self.assertRaisesRegex(RuntimeError, "changed identity"), self.capture():
            self.log.write_bytes(self.log.read_bytes().replace(b"100.25", b"100.50"))
        self.assertFalse((self.case / "scope.json").exists())

    def test_rejects_unmapped_profiler_and_noninteger_cupti_version(self):
        mapped = self.maps
        self.maps = mapped.replace("r-xp", "r--p")
        with self.assertRaisesRegex(RuntimeError, "does not map"), self.capture():
            self.fail("admitted an unmapped profiler library")
        self.maps = mapped
        trace = Path(self.extra.receipt["work_env"]["ROUTECACHE_CUPTI_FILE"])
        trace.write_bytes(trace.read_bytes().replace(b'"cupti_version": 26', b'"cupti_version": 26.0'))
        with self.assertRaisesRegex(RuntimeError, "tracer identity"), self.capture():
            self.fail("admitted an invalid CUPTI header version")
        self.assertFalse((self.case / "scope.json").exists())


if __name__ == "__main__":
    unittest.main()
