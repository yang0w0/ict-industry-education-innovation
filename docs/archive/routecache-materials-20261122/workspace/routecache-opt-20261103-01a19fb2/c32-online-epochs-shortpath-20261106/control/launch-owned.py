"""Supervise only this new suite's explicitly selected controller."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,hashlib,json,os,subprocess,sys
import psutil

HERE=Path(__file__).resolve().parent
SUITE=HERE.parent
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def identity(p):
    p=Path(p)
    with p.open('rb') as f:d=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=d)
def save(p,v):
    with p.open('w',encoding='utf-8') as f:
        json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False);f.flush();os.fsync(f.fileno())

def main():
    cli=argparse.ArgumentParser();cli.add_argument('action',choices=['diagnostic','reserve','A1','B1','B2','A2','close-reservation']);action=cli.parse_args().action
    if action=='diagnostic':
        ready=read(SUITE/'qdrant-check/readiness.json');assert ready['passed']
        for r in ready['artifacts']:
            x=identity(r['path']);assert x['bytes']==r['bytes'] and x['sha256']==r['sha256'],r['path']
        argv=list(ready['canonical_command_argv'])
        flag=argv.index('--admission-sha256')
        assert argv[flag+1]=='<ADMISSION_SHA256>'
        receipt=SUITE/'qdrant-check/admission.json'
        assert read(receipt)['admitted']
        argv[flag+1]=identity(receipt)['sha256']
    else:
        cmd='admit' if action=='reserve' else 'close' if action=='close-reservation' else 'run'
        argv=[sys.executable,'-B',str(SUITE/'runner/run.py'),cmd]
        if action in ('A1','B1','B2','A2'):argv.append(str(('A1','B1','B2','A2').index(action)+1))
    folder=SUITE/'controller-processes';folder.mkdir(exist_ok=True)
    record=folder/(action+'.json');log=folder/(action+'.log')
    if record.exists() or log.exists():raise FileExistsError('Consumed controller is not repeated: '+action)
    row=dict(action=action,argv=argv,executable=identity(argv[0]),controller=identity(argv[2]),
        wrapper_pid=os.getpid(),wrapper_create_time=psutil.Process().create_time(),
        started_at_utc=datetime.now(timezone.utc).isoformat(),state='launching',log=str(log))
    save(record,row)
    env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8',PYTHONDONTWRITEBYTECODE='1')
    with log.open('xb') as output:
        p=subprocess.Popen(argv,cwd=SUITE,env=env,stdout=output,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        row.update(pid=p.pid,create_time=psutil.Process(p.pid).create_time(),state='running');save(record,row)
        print(json.dumps({'action':action,'pid':row['pid'],'create_time':row['create_time'],'state':'running'}),flush=True)
        code=p.wait();output.flush();os.fsync(output.fileno())
    alive=False
    try:
        other=psutil.Process(row['pid']);alive=other.is_running() and abs(other.create_time()-row['create_time'])<.001
    except psutil.NoSuchProcess:pass
    row.update(state='exited',exit_code=code,original_child_still_alive=alive,
        finished_at_utc=datetime.now(timezone.utc).isoformat(),log_identity=identity(log),
        exit_evidence='Popen.wait plus exact PID/create_time check; actual script/service identities separately recorded')
    save(record,row);print(json.dumps({'action':action,'exit_code':code,'original_child_still_alive':alive}),flush=True)
    raise SystemExit(code)

if __name__=='__main__':main()
