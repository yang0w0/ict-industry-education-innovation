from pathlib import Path
import json,time,urllib.request,urllib.parse,traceback,hashlib
ROOT=Path(__file__).resolve().parent
KEYS=json.loads((ROOT/'private-keys.json').read_text())
def save(x):
 x['updated_unix']=time.time();p=ROOT/'real-model-binding.json';q=p.with_suffix('.tmp');q.write_text(json.dumps(x,indent=2));q.replace(p);print(json.dumps(x),flush=True)
def req(port,path,body=None,method=None,key=None):
 h={'Content-Type':'application/json'}
 if key:h['Authorization']='Bearer '+key
 with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:'+str(port)+path,data=None if body is None else json.dumps(body).encode(),headers=h,method=method),timeout=5) as r:return json.load(r)
last=None;known=set();deadline=time.monotonic()+7200
save({'stage':'WAITING_REAL_ENGINE','gateway_port':18093,'engine_port':19001})
while time.monotonic()<deadline:
 try:
  data=req(19001,'/v1/models');models=data.get('data',[])
  ids=[x['id'] for x in models if x.get('id') in ('qwen3-4b-instruct-2507','qwen3.5-27b-fp8')]
  current=ids[0] if ids else None
  if current and current!=last:
   row={'name':current,'backend_model':current,'cache_revision':current+'-l3-isolated-20261116','max_context':8192,'endpoints':[{'id':'real-l3-'+hashlib.sha256(current.encode()).hexdigest()[:10],'url':'http://127.0.0.1:19001','weight':1,'metrics_adapter':'vllm'}]}
   result=req(18093,'/admin/models',row,key=KEYS['ADMIN']);known.add(current)
   for old in known-{current}:req(18093,'/admin/models?name='+urllib.parse.quote(old),method='DELETE',key=KEYS['ADMIN'])
   cfg=json.loads((ROOT/'gateway-l3.json').read_text());cfg['models']=[x for x in cfg['models'] if x['name'] not in known]+[row];tmp=ROOT/'gateway-l3.json.tmp';tmp.write_text(json.dumps(cfg,indent=2));tmp.replace(ROOT/'gateway-l3.json')
   save({'stage':'REAL_MODEL_REGISTERED','model':current,'gateway_port':18093,'l3_enabled':True,'mode':'enforce','inference_test':'NOT_RUN','original_gateway_modified':False});last=current
 except Exception as e:
  if last:save({'stage':'WAITING_ENGINE_RESTART','last_registered':last,'error_type':type(e).__name__})
 time.sleep(10)
save({'stage':'BOUNDED_WATCH_FINISHED','last_registered':last,'inference_test':'NOT_RUN'})
