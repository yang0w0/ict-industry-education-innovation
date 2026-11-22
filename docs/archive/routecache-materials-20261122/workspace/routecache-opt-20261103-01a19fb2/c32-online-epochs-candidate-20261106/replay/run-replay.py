"""Run only the real candidate Go historical mechanism test, never a service."""
from pathlib import Path
import argparse, hashlib, json, os, shutil, subprocess, time

OUT=Path(__file__).resolve().parent
def identity(p):
 with p.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
 return {'path':str(p),'bytes':p.stat().st_size,'sha256':sha}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--source',type=Path,required=True);args=ap.parse_args()
 source=args.source.resolve();assert (source/'internal/routing/online_epochs_replay_test.go').is_file()
 scratch=OUT.parent/'scratch';cache=scratch/'go-cache';tmp=scratch/'go-tmp'
 cache.mkdir(parents=True,exist_ok=True);tmp.mkdir(parents=True,exist_ok=True)
 env=os.environ.copy();env.update({'GOCACHE':str(cache),'GOTMPDIR':str(tmp),'CGO_ENABLED':'0','GOENV':'off','GOWORK':'off','GOPROXY':'off','GOSUMDB':'off','GOMAXPROCS':'2','GOFLAGS':'-mod=readonly',
  'ROUTECACHE_REPLAY_INPUT':str(OUT/'historical-guard-inputs.jsonl'),'ROUTECACHE_REPLAY_OUTPUT':str(OUT)})
 go=shutil.which('go');assert go
 cmd=[go,'test','-p','2','./internal/routing','-run','^TestOnlineEpochsHistoricalReplay$','-count=1','-timeout=120s','-v']
 input_paths=[source/p for p in ('internal/routing/decode_guard.go','internal/routing/decode_guard_online.go','internal/routing/online_epochs_replay_test.go')]+[OUT/'historical-guard-inputs.jsonl',OUT/'event-extraction.json']
 before=[identity(p) for p in input_paths]
 start=time.time();p=subprocess.run(cmd,cwd=source,env=env,capture_output=True,text=True,encoding='utf8',errors='replace',timeout=180)
 (OUT/'replay-test.log').write_text(p.stdout+'\n'+p.stderr,encoding='utf8')
 after=[identity(p) for p in input_paths];unchanged=before==after
 result={'schema':'candidate_real_Go_historical_replay_receipt_v1','command':cmd,'source':str(source),'returncode':p.returncode,'passed':p.returncode==0 and unchanged,'inputs_unchanged':unchanged,'elapsed_seconds':time.time()-start,'input_identities':before,
   'reproducible_env':{k:env[k] for k in ('GOCACHE','GOTMPDIR','CGO_ENABLED','GOENV','GOWORK','GOPROXY','GOSUMDB','GOMAXPROCS','GOFLAGS','ROUTECACHE_REPLAY_INPUT','ROUTECACHE_REPLAY_OUTPUT')},
   'services_started':0,'new_load_seconds':0,'new_budget_charge':0,'performance_claim':'NONE; captured-history shadow replay only'}
 (OUT/'replay-test-receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:result[k] for k in ('passed','returncode','inputs_unchanged','elapsed_seconds','new_load_seconds')},ensure_ascii=False));print(p.stdout[-3000:]);print(p.stderr[-1000:])
 raise SystemExit(0 if result['passed'] else 1)

if __name__=='__main__':main()
