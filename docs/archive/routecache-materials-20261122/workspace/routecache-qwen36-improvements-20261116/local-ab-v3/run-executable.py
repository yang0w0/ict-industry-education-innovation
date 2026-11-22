import hashlib,json,os,subprocess,sys,time
from pathlib import Path
root=Path(__file__).resolve().parent
label=sys.argv[1]
out=root/(time.strftime('%Y%m%d-%H%M%S')+'-'+label)
out.mkdir()
binary=root/(label+'.test.exe')
env=os.environ.copy()
env['ROUTECACHE_LOCAL_STRESS_OUT']=str(out)
env['ROUTECACHE_SERVICE_LIMITS']='1' if label=='v3-service' else '0'
command=[str(binary),'-test.run=^TestSemanticLocalMinuteStress$','-test.v','-test.timeout=100s']
receipt={'command':command,'label':label,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'workload':{'concurrency':64,'duration_seconds':60,'model_slots':4,'embedding_ms':40,'rerank_ms':80,'service_parallelism_each':1},'server_accessed':False}
receipt['frozen_workload']=json.loads((root/'frozen-workload.json').read_text(encoding='utf-8'))
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
with (out/'go-test.log').open('w',encoding='utf-8') as log:
    p=subprocess.Popen(command,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace')
    for line in p.stdout:
        log.write(line);log.flush()
        if 'elapsed=' in line or line.startswith(('=== RUN','--- PASS','--- FAIL','FAIL','PASS')): print(line.rstrip(),flush=True)
    code=p.wait()
receipt['exit_code']=code
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
if (out/'summary.json').exists(): print((out/'summary.json').read_text(encoding='utf-8'))
else: print((out/'go-test.log').read_text(encoding='utf-8')[-4000:])
print('OUTPUT='+str(out),flush=True)
sys.exit(code)
