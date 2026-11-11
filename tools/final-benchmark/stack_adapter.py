"""Owned local Docker stack adapter. Bind resources in JSON; no bespoke hook code needed.

It never builds/deploys containers. Only explicitly named, owner-labelled containers
may be changed. Reset/readiness/drain checks are supplied with the rented stack.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import time
import urllib.request
import urllib.error
from urllib.parse import urlsplit

import core


def docker_info(name):
    p=subprocess.run(['docker','inspect',name],capture_output=True,timeout=10,check=True)
    if len(p.stdout)>2*1024*1024:
        raise ValueError('Docker inspect output limit')
    return json.loads(p.stdout)[0]


def owned(binding):
    inventory={name:docker_info(name) for name in binding['containers']}
    label=binding['owner_label']
    if not label['value'] or 'BIND_' in json.dumps(binding):
        raise ValueError('Stack binding is incomplete')
    for name,item in inventory.items():
        if item['Config'].get('Labels',{}).get(label['key'])!=label['value']:
            raise ValueError('Container not owned by this benchmark: '+name)
    return inventory


def request(step):
    headers={}
    if step.get('key_env'):
        headers['Authorization']='Bearer '+os.environ[step['key_env']]
    body=step.get('body')
    if body is not None:
        body=json.dumps(body).encode()
        headers['Content-Type']='application/json'
    req=urllib.request.Request(step['url'],data=body,headers=headers,method=step.get('method','GET'))
    try:
        response=urllib.request.urlopen(req,timeout=step.get('timeout_seconds',5))
    except urllib.error.HTTPError as exc:
        if exc.code not in step.get('allowed_status',[]):
            raise
        response=exc
    with response:
        data=response.read(2*1024*1024+1)
        if len(data)>2*1024*1024:
            raise ValueError('Lifecycle HTTP body limit')
        if response.status not in step.get('allowed_status',[step.get('status',200)]):
            raise ValueError('Lifecycle status mismatch')
        if 'metric_name' in step:
            from prometheus_client.parser import text_string_to_metric_families
            values=[s.value for family in text_string_to_metric_families(data.decode()) for s in family.samples
                    if s.name in step['metric_name']]
            present={s.name for family in text_string_to_metric_families(data.decode()) for s in family.samples}
            if not values or not set(step['metric_name']).issubset(present):
                raise ValueError('Required drain metric missing')
            return sum(values)
        return json.loads(data) if data.strip() and step.get('json_pointer') is not None else None


def step(binding, spec):
    if spec['container'] not in binding['containers']:
        raise ValueError('Action/check owner not declared')
    if 'url' in spec:
        u=urlsplit(spec['url'])
        if u.hostname not in ('127.0.0.1','localhost') or u.scheme!='http' or u.username or u.password:
            raise ValueError('Lifecycle HTTP actions require local published container ports')
        container=docker_info(spec['container'])
        ports={int(p['HostPort']) for entries in (container['NetworkSettings'].get('Ports') or {}).values()
               for p in (entries or [])}
        if u.port not in ports:
            raise ValueError('HTTP target is not a published port of the declared owned container')
        value=request(spec)
        if 'json_pointer' in spec:
            for part in spec['json_pointer'].strip('/').split('/') if spec['json_pointer'] else []:
                value=value[int(part)] if isinstance(value,list) else value[part.replace('~1','/').replace('~0','~')]
    else:
        # Restricted container operations only, never shell or arbitrary host execution.
        argv=spec['argv']
        if len(argv)<3 or argv[0]!='docker' or argv[1] not in ('start','stop','restart','exec') or argv[2]!=spec['container']:
            raise ValueError('Only explicit owned-container Docker actions are supported')
        p=subprocess.run(argv,capture_output=True,timeout=spec.get('timeout_seconds',20),check=True)
        if len(p.stdout)+len(p.stderr)>65536:
            raise ValueError('Lifecycle command output limit')
        value=p.stdout.decode().strip()
    if 'equals' in spec and value!=spec['equals']:
        raise ValueError('Lifecycle state check mismatch: '+spec.get('name','unnamed'))
    return {'name':spec.get('name','unnamed'),'container':spec['container'],'checked':True}


def execute(binding, action, role):
    info=owned(binding)
    evidence=[]
    section=binding['roles'][role]
    expected=section['topology']
    fronts=section['frontend_containers']
    if len(fronts)!=len(set(fronts)) or len(fronts)!=expected['frontend_replicas']:
        raise ValueError('Actual frontend replica inventory mismatch')
    # Compare the immutable launched config and command, not only a declared strategy.
    config_env='ROUTECACHE_BENCH_BASELINE_CONFIG' if role=='B' else 'ROUTECACHE_BENCH_GATEWAY_CONFIG'
    config_file=Path(os.environ[config_env])
    if not config_file.is_absolute() or core.sha(config_file)!=expected['frontend_config_sha256']:
        raise ValueError('Actual frontend configuration identity differs')
    import yaml
    runtime_config=yaml.safe_load(config_file.read_text(encoding='utf-8'))
    if runtime_config.get('cache',{}).get('enabled') is not expected['response_cache']:
        raise ValueError('Actual response-cache switch differs from B/G protocol')
    if role=='G':
        l3=runtime_config.get('cache',{}).get('l3',{})
        if l3.get('enabled') is not True or l3.get('mode')!='enforce':
            raise ValueError('Semantic-main optimized frontend must enable L3 enforce')
    for name in fronts:
        item=info[name]
        cmd=item['Config']['Cmd']
        if dataset_hash(cmd)!=expected['frontend_cmd_sha256']:
            raise ValueError('Actual frontend command differs')
        modes=[a.split('=',1)[1] for a in cmd if a.startswith('-routing=')]
        if '-routing' in cmd:
            modes.append(cmd[cmd.index('-routing')+1])
        if role=='B' and modes!=['round_robin']:
            raise ValueError('Baseline must explicitly launch round_robin mode')
        if role=='G' and modes and modes!=['dynamic']:
            raise ValueError('Optimized frontend cannot use baseline mode')
        # Bind the checked host config to the actual -config container path mount.
        config_args=[a.split('=',1)[1] for a in cmd if a.startswith('-config=')]
        if '-config' in cmd:
            config_args.append(cmd[cmd.index('-config')+1])
        if len(config_args)!=1:
            raise ValueError('Frontend must explicitly bind one configuration file')
        if not any(Path(m['Source']).resolve()==config_file.resolve() and m['Destination']==config_args[0]
                   for m in item.get('Mounts',[])):
            raise ValueError('Checked configuration is not the actual mounted frontend config')
    engines=binding['engine_containers']
    if len(engines)!=len(set(engines)) or len(engines)!=expected['engine']['backend_replicas']:
        raise ValueError('Actual backend replica inventory mismatch')
    for name in engines:
        item=info[name]
        if item['Config']['Cmd']!=expected['engine']['launch_args'] or item['Image']!=expected['engine']['image_digest']:
            raise ValueError('Actual engine launch command/image differs from frozen identity')
    checks=section['drain_checks']
    if len(checks)<section['topology']['engine']['backend_replicas']:
        raise ValueError('Every backend needs an actual drained-state check')
    if not set(engines).issubset({s['container'] for s in checks}):
        raise ValueError('Drain checks must cover every actual backend')
    # Drain before mutation as well as after measurement; no reset of busy engines.
    drain_deadline=time.monotonic()+binding['readiness_timeout_seconds']
    while True:
        try:
            for spec in checks:
                if spec.get('equals') not in (0,'0'):
                    raise ValueError('Drain checks must require zero')
                evidence.append(step(binding,spec))
            break
        except Exception:
            if time.monotonic()>=drain_deadline:
                raise
            time.sleep(1)
    if action=='prepare':
        if not section['reset_steps'] or not section['fresh_checks']:
            raise ValueError('Explicit reset steps and fresh-state checks required')
        for spec in section['reset_steps']:
            evidence.append(step(binding,spec))
        deadline=time.monotonic()+binding['readiness_timeout_seconds']
        while True:
            try:
                for spec in section['ready_checks']:
                    step(binding,spec)
                break
            except Exception:
                if time.monotonic()>=deadline:
                    raise
                time.sleep(1)
        for spec in section['fresh_checks']:
            evidence.append(step(binding,spec))
    if action=='finish':
        for spec in section.get('finish_steps',[]):
            evidence.append(step(binding,spec))
        return {'finished':True}

    info=owned(binding)
    expected=section['topology']
    for name in binding['engine_containers']:
        item=info[name]
        if item['Config']['Cmd']!=expected['engine']['launch_args'] or item['Image']!=expected['engine']['image_digest']:
            raise ValueError('Actual engine launch command/image differs from frozen identity')
        if not item['State']['Running']:
            raise ValueError('Engine is not running')
        evidence.append({'container':name,'cmd_sha256':dataset_hash(item['Config']['Cmd']),
                         'image':item['Image'],'container_id':item['Id']})

    for name in fronts:
        item=info[name]
        if (not item['State']['Running'] or item['HostConfig']['NanoCpus']!=int(expected['frontend_cpu_limit']*1e9)
                or item['HostConfig']['Memory']!=int(expected['frontend_memory_gib']*1024**3)):
            raise ValueError('Actual frontend resource limits differ')
        evidence.append({'container':name,'container_id':item['Id'],'cmd_sha256':dataset_hash(item['Config']['Cmd'])})
    return {'schema':'routecache-stack-receipt-v1','role':role,'owned':True,'fresh_state':action=='prepare',
            'active_requests':0,'observed_topology':expected,'evidence':evidence,
            'processes':{name:item['State']['Pid'] for name,item in info.items() if item['State']['Running']}}


def dataset_hash(value):
    from dataset import payload_hash
    return payload_hash(value)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('prepare','verify','finish'))
    args=p.parse_args()
    binding_path=Path(os.environ['ROUTECACHE_BENCH_STACK_BINDING'])
    if not binding_path.is_absolute():
        raise ValueError('External stack binding environment path must be absolute')
    binding=json.loads(binding_path.read_text(encoding='utf-8'))
    settings=json.loads(Path(os.environ['ROUTECACHE_BENCH_SETTINGS']).read_text(encoding='utf-8'))
    for role in ('B','G'):
        binding['roles'][role]['topology']=settings['topology'][role]
    result=execute(binding,args.action,os.environ['ROUTECACHE_BENCH_ROLE'])
    if args.action!='finish':
        core.write_json(Path(os.environ['ROUTECACHE_BENCH_STACK_RECEIPT']),result)


if __name__=='__main__':
    main()
