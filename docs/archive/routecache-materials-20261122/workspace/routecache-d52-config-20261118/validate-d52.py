"""Validate live topology and aggregate functional outcomes, not performance."""
import hashlib,json,pathlib,socket,time,urllib.request
import psutil
R=pathlib.Path(__file__).resolve().parent
cfg=json.loads((R/'runtime.json').read_text());assert socket.gethostname()==cfg['hostname']
def get(port,path,body=None):
 q=urllib.request.Request('http://127.0.0.1:'+str(port)+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(q,timeout=180) as response:
  raw=response.read();return json.loads(raw) if raw else None
nodes=[]
for s in [x for x in cfg['services'] if x['name'].startswith('vllm-')]:
 matches=[p for p in psutil.process_iter(['cmdline']) if p.info['cmdline']==s['args']];assert len(matches)==1
 p=matches[0];args=p.cmdline();env=p.environ()
 assert env['CUDA_VISIBLE_DEVICES']==s['env']['CUDA_VISIBLE_DEVICES']
 assert args[args.index('--max-num-seqs')+1]=='32'
 assert args[args.index('--max-model-len')+1]=='32768'
 assert args[args.index('--max-num-batched-tokens')+1]=='8192'
 models=get(s['port'],'/v1/models');assert models['data'][0]['max_model_len']==32768
 nodes.append({'port':s['port'],'pid':p.pid,'gpu_uuid':cfg['gpu_uuids'][int(env['CUDA_VISIBLE_DEVICES'])],'native_max_num_seqs':32,'context':32768,'batch_tokens':8192})
assert len(nodes)==4
for s in cfg['services']:
 with urllib.request.urlopen('http://127.0.0.1:'+str(s['port'])+s['health'],timeout=10) as response:assert response.status==200
correct=0
for port in [x['port'] for x in nodes]+[18080]:
 result=get(port,'/v1/chat/completions',{'model':'Qwen3.6-27B-INT4','messages':[{'role':'user','content':'Compute 17 + 25. Reply only with the integer.'}],'temperature':0,'max_tokens':32,'stream':False})
 choice=result['choices'][0]
 ok=choice['message']['content'].strip()=='42' and choice['finish_reason']=='stop';correct+=ok
assert correct==5
d={'passed':True,'hostname':socket.gethostname(),'nodes':nodes,'healthy_services':8,'smoke_correct':correct,'smoke_total':5,'functional_only':True,'target_40_30_verified':False,'unix':time.time()}
(R/'live-validation.json').write_text(json.dumps(d,indent=2));print(json.dumps(d))
