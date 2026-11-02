#!/usr/bin/env python3
"""Private CPU L3 lifecycle. Never discovers, adopts or stops another instance."""
import sys
sys.dont_write_bytecode=True
import argparse
from contextlib import contextmanager
import errno
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import signal
import socket
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from install_resources import digest,verify


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True);temporary=path.with_name(path.name+'.new')
    temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');temporary.replace(path)


@contextmanager
def operation(state):
    if platform.system()!='Linux':raise ValueError('CPU L3 runtime requires Linux x64')
    import fcntl
    with (state/'operation.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError('This L3 instance already has a lifecycle operation')
        yield


def process_identity(pid):
    try:
        raw=Path('/proc',str(pid),'stat').read_text();fields=raw[raw.rfind(')')+2:].split()
        return {'start_ticks':fields[19],'executable':str(Path('/proc',str(pid),'exe').resolve(strict=True)),'process_group':os.getpgid(pid)}
    except (FileNotFoundError,ProcessLookupError):return None


def owned(record):
    actual=process_identity(record['pid'])
    if actual is None:return False
    return actual['start_ticks']==record['start_ticks'] and actual['executable']==record['executable'] and actual['process_group']==record['pid']


def group_snapshot(group):
    members=[]
    for item in Path('/proc').iterdir():
        if not item.name.isdigit():continue
        try:
            raw=(item/'stat').read_text();fields=raw[raw.rfind(')')+2:].split()
            if int(fields[2])!=group:continue
            members.append({'pid':int(item.name),'state':fields[0],'start_ticks':fields[19],
                            'identity':process_identity(int(item.name))})
        except (FileNotFoundError,PermissionError,ProcessLookupError):continue
    return members


def socket_snapshot(ports):
    entries=[];errors=[]
    for table in ('tcp','tcp6'):
        try:
            with Path('/proc/net',table).open() as source:
                next(source,None)
                for line in source:
                    fields=line.split()
                    if len(fields)<10:continue
                    port=int(fields[1].rsplit(':',1)[1],16)
                    if port in ports:
                        entries.append({'table':table,'port':port,'local':fields[1],'remote':fields[2],
                                        'state':fields[3],'inode':fields[9]})
        except (OSError,ValueError) as error:errors.append(table+':'+type(error).__name__)
    inodes={row['inode'] for row in entries if row['inode']!='0'};owners=[]
    if inodes:
        for item in Path('/proc').iterdir():
            if not item.name.isdigit():continue
            try:
                found=set()
                for fd in (item/'fd').iterdir():
                    try:target=os.readlink(fd)
                    except (FileNotFoundError,PermissionError):continue
                    if target.startswith('socket:[') and target[8:-1] in inodes:found.add(target[8:-1])
                if found:owners.append({'pid':int(item.name),'identity':process_identity(int(item.name)),'inodes':sorted(found)})
            except (FileNotFoundError,PermissionError,ProcessLookupError):continue
    return {'entries':entries,'owners':owners,'errors':errors}


def boot_identity():
    return Path('/proc/sys/kernel/random/boot_id').read_text().strip()


def append_evidence(state,name,entry):
    path=state/name
    history=json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
    save(path,(history+[entry])[-8:])


def confirmed_stop(config,state,port=None):
    path=state/'confirmed-stop.json'
    if not path.exists():return False
    value=json.loads(path.read_text(encoding='utf-8'))
    if value.get('schema')!='routecache_l3_confirmed_stop_v1' or value.get('instance_id')!=config['instance_id'] or value.get('ports')!=config['ports']:return False
    if port is not None and port not in value.get('owned_listener_ports',[]):return False
    same_models=value.get('model_asset_sha256')==config['model_asset_sha256']
    if not same_models:return False
    # start() has already verified the current directory against its external
    # manifest anchor. An identical payload may move to a new install path.
    if value.get('resource_manifest_sha256')!=config['resource_manifest_sha256']:
        transition_path=state/'upgrade-transition.json'
        if not transition_path.exists():return False
        transition=json.loads(transition_path.read_text(encoding='utf-8'))
        expected={'schema':'routecache_l3_upgrade_transition_v1','instance_id':config['instance_id'],'ports':config['ports'],
                  'from_resources':value['resources'],'from_manifest_sha256':value['resource_manifest_sha256'],
                  'to_resources':config['resources'],'to_manifest_sha256':config['resource_manifest_sha256'],
                  'model_asset_sha256':config['model_asset_sha256']}
        if transition!=expected:return False
    if value.get('boot_id')!=boot_identity() or not 0<=time.monotonic()-value.get('stopped_monotonic',-1000)<=300:return False
    records=value.get('processes',[])
    return bool(records) and all(not owned(record) and not any(p['state']!='Z' for p in group_snapshot(record['pid'])) for record in records)


def request(url,body=None,method=None,timeout=3):
    raw=None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(url,data=raw,method=method,headers={'Content-Type':'application/json'}),timeout=timeout) as response:
        data=response.read(4*1024*1024+1)
        if len(data)>4*1024*1024:raise ValueError('Dependency response exceeds bound')
        if response.status!=200:raise ValueError('Dependency returned non-success status')
        try:return json.loads(data)
        except ValueError:return {'status':'ok'}


