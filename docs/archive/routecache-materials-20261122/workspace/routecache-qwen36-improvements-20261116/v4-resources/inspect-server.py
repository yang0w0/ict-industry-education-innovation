"""Read-only capacity and process identity; never print credentials or prompts."""
import json,os,pathlib,subprocess,urllib.request

def emit(name,value):print(json.dumps({name:value},ensure_ascii=False),flush=True)
emit('cpu',{'visible':os.cpu_count(),'affinity':len(os.sched_getaffinity(0))})
for name in ['cpu.max','memory.max','memory.current']:
    p=pathlib.Path('/sys/fs/cgroup')/name
    if p.is_file():emit(name,p.read_text().strip())
try:
    r=subprocess.run(['nvidia-smi','--query-gpu=index,name,memory.total,memory.used,utilization.gpu','--format=csv'],capture_output=True,text=True,timeout=12)
    emit('gpu',{'exit':r.returncode,'output':r.stdout.strip()})
except Exception as e:emit('gpu_error',type(e).__name__)
flags={'-t','--threads','-tb','--threads-batch','-np','--parallel','-c','--ctx-size','--port','--host','--max-num-seqs','--gpu-memory-utilization','--max-model-len','-config','--config'}
for p in pathlib.Path('/proc').iterdir():
    if not p.name.isdigit():continue
    try:
        name=(p/'comm').read_text().strip()
        args=(p/'cmdline').read_bytes().decode(errors='replace').strip('\0').split('\0')
        if not any(x in name.lower() or any(x in a for a in args[:3]) for x in ['gateway','llama-server','vllm','qdrant','redis-server']):continue
        raw=(p/'stat').read_text();fields=raw[raw.rfind(')')+2:].split()
        options={arg:args[i+1] for i,arg in enumerate(args[:-1]) if arg in flags}
        emit('service',{'pid':int(p.name),'name':name,'start_ticks':fields[19],'exe':str((p/'exe').resolve()),'options':options})
        config=options.get('-config') or options.get('--config')
        if name=='gateway' and config:
            try:
                cfg=json.loads(pathlib.Path(config).read_text())
                l3=cfg.get('cache',{}).get('l3',{})
                emit('gateway_l3',{k:l3.get(k) for k in ['enabled','complete_lookup','max_concurrent_queries','complete_lookup_max_workflows','query_budget_ms']})
            except (ValueError,OSError):pass
    except (OSError,ValueError,IndexError):continue
for port,path in [(18191,'/health'),(18192,'/health'),(19001,'/health'),(19002,'/health'),(19003,'/health'),(19004,'/health')]:
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}',timeout=2) as response:emit('health',{'port':port,'status':response.status})
    except Exception as e:emit('health',{'port':port,'error':type(e).__name__})
emit('read_only_complete',True)
