"""Tests for the supplemental audit v2 controller-override resolution."""
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).with_name("extreme_load_audit_v2.py")


def load_module():
    spec = importlib.util.spec_from_file_location("extreme_load_audit_v2", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class AuditV2OverrideTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_module()
        cls.controller = cls.m.controller
        cls.audit = cls.m.audit

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.master = base / "master"
        self.changed = ("tests/l3-acceptance/extreme_load.py", "docs/interfaces/tests.md")
        self.added = "tests/l3-acceptance/test_extreme_load_admission.py"
        self.other = "internal/cache/other.py"
        self.old = {}
        for name in self.changed:
            p = self.repo / name
            write(p, "old-" + name)
            self.old[name] = sha(p)
        write(self.repo / self.other, "other")
        self.other_sha = sha(self.repo / self.other)
        for name in self.changed:
            write(self.repo / name, "new-" + name)
        write(self.repo / self.added, "added-test")
        self.new = {name: sha(self.repo / name) for name in self.changed}
        self.added_sha = sha(self.repo / self.added)
        manifest = {"sources": [
            {"path": str((self.repo / name).resolve()), "sha256": self.old[name]} for name in self.changed
        ] + [{"path": str((self.repo / self.other).resolve()), "sha256": self.other_sha}]}
        write(self.master / "source-manifest.json", json.dumps(manifest))
        identity = {
            "schema": "finite_controller_identity_v1",
            "historical_manifest_sha256": sha(self.master / "source-manifest.json"),
            "changes": {name: {"old_sha256": self.old[name], "new_sha256": self.new[name]} for name in self.changed},
            "added": {self.added: self.added_sha},
        }
        write(self.master / "main/controller-identity-v1.json", json.dumps(identity))
        self.manifest = manifest
        self.old_repo = self.controller.REPO
        self.old_changed = self.controller.CONTROLLER_CHANGED
        self.old_added = self.controller.CONTROLLER_ADDED
        self.controller.REPO = self.repo
        self.controller.CONTROLLER_CHANGED = self.changed
        self.controller.CONTROLLER_ADDED = (self.added,)

    def tearDown(self):
        self.controller.REPO = self.old_repo
        self.controller.CONTROLLER_CHANGED = self.old_changed
        self.controller.CONTROLLER_ADDED = self.old_added
        self.tmp.cleanup()

    def test_approved_override_is_recognized_and_unrelated_files_still_hashed(self):
        identity, overrides = self.m.controller_identity_overrides(self.master)
        self.assertTrue(identity and overrides)
        drift = self.m.source_identity_drift(self.manifest, overrides)
        self.assertEqual(drift, [])

    def test_unapproved_file_change_is_rejected(self):
        write(self.repo / self.other, "changed-unapproved")
        _, overrides = self.m.controller_identity_overrides(self.master)
        drift = self.m.source_identity_drift(self.manifest, overrides)
        self.assertEqual(drift, [str((self.repo / self.other).resolve())])

    def test_declaration_set_mismatch_rejected(self):
        identity = json.loads((self.master / "main/controller-identity-v1.json").read_text())
        identity["changes"].pop(self.changed[0])
        write(self.master / "main/controller-identity-v1.json", json.dumps(identity))
        with self.assertRaises(ValueError):
            self.m.controller_identity_overrides(self.master)

    def test_old_hash_mismatch_rejected(self):
        identity = json.loads((self.master / "main/controller-identity-v1.json").read_text())
        identity["changes"][self.changed[0]]["old_sha256"] = "0" * 64
        write(self.master / "main/controller-identity-v1.json", json.dumps(identity))
        with self.assertRaises(ValueError):
            self.m.controller_identity_overrides(self.master)

    def test_new_hash_mismatch_rejected(self):
        identity = json.loads((self.master / "main/controller-identity-v1.json").read_text())
        identity["changes"][self.changed[0]]["new_sha256"] = "0" * 64
        write(self.master / "main/controller-identity-v1.json", json.dumps(identity))
        with self.assertRaises(ValueError):
            self.m.controller_identity_overrides(self.master)

    def test_added_hash_mismatch_rejected(self):
        identity = json.loads((self.master / "main/controller-identity-v1.json").read_text())
        identity["added"][self.added] = "0" * 64
        write(self.master / "main/controller-identity-v1.json", json.dumps(identity))
        with self.assertRaises(ValueError):
            self.m.controller_identity_overrides(self.master)

    def test_missing_source_ledger_is_not_masked(self):
        out = Path(self.tmp.name) / "batch" / "run"
        out.mkdir(parents=True)
        with self.assertRaises(FileNotFoundError):
            self.audit.audit_source_ledger(out, {"arm": "O"}, {})

    def test_runtime_gate_failure_is_not_masked(self):
        runtime = {"source_hashes_stable": True, "asset_hashes_stable": True,
                   "all_original_instances_exited": True, "unforced": True, "resources_valid": False}
        self.assertEqual(self.m.runtime_gate_failures(runtime), ["resources_valid"])


if __name__ == "__main__":
    unittest.main()
