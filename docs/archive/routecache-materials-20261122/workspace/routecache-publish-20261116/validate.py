"""Validate an exact publication tree; retain every command log and exit code."""
import argparse,datetime,hashlib,json,os,subprocess,time
from pathlib import Path
HERE=Path(__file__).resolve().parent

def main():
    ap=argparse.ArgumentParser();ap.add_argument('repo');ap.add_argument('label');a=ap.parse_args()
    repo=Path(a.repo).resolve();out=HERE/('validation-'+a.label);out.mkdir(exist_ok=False)
    env=os.environ.copy();temp=out/'temp';temp.mkdir()
    env.update(TEMP=str(temp),TMP=str(temp),MAAS_DRAIN_E2E_ARTIFACTS=str(out/'drain'),MAAS_GATEWAY_PROJECT_ROOT=str(repo),CGO_ENABLED='0',PYTHONUTF8='1')
    commands=[['go','version'],['go','test','-p=4','./...'],['go','build','-p=4','./...'],['go','run','./tools/structurecheck','-root',str(repo)],['git','diff','--check']]
    receipt=dict(schema='publication-validation-v1',repo_label=a.label,started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),commands=[],status='RUNNING',scope='Exact publication tree; no additional load test or real-model acceptance',cgo_enabled=False,race='NOT_RUN',m16='Inherited FULL_SUITE_9_OF_10 and isolated P1 pass retained; not repeated by this publication check')
    path=out/'receipt.json'
    def save():path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    save()
    for i,command in enumerate(commands):
        print(a.label,'START',i+1,' '.join(command[:4]),flush=True);start=time.monotonic();log=out/f'{i+1:02}.log'
        with log.open('wb') as f:
            result=subprocess.run(command,cwd=repo,env=env,stdout=f,stderr=subprocess.STDOUT)
        normalized=[x if x!=str(repo) else '${PROJECT_ROOT}' for x in command]
        receipt['commands'].append(dict(command=normalized,exit_code=result.returncode,seconds=time.monotonic()-start,log_sha256=hashlib.sha256(log.read_bytes()).hexdigest(),log=log.name))
        save();print(a.label,'DONE',i+1,'exit',result.returncode,'seconds',round(time.monotonic()-start,2),flush=True)
    receipt['status']='PASS' if all(r['exit_code']==0 for r in receipt['commands']) else 'FAIL'
    receipt['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat();save()
    (repo/'docs/experiments/current-results-20261116/publication-validation.json').write_text(path.read_text('utf-8'),encoding='utf-8')
    print(json.dumps(dict(label=a.label,status=receipt['status'],receipt=str(path)),ensure_ascii=False),flush=True)
    raise SystemExit(0 if receipt['status']=='PASS' else 1)

if __name__=='__main__':main()
