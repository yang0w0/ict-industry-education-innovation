import base64
import json
from pathlib import Path
import secrets
import tempfile
import unittest

from export_safe import encoded, export, safe_request, safe_seeds, sha


class ExportTest(unittest.TestCase):
    def test_export_is_allowlisted_and_bound_to_original(self):
        private = secrets.token_hex(16)
        expected = 87320951
        row = dict(request_id=private, client_request_id=private, kind="semantic", cache_status="MISS",
                   measurement_errors=[private], error=private, prompt=private, headers={"Authorization":private},
                   sse="data: "+private, answer=private)
        seed = dict(intent_id=private, answer=json.dumps(dict(result=expected, reason=private)),
                    expected=expected, status=200, done=True, oracle_ok=True, finish_reasons=["stop"])
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/"C32-synthetic-r1-G"
            folder.mkdir()
            (folder/"analysis.json").write_text("{}")
            (folder/"requests-audited.jsonl").write_bytes(encoded(row)+b"\n")
            (folder/"cache-seeds.json").write_bytes(encoded([seed]))
            result=export(folder,sha(b"synthetic exporter"))
            self.assertEqual(set(result["files"]),{"requests-audited.safe.jsonl","cache-seeds.safe.json"})
            for name,blob in result["files"].items():
                safe=base64.b64decode(blob,validate=True)
                for forbidden in (private.encode(),str(expected).encode(),b"data: ",b'"prompt":',b'"answer":',b'"expected":'):
                    self.assertNotIn(forbidden,safe)
                audit=result["proof"]["files"][name]
                self.assertEqual(audit["source_sha256"],sha((folder/audit["source"]).read_bytes()))
                self.assertEqual(audit["output_sha256"],sha(safe))
                self.assertEqual(audit["rows"],1)
            self.assertTrue(json.loads(base64.b64decode(result["files"]["cache-seeds.safe.json"]))[0]["gate_passed"])
            safe=json.loads(base64.b64decode(result["files"]["requests-audited.safe.jsonl"]))
            self.assertEqual(safe["error"],"redacted_error")
            self.assertEqual(safe["measurement_errors"],["redacted_measurement_error"])
            self.assertEqual(safe["request_id"],sha(private.encode()))

    def test_failure_evidence_is_preserved(self):
        row=dict(intent_id="one",answer='{"result":7,"reason":"ok"}',expected=7,status=200,
                 done=True,oracle_ok=True,finish_reasons=["stop"])
        for change in (dict(answer='{"result":8,"reason":"ok"}'),dict(answer='{"result":7,"reason":"  "}'),
                       dict(answer='{"result":8,"result":7,"reason":"ok"}'),dict(answer='{"result":7.0,"reason":"ok"}'),
                       dict(finish_reasons=["length"]),dict(done=False),dict(oracle_ok=False),dict(status=429)):
            with self.subTest(change=change):
                self.assertFalse(safe_seeds([{**row,**change}])[0]["gate_passed"])
        self.assertFalse(any(x["gate_passed"] for x in safe_seeds([row,row])))
        with self.assertRaises(ValueError):
            safe_request(dict(cache_status="private-text",measurement_errors=[]))


if __name__=="__main__":
    unittest.main()