def load(state):
    config=json.loads((state/'instance.json').read_text(encoding='utf-8'))
    if config.get('schema')!='routecache_cpu_l3_instance_v1' or config.get('state_dir')!=str(state.resolve()):raise ValueError('Invalid L3 instance ownership')
    return config


def configure(resources,state,anchor,port):
    if not resources.is_absolute() or not state.is_absolute():raise ValueError('Absolute resource and state paths required')
    resources=resources.resolve();state=state.resolve()
    if not state.is_absolute() or state.exists() or state.is_relative_to(resources) or port<1024 or port>65531:raise ValueError('Use a new absolute state directory outside resources and a valid base port')
    manifest=verify(resources,anchor)
    if manifest.get('profile')!='cpu-l3':raise ValueError('CPU engine alone lacks Qdrant/embedding/reranker assets')
    state.mkdir(parents=True);(state/'logs').mkdir()
    identity='acceptance_l3_'+uuid.uuid4().hex
    config={'schema':'routecache_cpu_l3_instance_v1','instance_id':identity,'state_dir':str(state),'resources':str(resources),
            'resource_manifest_sha256':anchor,'source_commit':manifest['source_commit'],
            'ports':{'qdrant':port,'qdrant_grpc':port+1,'embedding':port+2,'reranker':port+3},
            'collection':identity,'knowledge_revision':identity,'device':'cpu','threads':2,
            'safe_score_threshold':0.92,'safe_score_margin':0.08,'query_budget_ms':45,
            'model_asset_sha256':{a['id']:a['sha256'] for a in manifest['assets'] if a['id'] in ('embedding','reranker')}}
    save(state/'instance.json',config);save(state/'processes.json',{'instance_id':identity,'processes':[]})
    qdrant={'log_level':'WARN','telemetry_disabled':True,
            'storage':{'storage_path':str(state/'qdrant/storage'),'snapshots_path':str(state/'qdrant/snapshots'),'temp_path':str(state/'qdrant/temp'),
                       'performance':{'max_search_threads':2,'optimizer_cpu_budget':1},
                       'optimizers':{'max_optimization_threads':1}},
            'service':{'host':'127.0.0.1','http_port':port,'grpc_port':port+1}}
    # JSON is a YAML subset: this does not introduce a PyYAML runtime dependency.
    save(state/'qdrant.yaml',qdrant)
    overlay={'cache':{'l3':{'enabled':True,'mode':'enforce','knowledge_revision':identity,
        'context_window_tokens':32768,'chunk_tokens':2048,'chunk_overlap_tokens':256,
        'dense_candidates':20,'sparse_candidates':20,'fused_candidates':10,'rerank_candidates':2,
        'query_budget_ms':45,'profile_queue_capacity':1024,'max_entries':10000,'ttl_seconds':86400,'shadow_sample_ratio':1,
        'score':{'question':0.35,'evidence':0.35,'session':0.15,'slots':0.15,'threshold':0.92,'margin':0.08},
        'stage1':{'enabled':False},
        'embedding':{'endpoint':f'http://127.0.0.1:{port+2}/v1/embeddings','model':'BAAI/bge-small-zh-v1.5','api_key':'','timeout_ms':60},
        'reranker':{'endpoint':f'http://127.0.0.1:{port+3}/rerank','model':'BAAI/bge-reranker-base','api_key':'','timeout_ms':200},
        'vector_store':{'driver':'qdrant','address':f'http://127.0.0.1:{port}','collection':identity,'api_key':''}}}}
    save(state/'gateway-l3-overlay.json',overlay)
    return {'configured':True,'instance_id':identity,'state_dir':str(state),'collection':identity,'ports':config['ports'],
            'resource_manifest_sha256':anchor,'next':'start; health; explicit probe; merge owned gateway overlay'}


