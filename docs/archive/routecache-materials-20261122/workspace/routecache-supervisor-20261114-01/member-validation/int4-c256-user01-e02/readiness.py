"""Exactly one empty E-only Qdrant readiness, disk evidence and graceful closure."""
import copy,json,socket,time,traceback
from pathlib import Path
import base as c
def run(artifacts,runtime):
    root=artifacts/'preflight';data=runtime/'preflight';root.mkdir();data.mkdir();(root/'logs').mkdir();(data/'temp').mkdir()
    for name in ('storage','temp','snapshots'):(data/'qdrant'/name).mkdir(parents=True)
    before=c.read(artifacts.parent/'int4-c256-user01/G1/G/qdrant/config.yaml');cfg=copy.deepcopy(before)
    for key,name in [('storage_path','storage'),('snapshots_path','snapshots'),('temp_path','temp')]:cfg['storage'][key]=str(data/'qdrant'/name)
    diff=c.diff(before,cfg);assert {d['pointer'] for d in diff}=={'/storage/storage_path','/storage/snapshots_path','/storage/temp_path'}
    h=c.h;h.ROOT=root;h.RUNTIME_TEMP=str(data/'temp');h.children=[];h.EXTERNAL_PROCESSES=[];h.WALL_END=time.monotonic()+300
    h.save('qdrant-config.yaml',cfg);h.save('processes.json',[])
    ticket=artifacts.parent.parent/'c256-E02-user-ticket.json';mainpath=artifacts.parent.parent/'c256-user-request.json';req=c.read(ticket);req['execution_state']='PREFLIGHT_QDRANT_ONLY';req['progress_path']=str(artifacts/'progress.json');ticket.write_text(json.dumps(req,ensure_ascii=False,indent=2),encoding='utf-8')
    main=c.read(mainpath);main['continuation']=dict(request_id=req['request_id'],ticket=ticket.name,execution_state=req['execution_state'],result=str(artifacts/'c256-result.json'),progress_path=req['progress_path']);mainpath.write_text(json.dumps(main,ensure_ascii=False,indent=2),encoding='utf-8')
    started=time.monotonic();result=dict(status='FAILED_EMPTY_QDRANT_PREFLIGHT',business_requests=0,Mock_or_model_processes=0,source_initial_bank_copied=False,config_path_only_diff=diff,storage_initial_files=0)
    failure=None
    try:
        h.start('qdrant',[str(c.AS/'bin/qdrant.exe'),'--config-path',str(root/'qdrant-config.yaml'),'--disable-telemetry'],50533,'/readyz')
        result['readyz']=h.get(50533,'/readyz');result['status']='PASS_EMPTY_QDRANT_READINESS'
    except BaseException:failure=traceback.format_exc();result['error']=failure
    finally:
        try:h.stop_to(0)
        except BaseException:failure=(failure or '')+traceback.format_exc();result['closure_error']=failure;result['status']='FAILED_EMPTY_QDRANT_PREFLIGHT'
        free=[]
        for p in c.PORTS:
            try:
                with socket.socket() as s:s.bind(('127.0.0.1',p));free.append(p)
            except OSError:pass
        result['all_ports_free']=free==c.PORTS;result['ports_free']=free;result['elapsed_seconds']=time.monotonic()-started
        result['disk_files_after_close']={str(p.relative_to(data)):c.sha(p) for p in data.rglob('*') if p.is_file()}
        result['closures']=c.read(root/'closures.json') if (root/'closures.json').exists() else []
        h.save('result.json',result)
    assert not failure and result['all_ports_free'] and result['disk_files_after_close'],'empty E Qdrant readiness/disk/closure failed; stop batch'
    req=c.read(ticket);req['execution_state']='PREFLIGHT_PASSED_STARTING_FIXED_DGGD';req['preflight_result']=str(root/'result.json');ticket.write_text(json.dumps(req,ensure_ascii=False,indent=2),encoding='utf-8')
    main=c.read(mainpath);main['continuation']['execution_state']=req['execution_state'];mainpath.write_text(json.dumps(main,ensure_ascii=False,indent=2),encoding='utf-8')
    print('EMPTY E QDRANT PREFLIGHT PASS_AND_CLOSED',flush=True);return result
