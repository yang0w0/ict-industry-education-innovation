import json
import unittest

from real_model_aiperf_ledger import profile_rows, stream_observation


def chunk(value, ns):
    return {"perf_ns": ns, "packets": [{"value": value if isinstance(value, str) else json.dumps(value)}]}


class NativeLedgerTests(unittest.TestCase):
    def test_creates_native_token_measurement(self):
        raw = {"start_perf_ns": 1_000_000, "responses": [
            chunk({"choices": [{"delta": {"content": "4"}, "token_ids": [14]}]}, 11_000_000),
            chunk({"choices": [{"delta": {"content": "2"}, "finish_reason": "stop"}]}, 17_000_000),
            chunk({"choices": [], "usage": {"completion_tokens": 3}}, 18_000_000),
            chunk("[DONE]", 19_000_000),
        ]}
        self.assertEqual(stream_observation(raw), ("42", 3, 10.0, 3.0))

    def test_rejects_http_200_streams_with_misleading_done_or_text(self):
        text = chunk({"choices": [{"delta": {"content": "42"}}]}, 11_000_000)
        stop = chunk({"choices": [{"delta": {}, "finish_reason": "stop"}]}, 12_000_000)
        length = chunk({"choices": [{"finish_reason": "length"}]}, 12_000_000)
        done = chunk("[DONE]", 13_000_000)
        for members in ([done], [stop, done], [text, stop], [text, length, done],
                        [text, stop, chunk("{malformed", 12_500_000), done],
                        [text, stop, done, done], [stop, text, done],
                        [text, chunk({"error": {"message": "timed out"}}, 12_500_000), done]):
            with self.subTest(members=members):
                self.assertIsNone(stream_observation({"status": 200, "start_perf_ns": 1, "responses": members}))

    def test_refuses_ambiguous_aiperf_identity(self):
        row = json.dumps({"metadata": {"benchmark_phase": "profiling", "x_request_id": "same"}})
        with self.assertRaisesRegex(ValueError, "duplicate native request ID"):
            list(profile_rows([row, row]))


if __name__ == "__main__":
    unittest.main()
