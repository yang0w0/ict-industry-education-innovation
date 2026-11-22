"""Native descendant shutdown contract; caller supplies actual owned process/API."""
from pathlib import Path
import subprocess,time
from protocol import require
from runtime_safety import exhaust_cleanup

def stop_owned_process(proc,log,path,interrupt,save,creation_time,kernel_cpu,clock=time):
    gateway=Path(proc.args[0]).name.lower()=='gateway.exe'
    budget=8 if gateway else 10
    began=clock.monotonic()
    closed={'pid':proc.pid,'forced':False,'signal_started_unix':clock.time(),'stop_budget_seconds':budget}
    process_errors=[]
    try:closed['create_time']=creation_time(proc.pid)
    except BaseException:closed['create_time']=getattr(proc,'_cache_native_create_time',None)
    try:
        if proc.poll() is None:
            try:closed['interrupt_helper_exit']=interrupt(proc.pid)
            except BaseException as e:closed['interrupt_error']=type(e).__name__
            try:proc.wait(timeout=max(0,budget-(clock.monotonic()-began)))
            except subprocess.TimeoutExpired:
                closed['forced']=True
                proc.kill();proc.wait(timeout=2)
        closed['exit_code']=proc.returncode
    except BaseException as e:
        closed['process_operation_error']=type(e).__name__
        closed['forced']=True
        process_errors=exhaust_cleanup([('fallback kill',lambda:proc.kill() if proc.poll() is None else None),
                                       ('fallback actual wait',lambda:proc.wait(timeout=2))])
        closed['exit_code']=proc.returncode
    finally:
        try:closed['kernel_cpu_seconds']=kernel_cpu(proc)
        except BaseException:closed['kernel_cpu_seconds']=None
        closed['role']={'gateway.exe':'gateway','mock-backend.exe':'mock','qdrant.exe':'qdrant'}.get(
            Path(proc.args[0]).name.lower(),'dependency')
        closed['closure_path']=str(path)
        closed['signal_to_exit_seconds']=clock.monotonic()-began
        closed['cleanup_errors']=process_errors+exhaust_cleanup([('log close',log.close)])
        errors=exhaust_cleanup([('closure receipt',lambda:save(path,closed))])
        closed['cleanup_errors']+=errors
    require(not closed['forced'] and closed.get('exit_code')==0 and not closed.get('interrupt_error')
            and not closed['cleanup_errors'] and closed['signal_to_exit_seconds']<=budget,
            'abnormal or over-budget owned process shutdown: '+str(path))
    return closed
