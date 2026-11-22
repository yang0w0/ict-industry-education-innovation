"""Independent failed-group accounting and read-only Windows diagnosis."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).resolve().parent
NONCE='8afe815050d24c739fea115df1f4bdc7'
OLD_NONCE='a867a926cc5e5d5f98c62edee6f4c205'
BASE_BYTES=117897
BASE_SHA='9fad0439257151b47b575c62916035926a0db80c1520d92b8961785393231ff9'
FINAL_SHA='ba9f5afcb7621d1223147071efaba55c1b82d9580470993e802dbfbdd19923c0'

def read(path):return json.loads(Path(path).read_text(encoding='utf8'))
def digest(raw):return hashlib.sha256(raw).hexdigest()
def ref(path):
    path=Path(path);raw=path.read_bytes()
    return dict(path=str(path),bytes=len(raw),sha256=digest(raw))
def save(name,value):
    with (OUT/name).open('x',encoding='utf8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2)
    return ref(OUT/name)
def powershell(command):
    result=subprocess.run(['powershell.exe','-NoProfile','-Command',command],capture_output=True,text=True,encoding='utf8',errors='replace',check=True)
    return json.loads(result.stdout) if result.stdout.strip() else None

def main():
    ledger=ROOT.parent/'load-ledger.jsonl';raw=ledger.read_bytes()
    assert digest(raw)==FINAL_SHA and digest(raw[:BASE_BYTES])==BASE_SHA
    assert digest(raw[:113304])=='f35d5cee7f360e89887fcd2d9473e3bd2d2c35de448073cf66b36a706da60f83'
    tail=raw[BASE_BYTES:].splitlines(keepends=True);assert len(tail)==5
    prefix=raw[:BASE_BYTES];seen=set();events=[]
    expected_kinds=['PROTECTED_BUDGET_TRANSFER','GROUP_RESERVED','LOAD_CHARGED_BEFORE_ACTIVATION','GROUP_RESERVATION_CLOSED','FINANCE_SESSION_CLOSED']
    for line,kind in zip(tail,expected_kinds):
        event=json.loads(line)
        assert event['event']==kind and event['session_nonce']==NONCE
        assert event['authorization_sha256']=='b79ce34ce1c15d20a0fc7d08e9a3b3f22d859adec9aca1ac262af3ceef29aaa4'
        assert event['package_sha256']=='24b1c1aa2e53322c9e58ec7fbb1fee27d9d4e02a8792a5cf45744b362e512729'
        assert event['event_id'] not in seen and event['previous_ledger_sha256']==digest(prefix)
        seen.add(event['event_id']);events.append(event);prefix+=line
    assert (events[0]['transfer_seconds'],events[0]['protected_before'],events[0]['protected_after'],events[0]['unreserved_before'],events[0]['unreserved_after'])==(230,11853,11623,8405,8635)
    assert events[1]['reserved_seconds']==230 and events[1]['source_bucket']=='unreserved' and events[1]['phase_id']=='provision'
    assert events[2]['charged_seconds']==230 and events[2]['charged_total_seconds']==65372 and events[2]['phase_id']=='provision'
    assert events[3]['released_reserved_seconds']==0 and events[3]['state']=='FAIL' and events[4]['state']=='FAIL'
    assert events[3]['charged_total_seconds']==events[4]['charged_total_seconds']==65372
    marker_path=ROOT/'runs'/('invocation-'+NONCE+'.json');marker=read(marker_path)
    assert marker['session_nonce']==NONCE and marker['owner']==events[1]['activation_owner']
    assert marker['owner']['pid']==50428
    result_path=ROOT/'runs'/('live-'+NONCE)/'provision/provision-supervisor-result.json'
    result=read(result_path);assert result['status']=='FAIL' and result['admin']['runas_attempts']==1
    assert result['admin']['process'] is None and result['admin']['exit_code'] is None and result['admin']['launch_pending'] is True
    plan_path=result_path.parent/'provision-runtime-plan.json';plan=read(plan_path);runtime=plan['provision_runtime']
    assert runtime['charged_at_unix_ns']==1794018550522602000
    assert runtime['work_deadline_unix_ns']==runtime['charged_at_unix_ns']+180*10**9
    assert runtime['cleanup_deadline_unix_ns']==runtime['charged_at_unix_ns']+220*10**9
    assert runtime['accounting_deadline_unix_ns']==runtime['charged_at_unix_ns']+230*10**9
    seal=read(ROOT/'runs/package-seal.json')
    for name,want in plan['tool_sha256'].items():
        assert ref(ROOT/'volume'/name)['sha256']==want==seal['files']['volume/'+name]['sha256']
    origin=runtime['financial_origin'];assert ref(origin['path'])['sha256']==origin['sha256']==result['financial_origin']['sha256']
    proof=read(origin['path']);snapshot=proof['post_precharge_ledger']
    assert digest(raw[:snapshot['prefix_bytes']])==snapshot['sha256'] and digest(raw)!=snapshot['sha256']
    sys.path.insert(0,str(ROOT/'volume'))
    spec=importlib.util.spec_from_file_location('_read_only_new_failed_provision',ROOT/'volume/provision.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    try:module.runtime_from_financial_origin(origin,NONCE)
    except ValueError as exc:
        rejection=dict(exception=type(exc).__name__,message=str(exc))
        assert str(exc)=='Provision payment ledger source drift or incomplete tail'
    else:raise AssertionError('New closed payment proof unexpectedly passed')
    control=module.ProvisionControl(runtime,watchdog=False)
    try:control.check('work')
    except TimeoutError as exc:expired=dict(exception=type(exc).__name__,message=str(exc))
    else:raise AssertionError('New failed work deadline unexpectedly passed')
    assert 'windows_backend' not in sys.modules
    observed=powershell("Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(python|pythonw|consent|gateway|mock|qdrant)' -or $_.ProcessId -in @(50428,29616) } | Select-Object ProcessId,ParentProcessId,Name,SessionId,CreationDate,@{Name='CreationFiletime';Expression={$_.CreationDate.ToFileTimeUtc()}},ExecutablePath,CommandLine | ConvertTo-Json -Depth 3 -Compress") or []
    if isinstance(observed,dict):observed=[observed]
    relevant=[];opaque=[];reused_pids=[]
    known_creation={29616:134384899870950577,50428:marker['owner']['creation_filetime_100ns']}
    for item in observed:
        if item['ProcessId']==os.getpid():continue
        command=item.get('CommandLine') or ''
        if item['Name'].lower().startswith(('python','gateway','mock','qdrant')) and not command:opaque.append(item)
        same_original_identity=False
        if item['ProcessId'] in known_creation:
            created=item.get('CreationFiletime')
            if not isinstance(created,int):opaque.append(item)
            elif abs(created-known_creation[item['ProcessId']])<10000:same_original_identity=True
            else:reused_pids.append(dict(current=item,original_creation_filetime_100ns=known_creation[item['ProcessId']],conclusion='PID_REUSED_DIFFERENT_CREATION_NOT_AN_ORIGINAL_EXECUTOR'))
        if same_original_identity or item['Name'].lower()=='consent.exe' or any(s in command for s in ('provision.py','host_controller.py','admin_coordinator.py','bootstrap_host',NONCE,OLD_NONCE)):
            relevant.append(item)
    roots=[Path(plan['execution_root']),Path(plan['mount_root']).parent,Path(plan['mount_root']),ROOT/'volume/runs'/NONCE,
        ROOT.parent/'c32-final-control-20261107'/('host-control-'+NONCE)]
    path_rows=[dict(path=str(p),exists=p.exists()) for p in roots]
    volume_rows=[dict(phase_id=v['phase_id'],kind=v['kind'],backing_path=v['backing_path'],backing_exists=Path(v['backing_path']).exists(),mount_path=v['mount_path'],mount_exists=Path(v['mount_path']).exists()) for v in plan['volumes']]
    assert not relevant and not opaque and not any(x['exists'] for x in path_rows)
    assert not any(x['backing_exists'] or x['mount_exists'] for x in volume_rows)
    balances=dict(charged=65372,unreserved=8405,protected=11623,C64_reserved=1000,active_reserved=0)
    assert sum(balances.values())==86400
    stages=['diag01','c32-p1-d','c32-p1-g','c32-p2-g','c32-p2-d','c32-p3-d','c32-p3-g','c64-d','c64-g']
    closure=dict(schema='routecache-restart-failed-group-independent-closure-v1',at_utc=datetime.now(timezone.utc).isoformat(),
        status='FORMAL_RESTART_FAILED_FINANCE_CLOSED_CANCEL_HISTORY_UNKNOWN',session_nonce=NONCE,
        references=dict(actual_ledger=ref(ledger),supervisor_result=ref(result_path),runtime_plan=ref(plan_path),financial_origin=ref(origin['path']),
            invocation_marker=ref(marker_path),actual_grant=ref(ROOT/'runs'/('actual-increment-'+NONCE)/'actual-user-decision-record.json'),
            seal=ref(ROOT/'runs/package-seal.json'),audit_script=ref(__file__)),
        canonical_chain=dict(base_bytes=BASE_BYTES,base_sha256=BASE_SHA,base_prefix_unchanged=True,
            original113304_prefix_unchanged=True,new_event_count=5,event_order=expected_kinds,unique_event_ids=True,
            every_previous_sha_checked=True,one_additional_transfer230=True,prior_transfer2787_not_repeated=True,
            provision_reserved230=True,provision_charged230=True,closed_outcome='FAIL',released_reserved_seconds=0,session_closed='FAIL'),
        actual_balances=balances,balance_total=86400,timing=runtime,
        execution=dict(provision='FAIL_SINGLE_RUNAS_NOT_RETURNED_BY_ORIGINAL180_220',entry_pid=50428,
            entry_exit_code=dict(value=1,source='Root owning retained exec session reported exit1; independent current process snapshot confirms PID50428 absent'),
            entry_pid_present=False,invocation_marker_retained=True,runas_attempts=1,admin_handle_pid_exit='UNKNOWN_NO_RETURNED_HANDLE',
            both_groups_OS_request_cancellation='UNKNOWN',late_process_creation='NOT_EXCLUDED',
            exact_new_late_volume_body='REJECTED_BY_CHANGED_COMPLETE_PAYMENT_SHA_BEFORE_WINDOWS_BACKEND_IMPORT',
            pure_original_payment_check=rejection,pure_original_work_deadline_check=expired,windows_backend_imported=False,
            matching_processes=relevant,opaque_relevant_processes=opaque,reused_original_numeric_PIDs=reused_pids,all_relevant_named_processes=observed,
            own_readonly_auditor_pid=os.getpid(),root_paths=path_rows,exact18volume_paths=volume_rows),
        business_stages={s:'NOT_RUN' for s in stages},formal_new_performance='NOT_RUN',project_complete=False,
        final_release_push=False,immutable_rules=dict(no_retry=True,no_refund=True,no_replacement=True,marker_never_reset=True,old_failures_preserved=True),
        audit_actions=dict(source_changes=0,canonical_writes=0,RunAs_calls=0,token_calls=0,volume_APIs=0,service_changes=0,real_mutex_acquisitions=0))
    closure_ref=save('FAILED-GROUP-CLOSURE.json',closure)
    command="""$begin=[datetime]::Parse('2026-11-07T02:28:40Z').ToLocalTime(); $end=[datetime]::Parse('2026-11-07T02:33:00.522602Z').ToLocalTime(); $rows=@(); foreach($log in @('Microsoft-Windows-UAC/Operational','Microsoft-Windows-Shell-Core/Operational','Microsoft-Windows-Winlogon/Operational','Microsoft-Windows-TerminalServices-LocalSessionManager/Operational','System','Application')) { try { $filter=@{LogName=$log;StartTime=$begin;EndTime=$end}; if($log -in @('System','Application')){$filter.Level=1,2,3}; $items=@(Get-WinEvent -FilterHashtable $filter -MaxEvents 20 -ErrorAction Stop); $rows+=@{LogName=$log;status='EVENTS';events=@($items | ForEach-Object { @{TimeCreated=$_.TimeCreated.ToUniversalTime().ToString('o');Id=$_.Id;Provider=$_.ProviderName;Message=$_.Message} })} } catch { $rows+=@{LogName=$log;status=if($_.FullyQualifiedErrorId -match 'NoMatchingEventsFound'){'NO_MATCHING_EVENTS'}else{'QUERY_ERROR'};error=$_.Exception.Message;error_id=$_.FullyQualifiedErrorId;events=@()} } }; [pscustomobject]@{queried_at_utc=[datetime]::UtcNow.ToString('o');from_utc=$begin.ToUniversalTime().ToString('o');through_utc=$end.ToUniversalTime().ToString('o');channels=$rows;Appinfo=@(Get-CimInstance Win32_Service -Filter \"Name='Appinfo'\" | Select-Object Name,State,ProcessId,StartName);old_UAC=@(Get-WinEvent -LogName 'Microsoft-Windows-UAC/Operational' -MaxEvents 2 -ErrorAction SilentlyContinue | ForEach-Object { @{TimeCreated=$_.TimeCreated.ToUniversalTime().ToString('o');Id=$_.Id;Provider=$_.ProviderName;Message=$_.Message} })} | ConvertTo-Json -Depth 5 -Compress"""
    logs=powershell(command)
    diagnostic=dict(schema='routecache-restart-windows-readonly-diagnosis-v1',at_utc=datetime.now(timezone.utc).isoformat(),
        status='NO_CONCRETE_EXTERNAL_CAUSE_PROVEN',group_nonce=NONCE,closed_group=closure_ref,
        postrun_fixed_window_log_query=logs,
        query_scope=dict(UAC_ShellCore_Winlogon_LocalSessionManager='all levels',System_Application='critical,error,warning only',
            fixed_utc_start='2026-11-07T02:28:40Z',fixed_utc_end='2026-11-07T02:33:00.522602Z'),
        prior_during_pending_observations=dict(source='This auditor read-only tools while root reported the request pending, before work180 expired',
            exact_query_wall_timestamp='NOT_CAPTURED',Appinfo=dict(State='Running',ProcessId=7624,StartName='LocalSystem'),
            entry=dict(pid=50428,session_id=3),explorer=dict(pid=41872,session_id=3),
            consent_and_LogonUI_observed=False,
            session_query=dict(api='WTSEnumerateSessionsW',ok=True,winerror=0,sessions=[dict(session_id=0,station='Services',state=4,state_name='Disconnected'),dict(session_id=3,station='Console',state=0,state_name='Active')],session_changes=0)),
        historical_UAC_is_not_this_group=True,
        causal_limits=['No matching events does not prove UAC cancellation, rejection or successful process creation',
            'The two ERROR_ELEVATION_REQUIRED events are dated2026-10-27/28 and cannot explain this2026-11-07 request',
            'Appinfo Running and Console Active do not prove ShellExecuteEx will complete',
            'COM/NOASYNC repair remained present; repeated timeout does not identify an external cause or validate bypassing UAC',
            'Both OS request cancellation histories and original admin HANDLE/PID/exit remain UNKNOWN'],
        operations=dict(second_RunAs=0,session_switches_or_closes=0,service_changes=0,registry_changes=0,ACL_changes=0,debug_or_suspend=0,business_API_calls=0,canonical_writes=0))
    diagnostic_ref=save('WINDOWS-READONLY-DIAGNOSIS.json',diagnostic)
    assert ref(ledger)['sha256']==FINAL_SHA
    print(json.dumps(dict(closure=closure_ref,diagnosis=diagnostic_ref,canonical_ledger_sha256=FINAL_SHA,actual_balances=balances,marker_retained=True,matching_executors=0,pure_new_payment_rejected=True,late_cancellation='UNKNOWN',fixed_window_event_statuses=[x['status'] for x in logs['channels']]),ensure_ascii=False))

if __name__=='__main__':main()
