"""Root-only bounded narrow qualification; refuses to run without resource grant."""
import hashlib,json,os,sys,time,traceback
from pathlib import Path
R=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(R/'controller/tools'))
from owned_native import Owned
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def main():
 ticketpath=R/'tickets/A-M13-01.json';ticket=read(ticketpath)
 assert ticket['state']=='GRANTED' and ticket['owner_thread']=='01a1d907-b2b5-7e43-8cdc-d985b0695553'
 assert ticket['global_resource_state']=='RESERVED_FOR_THIS_CONTROLLER'
 run=R/'validation/A-M13-01';source=run/'source';pins=read(R/'controller/toolchain-pins.json');intake=read(run/'intake.json')
 assert intake['candidate_patch_sha256']==ticket['candidate_patch_sha256']
 assert sha(R/'members/A-M13/delivery.patch')==ticket['candidate_patch_sha256']
 for v in intake['files']:assert sha(source/v['path'])==v['after_sha256']
 for v in pins['files'].values():assert v['present'] and sha(Path(v['path']))==v['sha256']
 assert read(R/'members/D-audit/A-STATIC-REVIEW.json')['verdict']=='ACCEPT_FOR_NARROW_TEST'
 for n,v in pins['helper_sha256'].items():assert sha(R/'controller/tools'/n)==v
 logs=run/'logs';logs.mkdir(exist_ok=False);runtime=run/'runtime';runtime.mkdir();(runtime/'temp').mkdir()
 env={k:v for k,v in os.environ.items() if not k.upper().startswith(('QDRANT__','LLAMA_ARG_','MAAS_GATEWAY_'))}
 env.update(GOROOT=pins['GOROOT'],GOTOOLCHAIN='local',GOPROXY='off',GOSUMDB='off',GOFLAGS='-mod=readonly -p=2',GOMAXPROCS='2',CGO_ENABLED='0',GOCACHE=str(runtime/'gocache'),GOMODCACHE=pins['GOMODCACHE'],GOTMPDIR=str(runtime/'temp'),TEMP=str(runtime/'temp'),TMP=str(runtime/'temp'),NO_PROXY='127.0.0.1,localhost')
 started=time.monotonic();end=started+ticket['limits']['wall_seconds'];result={'status':'RUNNING','steps':[],'candidate_patch_sha256':ticket['candidate_patch_sha256'],'real_GPU':'NOT_RUN','performance':'NOT_RUN'}
 ticket['state']='RUNNING';write(ticketpath,ticket)
 def command(name,args,childenv=None):
  left=end-time.monotonic();assert left>10,'wall reserve exhausted'
  owned=None;closure=None;error=None
  try:
   with (logs/(name+'.log')).open('xb') as log:
    try:
     owned=Owned(args,source,childenv or env,log,console=True)
     owned.wait(min(left-5,180))
    finally:
     if owned is not None:closure=owned.close()
  except BaseException:error=traceback.format_exc()
  step={'name':name,'argv':args,'closure':closure,'error':error};result['steps'].append(step);write(run/'progress.json',result)
  if error or closure is None:raise RuntimeError(name+' execution/cleanup failed; see progress receipt')
  assert closure['exit_code']==0 and not closure['forced'] and closure['job_after']['active_processes']==0,name+' failed'
  return (logs/(name+'.log')).read_text('utf-8',errors='replace')
 try:
  go=pins['files']['go']['path'];fmt=pins['files']['gofmt']['path']
  command('go-version',[go,'version'])
  gofiles=[v['path'] for v in intake['files'] if v['path'].endswith('.go')]
  before={n:sha(source/n) for n in gofiles};command('gofmt-private',[fmt,'-w',*gofiles]);after={n:sha(source/n) for n in gofiles}
  write(run/'canonical-format.json',{'before':before,'after':after,'owner_source_modified':False})
  command('module-tests',[go,'test','-json','./services/mock-backend/shared-gpu','-count=1','-timeout=90s'])
  renv=dict(env,CGO_ENABLED='1',CC=pins['files']['cc']['path'],CXX=pins['files']['cxx']['path'],PATH=pins['race_PATH_prefix']+os.pathsep+env.get('PATH',''))
  race=command('diagnostic-race',[go,'test','-race','-json','./services/mock-backend/shared-gpu','-run','^TestDiagnostic','-count=1','-timeout=90s'],renv)
  assert 'WARNING: DATA RACE' not in race
  command('structurecheck',[go,'run','./tools/structurecheck','-root',str(source)])
  result['status']='PASS_A_NARROW_MODULE_RACE_STRUCTURE'
 except BaseException:
  result.update(status='FAILED_RETAINED',error=traceback.format_exc())
 finally:
  result['elapsed_seconds']=time.monotonic()-started
  result['owner_source_pins_unchanged']=all(sha(R/'members/A-M13/source'/v['path'])==v['after_sha256'] for v in intake['files'])
  result['all_started_jobs_closed']=all(v.get('closure') is not None and v['closure']['job_after']['active_processes']==0 for v in result['steps'])
  result['within_wall_cap']=result['elapsed_seconds']<=ticket['limits']['wall_seconds']
  write(run/'result.json',result);ticket.update(state='RETURNED',result=str(run/'result.json'),all_started_jobs_closed=result['all_started_jobs_closed']);write(ticketpath,ticket)
 print(json.dumps({'status':result['status'],'steps':[v['name'] for v in result['steps']],'elapsed_seconds':result['elapsed_seconds'],'error':result.get('error')},ensure_ascii=False))
 return int(result['status']!='PASS_A_NARROW_MODULE_RACE_STRUCTURE')
if __name__=='__main__':raise SystemExit(main())