def specs(config):
    root=Path(config['resources']);ports=config['ports'];server=root/'native/llamacpp/llama-server'
    return [
      ('qdrant',[root/'native/qdrant/qdrant','--config-path',Path(config['state_dir'])/'qdrant.yaml'],f"http://127.0.0.1:{ports['qdrant']}/readyz"),
      ('embedding',[server,'-m',root/'models/bge-small-zh-v1.5-f16.gguf','--host','127.0.0.1','--port',str(ports['embedding']),'--embedding','-c','2048','-np','1','-t','2','-ngl','0','--no-webui'],f"http://127.0.0.1:{ports['embedding']}/health"),
      ('reranker',[server,'-m',root/'models/bge-reranker-base-q4_k_m.gguf','--host','127.0.0.1','--port',str(ports['reranker']),'--reranking','-c','1024','-np','1','-t','2','-ngl','0','--no-webui'],f"http://127.0.0.1:{ports['reranker']}/health")]


def current(state):
    value=json.loads((state/'processes.json').read_text(encoding='utf-8'))
    if value.get('instance_id')!=load(state)['instance_id']:raise ValueError('Process ledger belongs to another L3 instance')
    return value['processes']


def health(state):
    config=load(state);records=current(state);by_name={p['name']:p for p in records};components=[]
    for name,args,url in specs(config):
        record=by_name.get(name);ready=False;reason='not_started'
        if record:
            if owned(record):
                try:request(url,timeout=2);ready=True;reason=''
                except Exception as error:reason='health_'+type(error).__name__
            else:reason='owned_process_exited_or_identity_changed'
        components.append({'name':name,'state':'ready' if ready else 'unavailable','reason':reason,'pid':record['pid'] if record else None})
    return {'schema':'routecache_l3_health_v1','configured':True,'state':'ready' if all(c['state']=='ready' for c in components) else 'unavailable',
            'instance_id':config['instance_id'],'collection':config['collection'],'knowledge_revision':config['knowledge_revision'],
            'resource_manifest_sha256':config['resource_manifest_sha256'],'source_commit':config['source_commit'],'device':'cpu',
            'components':components,'missing_dependencies':[c['name']+':'+c['reason'] for c in components if c['state']!='ready'],
            'score_threshold':0.92,'score_margin':0.08,'query_budget_ms':45,'actual_hit_layer_source':'gateway X-Cache-Layer only'}


