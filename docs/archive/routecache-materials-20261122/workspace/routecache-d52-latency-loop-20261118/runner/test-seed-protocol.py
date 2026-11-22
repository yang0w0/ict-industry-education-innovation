"""Check the actual campaign prime call with a synthetic credential and an in-memory HTTP peer."""
import ast
import json
import os
from pathlib import Path
import secrets
import unittest
import urllib.request
from unittest.mock import patch

from seed_protocol import campaign_source


class Reply:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        answer = {"choices":[{"delta":{"content":'{"result":7}'},"finish_reason":"stop"}]}
        return ("data: "+json.dumps(answer)+"\ndata: [DONE]\n").encode()


class SeedProtocolTest(unittest.TestCase):
    def test_prime_is_the_only_authorized_call(self):
        root = Path(__file__).resolve().parents[2]
        original = (root/"routecache-joint4030-local-20261118"/"campaign.py").read_text(encoding="utf-8")
        key = secrets.token_hex(16)
        for protocol, header in (("historical",None),("matched","Bearer "+key)):
            with self.subTest(protocol=protocol):
                source = campaign_source(original, protocol)
                if protocol=="historical":
                    self.assertEqual(source, original)
                self.assertNotIn(key, source)
                definitions = {node.name:node for node in ast.parse(source).body if isinstance(node,ast.FunctionDef)}
                one = next(node for node in definitions["prime"].body if isinstance(node,ast.FunctionDef) and node.name=="one")
                code = ast.Module(body=[definitions["request"],one],type_ignores=[])
                ns = {"os":os,"json":json,"urllib":urllib}
                exec(compile(code,"campaign.py","exec"),ns)
                with patch.dict(os.environ,{"RC_BENCH_KEY":key}), patch.object(urllib.request,"urlopen",return_value=Reply()) as calls:
                    payload={"model":"test","stream":True}
                    receipt=ns["one"]((payload,{"answer":7,"intent_id":"example"}))
                    self.assertTrue(receipt["oracle_ok"] and receipt["done"])
                    self.assertNotIn(key, json.dumps(receipt))
                    req=calls.call_args.args[0]
                    self.assertEqual(json.loads(req.data),payload)
                    self.assertEqual(req.get_header("Authorization"),header)
                    self.assertEqual(req.full_url,"http://127.0.0.1:28093/v1/chat/completions")
                    self.assertEqual(calls.call_args.kwargs,{"timeout":240})
                    ns["request"]("http://127.0.0.1:28093/debug/cache")
                    self.assertIsNone(calls.call_args.args[0].get_header("Authorization"))


if __name__ == "__main__":
    unittest.main()
