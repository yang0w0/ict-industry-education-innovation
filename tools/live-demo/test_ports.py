import errno
from pathlib import Path
import shutil
import socket
import subprocess
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from server import bind_server


class PortSelectionTests(unittest.TestCase):
    def free_base(self):
        args=SimpleNamespace(port=32680,nodes=16)
        with bind_server(args):
            return args.port

    def test_prefers_requested_port(self):
        base=self.free_base()
        args=SimpleNamespace(port=base,nodes=16)
        with bind_server(args) as server:
            self.assertEqual(args.port,base)
            self.assertEqual(server.server_address,('127.0.0.1',base))

    def test_checks_panel_and_all_dependency_types(self):
        for offset in [0,1,3,10,11,12,13,100,147]:
            with self.subTest(offset=offset):
                base=self.free_base()
                with socket.socket() as occupied:
                    occupied.bind(('127.0.0.1',base+offset))
                    occupied.listen()
                    args=SimpleNamespace(port=base,nodes=16)
                    with bind_server(args) as server:
                        self.assertGreater(args.port,base)
                        self.assertEqual((args.port-base)%200,0)
                        self.assertEqual(server.server_address[1],args.port)
                        self.assertEqual(occupied.getsockname()[1],base+offset)

    def test_dependency_probes_are_released(self):
        args=SimpleNamespace(port=self.free_base(),nodes=16)
        with bind_server(args):
            for offset in [1,2,3,10,11,12,13,*range(100,148)]:
                with socket.socket() as dependency:
                    dependency.bind(('127.0.0.1',args.port+offset))

    def test_exhausted_range_fails_clearly(self):
        with patch('server.socket.socket',side_effect=OSError(errno.EADDRINUSE,'occupied')):
            with self.assertRaisesRegex(OSError,'没有可用'):
                bind_server(SimpleNamespace(port=65000,nodes=16))

    def test_other_socket_errors_are_not_hidden(self):
        with patch('server.socket.socket',side_effect=OSError(errno.EMFILE,'too many files')):
            with self.assertRaises(OSError) as error:
                bind_server(SimpleNamespace(port=32680,nodes=16))
            self.assertEqual(error.exception.errno,errno.EMFILE)

    @unittest.skipUnless(shutil.which('powershell.exe'),'Windows PowerShell unavailable')
    def test_launcher_reuses_automatically_selected_address(self):
        base=self.free_base()
        with socket.socket() as occupied:
            occupied.bind(('127.0.0.1',base+1))
            args=SimpleNamespace(port=base,nodes=16)
            with bind_server(args) as server:
                self.assertGreater(args.port,base)
                from server import SHOWCASE
                state={'application':'routecache-live-demo','status':'ready','browser_lifecycle':{'version':1},'showcase':SHOWCASE}
                server.demo=SimpleNamespace(snapshot=lambda:state)
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    result=subprocess.run([shutil.which('powershell.exe'),'-NoProfile','-ExecutionPolicy','Bypass',
                        '-File',str(Path(__file__).with_name('Start-Demo.ps1')),'-NoBrowser','-Port',str(base)],
                        capture_output=True,text=True,timeout=15)
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertIn(f'Demo is already running: http://127.0.0.1:{args.port}',result.stdout)
                    self.assertEqual(occupied.getsockname()[1],base+1)
                finally:
                    server.shutdown()
                    thread.join(5)


if __name__=='__main__':unittest.main()
