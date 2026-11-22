"""Owned ABBA full-gateway short comparison; no services start without --run."""
import argparse
import copy
import ctypes
import datetime as dt
import gc
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import time
import traceback

RUN=Path(__file__).resolve().parent
OUT=RUN.parent
sys.path.insert(0,str(OUT))
import httpx
import psutil
from console_control_v5 import interrupt_owned_console
import local_compare as a

a.h.owned.interrupt_owned_console=interrupt_owned_console
DELIVERY=OUT.parent/'l3-tail-fix-20261113-01'
QUALIFIED=DELIVERY/'QUALIFIED.json'
FROZEN_INPUT=OUT/'aiperf-hit30-c64-20261112-01/on'
ORIGINAL_JUDGE=OUT/'aiperf-hit30-c64-20261112-01/mock_judge.py'
JUDGE=RUN/'mock_judge.py'
PROFILE_SHA='99e678278777885614efff9c8c44ca184c635ecdf1fdfea98de1fd69ff202fd1'
ORDER=[('baseline_r1','r1','baseline',None),('gateway_r1','r1','gateway','G1'),
       ('gateway_r2','r2','gateway','G2'),('baseline_r2','r2','baseline',None)]


def save(name,value):
    with (RUN/name).open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def relative_path(value,anchor):
    path=Path(value)
    return path.resolve() if path.is_absolute() else (anchor/path).resolve()


def load_profile(path):
    profile=a.read(path)
    if a.sha(path)!=PROFILE_SHA:raise ValueError('full profile differs from the frozen M0 identity')
    if profile.get('schema')!='routecache-full-c32-v1':raise ValueError('unknown full-profile schema')
    workload=profile['workload']
    for key,value in (('concurrency',32),('dispatch_seconds',60),('grace_seconds',120)):
        if workload[key]!=value:raise ValueError('workload differs from authorized C32/60s')
    if profile['options']!=profile['l3_options']:raise ValueError('profile options aliases differ')
    baseline,gateway=(profile['face_configs'][face] for face in ('baseline','gateway'))
    if baseline['cache']['enabled'] or baseline['cache']['l3']['enabled']:raise ValueError('baseline must disable cache')
    if gateway['cache']['read_only'] or not gateway['cache']['enabled'] or not gateway['cache']['l3']['enabled']:
        raise ValueError('gateway must use the frozen writable full-cache profile')
    if gateway['cache']['l3']['vector_store']['address']!='__OWNED_QDRANT_URL__':raise ValueError('unbound owned Qdrant placeholder required')
    if profile['cli_args']!={'baseline':['-routing=round_robin'],'gateway':[]}:raise ValueError('CLI face definitions differ')
    for key in ('MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE','MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS'):
        if str(profile['required_environment'][key])!='0':raise ValueError('test fixtures and diagnostics must be disabled')
    a.REQUIRED_ENVIRONMENT={key:str(value) for key,value in profile['required_environment'].items()}
    return profile


def load_template(path):
    template=a.read(path)
    receipt_path=relative_path(template['copy_receipt'],path.parent)
    receipt=a.read(receipt_path)
    if not all(receipt.get(key) is True for key in ('all_checks_pass','source_and_original_config_unchanged','ordinary_independent_copies','no_hardlinks')):
        raise ValueError('isolated ordinary-copy qualification failed')
    if receipt.get('services_started') is not False:raise ValueError('copies were previously started')
    stores=[]
    for name in ('G1','G2'):
        item=template[name];qualified=receipt['copies'][name]
        config=relative_path(item['config'],path.parent)
        storage=relative_path(item['storage'],path.parent)
        if not config.is_relative_to(RUN/'isolated'/name) or not storage.is_relative_to(RUN/'isolated'/name):
            raise ValueError('Qdrant config/storage must be inside this owned arm')
        if not storage.is_dir() or not config.is_file():raise ValueError('owned Qdrant copy is missing')
        if a.sha(config)!=qualified['config_sha256'] or item['command']!=qualified['command']:
            raise ValueError('Qdrant launch differs from isolated copy receipt')
        if item['command'][item['command'].index('--config-path')+1]!=str(config):raise ValueError('Qdrant command uses another config')
        settings=a.read(config)
        if settings['service']['host']!='127.0.0.1':raise ValueError('Qdrant must bind loopback')
        for key in ('storage_path','snapshots_path','temp_path'):
            value=Path(settings['storage'][key]).resolve()
            if not value.is_relative_to(RUN/'isolated'/name) or str(value)!=qualified['data_paths'][key]:
                raise ValueError('Qdrant data path escaped the qualified copy')
        if str(storage)!=settings['storage']['storage_path']:raise ValueError('template storage differs from config')
        item['url']=f"http://127.0.0.1:{settings['service']['http_port']}"
        item['ports']=[settings['service']['http_port'],settings['service']['grpc_port']]
        stores.append(storage)
    if stores[0]==stores[1]:raise ValueError('gateway arms must not share Qdrant storage')
    return template,receipt_path


