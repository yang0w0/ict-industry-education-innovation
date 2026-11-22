"""Read retained files and exact process identities; no network/process launch."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,importlib.util,json,sys
import psutil
from ruamel.yaml import YAML

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;SUITE=HERE.parent;ROOT=SUITE.parent;Q=SUITE/'qdrant-check'
spec=importlib.util.spec_from_file_location('short_shared_audit',SUITE/'paths.py');paths=importlib.util.module_from_spec(spec);spec.loader.exec_module(paths)
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def identity(p):return {'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)}
def save(p,value):
    with p.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
def require(ok,why):
    if not ok:raise AssertionError(why)
def current_process(role,pid,ctime):
    row={'role':role,'pid':pid,'create_time':ctime,'observed_at_utc':datetime.now(timezone.utc).isoformat()}
    try:
        obj=psutil.Process(pid);now=obj.create_time();row['current_create_time']=now
        row['state']='ORIGINAL_STILL_ALIVE' if abs(now-ctime)<.001 and obj.is_running() else 'ORIGINAL_EXITED_PID_REUSED'
    except psutil.NoSuchProcess:row['state']='ORIGINAL_EXITED_NO_SUCH_PID'
    except psutil.Error as exc:row.update(state='UNKNOWN',error=repr(exc))
    require(row['state'].startswith('ORIGINAL_EXITED'),'Original process closure not verified: '+str(row))
    return row

def main():
    plan=read(Q/'plan.json');result=read(Q/'result.json');ready=read(Q/'readiness.json');admission=read(Q/'admission.json');active=read(Q/'activation.json');effective=read(Q/'effective-config.json');wrapper=read(SUITE/'controller-processes/diagnostic.json')
    require(result['passed'] and result['whole_procedure_seconds_before_terminal_receipt']<240 and not (Q/'deadline-failure.json').exists(),'Composite diagnostic acceptance failed')
    require(sha(Q/'plan.json')==ready['plan_sha256']==active['plan_sha256']==admission['plan_sha256'],'Plan binding changed')
    require(sha(Q/'readiness.json')==admission['readiness_sha256'] and sha(Q/'admission.json')==active['admission_sha256'],'Readiness/admission binding changed')
    for item in [*plan['input_bindings'],plan['runtime'],*ready['artifacts']]:require(sha(Path(item['path']))==item['sha256'],'Frozen input changed '+item['path'])
    owner=paths.diagnostic_case();actual_cfg=YAML(typ='safe').load(Path(effective['path']).read_text(encoding='utf-8'))
    service=effective['config']['service'];expected=paths.verify_qdrant_config(actual_cfg,owner,service['http_port'],service['grpc_port'])
    require(expected==effective['config'] and sha(Path(effective['path']))==effective['sha256'],'Effective actual YAML drift')
    require(paths.qdrant_paths(owner)==plan['path_binding']['diagnostic'] and effective['actual_storage_chars']==effective['formal_storage_chars']==83,'Actual/future physical path binding drift')

    captures=[]
    for metadata in sorted((Q/'http').glob('*.json')):
        row=read(metadata);request=metadata.with_suffix('.request').read_bytes();response=metadata.with_suffix('.response').read_bytes()
        require(hashlib.sha256(request).hexdigest()==row['request_sha256'] and len(request)==row['request_bytes'],'Request capture integrity')
        require(hashlib.sha256(response).hexdigest()==row['response_sha256'] and len(response)==row['response_bytes'],'Response capture integrity')
        require(row['status']==200 and row['response_complete'] and row['error'] is None,'HTTP failure/incomplete capture')
        row['path']=row['url'].split(str(service['http_port']),1)[1];row['request_body']=json.loads(request) if request else None
        row['response_body']=None if row['path']=='/healthz' else json.loads(response)
        row['capture_path']=str(metadata);captures.append(row)
    business=[row for row in captures if row['path']!='/healthz'];health=[row for row in captures if row['path']=='/healthz']
    require(len(business)==result['HTTP_nonhealth_calls']==20 and len(captures)==result['HTTP_calls']==22,'Actual HTTP count drift')
    base='/collections/'+plan['collection_name'];keys=plan['required_keyword_indexes']
    sequence=[('GET','/'),('PUT',base)]+[('PUT',base+'/index?wait=true')]*8+[('PUT',base+'/points?wait=true')]+[('GET',base),('POST',base+'/points'),('POST',base+'/points/scroll'),('POST',base+'/points/search')]+[('GET','/'),('GET',base),('POST',base+'/points'),('POST',base+'/points/scroll'),('POST',base+'/points/search')]
    require([(r['method'],r['path']) for r in business]==sequence,'Protocol order drift')
    require(business[1]['request_body']==plan['collection_body'] and business[1]['request_sha256']==plan['collection_request_sha256'] and business[1]['request_bytes']==138 and business[1]['response_body']['result'] is True,'Original collection body differs')
    for row,key in zip(business[2:10],keys):
        require(row['request_body']=={'field_name':key,'field_schema':'keyword'} and row['response_body']['result']['status']=='completed','Required wait=true index not completed')
    upsert=business[10];points=upsert['request_body']['points'];expected_points={}
    for i in range(1,9):
        vector=[0.0]*512;vector[i-1]=1.0
        payload={'entry_kind':'routecache_semantic','tenant_scope':'diag-tenant-a' if i<=4 else 'diag-tenant-b','model_scope':'diag-model','revision_scope':'diag-r1','knowledge_scope':'diag-k1','constraint_scope':'diag-c1','extra_scope':'diag-e1','prompt_scope':'diag-p1','diag_point':i}
        expected_points[i]={'id':i,'vector':vector,'payload':payload}
    require(points==list(expected_points.values()) and upsert['request_sha256']==plan['upsert_request_sha256'] and upsert['response_body']['result']['status']=='completed','Eight fixed points/upsert differs')
    phases=[]
    for name,offset,version_index in [('before_restart',11,0),('after_restart',16,15)]:
        require(business[version_index]['response_body']['version']=='1.15.1','Actual GET version differs')
        rows=business[offset:offset+4];info=rows[0]['response_body']['result'];retrieved=rows[1]['response_body']['result'];scroll=rows[2]['response_body']['result'];search=rows[3]['response_body']['result']
        require(info['points_count']==8 and info['config']['params']['vectors']=={'size':512,'distance':'Cosine'},'Actual collection point/vector configuration differs')
        require(info['config']['optimizer_config']['default_segment_number']==1 and info['config']['wal_config']['wal_capacity_mb']==1,'Original actual collection parameter drift')
        require(set(info['payload_schema'])==set(keys) and all(info['payload_schema'][k]['data_type']=='keyword' for k in keys),'Actual index schema differs')
        require(len(retrieved)==8 and {x['id']:x for x in retrieved}==expected_points,'Retrieved vectors/payload differ')
        require(rows[2]['request_body']['filter']==rows[3]['request_body']['filter']==plan['filter'],'Filter request drift')
        require({x['id'] for x in scroll['points']}=={1,2,3,4} and scroll['next_page_offset'] is None,'Filtered IDs differ')
        require(len(search)==1 and search[0]['id']==1 and search[0]['score']==1,'Cosine filtered search differs')
        phases.append({'phase':name,'point_count':8,'exact_payload_and_vector_matches':8,'vector_dimensions':512,'distance':'Cosine','keyword_indexes':keys,'filter_ids':[1,2,3,4],'query_top1_id':1,'query_top1_score':1,'capture_metadata':[r['capture_path'] for r in rows]})
    # The original request/response objects remain in HTTP files; report compact facts.
    http_index=[{k:r[k] for k in ['capture_path','method','path','status','request_sha256','request_bytes','response_sha256','response_bytes','at_utc']} for r in captures]
    manifest=read(Q/'data-files-after_restart.json');file_rows=manifest['files']
    for row in file_rows:
        target=Path(row['path']);require(target.is_relative_to(owner),'Actual data file outside owned diagnostic root')
        require(target.stat().st_size==row['bytes'] and sha(target)==row['sha256'],'Retained actual data changed '+str(target))
    require(all(len(str(Path(row['path'])))==row['path_chars'] for row in file_rows),'Actual file path length metadata differs')

    process_rows=[]
    require(len(result['processes'])==2 and wrapper['exit_code']==0 and not wrapper['original_child_still_alive'],'Start/launcher closure failure')
    for proc in result['processes']:
        require(proc['stopped'] and not proc['forced'] and proc['ctrl_break_helper_exit']==0,'Forced/unconfirmed Qdrant close')
        process_rows.append(current_process('qdrant_start_'+str(proc['index']),proc['pid'],proc['create_time']))
        for child in proc['descendants']:
            require(child['state']=='original_exited','Descendant prior close not confirmed')
            process_rows.append(current_process('qdrant_descendant_'+str(proc['index']),child['pid'],child['create_time']))
    process_rows += [current_process('activation_actual_python',active['pid'],active['create_time']),current_process('venv_launcher',wrapper['pid'],wrapper['create_time']),current_process('supervisor_wrapper',wrapper['wrapper_pid'],wrapper['wrapper_create_time'])]
    cleanup={'passed':True,'read_only':True,'processes':process_rows,'qdrant_close_receipts':result['processes'],'exit_semantics':'3221225786 = 0xC000013A CTRL_BREAK control exit; forced=false, semantic drain not asserted; restart persistence verified separately','controller_exit_code':wrapper['exit_code'],'synchronous_ctrl_break_helpers':'inherited helper subprocess.run returned0; helper individual PID/ctime not recorded by inherited implementation','inputs':[identity(Q/'activation.json'),identity(SUITE/'controller-processes/diagnostic.json'),identity(Q/'result.json')]}
    save(HERE/'process-cleanup.json',cleanup)

    ledger=[json.loads(line) for line in (ROOT/'load-ledger.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()];events=[r for r in ledger if r.get('phase')==plan['scope']]
    require([r['event'] for r in events]==['GROUP_RESERVED','LOAD_CHARGED_BEFORE_ACTIVATION','PHASE_CLOSED','GROUP_RESERVATION_CLOSED'],'Diagnostic ledger event sequence differs')
    require(events[0]['reserved_seconds']==events[1]['charged_seconds']==250 and events[1]['charged_total_seconds']==63112 and events[-1]['released_reserved_seconds']==0,'Diagnostic charge drift')
    charge_time=datetime.fromisoformat(events[1]['at_utc']).timestamp();require(charge_time<min(p['create_time'] for p in result['processes']),'Charge did not precede first Qdrant process')
    formal_admission=read(SUITE/'resource-admission.json');require(not formal_admission['root_admitted'] and formal_admission['current_group_reserved_seconds']==formal_admission['new_formal_charge_seconds']==0,'Formal group unexpectedly admitted/reserved')
    require(not any(r.get('phase')==formal_admission['scope'] for r in ledger),'Formal load/reservation ledger event exists')
    audit={'passed':True,'scope':plan['scope'],'evidence_tier':'actual one finite local Qdrant functional check; no performance/model evidence','protocol_plan_sha256':sha(Q/'plan.json'),'HTTP':{'all':len(captures),'health':len(health),'nonhealth':len(business),'all_complete_HTTP200':True,'collection_create_request_sha256':business[1]['request_sha256'],'upsert_request_sha256':upsert['request_sha256'],'index_PUTs':8,'phases':phases,'capture_index':http_index},'identity':{'binary':identity(Path(plan['runtime']['path'])),'version_observed_before_and_after':'1.15.1','shared_factory':identity(SUITE/'paths.py'),'actual_config':identity(Path(effective['path'])),'config_matches_shared_factory':True,'physical_owner':str(owner),'storage_path_chars':83,'formal_storage_path_chars':83,'actual_file_count':len(file_rows),'actual_file_maximum_path_chars':manifest['maximum_actual_path_chars'],'actual_file_logical_bytes':sum(x['bytes'] for x in file_rows),'actual_file_manifest':identity(Q/'data-files-after_restart.json'),'manifest_current_files_SHA_verified':True},'restart':{'starts':2,'fixed_restart':1,'same_collection_points_payload_vectors_indexes_read_after_restart':True,'close_verified':True},'billing':{'events':events,'charge_before_Qdrant':True,'new_charge_seconds':250,'cumulative_seconds':63112,'released_unspent':0,'active_reservation_seconds':0,'no_second_charge_for_restart':True},'timing':{'reported_whole_procedure_seconds_before_terminal_receipt':result['whole_procedure_seconds_before_terminal_receipt'],'outer_seconds':240,'deadline_failure_absent':True,'supervisor_exit_code':0},'resource':{'peak_owned_storage_bytes':result['peak_owned_storage_bytes'],'monitor_limit_bytes':134217728,'formal_admitted':False,'formal_gate_bytes':formal_admission['gate_bytes'],'formal_full_group_forecast_bytes':formal_admission['full_group_forecast_bytes'],'formal_projected_margin_bytes':formal_admission['projected_margin_bytes'],'new_formal_charge_seconds':0,'new_formal_reserved_seconds':0},'boundaries':{'original_long_path_cause':'STRONG_INFERENCE_UNCHANGED: same binary/body succeeds at shared shorter layout; no exact old OS failing-call trace or long-path rerun','performance':'NOT_RUN','no_additional_process_RPC_cleanup_signal':True,'all_diagnostic_data_retained':True,'old_failed1300_evidence':'not modified'},'inputs':[identity(Q/f) for f in ['plan.json','readiness.json','admission.json','activation.json','result.json','effective-config.json','events.jsonl','data-files-before_restart.json','data-files-after_restart.json']]+[identity(SUITE/'resource-admission.json'),identity(ROOT/'load-ledger.jsonl'),identity(HERE/'process-cleanup.json')]}
    save(HERE/'diag-audit.json',audit)
    report=f'''# Qdrant 短路径验收

实际有限功能诊断 **PASS**：同一冻结 Qdrant 1.15.1 二进制、原始512维/Cosine集合请求，建立1集合、8个原定 keyword 索引、8个合成点。22次HTTP全部200且完整闭合，其中20次固定业务请求、2次健康检查；没有业务请求重试。关闭后仅重启1次，8个点的完整payload/向量、8索引、过滤结果1～4及检索top1=1/score=1均再次通过。

实际 YAML 通过与正式runner共用的 `paths.write_qdrant_config` / `verify_qdrant_config` 绑定，冻结SHA及原始138字节建集合请求SHA全部核对通过。诊断与正式storage基路径均83字符；实际数据{len(file_rows)}文件、最大路径{manifest['maximum_actual_path_chars']}字符，最终文件SHA逐个核验通过。数据保留于独立 `eq32/d01`，未复制为正式缓存状态。

两个Qdrant PID为40764、55868，各自记录的子进程30068、46720均已退出。实际脚本26148、venv launcher42412、监督wrapper55884也按各自PID/creation_time只读确认原进程已退出。控制退出码均0xC000013A，CTRL_BREAK helper返回0、forced=false；这不是语义排空证据。重启后的读回单独证明本次持久化可用。继承helper未单独记录其PID/creation_time，已有证据是同步subprocess.run返回0，不补造历史身份。

本次账本恰好4条：预留250→启动前扣250→PHASE_CLOSED→预留关闭（释放0）。扣账早于第一次Qdrant创建；重启未再次扣账。报告整个过程{result['whole_procedure_seconds_before_terminal_receipt']:.3f}秒，小于240秒，监督进程退出0，无deadline-failure。累计63112秒，诊断活动预留0。峰值自有文件占用{result['peak_owned_storage_bytes']:,}字节，小于预先声明128MiB。

后续正式ABBA **NOT_RUN**：保留诊断数据后的24GiB门禁失败，现有{formal_admission['gate_bytes']:,}+整组预测{formal_admission['full_group_forecast_bytes']:,}={formal_admission['gate_bytes']+formal_admission['full_group_forecast_bytes']:,}字节，超限{-formal_admission['projected_margin_bytes']:,}字节。未新增正式预留或扣账；未启动正式服务/发压，未追加归档/清缓存。

旧长路径故障保持 **强推断**：相同二进制和集合参数在短路径成功，说明该布局可用；本次没有重放旧长路径，也没有旧失败系统调用的精确跟踪，不能升级为完全证实的唯一根因。此诊断不构成网关性能、online_epochs收益或真实模型验证。旧1300秒失败证据未修改。

机器证据见 `diag-audit.json`、`process-cleanup.json`；审计脚本 `audit_qdrant.py` 只读取既有文件及精确PID身份，没有RPC、Popen或清理信号。账本与全局资源最终快照由主任务收口。
'''
    with (HERE/'QDRANT-ACCEPTANCE.md').open('x',encoding='utf-8') as f:f.write(report)
    print(json.dumps({'passed':True,'HTTP_nonhealth':20,'HTTP_all':22,'starts':2,'files_hashed':len(file_rows),'exact_original_processes_exited':len(process_rows),'charged':250,'formal':'NOT_RUN'},ensure_ascii=True))

if __name__=='__main__':main()
