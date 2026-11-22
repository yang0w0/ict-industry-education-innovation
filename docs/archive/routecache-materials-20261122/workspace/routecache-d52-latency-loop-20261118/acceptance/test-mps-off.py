import json
from pathlib import Path
import tempfile
import unittest

from mps_off import evaluate
from mps_off_archive import aggregate_resources, collect_archive


HERE = Path(__file__).resolve().parent
UUIDS = ("GPU-99f61334-20f8-98ba-9d34-0652775d31df", "GPU-7b195135-ddad-2206-ed75-0d99e677e086")


class ArchiveTests(unittest.TestCase):
    def test_nvml_samples_preserve_mps_and_missing_coverage(self):
        gpus = [dict(index=str(i), uuid=uuid) for i, uuid in enumerate(UUIDS)]
        direct = f"22, VLLM::EngineCore, {UUIDS[0]}, 100"
        controller = f"33, /bin/nvidia-cuda-mps-server, {UUIDS[1]}, 100"
        rows = [dict(unix=t, gpus=gpus, gpu_processes_csv=csv, processes=[dict(pid=21, create_time=100)])
                for t, csv in ((4, controller), (11, direct), (12, controller), (14, ""))]
        data = "\n".join(map(json.dumps, rows)).encode()
        result = aggregate_resources(data, 10, 15, {"vllm-19011": 21})
        self.assertEqual(result["samples"], 3)
        self.assertEqual(result["valid_nvml"], 2)
        self.assertEqual(result["uuid_orders"], [UUIDS])
        self.assertEqual(result["mps_context_samples"], 1)
        self.assertEqual(result["max_observation_gap_seconds"], 3)
        self.assertEqual(result["service_process_births"], [(21, 100)])

    def test_refuses_unreleased_job(self):
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            root = Path(folder).resolve()
            (root / "status.json").write_text('{"stage":"WINDOW"}')
            (root / "cleanup.json").write_text('{"lock_released":false}')
            with self.assertRaisesRegex(ValueError, "released"):
                collect_archive(root)

    def test_real_off_local_receipts_do_not_invent_remote_proof(self):
        root = HERE.parent / "results" / "ctl-20261118-a"
        if not (root / "cleanup.json").is_file():
            self.skipTest("historical control archive is absent")
        result = evaluate(root)
        self.assertEqual(result["status"], "缺证据")
        self.assertFalse(result["formal_acceptance"])
        self.assertEqual(result["clean_tiers"], ["C32", "C64"])
        self.assertEqual(result["on_must_match"]["physical_uuids"], list(UUIDS))
        self.assertEqual(result["evidence_items"]["four_engine_identity"]["status"], "PASS")
        self.assertEqual(result["evidence_items"]["canonical_runtime"]["status"], "缺证据")
        for tier in ("C128", "C256"):
            self.assertEqual(result["tiers"][tier]["arms"]["D"]["failure_counts"]["transport_requests"], 1)


if __name__ == "__main__":
    unittest.main()
