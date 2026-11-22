"""Offline synthetic-clock checks for the composed analyzer."""
from io import StringIO
import json
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

from low_decode_pressure import build_source


NODES = ("a", "b", "c", "d")
CARDS = ("card-a", "card-a", "card-b", "card-b")
PORTS = (19011, 19012, 19013, 19014)
READY = {
    "groups": dict(zip(NODES, CARDS)),
    "engines": [{"port": port, "uuid": card, "ordinal": str(i // 2)}
                for i, (port, card) in enumerate(zip(PORTS, CARDS))],
}
PEERS = {"a": "b", "b": "a", "c": "d", "d": "c"}


class SyntheticClocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scope = {}
        source = build_source(READY).decode()
        compile(source, "synthetic-remote", "exec")
        with patch.dict(sys.modules, {"analyze": ModuleType("analyze")}), patch.object(sys, "path", sys.path[:]):
            exec(source.split("\nREADY = ")[0], cls.scope)

    def test_half_open_intervals_and_zero(self):
        timeline, exposure = (self.scope[name] for name in ("timeline", "exposure"))
        index = timeline([(0, 10), (5, 15), (10, 14), (14, 14), (15, 20), (20, 21)])
        self.assertEqual(exposure(index, 10, 20), (14, 2))
        self.assertEqual(exposure(index, 10, 15), (9, 1))
        self.assertEqual(exposure(index, 14, 15), (1, 0))
        self.assertEqual(exposure(index, 21, 30), (0, 0))

    def test_self_is_subtracted_once_and_other_card_excluded(self):
        timeline, pressure = (self.scope[name] for name in ("timeline", "pressure"))
        indices = {
            "a": timeline([(0, 10), (10, 15), (10, 15)]),
            "b": timeline([(7, 13), (20, 25)]),
            "c": timeline([(10, 20), (10, 20)]),
            "d": timeline([]),
        }
        self.assertEqual(pressure(indices, ("a", 0, 10), 10, 20, PEERS),
                         {"self": (0, 0), "same_node_other": (1, 2), "sibling_node": (.3, 0)})
        self.assertEqual(pressure(indices, ("a", 10, 15), 10, 20, PEERS)["same_node_other"], (.5, 1))

    def test_gateway_uses_matched_final_dispatch_clock(self):
        event = {"msg": "request", "request_id": "matched", "backend_id": "a", "handler_enter_unix_ns": 100,
                 "upstream_attempt_dispatch_elapsed_ns": 25, "gateway_dispatch_started_elapsed_ms": 999,
                 "retries": 1}
        stream = StringIO("non-json\n" + json.dumps(event | {"request_id": "unmatched"}) + "\n" + json.dumps(event))
        dispatches = self.scope["gateway_dispatches"](SimpleNamespace(open=lambda **_: stream), {"matched"})
        self.assertEqual(dispatches, {"matched": ("a", 100, 25, 1)})
        proxy = self.scope["proxy"]
        self.assertEqual(proxy({"start_ns": 99, "backend": "a"}, dispatches["matched"], 150, PEERS),
                         (("a", 125, 150), None))
        self.assertEqual(proxy({"start_ns": 99, "backend": "b"}, dispatches["matched"], 150, PEERS),
                         (None, "node_disagreement"))

    def test_full_denominator_and_cross_strata(self):
        base = 1_700_000_000_000_000_000
        ms = 1_000_000

        def row(identity, node, start, ttft, decode, tokens, **overrides):
            return {"request_id": identity, "backend": node, "start_ns": base + start * ms,
                    "end_ns": base + (start + 100) * ms, "ttft_ms": ttft, "native_ttft_ms": ttft,
                    "decode_ms": decode, "output_tokens": tokens, "content_chunks": 2, "ok": True,
                    "origin": True, **overrides}

        rows = [
            row("target", "a", 0, 10, 10, 6),
            row("same_node", "a", 10, 5, None, 1),
            row("peer", "b", 5, 8, None, 1, ok=False),
            row("tail_marker_only", "a", 20, 5, None, 1),
            row("zero", "a", 1000, 5, 0, 17),
            row("unmatched", "b", 1001, 5, 9, 40),
            row("no_native_ttft", "a", 1002, 5, 9, 40, native_ttft_ms=None),
            row("hit", "b", 0, 10, 10, 6, origin=False),
        ]
        dispatches = {r["request_id"]: (r["backend"], r["start_ns"], 0, 0)
                      for r in rows if r["request_id"] != "unmatched"}
        result = self.scope["summarize"](rows, 1, dispatches, PEERS)
        self.assertEqual(result["counts"]["requests"], 8)
        self.assertEqual(result["counts"]["origin"], 7)
        self.assertEqual(result["counts"]["observed_positive_proxy"], 6)
        self.assertEqual(result["counts"]["eligible"], 3)
        self.assertEqual(result["proxy_source_gaps"], {"gateway_unmatched": 1})
        opening = result["strata"]["opening"]["2-16"]
        self.assertEqual(opening["own_first_content_proxy_ms"]["mean"], 10)
        self.assertEqual(opening["pressure"]["same_node_other"]["tpot_ms_by_arrivals"]["1"]["p99"], 2)
        self.assertEqual(opening["pressure"]["sibling_node"]["tpot_ms_by_mean_active"]["(0.25,0.5]"]["mean"], 2)
        self.assertEqual(result["strata"]["warm"]["17-32"]["pressure_unavailable"], {"zero_decode_duration": 1})
        self.assertEqual(result["strata"]["warm"]["33-64"]["pressure_unavailable"], {"gateway_unmatched": 1})
        self.assertEqual(result["strata"]["all"]["all"]["tpot_ms"]["n"], 3)

    def test_archived_four_ports_and_window_peer_must_agree(self):
        verify = self.scope["verified_peers"]
        endpoints = [{"id": node, "url": f"http://127.0.0.1:{port}"} for node, port in zip(NODES, PORTS)]
        engines = [{"port": port, "pid": i + 1, "gpu": str(i // 2)} for i, port in enumerate(PORTS)]
        self.assertEqual(verify(endpoints, engines, READY), PEERS)
        with self.assertRaises(ValueError):
            verify(endpoints[:-1], engines, READY)
        engines[-1]["gpu"] = "0"
        with self.assertRaises(ValueError):
            verify(endpoints, engines, READY)
        engines[-1]["gpu"] = "1"
        endpoints[0]["url"], endpoints[2]["url"] = endpoints[2]["url"], endpoints[0]["url"]
        with self.assertRaises(ValueError):
            verify(endpoints, engines, READY)


if __name__ == "__main__":
    unittest.main()
