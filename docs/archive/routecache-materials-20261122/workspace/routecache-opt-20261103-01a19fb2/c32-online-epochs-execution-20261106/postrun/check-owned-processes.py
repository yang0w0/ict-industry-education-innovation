"""Exact PID/create_time post-failure checks; never signals any process."""
from pathlib import Path
from datetime import datetime,timezone
import json
import psutil

HERE=Path(__file__).resolve().parent
SUITE=HERE.parent


def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))


def main():
    rows=[]
    for path in (SUITE/'controller-processes').glob('*.json'):
        x=read(path)
        for prefix in ('','wrapper_'):
            if prefix+'pid' in x:rows.append(dict(pid=x[prefix+'pid'],create_time=x[prefix+'create_time'],name=prefix+path.stem,receipt=str(path)))
    for path in [SUITE/'group-reservation.json',SUITE/'campaign/a01/dispatch.json']:
        x=read(path);rows.append(dict(pid=x['pid'],create_time=x['create_time'],name=path.stem,receipt=str(path)))
    role=read(SUITE/'campaign/a01/c032/nt/role-closed.json')
    for row in role['processes']:rows.append(dict(row,receipt='role-closed.json'))
    states=[];seen=set()
    for row in rows:
        key=(row['pid'],row['create_time'])
        if key in seen:continue
        seen.add(key)
        try:
            process=psutil.Process(row['pid']);current=process.create_time()
            if abs(current-row['create_time'])>=.001:state='PID_REUSED_ORIGINAL_EXITED'
            else:state='ORIGINAL_ALIVE' if process.is_running() else 'ORIGINAL_EXITED'
            row.update(current_create_time=current,state=state)
        except psutil.NoSuchProcess:row['state']='PID_ABSENT_ORIGINAL_EXITED'
        except psutil.AccessDenied:row['state']='UNKNOWN_ACCESS_DENIED'
        states.append(row)
    quiescence=read(SUITE/'campaign/a01/batches/c032-gateway/dual-backend-quiescence.json')
    result=dict(at_utc=datetime.now(timezone.utc).isoformat(),exact_owned_processes=states,
        checked=len(states),survivors=[r for r in states if r['state']=='ORIGINAL_ALIVE'],
        unknown=[r for r in states if r['state'].startswith('UNKNOWN')],
        role_closed_flag=role['closed'],role_closed_survivors=role['surviving_owned_pids'],
        actual_started_role_count=len(role['processes']),gateway_or_native_process_started=False,
        mock_pre_stop_real_quiescence=bool(quiescence['passed'] and quiescence['before_Mock_stop']),
        limitations='Generic window cost_incomplete/snapshot_failure and role semantic_drained=unverified are preserved; no complete performance window is asserted.',
        process_signals_sent_by_this_check=0,other_tasks_or_MC_touched=False)
    result['passed']=not result['survivors'] and not result['unknown'] and role['closed'] and not role['surviving_owned_pids']
    (HERE/'process-cleanup.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'passed':result['passed'],'checked':result['checked'],'survivors':len(result['survivors']),'unknown':len(result['unknown'])}))


if __name__=='__main__':main()
