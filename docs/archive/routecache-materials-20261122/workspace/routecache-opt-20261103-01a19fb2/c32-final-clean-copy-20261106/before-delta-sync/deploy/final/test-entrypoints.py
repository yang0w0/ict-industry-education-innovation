"""Deployment contract tests; no services are started."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('final_local_stack',HERE/'local_stack.py')
stack_module=importlib.util.module_from_spec(spec);spec.loader.exec_module(stack_module)


class Process:
    pid=12345
    returncode=None
    def poll(self):return self.returncode
    def wait(self,timeout):self.returncode=0
    def kill(self):raise AssertionError('Expected cooperative exit')


class EntryContracts(unittest.TestCase):
    def test_close_sends_interrupt_once_and_retains_first_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            stack=stack_module.Stack.__new__(stack_module.Stack)
            stack.closed=False;stack.output=Path(directory);stack.logs=[]
            stack.processes=[('gateway',Process())]
            with patch.object(stack_module,'interrupt_owned_console',return_value=0) as interrupt:
                stack.close()
                original=(stack.output/'closed.json').read_bytes()
                stack.close()
                self.assertEqual(interrupt.call_count,1)
            self.assertEqual((stack.output/'closed.json').read_bytes(),original)
            receipt=json.loads(original)[0]
            self.assertFalse(receipt['forced'])
            self.assertEqual(receipt['semantic_drained'],'unverified')
            self.assertEqual(receipt['exit_code'],0)

    def test_source_drift_explicitly_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);build=root/'build';build.mkdir()
            (build/'build-receipt.json').write_text(json.dumps({'status':'PASS','source_sha256':{'go.mod':'bad'},'binaries_sha256':{}}))
            (root/'go.mod').write_text('module example')
            stack=stack_module.Stack.__new__(stack_module.Stack)
            stack.direct=True;stack.build=build
            with patch.object(stack_module,'ROOT',root):
                with self.assertRaisesRegex(RuntimeError,'Source/config drift'):
                    stack.verify()

    def test_plan_keeps_fixed_backend_curve_and_real_l3(self):
        stack=stack_module.Stack(HERE,HERE,HERE/'unused-output')
        commands=stack.commands()
        self.assertEqual(commands['embedding'][commands['embedding'].index('-ngl')+1],'0')
        for role,prefill,tpot in [('mock-a','120','8'),('mock-b','240','16')]:
            command=commands[role]
            self.assertEqual(command[command.index('-base-latency-ms')+1],prefill)
            self.assertEqual(command[command.index('-tpot-ms')+1],tpot)
            self.assertEqual(command[command.index('-rng-seed')+1],'2026110101')


if __name__=='__main__':unittest.main()
