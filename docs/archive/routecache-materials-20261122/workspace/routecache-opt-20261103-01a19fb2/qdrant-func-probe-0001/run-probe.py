"""Owned Qdrant-only empty-collection functionality; no other services."""
import copy,gzip,hashlib,json,threading,time,urllib.request,urllib.error
from pathlib import Path
from ruamel.yaml import YAML
import bench
from native_stack import NativeStack,ASSETS
from storage_inventory import inventory,frozen_roots
from admission import LIMITS
from helpers import utc
BASE=Path(__file__).resolve().parent.parent
ROOT=Path(__file__).resolve().parent
CAP=8*1024**2
HTTP=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def bind(path):return {'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size}
def put(path,value):
 with path.open('x',encoding='utf-8') as out:json.dump(value,out,ensure_ascii=False,indent=2);out.write('\n')
def request(case,label,url,body=None,method='GET'):
 raw=b'';headers={};status=None;error=None
 try:
  req=urllib.request.Request(url,data=None if body is None else json.dumps(body).encode(),method=method,headers={'Content-Type':'application/json'})
  try:
   with HTTP.open(req,timeout=30) as resp:status=resp.status;headers=dict(resp.headers);raw=resp.read(CAP+1)
  except urllib.error.HTTPError as fail:
   status=fail.code;headers=dict(fail.headers or {});raw=fail.read(CAP+1);fail.close()
 except Exception as fail:error=repr(fail)
 path=case/(label+'.response.body');path.write_bytes(raw[:CAP])
 record={'label':label,'method':method,'url':url,'request_body':body,'http_status':status,'response_headers':headers,
  'body':bind(path),'body_bytes_observed':len(raw),'complete_within_cap':len(raw)<=CAP,'error':error,'at_utc':utc()}
 put(case/(label+'.response.json'),record)
 return record

def main():
 source=BASE/'diagnostic-acquire-002/native-stack-control2/dependencies/qdrant.yaml'
 with source.open(encoding='utf-8') as f:template=YAML(typ='safe').load(f)
 closed=json.loads((BASE/'diagnostic-acquire-002/batches/acquire-control-2ms/native/closed.json').read_text(encoding='utf-8'))
 collection=closed['collection_retained'];params={'vectors':{'size':512,'distance':'Cosine'},'optimizers_config':{'default_segment_number':1},'wal_config':{'wal_capacity_mb':1}}
 ledger=bind(BASE/'load-ledger.jsonl');results=[]
 assert len(ROOT.name)==len('diagnostic-acquire-002')
 with bench.dispatch_guard('Qdrant-only-functional-emptyDB-no-business'):
  for name,col in (('native-stack-control2',collection),('nc',collection),('nt',collection.replace('control_2ms','treatment_8ms'))):
   case=ROOT/name;case.mkdir();directory=case/'dependencies';directory.mkdir()
   stack=NativeStack.__new__(NativeStack)
   stack.root=ROOT;stack.base=case;stack._capacity=1024;stack.yaml=YAML(typ='safe');stack.http=HTTP
   stack.processes=[];stack._ports={};stack._reservations={};stack._secrets=[];stack._seen=set();stack._lock=threading.RLock()
   stack._arm=None;stack._dependencies_ready=False;stack._closed=False
   for port in ('qdrant_http','qdrant_grpc'):stack._reserve(port)
   cfg=copy.deepcopy(template);cfg['service'].update(http_port=stack._ports['qdrant_http'],grpc_port=stack._ports['qdrant_grpc'])
   for key in ('storage_path','snapshots_path','temp_path'):
    target=directory/('qdrant-'+key.removesuffix('_path'));target.mkdir();cfg['storage'][key]=str(target)
   configpath=directory/'qdrant.yaml'
   with configpath.open('x',encoding='utf-8') as f:stack.yaml.dump(cfg,f)
   argv=[str(ASSETS['qdrant'][0]),'--config-path',str(configpath)]
   record={'case':name,'collection':col,'params':params,'config':bind(configpath),'command':argv,
    'binary':{'path':str(ASSETS['qdrant'][0]),'sha256':ASSETS['qdrant'][1]},'storage_path':cfg['storage']['storage_path'],
    'storage_path_characters':len(cfg['storage']['storage_path']),'source_storage_path_characters':len(template['storage']['storage_path']),
    'collection_name_characters':len(col),'at_utc':utc()}
   try:
    proc=stack._spawn('qdrant',argv,directory,('qdrant_http','qdrant_grpc'))
    record.update(pid=proc['pid'],create_time=proc['create_time'])
    endpoint='http://127.0.0.1:'+str(stack._ports['qdrant_http'])
    stack._wait(proc,endpoint+'/healthz')
    record['create']=request(case,'create',endpoint+'/collections/'+col,params,'PUT')
    record['get']=request(case,'get',endpoint+'/collections/'+col)
    record['get_exists']=record['get']['http_status']==200
   except Exception as fail:record['failure']=repr(fail)
   finally:
    try:stack.close();record['closed']=stack._closed and not stack.live_pids()
    except Exception as fail:record['close_failure']=repr(fail);record['closed']=False
    record['processes']=[{k:r.get(k) for k in ('name','pid','create_time','stopped')} for r in stack.processes]
    files=[p for p in case.rglob('*') if p.is_file()]
    record['longest_actual_file_path']=max((str(p) for p in files),key=len,default=None)
    record['longest_actual_file_path_characters']=max((len(str(p)) for p in files),default=0)
    record['file_manifest']=[bind(p) for p in files]
    logs=directory/'qdrant.stdout.log.gz'
    if logs.exists():
     with gzip.open(logs,'rt',encoding='utf-8',errors='replace') as f:record['error_log_lines']=[line.rstrip() for line in f if 'ERROR' in line][-8:]
    put(case/'case-result.json',record);results.append(record)
   stock=inventory(frozen_roots(BASE/'constraints-audit.json'));own=inventory([ROOT])
   if not record['closed'] or stock['errors'] or own['errors'] or stock['gate_bytes']+176*1024**2>=LIMITS['aggregate_early_bytes'] or own['gate_bytes']>=64*1024**2:
    raise RuntimeError('Probe closure/resource gate; stop next case')
 assert bind(BASE/'load-ledger.jsonl')==ledger,'Load ledger changed during functional probe'
 summary={'scope':'Qdrant-only-real-binary-emptyDB-functionality-no-business-load','source_failed_config':bind(source),'same_binary':ASSETS['qdrant'][1],
  'results':results,'ledger_before_after':ledger,'pure_load_seconds_added':0,
  'observation':'Compare actual statuses/paths only; MAX_PATH mechanism requires evidence, not assumed',
  'all_owned_processes_closed':all(r.get('closed') for r in results),'inventory':inventory([ROOT])}
 put(ROOT/'probe-result.json',summary)
 print(json.dumps({'cases':[{'case':r['case'],'storage_len':r['storage_path_characters'],'create':r.get('create',{}).get('http_status'),'get':r.get('get',{}).get('http_status'),'closed':r['closed'],'longest':r['longest_actual_file_path_characters']} for r in results],
  'receipt':bind(ROOT/'probe-result.json'),'pure_load_added':0},ensure_ascii=True))
if __name__=='__main__':main()
