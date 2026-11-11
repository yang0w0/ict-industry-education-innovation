"""Read-only local host/process/GPU and HTTP metric sampling, separate from AIPerf."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
import urllib.request

import core


def http_json(url, key_env=None, timeout=2):
    headers = {}
    if key_env:
        key = os.environ.get(key_env)
        if not key:
            raise ValueError('Missing HTTP credential environment variable')
        headers['Authorization'] = 'Bearer ' + key
    req = urllib.request.Request(url,headers=headers)
    with urllib.request.urlopen(req,timeout=timeout) as response:
        return json.load(response)


def scrape(spec, timeout):
    """Parse bounded Prometheus responses; never store auth or arbitrary metric labels."""
    from prometheus_client.parser import text_string_to_metric_families
    headers = {}
    if spec.get('key_env'):
        headers['Authorization'] = 'Bearer ' + os.environ[spec['key_env']]
    try:
        request = urllib.request.Request(spec['url'],headers=headers)
        with urllib.request.urlopen(request,timeout=timeout) as response:
            body = response.read(4*1024*1024+1)
        if len(body)>4*1024*1024:
            raise ValueError('metrics_body_limit')
        values = []
        for family in text_string_to_metric_families(body.decode()):
            for s in family.samples:
                if s.name.startswith(('routecache_', 'vllm:', 'process_', 'python_gc_')):
                    labels = {k:str(v)[:128] for k,v in s.labels.items()
                              if k in ('le','model','model_name','backend','backend_id','instance','phase','reason',
                                       'class','status','cache_status','stream','layer','result','strategy','direction','generation')}
                    values.append({'name':s.name,'labels':labels,'value':s.value if math.isfinite(s.value) else None})
        present={s['name'] for s in values}
        missing=[group for group in spec.get('required_any',[]) if not any(n in present for n in group)]
        return {'name':spec['name'],'ok':not missing,'missing_families':missing,'samples':values}
    except Exception as exc:
        return {'name':spec['name'],'ok':False,'error':type(exc).__name__,'samples':None}


def gpu():
    exe = shutil.which('nvidia-smi')
    if not exe:
        return {'ok':False,'error':'nvidia_smi_missing','devices':None}
    try:
        p = subprocess.run([exe,'--query-gpu=index,utilization.gpu,memory.used,memory.total,power.draw,temperature.gpu',
                            '--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=3,check=True)
        devices = []
        for line in p.stdout.splitlines():
            fields = [x.strip() for x in line.split(',')]
            values = []
            for field in fields:
                try:
                    v = float(field)
                    values.append(v if math.isfinite(v) else None)
                except ValueError:
                    values.append(None)
            devices.append(dict(zip(('index','utilization_percent','used_mib','total_mib','power_w','temperature_c'),values)))
        return {'ok':bool(devices) and all(d['utilization_percent'] is not None and d['used_mib'] is not None for d in devices),
                'devices':devices,'scope':'whole GPU, not per-process GPU utilization'}
    except Exception as exc:
        return {'ok':False,'error':type(exc).__name__,'devices':None}


class Sampler:
    def __init__(self, cfg, out, disk_root):
        self.cfg, self.out, self.disk_root = cfg, Path(out), Path(disk_root)
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.error = None
        self.sample_count=0
        self.bad_samples=0
        self.thread = threading.Thread(target=self.run,daemon=True)

    def start(self):
        self.thread.start()
        if not self.ready.wait(15):
            raise RuntimeError('Sampler did not create first sample')
        self.guard()

    def guard(self):
        if self.error:
            raise RuntimeError('Sampler failed: '+self.error)
        if self.bad_samples and (self.sample_count==1 or self.bad_samples>=3):
            raise RuntimeError('Required resource/service observations unavailable')
        free = shutil.disk_usage(self.disk_root).free
        if free < self.cfg['minimum_free_gib'] * 1024**3:
            raise RuntimeError('Output disk free-space gate')

    def close(self):
        self.stop.set()
        self.thread.join(timeout=15)
        if self.thread.is_alive():
            raise RuntimeError('Sampler did not stop')
        self.guard()

    def run(self):
        import psutil
        processes = {}
        previous_trees={}
        try:
            for name, pid in self.cfg['processes'].items():
                processes[name] = psutil.Process(int(pid))
                processes[name].cpu_percent()
            psutil.cpu_percent()
            with self.out.open('x',encoding='utf-8') as out, ThreadPoolExecutor(max_workers=8) as pool:
                while not self.stop.is_set():
                    began = time.monotonic()
                    stamp = time.time_ns()
                    proc = {}
                    for name,p in list(processes.items()):
                        try:
                            if not p.is_running():
                                raise psutil.NoSuchProcess(p.pid)
                            mem = p.memory_info()
                            proc[name] = {'pid':p.pid,'created':p.create_time(),'rss_bytes':mem.rss,
                                          'cpu_percent_one_core':p.cpu_percent(),'threads':p.num_threads()}
                            members=[p]+p.children(recursive=True)
                            identities=set()
                            total_rss=total_cpu=0
                            for child in members:
                                identities.add((child.pid,child.create_time()))
                                total_rss+=child.memory_info().rss
                                total_cpu+=sum(child.cpu_times()[:2])
                            now=time.monotonic()
                            prev=previous_trees.get(name)
                            rate=(total_cpu-prev[0])/(now-prev[1])*100 if prev and prev[2]==identities and total_cpu>=prev[0] else None
                            proc[name].update(tree_rss_bytes=total_rss,tree_cpu_seconds=total_cpu,
                                              tree_cpu_percent_one_core=rate,tree_process_count=len(identities))
                            previous_trees[name]=(total_cpu,now,identities)
                        except psutil.Error as exc:
                            proc[name] = {'error':type(exc).__name__}
                    native = []
                    for p in psutil.Process().children(recursive=True):
                        try:
                            native.append({'pid':p.pid,'created':p.create_time(),'rss_bytes':p.memory_info().rss,
                                           'cpu_seconds':sum(p.cpu_times()[:2])})
                        except psutil.Error:
                            pass
                    metrics = list(pool.map(lambda s:scrape(s,self.cfg['http_timeout_seconds']),self.cfg['metrics']))
                    vm, net = psutil.virtual_memory(), psutil.net_io_counters()
                    disk = psutil.disk_io_counters()
                    row = {'at_unix_ns':stamp,'at_monotonic_ns':time.monotonic_ns(),
                           'cpu_percent_system':psutil.cpu_percent(),'memory_available_bytes':vm.available,
                           'memory_used_bytes':vm.used,'processes':proc,'native_descendants':native,
                           'network':{'received_bytes':net.bytes_recv,'sent_bytes':net.bytes_sent},
                           'disk':{'read_bytes':disk.read_bytes,'write_bytes':disk.write_bytes} if disk else None,
                           'free_bytes':shutil.disk_usage(self.disk_root).free,'gpu':gpu(),'metrics':metrics}
                    out.write(json.dumps(row,allow_nan=False)+'\n')
                    out.flush()
                    healthy=all(m['ok'] and m['samples'] for m in metrics) and (not self.cfg['require_gpu'] or row['gpu']['ok'])
                    self.sample_count+=1
                    self.bad_samples=0 if healthy else self.bad_samples+1
                    self.ready.set()
                    self.stop.wait(max(0,self.cfg['interval_seconds']-(time.monotonic()-began)))
        except BaseException as exc:
            self.error = type(exc).__name__
            self.ready.set()


def summarize_samples(file, start_ns, end_ns, cfg):
    from analyze import distribution
    all_rows = [json.loads(l) for l in Path(file).read_text(encoding='utf-8').splitlines() if l]
    rows = [r for r in all_rows if start_ns <= r['at_unix_ns'] <= end_ns]
    expected = max(1,(end_ns-start_ns)/1e9/cfg['interval_seconds'])
    ratio = min(1,len(rows)/expected)
    # Sample-point coverage plus max gap; not a claim of continuous hardware observation.
    times = sorted([start_ns]+[r['at_unix_ns'] for r in rows]+[end_ns])
    max_gap = max((b-a)/1e9 for a,b in zip(times,times[1:])) if len(times)>1 else None
    metrics_coverage = {s['name']:sum(any(m['name']==s['name'] and m['ok'] and m['samples'] for m in r['metrics']) for r in rows)/len(rows)
                        if rows else 0 for s in cfg['metrics']}
    gpu_coverage = sum(r['gpu']['ok'] for r in rows)/len(rows) if rows else 0
    process_coverage = {name:sum('error' not in r['processes'].get(name,{'error':'missing'}) for r in rows)/len(rows)
                        if rows else 0 for name in cfg['processes']}
    missing = []
    threshold = cfg['minimum_coverage']
    if ratio<threshold or max_gap is None or max_gap>cfg['interval_seconds']*3:
        missing.append('resource_sample_coverage')
    if any(v<threshold for v in metrics_coverage.values()):
        missing.append('service_metric_coverage')
    if any(v<threshold for v in process_coverage.values()):
        missing.append('process_sample_coverage')
    if cfg['require_gpu'] and gpu_coverage<threshold:
        missing.append('gpu_sample_coverage')
    first, last = (rows[0],rows[-1]) if rows else ({},{})
    seconds = (last.get('at_unix_ns',0)-first.get('at_unix_ns',0))/1e9
    result = {'sample_points':len(rows),'point_coverage':ratio,'maximum_gap_seconds':max_gap,
              'gpu_valid_ratio':gpu_coverage,'metrics_valid_ratio':metrics_coverage,'process_valid_ratio':process_coverage,
              'validity_failures':missing,'cpu_percent':distribution([r['cpu_percent_system'] for r in rows]),
              'available_memory_bytes':distribution([r['memory_available_bytes'] for r in rows]),
              'notes':['CPU samples are interval estimates; GPU/memory are discrete points.',
                       'Network/disk counters include other processes; deltas do not establish causality.']}
    result['processes'] = {name:{'rss_bytes':distribution([r['processes'].get(name,{}).get('rss_bytes') for r in rows]),
                                 'cpu_percent_one_core':distribution([r['processes'].get(name,{}).get('cpu_percent_one_core') for r in rows]),
                                 'tree_rss_bytes':distribution([r['processes'].get(name,{}).get('tree_rss_bytes') for r in rows]),
                                 'tree_cpu_percent_one_core':distribution([r['processes'].get(name,{}).get('tree_cpu_percent_one_core') for r in rows])}
                           for name in cfg['processes']}
    result['gpus'] = {str(idx):{'utilization_percent':distribution([d['utilization_percent'] for r in rows for d in (r['gpu'].get('devices') or []) if d['index']==idx]),
                               'used_mib':distribution([d['used_mib'] for r in rows for d in (r['gpu'].get('devices') or []) if d['index']==idx])}
                       for idx in {d['index'] for r in rows for d in (r['gpu'].get('devices') or [])}}
    result['counter_rates'] = {}
    for group in ('network','disk'):
        for key in (first.get(group) or {}):
            a,b = first[group][key], (last.get(group) or {}).get(key)
            result['counter_rates'][group+'.'+key+'_per_second'] = (b-a)/seconds if b is not None and b>=a and seconds>0 else None
    # Preserve endpoint-specific counter deltas/gauge summaries, including bucket/count/sum.
    families={}
    for r in rows:
        for endpoint in r['metrics']:
            for s in endpoint.get('samples') or []:
                key=endpoint['name']+'|'+s['name']+'|'+json.dumps(s['labels'],sort_keys=True)
                families.setdefault(key,[]).append(s['value'])
    result['service_series']={k:{'samples':len(v),'first':v[0],'last':v[-1],
                                  'delta':v[-1]-v[0] if v[-1] is not None and v[0] is not None and v[-1]>=v[0] else None,
                                  'distribution':distribution(v)} for k,v in families.items()}
    result['notes'].append('Series delta is meaningful only for counters without reset. Histogram quantiles are approximate; do not add stage P99s.')
    return result


LOG_STRING_FIELDS={'event','request_id','backend_id','backend','model','cache_status','cache_layer','strategy',
                   'code','outcome','reason','input_class','output_class','delivery_mode'}


def log_offsets(specs,role):
    offsets={}
    for spec in specs:
        if role not in spec.get('roles',['B','G']):
            continue
        raw=os.environ[spec['path_env']] if spec.get('path_env') else spec['path']
        if spec.get('path_env') and not Path(raw).is_absolute():
            raise ValueError('External log environment path must be absolute')
        p=core.path(raw)
        if not p.exists():
            raise ValueError('Required access log missing')
        offsets[str(p)]=p.stat().st_size
    return offsets


def collect_logs(offsets,out,request_ids,maximum_bytes=64*1024*1024):
    from analyze import distribution
    rows,malformed,rotated=0,0,False
    joined=set()
    fields={}
    with Path(out).open('x',encoding='utf-8') as dest:
        for source,offset in offsets.items():
            p=Path(source)
            if not p.exists() or p.stat().st_size<offset:
                rotated=True
                continue
            with p.open('rb') as stream:
                stream.seek(offset)
                body=stream.read(maximum_bytes+1)
            if len(body)>maximum_bytes:
                raise ValueError('Access log capture budget exceeded')
            for line in body.splitlines():
                try:
                    obj=json.loads(line)
                except (ValueError,UnicodeDecodeError):
                    malformed+=1
                    continue
                if str(obj.get('request_id','')) not in request_ids:
                    continue
                safe={}
                for k,v in obj.items():
                    if k in LOG_STRING_FIELDS and isinstance(v,(str,int)):
                        safe[k]=str(v)[:128]
                    elif isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v):
                        if k.endswith(('_ms','_ns','_tokens')) or k in ('status','completion_tokens','prompt_tokens','gen_ms','attempts','retries'):
                            safe[k]=v
                            fields.setdefault(k,[]).append(v)
                rid=safe.get('request_id')
                if rid in request_ids:
                    joined.add(rid)
                if safe:
                    dest.write(json.dumps(safe,ensure_ascii=False)+'\n')
                    rows+=1
    return {'sanitized_rows':rows,'malformed_lines':malformed,'rotation_or_truncation':rotated,
            'joined_request_ids':len(joined),'request_ids':len(request_ids),
            'join_ratio':len(joined)/len(request_ids) if request_ids else None,
            'numeric_fields':{k:distribution(v) for k,v in fields.items()},
            'notes':'Only allowlisted strings and numeric timings/counts retained. Warmup logs may be present; join IDs select measurement.'}
