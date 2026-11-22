"""Independent graph/asset tests. No service/native profile/admission/ledger write."""
from pathlib import Path
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch

import matrix_timed_controller_v4 as controller

BASE=Path(__file__).resolve().parent
EXPECTED=BASE/'round-004/gateway-cgo0-v16.exe'
DIGEST='c69242dd757d9b34fec30930e96110441c6a071e93e88f5036e65d9f8a58c16e'


class RealAssetGraph(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.unbound=controller.graph()
        cls.bound=controller.graph()
        cls.identity=cls.bound.acquire.verify_identity(BASE/'phase-log-functional-002')

    def test_actual_distinct_graph_isolation_reproduces_previous_gap(self):
        self.assertIsNot(self.unbound.native, self.bound.native)
        self.assertEqual(self.unbound.native.ASSETS['gateway'][1], '094c3676580a3a2ee54f7fcfc2bf19b0e0ba5be03589e9921d793ae0f4697381')
        self.assertEqual(self.bound.native.ASSETS['gateway'], (EXPECTED.resolve(), DIGEST))
        self.assertEqual(self.identity['diagnostic_binary']['sha256'], DIGEST)

    def test_real_cloned_callers_share_exact_bound_native(self):
        graph=self.bound
        self.assertIs(graph.bench.native_stack, graph.native)
        self.assertIs(graph.acquire.native_stack, graph.native)
        self.assertIs(graph.acquire.connection.native_stack, graph.native)
        self.assertIs(graph.Stack.__mro__[-2].__init__.__globals__['ASSETS'], graph.native.ASSETS)
        self.assertIs(graph.native.NativeStack._spawn.__globals__['ASSETS'], graph.native.ASSETS)
        self.assertIs(graph.native.NativeStack.start_arm.__globals__['ASSETS'], graph.native.ASSETS)

    def test_real_no_service_stack_constructor_binds_asset_receipt(self):
        fixture=Path(tempfile.mkdtemp(prefix='phase-v2-assets-',dir=BASE)).resolve()
        self.assertTrue(fixture.is_relative_to(BASE.resolve()))
        try:
            state=fixture/'c002';state.mkdir()
            stack=self.bound.Stack(state,capacity=1024,base_name='nt',owner_root=fixture)
            receipt=json.loads((stack.base/'asset-verification.json').read_text(encoding='utf-8'))
            self.assertFalse(stack.processes)
            rows=receipt['assets']
            gateway=next(row for row in rows if row.get('role')=='gateway')
            self.assertEqual(Path(gateway['path']).resolve(), EXPECTED.resolve())
            self.assertEqual(gateway['expected_sha256'], DIGEST)
            self.assertEqual(gateway['actual_sha256'], DIGEST)
        finally:
            resolved=fixture.resolve(strict=True)
            if resolved.parent!=BASE.resolve() or not resolved.name.startswith('phase-v2-assets-'):
                raise RuntimeError('Unsafe independent fixture cleanup')
            shutil.rmtree(resolved)


if __name__=='__main__':unittest.main(verbosity=2)
