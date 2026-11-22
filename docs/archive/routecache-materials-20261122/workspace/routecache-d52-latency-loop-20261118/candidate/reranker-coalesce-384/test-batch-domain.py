from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from batch_domain import audit_log


STARTUP = (
    b"load_tensors: offloaded 13/13 layers to GPU\n"
    b"llama_context: n_ctx         = 8192\n"
    b"llama_context: n_ctx_seq     = 512\n"
    b"llama_context: n_batch       = 512\n"
    b"llama_context: n_ubatch      = 512\n"
    + b"".join(f"slot   load_model: id {slot:2d} | task -1 | new slot, n_ctx = 512\n".encode() for slot in range(16))
    + b"main: server is listening on http://127.0.0.1:18193\n"
)
LAUNCH = "slot launch_slot_: id 15 | task 7 | processing task\n"
PROMPT = "slot update_slots: id 15 | task 7 | new prompt, n_ctx_slot = 512, n_keep = 0, task.n_tokens = 500\n"
DONE = "slot update_slots: id 15 | task 7 | prompt done, n_tokens = 500, batch.n_tokens = 500\n"
RELEASE = "slot      release: id 15 | task 7 | stop processing: n_tokens = 500, truncated = 0\n"
HTTP = "srv  log_server_r: request: POST /rerank 127.0.0.1 200\n"


class BatchDomainTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "reranker.log"

    def cut(self, *rows):
        data = STARTUP + "".join(rows).encode()
        self.path.write_bytes(data)
        return audit_log(self.path, len(STARTUP), len(data))

    def test_log_cut_proves_complete_500_token_task_and_excludes_health(self):
        result = self.cut(LAUNCH, PROMPT, "srv  log_server_r: request: GET /metrics 127.0.0.1 200\n", DONE, RELEASE, HTTP)
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["max_task_tokens"], 500)
        self.assertEqual(result["tasks_above_384"], 1)
        self.assertEqual(result["complete_tasks"], 1)
        self.assertEqual(result["rerank_http_rows"], 1)
        self.assertEqual(result["control_http_rows"], {"/metrics": 1})
        self.assertFalse(result["cross_process_request_association"])
        shifted = audit_log(self.path, len(STARTUP) + 1, self.path.stat().st_size)
        self.assertEqual(shifted["issues"], {"unaligned_byte_cut": 1})

    def test_gap_cancel_truncated_release_and_other_api_fail_closed(self):
        result = self.cut(
            LAUNCH, PROMPT.replace("500", "513"), RELEASE.replace("truncated = 0", "truncated = 1"),
            "srv         stop: cancel task, id_task = 7\n",
            "srv  log_server_r: request: POST /embedding 127.0.0.1 200\n",
            HTTP.replace("200", "500"),
        )
        self.assertFalse(result["passed"])
        for reason in ("out_of_domain_prompt", "truncated_release", "incomplete_task_chains",
                       "explicit_task_cancel", "unaccounted_http_traffic", "rerank_http_non_200"):
            self.assertEqual(result["issues"][reason], 1)
        self.assertEqual(result["canceled_task_ids"], [7])


if __name__ == "__main__":
    unittest.main()
