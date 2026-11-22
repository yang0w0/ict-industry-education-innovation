"""Launch only this approved suite's controllers, with exact process receipts."""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import hashlib
import json
import os
import subprocess
import sys
import psutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=sha)


def save(path, data):
    with path.open('w',encoding='utf-8') as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2,allow_nan=False)
        stream.flush();os.fsync(stream.fileno())


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('action',choices=['archive','reserve','A1','B1','B2','A2','close-reservation'])
    action=cli.parse_args().action
    retained_python=Path(sys.executable)
    if action=='archive':
        ready=read(HERE/'archive-tool/readiness.json');assert ready['passed']
        for row in ready['artifacts']:
            assert identity(row['path']) == row, row['path']
        argv=ready['canonical_command_argv']
    else:
        command='admit' if action=='reserve' else 'close' if action=='close-reservation' else 'run'
        argv=[str(retained_python),'-B',str(HERE/'runner/run.py'),command]
        if action in ('A1','B1','B2','A2'):argv.append(str(('A1','B1','B2','A2').index(action)+1))
    folder=HERE/'controller-processes';folder.mkdir(exist_ok=True)
    record=folder/(action+'.json');log=folder/(action+'.log')
    if record.exists() or log.exists():raise FileExistsError('No automatic controller repeat: '+action)
    env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8',PYTHONDONTWRITEBYTECODE='1')
    row=dict(action=action,argv=argv,executable=identity(argv[0]),controller=identity(argv[2]),
        wrapper_pid=os.getpid(),wrapper_create_time=psutil.Process().create_time(),
        started_at_utc=datetime.now(timezone.utc).isoformat(),state='launching',log=str(log))
    save(record,row)
    with log.open('xb') as output:
        process=subprocess.Popen(argv,cwd=HERE,env=env,stdout=output,stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        row.update(pid=process.pid,create_time=psutil.Process(process.pid).create_time(),state='running')
        save(record,row);print(json.dumps({'action':action,'pid':row['pid'],'create_time':row['create_time'],'state':'running'}),flush=True)
        code=process.wait();output.flush();os.fsync(output.fileno())
    alive=False
    try:
        existing=psutil.Process(row['pid'])
        alive=existing.is_running() and abs(existing.create_time()-row['create_time'])<.001
    except psutil.NoSuchProcess:pass
    row.update(state='exited',exit_code=code,original_child_still_alive=alive,
        finished_at_utc=datetime.now(timezone.utc).isoformat(),log_identity=identity(log),
        exit_evidence='Popen.wait returned; PID/create_time recheck; service descendants separately audited by retained lifecycle')
    save(record,row)
    print(json.dumps({'action':action,'exit_code':code,'original_child_still_alive':alive}),flush=True)
    raise SystemExit(code)


if __name__=='__main__':main()
