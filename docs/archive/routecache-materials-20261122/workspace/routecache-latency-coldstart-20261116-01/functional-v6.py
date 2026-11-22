"""Owned normal-Mock stack for existing functional suite; no performance claim."""
import hashlib, importlib.util, json, os, secrets, socket, subprocess, sys, time, traceback, urllib.request
from pathlib import Path
import psutil, yaml
sys.dont_write_bytecode = True
source = Path(sys.argv[1]).resolve(strict=True)
binary = Path(sys.argv[2]).resolve(strict=True)
root = Path(__file__).resolve().parent/'functional-v6'
root.mkdir(exist_ok=False)
ports = [9001,9002,19403,19490]
lock = root.parent.parent/'routecache-performance-runtime.lock.json'
owner = dict(pid=os.getpid(), root=str(root), created_unix=time.time(), purpose='latency-aware functional validation')
processes=[]; logs=[]; closures=[]; held=False

def save(name,value): (root/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(path):
    with Path(path).open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()
def free():
    result=[]
    for port in ports:
        with socket.socket() as sock:
            try: sock.bind(('127.0.0.1',port)); result.append(port)
            except OSError: pass
    return result
spec=importlib.util.spec_from_file_location('owned_stack',source/'deploy/final/local_stack.py')
owned=importlib.util.module_from_spec(spec); spec.loader.exec_module(owned)
key='sk-local-'+secrets.token_hex(12); admin='sk-admin-'+secrets.token_hex(12)
env=dict(os.environ, CGO_ENABLED='0', GOMAXPROCS='4', PYTHONUTF8='1', PYTHONIOENCODING='utf-8',
    MAAS_GATEWAY_PROJECT_ROOT=str(source), MAAS_GATEWAY_ARTIFACTS_ROOT=str(root/'artifacts'),
    GATEWAY_BASE='http://127.0.0.1:19490', GATEWAY_KEY=key, GATEWAY_ADMIN_KEY=admin,
    GATEWAY_MODEL='qwen2.5-14b-instruct')
env['PATH']=str(Path(sys.argv[3]).parent)+os.pathsep+env['PATH']
for name in ('temp','go-cache'): (root/name).mkdir()
env.update(TEMP=str(root/'temp'),TMP=str(root/'temp'),GOCACHE=str(root.parent.parent/'routecache-latency-aware-20261116-01/functional-v3/go-cache'),GOFLAGS='-p=4')
http=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def start(name,args):
    log=(root/(name+'.log')).open('xb'); logs.append(log)
    proc=subprocess.Popen([str(x) for x in args],cwd=source,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,**owned.hidden_console())
    processes.append((name,proc)); save('processes.json',[dict(role=n,pid=p.pid) for n,p in processes]); return proc
def ready(port,path,proc):
    deadline=time.monotonic()+30
    while time.monotonic()<deadline:
        if proc.poll() is not None: raise RuntimeError(f'{port} process exited {proc.returncode}')
        try:
            with http.open(f'http://127.0.0.1:{port}{path}',timeout=1) as response:
                if response.status==200: return
        except OSError: pass
        time.sleep(.2)
    raise TimeoutError(f'{port} readiness')
try:
    assert free()==ports,'A required functional-test port is occupied; existing processes untouched'
    with lock.open('x',encoding='utf-8') as stream: json.dump(owner,stream)
    held=True
    cfg=yaml.safe_load((source/'config/config.example.yaml').read_text(encoding='utf-8'))
    cfg['server']['listen']='127.0.0.1:19490'
    cfg['auth'].update(api_keys=[key],admin_api_keys=[admin],allow_admin_with_api_key=False,allow_anonymous=False,trusted_proxies=['127.0.0.1'])
    cfg['models'][1]['endpoints'][0]['url']='http://127.0.0.1:19403'
    cfg['cache']['l3']={'enabled':False}
    cfg['routing']['latency_aware']={'enabled':True,'wait_enabled':True,'early_feedback_enabled':True,'cold_start_enabled':True,'cold_coverage_enabled':True}
    cfg['routing']['queue'].update(enabled=True,retry_interval_ms=5)
    cfg['routing']['max_concurrency_per_instance']=200
    cfg['rate_limit'].update(enabled=True,tenants={'limit-demo':{'qps':3,'burst':2}})
    config=root/'config.json'; config.write_text(json.dumps(cfg,indent=2),encoding='utf-8')
    save('manifest.json',dict(scope='functional only, normal Mock base 50/100ms, TPOT 8/14ms, output 1..64, L3 off',source=str(source),
        gateway_sha256=sha(binary/'gateway.exe'),mock_sha256=sha(binary/'mock-backend.exe'),config_sha256=sha(config),
        controller_sha256=sha(__file__),suite_sha256=sha(source/'tests/run-all.ps1'),ports=ports))
    for i,port in enumerate(ports[:3]):
        model='deepseek-v3-33b' if i==2 else 'qwen2.5-14b-instruct'
        proc=start('mock-'+str(i),[binary/'mock-backend.exe','-addr',f'127.0.0.1:{port}','-node-id','functional-'+str(i),
            '-model-name',model,'-base-latency-ms','50' if i==0 else '100','-tpot-ms','8' if i==0 else '14',
            '-tokens-min','1','-tokens-max','64','-queue-threshold','16','-queue-slope-ms','40',
            '-max-queue-delay-ms','1500','-max-inflight','200'])
        ready(port,'/health',proc)
    gateway=start('gateway',[binary/'gateway.exe','-config',config]); ready(19490,'/healthz',gateway)
    print('FUNCTIONAL START: latency-aware ON, independent owned normal-Mock stack',flush=True)
    suite=start('run-all',['pwsh','-NoProfile','-File',source/'tests/run-all.ps1'])
    code=suite.wait(timeout=600)
    save('result.json',dict(exit_code=code,passed=code==0))
    print('FUNCTIONAL EXIT '+str(code),flush=True)
except BaseException:
    save('failure.json',dict(error=traceback.format_exc())); raise
finally:
    for name,proc in reversed(processes):
        receipt=dict(role=name,pid=proc.pid,forced=False)
        if proc.poll() is None:
            receipt['interrupt_helper_exit']=owned.interrupt_owned_console(proc.pid)
            try: proc.wait(timeout=25)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait(timeout=10); receipt['forced']=True
        receipt['exit_code']=proc.returncode; closures.append(receipt)
    for log in logs: log.close()
    if held and lock.exists() and json.loads(lock.read_text(encoding='utf-8'))==owner: lock.unlink()
    save('closed.json',dict(processes=closures,ports_free=free(),lease_released=not lock.exists()))
    assert free()==ports,'owned port not released'
