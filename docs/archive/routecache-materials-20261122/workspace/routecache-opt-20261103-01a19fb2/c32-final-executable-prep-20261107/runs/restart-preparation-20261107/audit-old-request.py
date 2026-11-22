"""Read-only old-attempt evidence; output receipts only, no lock/RunAs/token API."""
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
RECOVERY=ROOT/'runs/recovery-20261107'
NONCE='a867a926cc5e5d5f98c62edee6f4c205'
EXPECTED_LEDGER='9fad0439257151b47b575c62916035926a0db80c1520d92b8961785393231ff9'

def digest(raw):return hashlib.sha256(raw).hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding='utf8'))
def ref(path):
    path=Path(path);raw=path.read_bytes()
    return dict(path=str(path),bytes=len(raw),sha256=digest(raw))

def main():
    closure=read(RECOVERY/'FAILED-GROUP-CLOSURE.json')
    raw=(ROOT.parent/'load-ledger.jsonl').read_bytes()
    assert digest(raw)==EXPECTED_LEDGER
    base=closure['canonical_chain']['base_bytes']
    assert digest(raw[:base])==closure['canonical_chain']['base_sha256']
    tail=raw[base:].splitlines(keepends=True)
    assert len(tail)==5
    prefix=raw[:base];ids=set();events=[]
    for line in tail:
        item=json.loads(line)
        assert item['session_nonce']==NONCE and item['previous_ledger_sha256']==digest(prefix)
        assert item['event_id'] not in ids
        ids.add(item['event_id']);events.append(item);prefix+=line
    assert [x['event'] for x in events]==['PROTECTED_BUDGET_TRANSFER','GROUP_RESERVED','LOAD_CHARGED_BEFORE_ACTIVATION','GROUP_RESERVATION_CLOSED','FINANCE_SESSION_CLOSED']
    assert events[0]['transfer_seconds']==2787 and events[1]['reserved_seconds']==230 and events[2]['charged_seconds']==230
    assert events[3]['state']=='FAIL' and events[3]['released_reserved_seconds']==0 and events[4]['state']=='FAIL'
    failed_seal=read(RECOVERY/'package-seal.json')
    plan_path=RECOVERY/'provision-live01/provision-runtime-plan.json'
    assert ref(plan_path)['sha256']==closure['references']['runtime_plan']['sha256']
    plan=read(plan_path)
    source_refs={}
    for name,want in plan['tool_sha256'].items():
        p=ROOT/'volume'/name
        assert ref(p)['sha256']==want==failed_seal['files']['volume/'+name]['sha256']
        source_refs[name]=ref(p)
    runtime=plan['provision_runtime'];origin_ref=runtime['financial_origin'];proof_path=Path(origin_ref['path'])
    assert ref(proof_path)['sha256']==origin_ref['sha256']==closure['timing']['financial_origin']['sha256']
    proof=read(proof_path);old_snapshot=proof['post_precharge_ledger']
    assert Path(old_snapshot['path']).resolve()==(ROOT.parent/'load-ledger.jsonl').resolve()
    assert digest(raw[:old_snapshot['prefix_bytes']])==old_snapshot['sha256']
    assert old_snapshot['sha256']!=digest(raw)
    now=time.time_ns();assert now>runtime['accounting_deadline_unix_ns']
    sys.path.insert(0,str(ROOT/'volume'))
    p=ROOT/'volume/provision.py';spec=importlib.util.spec_from_file_location('_readonly_old_provision',p)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    backend_before='windows_backend' in sys.modules
    try:module.runtime_from_financial_origin(origin_ref,NONCE)
    except ValueError as error:
        origin_reject=dict(exception=type(error).__name__,message=str(error))
        assert str(error)=='Provision payment ledger source drift or incomplete tail'
    else:raise AssertionError('Old committed-payment proof was unexpectedly usable')
    control=module.ProvisionControl(runtime,watchdog=False)
    try:control.check('work')
    except TimeoutError as error:deadline_reject=dict(exception=type(error).__name__,message=str(error))
    else:raise AssertionError('Old work180 clock unexpectedly usable')
    assert ('windows_backend' in sys.modules)==backend_before is False
    query="Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(python|pythonw|consent|gateway|mock|qdrant)' -or $_.ProcessId -eq 29616 } | Select-Object ProcessId,ParentProcessId,Name,CreationDate,SessionId,ExecutablePath,CommandLine | ConvertTo-Json -Depth 3 -Compress"
    captured=subprocess.run(['powershell.exe','-NoProfile','-Command',query],capture_output=True,text=True,encoding='utf8',errors='replace',check=True)
    observed=json.loads(captured.stdout) if captured.stdout.strip() else []
    if isinstance(observed,dict):observed=[observed]
    relevant=[];opaque=[]
    for item in observed:
        if item['ProcessId']==os.getpid():continue
        command=item.get('CommandLine') or ''
        if item['Name'].lower().startswith(('python','gateway','mock','qdrant')) and not command:opaque.append(item)
        if item['ProcessId']==29616 or item['Name'].lower()=='consent.exe' or any(s in command for s in ('provision.py','host_controller.py','admin_coordinator.py','bootstrap_host','c32-final-execution-20261107',NONCE)):
            relevant.append(item)
    roots=[Path(plan['execution_root']),Path(plan['mount_root']).parent,Path(plan['mount_root']),ROOT/'volume/runs'/NONCE,ROOT.parent/'c32-final-control-20261107'/('host-control-'+NONCE)]
    paths=[dict(path=str(p),exists=p.exists()) for p in roots]
    volumes=[dict(phase_id=x['phase_id'],kind=x['kind'],backing_path=x['backing_path'],backing_exists=Path(x['backing_path']).exists(),mount_path=x['mount_path'],mount_exists=Path(x['mount_path']).exists()) for x in plan['volumes']]
    no_current_executor=not relevant and not opaque
    no_roots=not any(x['exists'] for x in paths)
    no_volumes=not any(x['backing_exists'] or x['mount_exists'] for x in volumes)
    lock=ROOT.parent/'dispatch.global.lock'
    receipt=dict(schema='routecache-old-executor-preparation-audit-v1',at_utc=datetime.now(timezone.utc).isoformat(),
        decision='OLD_EXACT_REQUEST_CANNOT_ENTER_VOLUME_BODY; LIVE_RECHECK_AND_MUTEX_REQUIRED' if no_current_executor and no_roots and no_volumes else 'BLOCKED_CURRENT_EXECUTOR_OR_PATH_UNCERTAINTY',
        old_nonce=NONCE,actual_ledger=ref(ROOT.parent/'load-ledger.jsonl'),balances=closure['actual_balances'],
        canonical_chain=dict(base_prefix_unchanged=True,event_count=5,unique_event_ids=True,previous_sha_chain_checked=True,transfer2787_already_committed=True,charge230_retained=True,stage_and_session_terminal_FAIL=True),
        old_failure=ref(RECOVERY/'FAILED-GROUP-CLOSURE.json'),failed_seal=ref(RECOVERY/'package-seal.json'),old_runtime_plan=ref(plan_path),old_financial_origin=ref(proof_path),old_helper_sources=source_refs,
        pure_negative_checks=dict(actual_original_function='volume/provision.py:25 runtime_from_financial_origin',origin=origin_reject,original_work_deadline=deadline_reject,windows_backend_imported=False,volume_API_calls=0,watchdog_threads_started=0),
        old_postcharge_sha256=old_snapshot['sha256'],current_ledger_differs_from_old_payment_snapshot=True,
        old_work_deadline_unix_ns=runtime['work_deadline_unix_ns'],observed_now_unix_ns=now,
        process_snapshot=observed,own_readonly_auditor_pid=os.getpid(),matching_current_executor=relevant,opaque_relevant_processes=opaque,no_current_executor_observed=no_current_executor,
        root_paths=paths,exact18volume_paths=volumes,no_old_roots_or_exact_volume_paths_observed=no_roots and no_volumes,
        mutex=dict(file=ref(lock) if lock.exists() else None,live_owner='UNKNOWN_NOT_QUERIED',lock_acquisitions=0,file_read_does_not_prove_unlocked=True,
            required_live_gate='Acquire the existing canonical dispatch.global.lock byte0 before any fresh admission, transfer or charge; retain across provisioning/host ownership handoff without a second controller'),
        old_request_cancellation_history='UNKNOWN_NO_SHELLEXECUTE_RETURN_OR_CANCEL_RECEIPT',late_process_creation='NOT_EXCLUDED',
        volume_write_threat=dict(status='REJECTED_FOR_EXACT_PRESERVED_OLD_ARGV_AND_SOURCE',
            argument='No matching/opaque process is present now. A later launch must re-enter main at line223; its exact old proof requires a complete ledger SHA which already differs. The old failure prefix is immutable and future events only append, so the old required bytes cannot become current again. main rejects before importing WindowsBackend or creating nonce receipts. In addition each provision step checks the original expired180 clock before calling admin/create.',
            assumptions=['Retain the exact recorded old argv, runtime-plan, financial proof and helper bytes','Never restore/truncate the canonical ledger to the old paid snapshot','Recheck process/path/source/proof state while holding the owning dispatch lock before a new activation']),
        remaining_missing_evidence=['No actual ShellExecute completion/cancellation or admin HANDLE/PID/exit exists; do not label historical request cancelled or all admin resources closed','Current byte0 lock owner is not proved by this read-only audit; actual exclusive acquisition is mandatory only in an authorized live entry'],
        new_live_calls=dict(RunAs=0,tokens=0,volume=0,services=0,ledger_writes=0,mutex_acquisitions=0),
        audit_script=ref(__file__))
    assert ref(ROOT.parent/'load-ledger.jsonl')['sha256']==EXPECTED_LEDGER
    with (OUT/'OLD-EXECUTOR-AUDIT.json').open('x',encoding='utf8') as stream:json.dump(receipt,stream,ensure_ascii=False,indent=2)
    text='''# 旧RunAs与写入互斥：只读核验

真实账本仍为 `9fad0439257151b47b575c62916035926a0db80c1520d92b8961785393231ff9`，旧前缀不变，五事件链唯一完整：2787秒已转拨，230秒保留，阶段及会话均终态FAIL。余额65142／8405／11853／C64预留1000／活跃预留0。

当前完整相关进程快照没有旧supervisor、provision/helper、consent或命令行不可读的相关Python；仅观察到无关headroom及本次只读审计器。原18个backing/mount路径及旧nonce日志根均不存在。本结论是时点观察，原ShellExecute请求取消、返回和历史子进程退出仍UNKNOWN。

已按旧失败seal逐一核16个helper源码SHA，核旧runtime-plan和付款proof原SHA。实际调用原 `provision.runtime_from_financial_origin` 纯函数，得到 `ValueError: Provision payment ledger source drift or incomplete tail`；未导入WindowsBackend、未启动watchdog、未调用任何卷API。旧proof期望的完整付款后账本SHA为 `939b3de419606381923dc328f84a172ff6769dba305a5637172a7c24eda60800`，当前账本已追加关闭FAIL事件且SHA不同。原180秒工作截止纯检查也明确TimeoutError。

`provision.py:223`在导入WindowsBackend、创建本nonce目录以及所有卷API前调用该校验；`step`每次还在admin/create前检查原180秒时钟。因此，在保持原argv和原件、绝不回退账本的前提下，任何从现在才迟到创建的旧helper都无法进入卷业务。此处排除的是原精确请求的迟到卷写入威胁，不是把“可能迟到创建Python”改判为“操作系统请求已取消”。

只读文件存在/mtime不能证明byte0互斥空闲，本轮没有取锁。新入口在授权后必须先取得既有 `dispatch.global.lock` byte0排他锁，在持锁期间重核旧helper/proof/SHA/无根/无相关或opaque进程，再做新鲜资源准入与收费；单一控制入口持续持锁或做有证明的独占交接。失败、漂移、未知进程、旧根出现或锁不可得，一律不启动。不得为了证明互斥而终止无关进程。

缺失的历史证据仍为旧ShellExecute返回/取消回执及其原admin HANDLE/PID/exit；当前锁占用也尚未实测。没有改旧记录、账本、源码、ACL或卷；所有本次原生RunAs/token/卷/服务/真实锁操作均为0。详细路径、SHA、进程与18卷时点记录见同目录 `OLD-EXECUTOR-AUDIT.json`。
'''
    with (OUT/'OLD-EXECUTOR-AUDIT.md').open('x',encoding='utf8') as stream:stream.write(text)
    print(json.dumps(dict(decision=receipt['decision'],receipt=ref(OUT/'OLD-EXECUTOR-AUDIT.json'),note=ref(OUT/'OLD-EXECUTOR-AUDIT.md'),matching_current_executor=len(relevant),opaque_relevant_processes=len(opaque),ledger_unchanged=True),ensure_ascii=False))

if __name__=='__main__':main()
