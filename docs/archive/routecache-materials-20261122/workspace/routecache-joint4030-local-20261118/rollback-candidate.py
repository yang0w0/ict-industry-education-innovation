"""Restore only this deployment's exact binary/config/process; keep backups."""
import fcntl,hashlib,json,os,pathlib,shutil,subprocess,time,urllib.request
import psutil

R=pathlib.Path(__file__).resolve().parent
receipt=json.loads((R/'deployment-receipt.json').read_text())
D=pathlib.Path(receipt['deployment_root'])
assert D.is_absolute() and receipt['stage']=='DEPLOYED'
lock=(D.parent/'routecache-real4-performance.lock').open('a+')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
binary=D/'gateway-latest';config=D/'config/gateway-l3.yaml';backup=R/'backup'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(binary)==receipt['new_binary_sha256'] and sha(config)==receipt['new_config_sha256']
assert sha(backup/'gateway')==receipt['old_binary_sha256'] and sha(backup/'gateway.yaml')==receipt['old_config_sha256']
process=psutil.Process(receipt['new_pid'])
assert process.create_time()==receipt['new_create_time']
assert process.cmdline()==[str(binary),'-config',str(config)]
for port in [19011,19012,19013,19014]:
 with urllib.request.urlopen(f'http://127.0.0.1:{port}/metrics',timeout=10) as response:raw=response.read().decode()
 values=[float(line.split()[-1]) for line in raw.splitlines() if line.startswith(('vllm:num_requests_running{','vllm:num_requests_waiting{'))]
 assert len(values)>=2 and all(value==0 for value in values),'Drain workload before rollback'
env=json.loads((R/'private-process-environment.json').read_text())
subprocess.run([str(backup/'gateway'),'-config',str(backup/'gateway.yaml'),'-check-config'],env=env,check=True,timeout=30)
process.terminate();process.wait(timeout=45)
shutil.copy2(backup/'gateway',D/'gateway-latest.rollback');os.replace(D/'gateway-latest.rollback',binary)
shutil.copy2(backup/'gateway.yaml',D/'config/gateway-l3.yaml.rollback');os.replace(D/'config/gateway-l3.yaml.rollback',config)
with (R/'manual-rollback.log').open('ab') as log:
 p=subprocess.Popen([str(binary),'-config',str(config)],cwd=receipt['original_cwd'],env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
for _ in range(100):
 if p.poll() is not None:raise RuntimeError('Rollback gateway exited; original files already restored')
 try:
  with urllib.request.urlopen('http://127.0.0.1:18080/healthz',timeout=2) as response:assert response.status==200
  break
 except OSError:time.sleep(.2)
else:raise TimeoutError('Rollback health timeout; original files already restored')
receipt.update(stage='ROLLED_BACK',rollback_pid=p.pid,rollback_unix=time.time())
(R/'deployment-receipt.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps({'stage':'ROLLED_BACK','binary_sha256':sha(binary),'config_sha256':sha(config),'pid':p.pid}))
