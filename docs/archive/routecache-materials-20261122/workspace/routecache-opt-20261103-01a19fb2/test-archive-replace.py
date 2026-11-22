"""Only temporary, owned fixtures; no historical original is read or removed."""
import contextlib
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

import archive_replace as target
from storage_inventory import inventory

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "archive-fixtures"


class Fixture:
    def __init__(self, count=20):
        FIXTURES.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="replace-fixture-", dir=FIXTURES)
        self.base = Path(self.temp.name).resolve()
        assert FIXTURES.resolve() in self.base.parents
        self.work = self.base / "owned"
        self.work.mkdir()
        self.archives = self.work / "evidence-archives"
        self.archives.mkdir()
        self.sources = []
        entries = []
        for index in range(20):
            source = self.base / "history" / str(index) / "profile_export_raw.jsonl"
            source.parent.mkdir(parents=True)
            body = ("public-fixture-" + str(index)).encode() * 7
            source.write_bytes(body)
            self.sources.append(source)
            archive = self.archives / (str(index) + ".gz")
            packed = gzip.compress(body, compresslevel=1, mtime=0)
            archive.write_bytes(packed)
            entries.append({"source": str(source), "archive": str(archive),
                            "source_sha256": hashlib.sha256(body).hexdigest(),
                            "archive_sha256": hashlib.sha256(packed).hexdigest(),
                            "source_bytes": len(body), "archive_bytes": len(packed),
                            "source_stat_before": target.stat_identity(source),
                            "restore_command": "fixture-only exclusive restore"})
        self.neighbor = self.base / "history" / "historical-load-ledger.jsonl"
        self.neighbor.write_text("immutable-fixture-ledger\n", encoding="utf-8")
        plan = self.work / "archive-preparation.json"
        plan.write_text(json.dumps({"archives": entries}), encoding="utf-8")
        self.auth = self.work / "archive-authorization.json"
        self.authorization = {"schema": "routecache_archive_authorization_v1",
                              "status": "explicit_user_granted", "ownership_transferred": True,
                              "user_quote": "FIXTURE authorization; only temporary files",
                              "chat_id": "fixture-only", "archive_preparation_sha256": target.sha(plan),
                              "entries": [{k:v for k,v in entry.items() if k not in ["source_stat_before", "restore_command"]}
                                          for entry in entries[:count]]}
        self.review = {"authorization_sha256": None,
                       "files": [{"source": str(p), "window_closed": True, "native_closed": True,
                                  "ownership_transferred": True, "original_native_instance_alive": False}
                                 for p in self.sources]}
        self.write_authorization()

    def write_authorization(self):
        self.auth.write_text(json.dumps(self.authorization), encoding="utf-8")
        self.review["authorization_sha256"] = target.sha(self.auth)
        self.write_review()

    def write_review(self):
        (self.work / "archive-ownership-review.json").write_text(json.dumps(self.review), encoding="utf-8")

    def run(self, guard=lambda: None):
        with contextlib.redirect_stdout(io.StringIO()):
            return target.execute(self.work, self.auth, guard)

    def unchanged_originals(self):
        return all(p.exists() for p in self.sources)

    def close(self):
        assert FIXTURES.resolve() in self.base.parents
        self.temp.cleanup()


