"""Start the selected reranker, then publish readiness after calibration succeeds."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import time
import urllib.request

sys.dont_write_bytecode=True

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime',required=True)
    parser.add_argument('--run-dir',required=True,help='New directory for logs and readiness receipts')
    parser.add_argument('--check-startup',action='store_true',help='Verify readiness, then stop the owned process')
    args=parser.parse_args()
    runtime_path=Path(args.runtime).resolve()
    profile=json.loads(runtime_path.read_text(encoding='utf-8-sig'))
    command=[profile['executable'],*map(str,profile['args'])]
    port=int(profile['port'])
    assert int(command[command.index('--port')+1])==port
    host=command[command.index('--host')+1]
    assert host=='127.0.0.1','This tested profile uses loopback only'
    for path,digest in profile.get('artifact_sha256',{}).items():
        with Path(path).open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==digest,path
    with socket.socket() as s:s.bind((host,port))
    folder=Path(args.run_dir).resolve()
    folder.mkdir(parents=True,exist_ok=False)
    warm=runpy.run_path(str(Path(__file__).with_name('warm-reranker.py')))['warm']
    process=None;ready=False;began=time.perf_counter()
    try:
        with (folder/'reranker.log').open('xb') as log:
            process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            (folder/'process.json').write_text(json.dumps(dict(pid=process.pid,args=command,runtime=str(runtime_path)),indent=2),encoding='utf-8')
            deadline=time.monotonic()+60
            while True:
                assert process.poll() is None,'Owned reranker exited before readiness'
                try:
                    with urllib.request.urlopen(f'http://{host}:{port}/health',timeout=1) as response:
                        if response.status==200:break
                except Exception:
                    if time.monotonic()>deadline:raise
                    time.sleep(.1)
            calibration=warm(f'http://{host}:{port}','BAAI/bge-reranker-base',folder/'warmup.json')
            assert process.poll() is None,'Owned reranker exited during calibration'
            receipt=dict(ready=True,pid=process.pid,url=f'http://{host}:{port}',startup_seconds=time.perf_counter()-began,
                         warmup_seconds=calibration['elapsed_seconds'],warmup_requests=calibration['requests'])
            (folder/'ready.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
            ready=True
            print(json.dumps(receipt),flush=True)
            if not args.check_startup:
                code=process.wait()
                if code:raise RuntimeError(f'Reranker exited with code {code}')
    finally:
        if process is not None:
            if process.poll() is None:process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
        (folder/'ended.json').write_text(json.dumps(dict(ready_was_reached=ready,check_startup=args.check_startup,
            process_exited=process is None or process.poll() is not None)),encoding='utf-8')

if __name__=='__main__':main()
