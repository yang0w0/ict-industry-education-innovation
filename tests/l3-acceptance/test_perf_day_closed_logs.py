"""Window55 pure filesystem/identity cases; no HTTP or service processes."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock
import copy

import perf_day_stack as K
import perf_day_sources as S
import storage_diagnostic as D


class ClosedGatewayLogTests(unittest.TestCase):
    fixture_budget_lock = threading.RLock()
    fixtures = []

    def setUp(self):
        self.fixture_budget_lock.acquire()
        self.addCleanup(self.fixture_budget_lock.release)
        self.parent = Path(os.environ["PERF_DAY_LOG_TEST_ROOT"])
        identity = mock.patch.object(D, "popen_creation_time", side_effect=lambda proc: (proc.creation, None))
        identity.start(); self.addCleanup(identity.stop)
        resource = mock.patch.object(D, "resource_observation", return_value=dict(processes=[dict(creation_filetime=333)]))
        resource.start(); self.addCleanup(resource.stop)

    def stack(self):
        root = Path(tempfile.mkdtemp(prefix="closed-log-", dir=self.parent))
        out = root / "out"; out.mkdir()
        runtime = out / "runtime"; logs = runtime / "logs"; logs.mkdir(parents=True)
        owner = dict(run_id="synthetic-log-window55", group="closed-log", budget_root=str(root), runtime=str(runtime))
        (runtime / D.MARKER).write_text(json.dumps(owner), encoding="utf-8")
        procs = []
        rows = {}
        proofs = {}
        for n, label in enumerate(("gateway-helper", "gateway-business")):
            proc = SimpleNamespace(pid=1001 + n, creation=111 + n, code=0)
            proc.poll = lambda proc=proc: proc.code
            procs.append((label, proc))
            rows[id(proc)] = dict(label=label, pid=proc.pid, creation_filetime=proc.creation, identity_error=None)
            proofs[id(proc)] = dict(valid=True)
            (logs / (label + ".log")).write_bytes(b'non-json\r\n\n{"msg":"request","semantic_trace":["all metadata preserved"]}\n' * (n + 1))
        state = dict(first=None, samples=[], estimates=[])
        def check():
            if state["first"] is not None:
                raise RuntimeError("synthetic permanent stop")
        def fail(reason, detail=None):
            if state["first"] is None: state["first"] = dict(reason=reason, detail=detail)
        def safe():
            if any(proc.poll() is None for _, proc in procs):
                raise RuntimeError("original instance still alive")
        def sample(stage, full=False):
            size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
            state["samples"].append(dict(stage=stage, size=size, full=full))
        def action(stage, delta, callback, *, full):
            state["estimates"].append(dict(stage=stage, delta=delta, full=full))
            check(); value = callback(); check(); return value
        diag = SimpleNamespace(root=root, out=out, owner=owner, process_instances=rows,
            check=check, fail=fail, assert_cleanup_safe=safe, sample=sample, action=action,
            lock=self.fixture_budget_lock)
        stack = K.NativeStack.__new__(K.NativeStack)
        stack.diag = diag; stack.runtime = runtime; stack.out = out; stack.close_errors = []
        stack.group = SimpleNamespace(_procs=procs, log_path=lambda label: logs / (label + ".log"))
        stack.gateway_shutdown_receipts = proofs; stack.gateway_log_gzip = None
        self.fixtures.append(dict(root=str(root), synthetic_processes=True, actual_http_count=0))
        return stack, state

    def test_two_closed_logs_roundtrip_hashes_cap_and_overlap(self):
        stack, state = self.stack()
        original = {label: stack.group.log_path(label).read_bytes() for label, _ in stack.group._procs}
        stack._gzip_closed_gateway_logs()
        report = stack.gateway_log_gzip
        self.assertEqual(report["state"], "complete")
        self.assertTrue(report["closed"])
        self.assertEqual(report["parent_actor"], dict(pid=os.getpid(), creation_filetime=333))
        self.assertEqual(report["encoded_bytes"], sum(row["gzip_bytes"] for row in report["files"]))
        self.assertLessEqual(report["encoded_bytes"], 25165824)
        self.assertEqual(state["estimates"][0]["delta"], 25165824)
        self.assertTrue(any(row["stage"] == "closed_gateway_log_gzip_overlap" and row["full"] for row in state["samples"]))
        for row in report["files"]:
            encoded = Path(row["gzip_path"]).read_bytes()
            decoded = gzip.decompress(encoded)
            self.assertEqual(decoded, original[row["label"]])
            self.assertEqual(hashlib.sha256(encoded).hexdigest(), row["gzip_sha256"])
            self.assertEqual(hashlib.sha256(decoded).hexdigest(), row["raw_sha256"])
            self.assertEqual(encoded[4:8], b"\0\0\0\0")
            self.assertFalse(encoded[3] & 8)
            self.assertTrue(row["raw_removed"])
            self.assertFalse(Path(row["raw_path"]).exists())

    def test_actual_open_parent_writer_refuses_delete_and_keeps_plain(self):
        stack, state = self.stack()
        path = stack.group.log_path("gateway-helper")
        with path.open("ab", buffering=0), self.assertRaises(Exception):
            stack._gzip_closed_gateway_logs()
        self.assertIsNotNone(state["first"])
        self.assertTrue(all(stack.group.log_path(label).exists() for label, _ in stack.group._procs))

    def test_aggregate_encoded_cap_keeps_plain_and_partial_gzip(self):
        stack, state = self.stack()
        stack.group.log_path("gateway-helper").write_bytes(bytes(range(256)) * 8)
        with mock.patch.object(K, "CLOSED_LOG_GZIP_CAP", 128), self.assertRaises(Exception):
            stack._gzip_closed_gateway_logs()
        self.assertTrue(all(stack.group.log_path(label).exists() for label, _ in stack.group._procs))
        partial = stack.group.log_path("gateway-helper").with_suffix(".log.gz")
        self.assertTrue(partial.exists())
        self.assertLessEqual(partial.stat().st_size, 128)
        self.assertIsNotNone(state["first"])

    def test_real_crc_corruption_fails_and_retains_both_representations(self):
        stack, state = self.stack()
        real = K._HashedLogReader
        def corrupt(stream, diag):
            with Path(stream.name).open("r+b") as encoded:
                encoded.seek(-8, os.SEEK_END)
                value = encoded.read(1)
                encoded.seek(-1, os.SEEK_CUR)
                encoded.write(bytes([value[0] ^ 1]))
            return real(stream, diag)
        with mock.patch.object(K, "_HashedLogReader", side_effect=corrupt), self.assertRaises(Exception):
            stack._gzip_closed_gateway_logs()
        self.assertTrue(stack.group.log_path("gateway-helper").exists())
        self.assertTrue(stack.group.log_path("gateway-helper").with_suffix(".log.gz").exists())
        self.assertIsNotNone(state["first"])

    def test_owner_original_exit_ack_and_identity_fail_closed(self):
        for mode in ("owner", "nonzero", "alive", "identity", "ack"):
            stack, state = self.stack()
            proc = stack.group._procs[0][1]
            if mode == "owner": (stack.runtime / D.MARKER).write_text("{}", encoding="utf-8")
            if mode == "nonzero": proc.code = 1
            if mode == "alive": proc.code = None
            if mode == "identity": proc.creation += 10
            if mode == "ack": stack.gateway_shutdown_receipts[id(proc)]["valid"] = False
            with self.subTest(mode=mode), self.assertRaises(Exception): stack._gzip_closed_gateway_logs()
            self.assertTrue(all(stack.group.log_path(label).exists() for label, _ in stack.group._procs))
            self.assertIsNotNone(state["first"])

    def test_hardlink_is_refused_without_modifying_either_name(self):
        stack, state = self.stack()
        source = stack.group.log_path("gateway-helper"); alias = stack.out / "owned-link"
        os.link(source, alias)
        try:
            with self.assertRaises(Exception): stack._gzip_closed_gateway_logs()
            self.assertTrue(source.exists()); self.assertTrue(alias.exists())
        finally:
            alias.unlink()
        self.assertIsNotNone(state["first"])

    def test_delete_failure_keeps_verified_gzip_and_plain(self):
        stack, state = self.stack()
        original = Path.unlink
        def deny(path, *args, **kwargs):
            if path == stack.group.log_path("gateway-helper"): raise PermissionError("synthetic delete failure")
            return original(path, *args, **kwargs)
        with mock.patch.object(Path, "unlink", new=deny), self.assertRaises(Exception): stack._gzip_closed_gateway_logs()
        self.assertTrue(all(stack.group.log_path(label).exists() for label, _ in stack.group._procs))
        self.assertTrue(all(stack.group.log_path(label).with_suffix(".log.gz").exists() for label, _ in stack.group._procs))
        self.assertIsNotNone(state["first"])

    def test_abort_before_duplicate_delete_preserves_first_cause(self):
        stack, state = self.stack()
        original = stack.diag.sample
        def abort(stage, full=False):
            original(stage, full=full)
            stack.diag.fail("synthetic_original_abort", {})
        stack.diag.sample = abort
        with self.assertRaises(Exception): stack._gzip_closed_gateway_logs()
        self.assertEqual(state["first"]["reason"], "synthetic_original_abort")
        self.assertTrue(all(stack.group.log_path(label).exists() for label, _ in stack.group._procs))

    def test_source_audit_reads_all_decoded_bytes_and_rejects_wrong_proof(self):
        stack, state = self.stack()
        stack._gzip_closed_gateway_logs()
        row = next(row for row in stack.gateway_log_gzip["files"] if row["label"] == "gateway-business")
        receipt = dict(gateway_access_logs={"gateway-business": row["gzip_path"]}, gateway_log_gzip=stack.gateway_log_gzip)
        bounds = dict(max_requests=1, max_origins=1, max_sources=1, max_versions=1, max_events=1,
            max_pending=1, max_body_bytes=8388608, max_artifact_bytes=16777216, max_output_units=512)
        plan = dict(source_limits=bounds, audit_timeout_seconds=5, phases=[], arm="G", collection="owned", gzip_closed_gateway_logs=True)
        out = stack.out / "source-audit-success"; out.mkdir()
        result = S.audit_face(plan, out, stack_receipt=receipt)
        self.assertTrue(result["evidence_valid"])
        self.assertEqual(result["consumed_uncompressed_bytes"], row["raw_bytes"])
        for mode in ("flag", "hash", "missing"):
            changed = copy.deepcopy(receipt); selected = dict(plan)
            if mode == "flag": selected["gzip_closed_gateway_logs"] = False
            if mode == "hash":
                for item in changed["gateway_log_gzip"]["files"]: item["raw_sha256"] = "0" * 64
            if mode == "missing": changed["gateway_log_gzip"]["files"] = []
            folder = stack.out / ("source-audit-fail-" + mode); folder.mkdir()
            with self.subTest(mode=mode), self.assertRaises(S.SourceError):
                S.audit_face(selected, folder, stack_receipt=changed)


if __name__ == "__main__":
    unittest.main()
