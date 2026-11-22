import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import reranker_position_cli as cli


class PlacementCLI(unittest.TestCase):
    def test_frozen_b216_plan(self):
        overlay, engines = cli.frozen_reference(cli.PROJECT / "results" / cli.REFERENCE)
        plan = cli.plan_for("rerank-test", overlay, engines)
        self.assertEqual((plan["levels"], plan["repeats"], plan["seconds"], plan["candidate_sha"]),
                         ([64], 2, 60, cli.B216))
        self.assertEqual(plan["reranker_position_port"], 18193)
        for argv in engines.values():
            self.assertEqual(argv[argv.index("--gpu-memory-utilization") + 1], "0.45")
            self.assertEqual(json.loads(argv[argv.index("--speculative-config") + 1])["num_speculative_tokens"], 3)

    def test_stage_checks_every_file_and_rejects_reuse(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "code"
            source.mkdir()
            state, binary = base / "state.py", base / "gateway-sealed"
            state.write_bytes(b"# fixture state\n")
            binary.write_bytes(b"fixture gateway")
            for name in cli.MODULES:
                (source / name).write_bytes(b"# fixture script\n")
            staged = base / "latency-loop-fixture"
            engines = {str(port): [str(port)] for port in cli.PORTS}
            with patch.multiple(cli, HERE=source, STATE=state, BINARY=binary, B216=cli.sha(binary)):
                with patch.object(cli, "frozen_reference", return_value=({"cache": {}}, engines)):
                    self.assertEqual(cli.stage(staged), cli.verify_bundle(staged))
                    with self.assertRaisesRegex(ValueError, "new staging directory"):
                        cli.stage(staged)
                (staged / "campaign.py").write_bytes(b"old prepared campaign")
                with self.assertRaisesRegex(ValueError, "fresh job directory"):
                    cli.verify_bundle(staged)
                (staged / "campaign.py").unlink()
                (staged / "reranker_position_evidence.py").write_bytes(b"modified")
                with self.assertRaisesRegex(ValueError, "Staged file differs"):
                    cli.verify_bundle(staged)

    def test_resident_source_requires_receipt_and_matching_args(self):
        with TemporaryDirectory() as tmp:
            disk = Path(tmp).resolve()
            source = disk / "resident"
            source.mkdir()
            overlay = {"cache": {}}
            engines = {str(port): [str(port)] for port in cli.PORTS}
            plan = cli.plan_for("fixture", overlay, engines)
            cli.write(source / "spec.json", dict(candidate_sha=cli.B216, seed_protocol="historical", overlay=overlay))
            runtime = source / "runtime.json"
            services = [dict(port=p, args=engines[str(p)], env={"VLLM_HTTP_TIMEOUT_KEEP_ALIVE": "120"})
                        for p in cli.PORTS]
            runtime.write_bytes(json.dumps(dict(services=services)).encode())
            receipt = disk / "services.json"

            def seal():
                receipt.write_text(json.dumps(dict(source_job=str(source), retained_service_config_sha256=cli.sha(runtime))))

            seal()
            cli.verify_resident_source(plan, disk / "latency-loop-fixture", receipt, disk)
            services[0]["env"]["VLLM_HTTP_TIMEOUT_KEEP_ALIVE"] = "30"
            runtime.write_bytes(json.dumps(dict(services=services)).encode())
            with self.assertRaisesRegex(ValueError, "runtime differs"):
                cli.verify_resident_source(plan, disk / "latency-loop-fixture", receipt, disk)
            seal()
            with self.assertRaisesRegex(ValueError, "keep-alive differ"):
                cli.verify_resident_source(plan, disk / "latency-loop-fixture", receipt, disk)


if __name__ == "__main__":
    unittest.main()