def stop_inner(state):
    config=load(state);records=current(state)
    before=[{'name':r['name'],'record':r,'members':group_snapshot(r['pid'])} for r in records]
    sockets_before=socket_snapshot(set(config['ports'].values())) if records else None
    for record in records:
        if process_identity(record['pid']) is not None and not owned(record):raise ValueError('Refused to stop a recycled/unowned process')
    for record in reversed(records):
        if not owned(record):continue
        os.killpg(record['pid'],signal.SIGTERM)
        deadline=time.monotonic()+12
        while owned(record) and time.monotonic()<deadline:time.sleep(.1)
        if owned(record):
            os.killpg(record['pid'],signal.SIGKILL)
            deadline=time.monotonic()+3
            while owned(record) and time.monotonic()<deadline:time.sleep(.05)
            if owned(record):raise ValueError('Owned L3 process exit remains unconfirmed; process ledger retained')
        try:os.waitpid(record['pid'],os.WNOHANG)
        except ChildProcessError:pass
    after=[{'name':r['name'],'record':r,'members':group_snapshot(r['pid'])} for r in records]
    if records:
        owned_pids={p['pid'] for component in before for p in component['members'] if p['state']!='Z'}
        owned_inodes={inode for owner in sockets_before['owners'] if owner['pid'] in owned_pids for inode in owner['inodes']}
        listener_ports=sorted({row['port'] for row in sockets_before['entries'] if row['state']=='0A' and row['inode'] in owned_inodes})
        detail={'instance_id':config['instance_id'],'ports':config['ports'],'before':before,'after':after,
                'sockets_before_stop':sockets_before,'sockets_after_stop':socket_snapshot(set(config['ports'].values()))}
        append_evidence(state,'stop-evidence.json',detail)
        if any(p['state']!='Z' for component in after for p in component['members']):
            raise ValueError('Owned process group still has live members; ledger retained for inspection')
        save(state/'confirmed-stop.json',{'schema':'routecache_l3_confirmed_stop_v1','instance_id':config['instance_id'],
             'ports':config['ports'],'processes':records,'boot_id':boot_identity(),'stopped_monotonic':time.monotonic(),
             'stopped_unix':time.time(),'resource_manifest_sha256':config['resource_manifest_sha256'],
             'resources':config['resources'],'model_asset_sha256':config['model_asset_sha256'],'owned_listener_ports':listener_ports})
    save(state/'processes.json',{'instance_id':load(state)['instance_id'],'processes':[]})
    save(state/'health.json',health(state))


def reserve_ports(ports,config=None,state=None):
    reservations=[];deadline=time.monotonic()+90;events=[]
    try:
        for port in ports:
            sock=socket.socket();reservations.append(sock)
            # This does not share a listener: SO_REUSEPORT stays disabled.
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            waiting=None
            while True:
                try:sock.bind(('127.0.0.1',port));break
                except OSError as error:
                    snapshot=socket_snapshot({port})
                    if waiting is None:
                        waiting={'port':port,'errno':error.errno,'before':snapshot,'started_monotonic':time.monotonic()}
                        events.append(waiting)
                    entries=snapshot['entries']
                    allowed=(error.errno==errno.EADDRINUSE and state is not None and config is not None and confirmed_stop(config,state,port)
                             and not snapshot['errors'] and bool(entries) and all(row['state']=='06' for row in entries))
                    if not allowed or time.monotonic()>=deadline:
                        waiting.update(after=snapshot,waited_seconds=time.monotonic()-waiting['started_monotonic'],outcome='refused')
                        raise ValueError(f'L3 port {port} cannot be reserved ({error.errno}); active or unproven occupancy refused, see port-evidence.json') from error
                    time.sleep(min(.25,max(0,deadline-time.monotonic())))
            if waiting is not None:waiting.update(after=socket_snapshot({port}),waited_seconds=time.monotonic()-waiting['started_monotonic'],outcome='reserved_after_confirmed_stop_TIME_WAIT')
        return reservations
    except Exception:
        for sock in reservations:sock.close()
        raise
    finally:
        if state is not None and events:append_evidence(state,'port-evidence.json',{'instance_id':config['instance_id'],'total_wait_bound_seconds':90,'events':events})