@unittest.skipUnless(os.name == "nt", "Windows exclusive sharing required")
class ReplacementTests(unittest.TestCase):
    def fixture(self, count=20):
        fixture = Fixture(count)
        self.addCleanup(fixture.close)
        return fixture

    def test_missing_authorization_refuses(self):
        f = self.fixture()
        f.auth.unlink()
        with self.assertRaises(FileNotFoundError):
            f.run()
        self.assertTrue(f.unchanged_originals())

    def test_not_exactly14_or20_refuses(self):
        f = self.fixture()
        f.authorization["entries"].pop()
        f.write_authorization()
        with self.assertRaisesRegex(RuntimeError, "exactly14 or20"):
            f.run()
        self.assertTrue(f.unchanged_originals())

    def test_path_outside_frozen_plan_refuses(self):
        f = self.fixture()
        extra = f.base / "history" / "extra" / "profile_export_raw.jsonl"
        extra.parent.mkdir()
        extra.write_bytes(b"outside whitelist")
        f.authorization["entries"][0]["source"] = str(extra)
        f.write_authorization()
        with self.assertRaisesRegex(RuntimeError, "absent"):
            f.run()
        self.assertTrue(extra.exists() and f.unchanged_originals())

    def test_changed_source_refuses_before_any_removal(self):
        f = self.fixture()
        f.sources[-1].write_bytes(b"changed")
        with self.assertRaisesRegex(RuntimeError, "stat"):
            f.run()
        self.assertTrue(f.unchanged_originals())

    def test_last_corrupt_archive_refuses_entire_preflight(self):
        f = self.fixture()
        archive = Path(f.authorization["entries"][-1]["archive"])
        with archive.open("ab") as stream:
            stream.write(b"corrupt")
        with self.assertRaisesRegex(RuntimeError, "Archive SHA"):
            f.run()
        self.assertTrue(f.unchanged_originals())

    def test_unknown_owner_refuses(self):
        f = self.fixture()
        f.review["files"][0]["ownership_transferred"] = False
        f.write_review()
        with self.assertRaisesRegex(RuntimeError, "unknown source owner"):
            f.run()
        self.assertTrue(f.unchanged_originals())

    def test_live_original_process_refuses(self):
        f = self.fixture()
        f.review["files"][0]["original_native_instance_alive"] = True
        f.write_review()
        with self.assertRaisesRegex(RuntimeError, "remains alive"):
            f.run()
        self.assertTrue(f.unchanged_originals())

    def test_active_file_writer_refuses_exclusive_handle(self):
        f = self.fixture()
        with f.sources[0].open("ab"):
            with self.assertRaises(OSError):
                f.run()
        self.assertTrue(f.unchanged_originals())

    def test_readonly_inventory_can_observe_exclusive_source(self):
        f = self.fixture()
        with target.LockedFile(f.sources[0], delete=True):
            self.assertEqual(inventory([f.base])["errors"], [])

    def test_new_hardlink_refuses(self):
        f = self.fixture()
        os.link(f.sources[0], f.base / "history" / "source-alias")
        with self.assertRaisesRegex(RuntimeError, "link count"):
            f.run()
        self.assertTrue(f.unchanged_originals())

    def test_resource_guard_refuses_before_removal(self):
        f = self.fixture()
        def denied():
            raise RuntimeError("fixture resource floor")
        with self.assertRaisesRegex(RuntimeError, "resource floor"):
            f.run(denied)
        self.assertTrue(f.unchanged_originals())

    def test_exact20_single_file_replacements_preserve_neighbor(self):
        f = self.fixture()
        state = f.run()
        self.assertEqual(state["state"], "complete_exact_authorized_replacement")
        self.assertEqual(len(state["removed"]), 20)
        self.assertTrue(all(not p.exists() for p in f.sources))
        self.assertEqual(f.neighbor.read_text(encoding="utf-8"), "immutable-fixture-ledger\n")
        self.assertTrue((f.work / "archive-replacement-map.json").is_file())
        for entry in f.authorization["entries"]:
            body = gzip.decompress(Path(entry["archive"]).read_bytes())
            self.assertEqual(hashlib.sha256(body).hexdigest(), entry["source_sha256"])

    def test_exact14_leaves_other6_sources_intact(self):
        f = self.fixture(14)
        self.assertEqual(len(f.run()["removed"]), 14)
        self.assertTrue(all(not p.exists() for p in f.sources[:14]))
        self.assertTrue(all(p.exists() for p in f.sources[14:]))


if __name__ == "__main__":
    unittest.main()
