"""Independent graph/asset tests. No service/native profile/admission/ledger write."""
from pathlib import Path
from contextlib import nullcontext
import ast
import copy
import inspect
import json
import shutil
import tempfile
import types
import unittest
from unittest.mock import patch

import matrix_timed_controller_v4 as controller
import phase_log_functional_probe_v2 as probe
import phase_log_functional_probe_v1 as prior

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
            gateway=receipt['assets']['gateway']
            self.assertEqual(Path(gateway['path']).resolve(), EXPECTED.resolve())
            self.assertEqual(gateway['expected_sha256'], DIGEST)
            self.assertEqual(gateway['sha256'], DIGEST)
        finally:
            resolved=fixture.resolve(strict=True)
            if resolved.parent!=BASE.resolve() or not resolved.name.startswith('phase-v2-assets-'):
                raise RuntimeError('Unsafe independent fixture cleanup')
            shutil.rmtree(resolved)

    def test_guard_rejects_actual_unbound_graph_and_split_namespaces(self):
        protocol={'candidate':self.identity}
        self.assertTrue(probe.verify_runtime_graph(protocol,self.bound)['passed'])
        with self.assertRaisesRegex(RuntimeError,'not the frozen candidate'):
            probe.verify_runtime_graph(protocol,self.unbound)
        split=types.SimpleNamespace(native=self.bound.native,bench=self.bound.bench,
            acquire=types.SimpleNamespace(native_stack=self.bound.native,
                connection=types.SimpleNamespace(native_stack=self.unbound.native)))
        with self.assertRaisesRegex(RuntimeError,'not shared'):
            probe.verify_runtime_graph(protocol,split)
        with patch.object(probe,'sha',return_value='0'*64):
            with self.assertRaisesRegex(RuntimeError,'bytes changed'):
                probe.verify_runtime_graph(protocol,self.bound)

    def test_protocol_wrong_candidate_or_shadow_binary_rejected(self):
        for field,value in (('path',str(self.unbound.native.ASSETS['gateway'][0])),('sha256','0'*64),('bytes',1)):
            protocol={'candidate':copy.deepcopy(self.identity)}
            protocol['candidate']['candidate']['binary'][field]=value
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                probe.verify_runtime_graph(protocol,self.bound)

    def test_closed_whole_population_chain_is_unchanged(self):
        self.assertEqual(ast.dump(ast.parse(inspect.getsource(probe.verify_closed))),
            ast.dump(ast.parse(inspect.getsource(prior.verify_closed))))

    def test_execute_dispatches_same_real_verified_graph_before_charge(self):
        self.flow(False)

    def test_execute_real_unbound_graph_rejected_before_constructor_charge_service(self):
        self.flow(True)

    def flow(self, wrong):
        fixture=Path(tempfile.mkdtemp(prefix='phase-v2-flow-',dir=BASE)).resolve()
        events=[]; calls=[]; protocol={'candidate':self.identity}
        try:
            (fixture/'c002').mkdir();(fixture/'protocol.json').write_text('{}',encoding='utf-8')
            selected=self.unbound if wrong else self.bound
            original_stack=selected.Stack
            def construct(*args,**kwargs):
                calls.append('verified_graph_constructor')
                stack=original_stack(*args,**kwargs)
                stack.start_dependencies=lambda:calls.append('services')
                return stack
            def run(stack,root,role,inputs,state,*,pilot):
                calls.append('native');self.assertEqual((role,pilot),('gateway',True))
                self.assertEqual(stack.base,fixture/'c002/nt')
                (root/'batches'/probe.CASE).mkdir(parents=True)
            def event(**kwargs):
                events.append(kwargs)
                if kwargs['event']=='LOAD_CHARGED_BEFORE_ACTIVATION':
                    calls.append('charge')
                    self.assertEqual(kwargs['charged_seconds'],250)
                    self.assertTrue((fixture/'preactivation-runtime-binding.json').is_file())
                    audit=json.loads((fixture/'c002/nt/asset-verification.json').read_text())
                    self.assertEqual(audit['assets']['gateway']['sha256'],DIGEST)
            # Startup dispatcher graph is a separate actual graph. Only the graph returned by
            # verify_frozen may construct the Stack, charge or start services.
            outer=controller.graph()
            with patch.object(probe,'ROOT',fixture), \
                 patch.object(probe,'controller',return_value=types.SimpleNamespace(graph=lambda:outer)), \
                 patch.object(outer.bench,'dispatch_guard',return_value=nullcontext()), \
                 patch.object(outer,'Stack',side_effect=AssertionError('Unverified outer graph used')), \
                 patch.object(outer.bench,'event',side_effect=AssertionError('Unverified outer graph charged')), \
                 patch.object(probe,'preflight',return_value={}), \
                 patch.object(probe,'verify_frozen',return_value=(protocol,selected)), \
                 patch.object(selected,'Stack',side_effect=construct), \
                 patch.object(selected.bench,'event',side_effect=event), \
                 patch.object(selected.bench,'charged',return_value=34512), \
                 patch.object(selected.bench,'live_arm_admission'), \
                 patch.object(selected.bench,'final_resources'), \
                 patch.object(selected.acquire,'close_role_stack',side_effect=lambda *_:calls.append('cleanup')), \
                 patch.object(selected.acquire,'verify_actual_config',return_value={}), \
                 patch.object(selected.acquire,'final_role_resources'), \
                 patch.object(probe,'local_runner',return_value=types.SimpleNamespace(run_arm=run)), \
                 patch.object(probe,'seal'),patch.object(probe,'verify_closed'):
                if wrong:
                    with self.assertRaisesRegex(RuntimeError,'not the frozen candidate'):probe.execute(fixture)
                    self.assertEqual(calls,[]);self.assertEqual(events,[])
                else:
                    state=probe.execute(fixture)
                    self.assertEqual(state['state'],'complete')
                    self.assertEqual(calls,['verified_graph_constructor','charge','services','native','cleanup'])
                    self.assertEqual(sum(e['event']=='LOAD_CHARGED_BEFORE_ACTIVATION' for e in events),1)
                    binding=json.loads((fixture/'preactivation-runtime-binding.json').read_text())
                    self.assertEqual(binding['runtime']['selected_sha256'],DIGEST)
                    self.assertEqual(binding['Stack_assets']['gateway']['sha256'],DIGEST)
        finally:
            resolved=fixture.resolve(strict=True)
            if resolved.parent!=BASE.resolve() or not resolved.name.startswith('phase-v2-flow-'):
                raise RuntimeError('Unsafe independent flow cleanup')
            shutil.rmtree(resolved)


if __name__=='__main__':unittest.main(verbosity=2)