def start(state):
    config=load(state)
    with operation(state):
        if current(state):
            result=health(state)
            if result['state']=='ready':return {**result,'reused_verified_owned_instance':True}
            raise ValueError('Existing owned L3 ledger is not healthy; inspect diagnostics and stop before retry')
        verify(Path(config['resources']),config['resource_manifest_sha256'])
        reservations=[]
        try:
            reservations=reserve_ports(config['ports'].values(),config,state)
        finally:
            for sock in reservations:sock.close()
        records=[]
        try:
            for name,args,url in specs(config):
                env=os.environ.copy();env['LD_LIBRARY_PATH']=str(Path(config['resources'])/'native/llamacpp')+':'+env.get('LD_LIBRARY_PATH','')
                with (state/'logs'/(name+'.log')).open('ab') as log:
                    process=subprocess.Popen(list(map(str,args)),cwd=state,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                identity=process_identity(process.pid)
                if identity is None:raise ValueError('L3 component exited before ownership was recorded: '+name)
                record={'name':name,'pid':process.pid,**identity};records.append(record)
                save(state/'processes.json',{'instance_id':config['instance_id'],'processes':records})
                deadline=time.monotonic()+120;ready=False
                while time.monotonic()<deadline:
                    if process.poll() is not None:raise ValueError('Owned L3 component exited: '+name)
                    try:request(url);ready=True;break
                    except Exception:time.sleep(.3)
                if not ready:raise ValueError('Owned L3 component health timeout: '+name)
            # A stopped-instance upgrade preserves its own collection. Never
            # delete/rebuild a collection to hide an incompatible vector schema.
            collection_url=f"http://127.0.0.1:{config['ports']['qdrant']}/collections/{config['collection']}"
            try:
                existing=request(collection_url)
                vectors=existing['result']['config']['params']['vectors']
                if vectors.get('size')!=512 or vectors.get('distance')!='Cosine':raise ValueError('Existing owned collection vector contract differs')
            except urllib.error.HTTPError as error:
                if error.code!=404:raise
                request(collection_url,{'vectors':{'size':512,'distance':'Cosine'}},'PUT')
            result=health(state);save(state/'health.json',result);return result
        except Exception:
            stop_inner(state);raise


def probe(state):
    config=load(state);before=health(state)
    if before['state']!='ready':raise ValueError('Cannot probe unavailable L3 dependencies')
    start_time=time.monotonic();embedding=request(f"http://127.0.0.1:{config['ports']['embedding']}/v1/embeddings",{'model':'BAAI/bge-small-zh-v1.5','input':['独立语义缓存安装验证']},timeout=20)
    vector=embedding['data'][0]['embedding']
    if len(vector)!=512 or any(not isinstance(v,(int,float)) or not math.isfinite(v) for v in vector):raise ValueError('Embedding contract is not 512 finite numeric dimensions')
    ranking=request(f"http://127.0.0.1:{config['ports']['reranker']}/rerank",{'model':'BAAI/bge-reranker-base','query':'重置密码','documents':['在账户安全设置中重置密码。']},timeout=20)
    rows=ranking if isinstance(ranking,list) else ranking.get('results',ranking.get('data',[]))
    if not isinstance(rows,list) or not any(isinstance(row,dict) and row.get('index')==0 and isinstance(row.get('relevance_score',row.get('score')),(int,float)) and math.isfinite(row.get('relevance_score',row.get('score'))) for row in rows):
        raise ValueError('Reranker did not provide a finite indexed score')
    result={'schema':'routecache_l3_probe_v1','passed':True,'instance_id':config['instance_id'],'embedding_dimensions':len(vector),
            'reranker_response':ranking,'elapsed_ms':(time.monotonic()-start_time)*1000,'source':'actual CPU model HTTP responses','performance_qualification':False}
    save(state/'probe-receipt.json',result);return result


def main():
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='command',required=True)
    add=sub.add_parser('configure');add.add_argument('--resources',type=Path,required=True);add.add_argument('--state-dir',type=Path,required=True);add.add_argument('--manifest-sha256',required=True);add.add_argument('--base-port',type=int,default=18890)
    for command in ('start','stop','health','probe'):
        item=sub.add_parser(command);item.add_argument('--state-dir',type=Path,required=True)
    args=parser.parse_args()
    if not args.state_dir.is_absolute():raise ValueError('Absolute state directory required')
    state=args.state_dir.resolve()
    if args.command=='configure':value=configure(args.resources,state,args.manifest_sha256,args.base_port)
    elif args.command=='start':value=start(state)
    elif args.command=='stop':
        with operation(state):stop_inner(state)
        value={'stopped':True,'user_data_retained':True}
    elif args.command=='probe':value=probe(state)
    else:value=health(state)
    print(json.dumps(value,ensure_ascii=False))
    return 0 if args.command!='health' or value['state']=='ready' else 1


if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,OSError,KeyError) as error:
        print(json.dumps({'state':'failed','error_type':type(error).__name__,'message':str(error)}));raise SystemExit(1)
