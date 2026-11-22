import json,math,pathlib,re,sys,tarfile
PHASES={'queue':'request_queue_time_seconds','prefill':'request_prefill_time_seconds','decode':'request_decode_time_seconds','ttft':'time_to_first_token_seconds'}
def parse(text):
 out={}
 for line in text.splitlines():
  if line.startswith('#'):continue
  m=re.match(r'(\S+?)(?:\{([^}]*)\})?\s+([\deE+.-]+)(?:\s|$)',line)
  if not m:continue
  name,labels,value=m.groups(); labels=dict(re.findall(r'(\w+)="([^"]*)"',labels or ''))
  if labels.get('model_name')!='Qwen3.6-27B-INT4':continue
  key=(name,labels.get('le',''));out[key]=out.get(key,0)+float(value)
 return out
def delta(a,b):
 result={}
 for key,name in PHASES.items():
  name='vllm:'+name
  n=b.get((name+'_count',''),0)-a.get((name+'_count',''),0)
  s=b.get((name+'_sum',''),0)-a.get((name+'_sum',''),0)
  if n<=0 or s<0:result[key]={'valid':False};continue
  buckets=sorted((float(le),value-a.get((metric,le),0)) for (metric,le),value in b.items() if metric==name+'_bucket')
  lower=0;bounds=None
  for upper,count in buckets:
   if count<0:raise ValueError('counter reset')
   if count>=n*.99:bounds=[lower*1000,upper*1000 if math.isfinite(upper) else None];break
   lower=upper
  result[key]={'n':int(n),'mean_ms':s/n*1000,'p99_bucket_ms':bounds}
 return result
def summarize(read):
 return {role:{str(port):delta(parse(read(f'C64-{role}/prometheus/before-{port}.prom')),parse(read(f'C64-{role}/prometheus/after-{port}.prom'))) for port in [19011,19012,19013,19014]} for role in ['D','G']}
if __name__=='__main__':
 path=pathlib.Path(sys.argv[1])
 if path.is_dir():data=summarize(lambda n:(path/n).read_text())
 else:
  with tarfile.open(path) as t:data=summarize(lambda n:t.extractfile(n).read().decode())
 text=json.dumps(data,indent=2)
 if len(sys.argv)>2:pathlib.Path(sys.argv[2]).write_text(text)
 else:print(text)
