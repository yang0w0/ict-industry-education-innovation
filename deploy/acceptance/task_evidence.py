"""Bounded, sanitized diagnostics for an explicitly owned synthetic CI fixture."""
import ipaddress
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

JSON_LIMIT=512*1024
ERROR_BODY_LIMIT=16*1024
PRIVATE_FIELDS={'authorization','api_key','gateway_key','gateway_admin_key','management_token','token',
                'request_body','request_body_base64','request_headers','response_headers','headers',
                'inputs','prompt','system_prompt','messages','text'}


def redact_text(text,secrets):
    for secret in secrets:
        if secret:text=text.replace(secret,'<redacted>')
    return re.sub(r'(?i)(bearer\s+)[A-Za-z0-9_.-]+',r'\1<redacted>',text)


def sanitize(value,secrets):
    if isinstance(value,dict):
        return {key:('<omitted-private-field>' if key.lower() in PRIVATE_FIELDS else sanitize(item,secrets)) for key,item in value.items()}
    if isinstance(value,list):return [sanitize(item,secrets) for item in value]
    if isinstance(value,str):return redact_text(value,secrets)
    return value


def classify_error(text):
    try:
        parsed=json.loads(text)
        error=parsed.get('error',parsed) if isinstance(parsed,dict) else {}
        if isinstance(error,str):return {'message':error[:512]}
        if isinstance(error,dict):return {key:str(error[key])[:512] for key in ('code','type','message','param') if key in error}
    except (ValueError,TypeError):pass
    return {'message':'Non-JSON captured response; see bounded sanitized response prefix.'}


def collect_task_evidence(config_path,resource_path,output,task_ids=None):
    config=json.loads(Path(config_path).read_text(encoding='utf-8-sig'))
    resource=json.loads(Path(resource_path).read_text(encoding='utf-8-sig'))
    if config.get('server_mode')!='dedicated' or resource.get('mode')!='mock' or resource.get('schema')!='dedicated-installed-v1':
        raise ValueError('Diagnostics require this installer-owned dedicated synthetic Mock fixture')
    base='http://'+config['listen']+'/api/v1'
    if not ipaddress.ip_address(urllib.parse.urlparse(base).hostname).is_loopback:raise ValueError('CI diagnostics require numeric loopback')
    secrets=[]
    for key in ('management_token_file','gateway_key_file','gateway_admin_key_file'):
        secrets.append(Path(config[key]).read_text(encoding='utf-8-sig').strip())
    token=secrets[0]
    out=Path(output);out.mkdir(parents=True,exist_ok=True)

    def fetch(path,limit=JSON_LIMIT):
        req=urllib.request.Request(base+path,headers={'Authorization':'Bearer '+token})
        try:
            response=urllib.request.urlopen(req,timeout=12)
        except urllib.error.HTTPError as error:response=error
        except Exception as error:return {'transport_error_type':type(error).__name__},None
        with response:
            raw=response.read(limit+1)
            meta={'api_status':response.code,'truncated':len(raw)>limit,'observed_bytes':min(len(raw),limit)}
            raw=raw[:limit]
        return meta,raw

    def json_result(path):
        meta,raw=fetch(path)
        value=None
        if raw is not None and not meta.get('truncated'):
            try:value=json.loads(raw)
            except ValueError:meta['parse_error']='non_json'
        return {**meta,'value':sanitize(value,secrets)},value

    health,_=json_result('/health')
    (out/'health.json').write_text(json.dumps(health,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if task_ids is None:
        history,decoded=json_result('/tasks?limit=50')
        (out/'history.json').write_text(json.dumps(history,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        task_ids=[item['id'] for item in (decoded or {}).get('items',[]) if item.get('mode')=='mock']
    identities=list(dict.fromkeys(task_ids or []))[:8]
    records=[]
    for task_id in identities:
        if not re.fullmatch('[A-Za-z0-9_-]{1,128}',task_id):raise ValueError('Unsafe task identity')
        directory=out/task_id;directory.mkdir(exist_ok=True)
        task_record={'task_id':task_id,'source':'actual-owned-manager-api','mode':'mock'}
        raw_task=None
        for label,suffix in (('status',''),('snapshot','/snapshot'),('report','/report'),('requests','/requests?limit=100')):
            result,decoded=json_result('/tasks/'+task_id+suffix)
            (directory/(label+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            if label=='status':raw_task=decoded
            if label=='requests':rows=(decoded or {}).get('items',[])
        if not isinstance(raw_task,dict) or raw_task.get('mode')!='mock':
            task_record['raw_response_capture']='refused_non_mock_or_unavailable';records.append(task_record);continue
        # The first trace identity is one-based; one error in the first-100 page is
        # a fallback. Do not claim exhaustive/earliest-error coverage beyond this.
        candidates=[1]
        for row in rows:
            status=row.get('status',row.get('status_code'))
            index=row.get('trace_index',row.get('index'))
            if isinstance(status,(int,float)) and status>=400 and isinstance(index,(int,float)) and index>=1:
                candidates.append(int(index));break
        task_record['error_selection']='trace_index_one_then_first_error_in_bounded_first100'
        for index in list(dict.fromkeys(candidates))[:2]:
            detail,decoded=json_result('/tasks/'+task_id+'/requests/'+str(index))
            (directory/('request-'+str(index)+'.json')).write_text(json.dumps(detail,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            sample=(decoded or {}).get('sample') or {}
            status=sample.get('status',sample.get('status_code'))
            if not isinstance(status,(int,float)) or status<400:continue
            meta,body=fetch('/tasks/'+task_id+'/requests/'+str(index)+'/download',ERROR_BODY_LIMIT)
            capture={**meta,'task_id':task_id,'trace_index':index,'observed_http_status':status,
                     'source':'actual_captured_gateway_HTTP_response_entity','synthetic_fixture_only':True,
                     'body_prefix_limit_bytes':ERROR_BODY_LIMIT}
            if body is not None:
                text=redact_text(body.decode('utf-8',errors='replace'),secrets)
                capture['classification']=classify_error(text) if meta.get('api_status')==200 else {'message':'Captured response API unavailable; body below is the diagnostic API error.'}
                capture['redacted']=text!=body.decode('utf-8',errors='replace')
                (directory/'first-observed-http-error.txt').write_text(text,encoding='utf-8')
            (directory/'first-observed-http-error.json').write_text(json.dumps(capture,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            task_record['captured_http_error']=capture;break
        records.append(task_record)
    receipt={'schema':'routecache_ci_failure_evidence_v1','mode':'mock','maximum_tasks':8,
             'request_page_limit':100,'json_body_limit_bytes':JSON_LIMIT,'error_body_prefix_limit_bytes':ERROR_BODY_LIMIT,
             'tasks':records,'validation_verdict':'diagnostics_only_no_success_inferred'}
    (out/'collection-receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return receipt
