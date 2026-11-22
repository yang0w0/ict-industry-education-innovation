import hashlib,json,os,subprocess,sys,time
from pathlib import Path
root=Path(__file__).resolve().parent
capacity=int(sys.argv[1]);assert capacity in [4,16]
label=f'pool-{capacity}'
out=root/(time.strftime('%Y%m%d-%H%M%S')+'-'+label);out.mkdir()
binary=root/'pool.test.exe'
frozen=json.loads((root/'frozen-workload.json').read_text(encoding='utf-8'))
assert hashlib.sha256(binary.read_bytes()).hexdigest()==frozen['binary_sha256']
env=os.environ.copy();env.update(ROUTECACHE_LOCAL_STRESS_OUT=str(out),ROUTECACHE_SERVICE_LIMITS='0',ROUTECACHE_SHARED_SLOTS=str(capacity),GOMAXPROCS='4')
command=[str(binary),'-test.run=^TestSemanticLocalMinuteStress$','-test.v','-test.timeout=100s']
receipt={'label':label,'shared_slots':capacity,'command':command,'frozen_workload':frozen,'server_accessed':False}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print('OUTPUT='+str(out),flush=True)
with (out/'go-test.log').open('w',encoding='utf-8') as log:
    p=subprocess.Popen(command,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace')
    for line in p.stdout:
        log.write(line);log.flush()
        if 'elapsed=' in line or line.startswith(('=== RUN','--- PASS','--- FAIL','FAIL','PASS')):print(line.rstrip(),flush=True)
    code=p.wait()
receipt['exit_code']=code
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print((out/'summary.json').read_text(encoding='utf-8') if (out/'summary.json').exists() else (out/'go-test.log').read_text(encoding='utf-8')[-4000:])
sys.exit(code)