def bind_config(config,url):
    if isinstance(config,dict):return {key:bind_config(value,url) for key,value in config.items()}
    if isinstance(config,list):return [bind_config(value,url) for value in config]
    return url if config=='__OWNED_QDRANT_URL__' else config


def source_inventory():
    return {name:a.sha(a.h.ROOT/name) for name in a.read(QUALIFIED)['source_sha256']}


def bank(url,collection):
    points=[];offset=None
    with httpx.Client(trust_env=False,timeout=120) as client:
        while True:
            body=dict(limit=512,with_payload=True,with_vector=True)
            if offset is not None:body['offset']=offset
            response=client.post(url+f'/collections/{collection}/points/scroll',json=body)
            response.raise_for_status();page=response.json()['result'];points.extend(page['points'])
            offset=page.get('next_page_offset')
            if offset is None:break
    digest=hashlib.sha256()
    for point in sorted(points,key=lambda value:str(value['id'])):
        digest.update(json.dumps(dict(id=point['id'],payload=point['payload']),sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
        digest.update(b'\n');digest.update(struct.pack('<512f',*point['vector']));digest.update(b'\n')
    result=dict(points=len(points),id_payload_float32_sha256=digest.hexdigest())
    del points;gc.collect()
    return result


def prepare_round(name,profile,url,binary_sha):
    root=RUN/name;root.mkdir()
    original=a.read(FROZEN_INPUT/'manifest.json')
    for filename,key in (('inputs.jsonl','inputs_sha256'),('labels.jsonl','labels_sha256')):
        if a.sha(FROZEN_INPUT/filename)!=original[key]:raise ValueError('frozen workload drift')
        shutil.copyfile(FROZEN_INPUT/filename,root/filename)
    configs={face:bind_config(profile['face_configs'][face],url) for face in ('baseline','gateway')}
    manifest=dict(schema='aiperf-full-c32-v1',round=name,collection=profile['collection'],
        options=profile['options'],configs=configs,cli_args=profile['cli_args'],
        gateway_sha256=binary_sha,mock_sha256=a.sha(a.MOCK),aiperf_executable_sha256=a.sha(a.AIPERF),
        inputs_sha256=original['inputs_sha256'],labels_sha256=original['labels_sha256'],
        positive_queries_sha256=original['positive_queries_sha256'],
        nodes=original['nodes'],concurrency=32,dispatch_seconds=60,grace_seconds=120,
        workload_records=65536,profile_sha256=PROFILE_SHA,full_config_binding='only owned Qdrant URL replaces placeholder')
    a.save(root/'manifest.json',manifest);a.save(root/'planned-configs.json',configs)
    return root,manifest


def dependency_commands():
    result=[]
    for item in a.read(OUT/'dependencies/processes.json'):
        if item['role'] not in ('embedding','reranker'):continue
        command=list(item['command']);command[command.index('-t')+1]='4'
        if command[command.index('-ngl')+1]!='0':raise ValueError('CPU-only BGE required')
        if '-tb' not in command:command.extend(['-tb','4'])
        elif command[command.index('-tb')+1]!='4':raise ValueError('BGE batch threads differ')
        result.append(dict(role=item['role'],command=command))
    result.append(dict(role='judge',command=[sys.executable,'-B','-u',str(JUDGE),'--host','127.0.0.1','--port','29115','--output',str(RUN/'judge')]))
    if {item['role'] for item in result}!={'embedding','reranker','judge'}:raise ValueError('shared dependency roles differ')
    return result


def start_owned(role,command,health_url,ports):
    a.free_ports(ports)
    log=(RUN/(role+'.log')).open('xb')
    env={key:value for key,value in os.environ.items() if not key.upper().startswith(('QDRANT__','LLAMA_ARG_'))}
    env.update(a.REQUIRED_ENVIRONMENT)
    env.update(MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='0',MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='0')
    try:
        process=subprocess.Popen(command,cwd=RUN,env=env,stdin=subprocess.DEVNULL,
             stdout=log,stderr=subprocess.STDOUT,**a.h.owned.hidden_console())
    except BaseException:
        log.close();raise
    save(role+'-started.json',dict(pid=process.pid,command=command,executable_sha256=a.sha(Path(command[0]))))
    try:
        deadline=time.monotonic()+120
        with httpx.Client(trust_env=False,timeout=2) as client:
            while time.monotonic()<deadline:
                if process.poll() is not None:raise RuntimeError(role+' exited during startup')
                try:
                    if client.get(health_url).status_code==200:return process,log
                except httpx.HTTPError:pass
                time.sleep(.2)
        raise TimeoutError(role+' health timeout')
    except BaseException:
        a.close_owned(process,log,RUN/(role+'-closed.json'));raise


def judge_status():
    with httpx.Client(trust_env=False,timeout=3) as client:
        response=client.get('http://127.0.0.1:29115/status');response.raise_for_status();return response.json()


def dependency_closed_cleanly(item):
    native={'embedding','reranker','G1-qdrant','G2-qdrant'}
    allowed=(0,3221225786) if item['role'] in native else (0,)
    return not item['forced'] and item['exit_code'] in allowed


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',type=Path,default=RUN/'full-profile.json')
    parser.add_argument('--qdrant-template',type=Path,default=RUN/'isolated/qdrant-template.json')
    parser.add_argument('--run',action='store_true')
    args=parser.parse_args()
    profile=load_profile(args.profile.resolve());template,copy_receipt=load_template(args.qdrant_template.resolve())
    qualified=a.read(QUALIFIED)
    a.GATEWAY=Path(qualified['binary']).resolve()
    if not a.GATEWAY.is_relative_to(DELIVERY.resolve()):
        raise ValueError('qualified candidate binary must be within this owned fix delivery')
    binary_sha=a.sha(a.GATEWAY)
    rejected=DELIVERY/'checks-01/QUALIFIED.original.json'
    if rejected.exists() and a.sha(QUALIFIED)==a.sha(rejected):
        raise ValueError('pre-review qualification was explicitly held; the reviewed replacement candidate is required')
    if qualified.get('all_checks_pass') is not True or binary_sha!=qualified['binary_sha256']:
        raise ValueError('gateway differs from the qualified tested binary')
    if a.sha(JUDGE)!=a.sha(ORIGINAL_JUDGE):raise ValueError('local judge differs from the sealed original EDU script')
    commands=dependency_commands()
    if not args.run:
        print(json.dumps(dict(state='PREPARED_ONLY',services_started=False,network_requests=0,
             profile_sha256=PROFILE_SHA,binary_sha256=binary_sha,order=[item[0] for item in ORDER],
             concurrency=32,dispatch_seconds=60,grace_seconds=120,qdrant_urls={key:template[key]['url'] for key in ('G1','G2')})))
        return
    if (RUN/'PROTOCOL.json').exists() or any((RUN/name).exists() for name in ('r1','r2')):
        raise FileExistsError('retain all previous artifacts; use a new qualified RUN and new copies')
    preflight=a.read(RUN/'judge-preflight-validation.json')
    if preflight.get('all_checks_pass') is not True or preflight.get('judge_sha256')!=a.sha(JUDGE):
        raise ValueError('local judge health/close preflight is missing or differs')
    before_source=source_inventory()
    if before_source!=qualified['source_sha256']:raise ValueError('source differs from qualified inventory')
    preserved=[OUT/name for name in ('aiperf_compare.py','harness.py','harness_v7.py',
         'final-v7-positive-queries.jsonl','epoch-v7/selected-profile.json','dependencies/processes.json',
         'dependencies/qdrant.yaml','final-v7-bank-before.json')]
    preserved.extend([QUALIFIED,JUDGE,ORIGINAL_JUDGE,RUN/'judge-preflight-validation.json',args.profile.resolve(),args.qdrant_template.resolve(),copy_receipt])
    for name in ('run.py','local_compare.py','report.py','full-profile.json','FULL_PROFILE.txt','PROTOCOL.json','execution.json','summary.json','runner-offline-validation.json'):
        preserved.append(OUT/'aiperf-full-c32-2round-20261113-01'/name)
    for folder in ('aiperf-hit30-c64-20261112-01','aiperf-enforce-c64-20261112-01'):
        for name in ('run.py','summary.json','execution.json','PROTOCOL.json'):
            preserved.append(OUT/folder/name)
    before_files={str(path):a.sha(path) for path in preserved}
    save('source-before.json',before_source);save('preserved-before.json',before_files)
    rounds={name:prepare_round(name,profile,template[qkey]['url'],binary_sha) for name,qkey in (('r1','G1'),('r2','G2'))}
    save('PROTOCOL.json',dict(schema='aiperf-full-c32-abba-v1',frozen_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
         runner_sha256=a.sha(Path(__file__)),local_compare_sha256=a.sha(RUN/'local_compare.py'),profile_sha256=PROFILE_SHA,
         binary_sha256=binary_sha,source_inventory_sha256=a.sha(RUN/'source-before.json'),
         mock_judge_sha256=a.sha(JUDGE),judge_script=str(JUDGE),original_judge_sha256=a.sha(ORIGINAL_JUDGE),
         judge_preflight_sha256=a.sha(RUN/'judge-preflight-validation.json'),qdrant_template_sha256=a.sha(args.qdrant_template),
         qdrant_copy_receipt_sha256=a.sha(copy_receipt),concurrency=32,dispatch_seconds=60,grace_seconds=120,
         order=[item[0] for item in ORDER],display_order=['B1','G1','G2','B2'],
         arm_directories={name:f'{round_name}/{face}' for name,round_name,face,_ in ORDER},
         frozen_manifests={name:a.sha(root/'manifest.json') for name,(root,_) in rounds.items()},
         dependency_commands=commands,full_profile=str(args.profile.resolve()),qdrant_template=str(args.qdrant_template.resolve()),
         baseline='same qualified gateway, all cache disabled and round_robin CLI; not direct backend',
         strict_arm_shutdown_gate='all AIPerf/gateway/Mock processes must exit0 without OS force; semantic_shutdown_failed rejects the arm',
         gateway='frozen full profile; fresh gateway/L1/L2 and independent writable cloned Qdrant per G arm',
         judge_mode='original received-order cyclic E/D/U with 20/35/50ms; no semantic or GT decisions',
         boundaries=['C32/60s authorized short comparison, not old C32/600s formal acceptance',
              'BGE/judge shared own processes across ABBA; warm state and judge phase carry between arms',
              'full profile differs from old read-only hit30 run; all HIT/MERGED answers audited against frozen exact GT',
              'overlap may perform discarded/canceled origin work, accounted separately from primary HTTP errors',
              'different-length sequential prefixes remain family balanced; no pool filtering or threshold tuning']))
    save('environment.json',dict(os=platform.platform(),python=sys.version,cpu_logical=psutil.cpu_count(),
         cpu_physical=psutil.cpu_count(logical=False),memory_available=psutil.virtual_memory().available,
         memory_total=psutil.virtual_memory().total,disk_free=psutil.disk_usage(str(RUN)).free))
    execution=dict(state='RUNNING',started_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    processes=[];closed=[];cleanup_errors=[];arms={}
    awake=ctypes.WinDLL('kernel32',use_last_error=True).SetThreadExecutionState
    awake.argtypes=[ctypes.c_uint32];awake.restype=ctypes.c_uint32
    execution['sleep_inhibition_acquired']=bool(awake(0x80000001))
    try:
        if not execution['sleep_inhibition_acquired']:raise RuntimeError('sleep inhibition unavailable')
        a.free_ports([28090,28181,28182,28333,28334,29115,*a.PORTS])
        health={'embedding':(28181,'/health'),'reranker':(28182,'/health'),'judge':(29115,'/health')}
        for item in commands:
            port,path=health[item['role']]
            process,log=start_owned(item['role'],item['command'],f'http://127.0.0.1:{port}{path}',[port])
            processes.append((item['role'],process,log));print(item['role']+': ready',flush=True)
        for name,round_name,face,qkey in ORDER:
            root,manifest=rounds[round_name];qprocess=qlog=None
            try:
                if qkey:
                    item=template[qkey];role=qkey+'-qdrant'
                    qprocess,qlog=start_owned(role,item['command'],item['url']+'/healthz',item['ports'])
                    a.h.Q=item['url']
                    before_bank=bank(item['url'],manifest['collection']);save(qkey+'-bank-before.json',before_bank)
                    if before_bank!=a.read(OUT/'final-v7-bank-before.json'):raise ValueError('cloned bank differs from frozen 33000 points')
                status_before=judge_status();save(name+'-judge-before.json',status_before)
                print(name+': fresh C32/60s arm',flush=True)
                a.run_arm(root,manifest,face)
                status_after=judge_status();save(name+'-judge-after.json',status_after)
                labels={row['session_id']:row for row in a.rows(root/'labels.jsonl')}
                arms[name]=a.analyze_arm(root,face,labels)
                if face=='gateway':
                    reuse=arms[name]['cache_after']['semantic_l3']['reuse_shadow']
                    actual=status_after['received']-status_before['received']
                    if not 0<=actual<=reuse['calls_reserved']<=profile['face_configs']['gateway']['cache']['l3']['reuse_shadow']['max_calls']:
                        raise RuntimeError('judge actual attempts exceed reserved per-gateway budget')
                    if reuse['active']!=0 or status_after['inflight']!=0:raise RuntimeError('judge work still active after arm')
                elif status_after['received']!=status_before['received']:raise RuntimeError('cache-off baseline called judge')
                if qkey:save(qkey+'-bank-after.json',bank(template[qkey]['url'],manifest['collection']))
                if not arms[name]['all_checks_pass']:raise RuntimeError(name+' raw/counter evidence checks failed')
            finally:
                if qprocess is not None:
                    path=RUN/(qkey+'-qdrant-closed.json')
                    a.close_owned(qprocess,qlog,path);closed.append(dict(role=qkey+'-qdrant',**a.read(path)))
        save('summary.json',dict(arms=arms,all_checks_pass=all(item['all_checks_pass'] for item in arms.values())))
        execution.update(state='PASS',all_checks_pass=True)
    except BaseException as error:
        execution.update(state='FAIL',error=str(error),traceback=traceback.format_exc())
        if not (RUN/'summary.json').exists():save('summary.json',dict(arms=arms,all_checks_pass=False))
        raise
    finally:
        for role,process,log in reversed(processes):
            try:
                path=RUN/(role+'-closed.json');a.close_owned(process,log,path)
                closed.append(dict(role=role,**a.read(path)))
            except BaseException as error:cleanup_errors.append(dict(role=role,error=str(error)))
        after_source=source_inventory();after_files={str(path):a.sha(path) for path in preserved}
        save('source-after.json',after_source);save('preserved-after.json',after_files)
        execution.update(owned_dependencies_closed=closed,cleanup_errors=cleanup_errors,
             cleanup_no_forced_dependencies=not cleanup_errors and len(closed)==5 and all(dependency_closed_cleanly(item) for item in closed),
             source_unchanged=before_source==after_source,prior_files_unchanged=before_files==after_files,
             binary_unchanged=a.sha(a.GATEWAY)==binary_sha,sleep_inhibition_released=bool(awake(0x80000000)),
             finished_utc=dt.datetime.now(dt.timezone.utc).isoformat())
        if not all(execution.get(key) for key in ('cleanup_no_forced_dependencies','source_unchanged','prior_files_unchanged','binary_unchanged','sleep_inhibition_released')):
            execution['state']='FAIL'
        save('execution.json',execution);print(json.dumps(execution,ensure_ascii=False),flush=True)
    if execution['state']!='PASS':raise RuntimeError('benchmark evidence/cleanup failed')


if __name__=='__main__':main()
