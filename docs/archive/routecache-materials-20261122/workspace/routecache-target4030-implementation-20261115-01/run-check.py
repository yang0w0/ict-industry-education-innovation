"""Serialize Go checks with immutable logs and explicit exit receipts."""
import argparse,datetime,json,os,shutil,subprocess,sys,time
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('stage');p.add_argument('--repo',required=True);p.add_argument('command',nargs=argparse.REMAINDER);a=p.parse_args()
    root=Path(__file__).resolve().parent;folder=root/'logs';folder.mkdir(exist_ok=True)
    log=folder/(a.stage+'.log');receipt=folder/(a.stage+'-receipt.json');assert not log.exists() and not receipt.exists(),'use a fresh stage name'
    args=a.command[1:] if a.command and a.command[0]=='--' else a.command
    assert args and args[0] in ['test','build','vet','run'],'only Go checks admitted'
    cmd=[shutil.which('go'),*args];begin=time.monotonic()
    with log.open('xb') as f:r=subprocess.run(cmd,cwd=Path(a.repo),stdout=f,stderr=subprocess.STDOUT,env=dict(os.environ,GOMAXPROCS='4'))
    data=dict(stage=a.stage,command=cmd,repo=str(Path(a.repo).resolve()),exit_code=r.returncode,elapsed_seconds=time.monotonic()-begin,
        timestamp=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),log=str(log))
    receipt.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(data,ensure_ascii=False),flush=True)
    if r.returncode:print(log.read_text(encoding='utf-8',errors='replace')[-6500:],flush=True)
    return r.returncode

if __name__=='__main__':sys.exit(main())
