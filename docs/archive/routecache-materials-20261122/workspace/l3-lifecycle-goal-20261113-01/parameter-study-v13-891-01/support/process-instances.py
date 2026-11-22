"""Exact retained-handle root keys and conservative Job event association."""
import ctypes as C
from ctypes import wintypes as W


def configure_kernel(kernel):
    kernel.GetProcessId.argtypes=[W.HANDLE];kernel.GetProcessId.restype=W.DWORD
    kernel.GetProcessTimes.argtypes=[W.HANDLE,*([C.POINTER(W.FILETIME)]*4)];kernel.GetProcessTimes.restype=W.BOOL
    kernel.QueryInformationJobObject.argtypes=[W.HANDLE,C.c_int,C.c_void_p,W.DWORD,C.POINTER(W.DWORD)];kernel.QueryInformationJobObject.restype=W.BOOL


def kernel_identity(kernel,handle):
    pid=kernel.GetProcessId(int(handle))
    if not pid:raise C.WinError(C.get_last_error())
    values=[W.FILETIME() for _ in range(4)]
    if not kernel.GetProcessTimes(int(handle),*(C.byref(x) for x in values)):raise C.WinError(C.get_last_error())
    ticks=[(x.dwHighDateTime<<32)|x.dwLowDateTime for x in values]
    return {'pid':pid,'creation_filetime_100ns':ticks[0],'exit_filetime_100ns':ticks[1],
            'source':'GetProcessId/GetProcessTimes on queried native HANDLE',
            'units':'raw FILETIME 100ns ticks; actual host clock resolution/accuracy UNKNOWN'}


def require_owned_root(record,observed):
    expected=record['root_handle_identity']
    assert observed.get('member_of_job') is True,'retained root handle not in owned Job'
    assert type(expected['creation_filetime_100ns']) is int and expected['creation_filetime_100ns']>0
    assert type(observed['creation_filetime_100ns']) is int and observed['creation_filetime_100ns']>0
    assert record['pid']==expected['pid']==observed['pid'],'foreign/reused PID refused'
    assert expected['creation_filetime_100ns']==observed['creation_filetime_100ns'],'creation token changed; refuse signal'
    assert record['instance']['pid']==expected['pid'] and record['instance']['creation_filetime_100ns']==expected['creation_filetime_100ns']
    return True


def observe(instances,current,pid,kind,snapshot,when):
    """A fresh native root never inherits a previous instance's psutil data."""
    if kind=='root_suspended_before_resume':
        assert snapshot and snapshot['pid']==pid and snapshot.get('member_of_job') is True,'root needs exact owned handle identity'
        assert type(snapshot['creation_filetime_100ns']) is int and snapshot['creation_filetime_100ns']>0
    ticks=snapshot.get('creation_filetime_100ns') if snapshot else None
    row=next((x for x in instances if x['pid']==pid and ticks is not None and x.get('creation_filetime_100ns')==ticks),None)
    if row is None:
        row={'pid':pid,'instance_id':len(instances)+1,'creation_identity':'UNKNOWN','job_events':[]}
        instances.append(row)
    if snapshot:
        # Exact PID + raw native creation token is the identity. psutil float
        # and pywintypes display timestamps are independent evidence only.
        assert snapshot['pid']==pid and snapshot.get('member_of_job') is True
        for key,value in snapshot.items():
            if value is None and row.get(key) is not None:
                row.setdefault('later_snapshot_unknown_fields',[]).append(key)
            else:row[key]=value
        row['creation_identity']='OBSERVED';row['creation_identity_source']='native raw FILETIME; psutil values separately labelled'
    row['job_events'].append({'kind':kind,'observed_unix':when})
    if kind=='root_suspended_before_resume':row['root_handle_bound']=True
    if kind=='new_process':
        if row.get('new_event_received'):row['duplicate_or_delayed_new_event']=True
        row['new_event_received']=True
        row['new_event_association']='snapshot of current owned Job member; raw event itself contains PID only'
    previous=current.get(pid)
    if previous is None or previous is row or previous.get('terminal_event') or (
            ticks is not None and ticks>=previous.get('creation_filetime_100ns',0)):
        current[pid]=row
    return row


def terminal_event(instances,pid,kind,when,unattributed):
    pending=[x for x in instances if x['pid']==pid and x.get('new_event_received') and not x.get('terminal_event') and not x.get('retained_handle_terminal')]
    event={'kind':kind,'pid':pid,'observed_unix':when,'candidate_instance_ids':[x['instance_id'] for x in pending]}
    if len(pending)==1 and pending[0].get('root_handle_bound'):
        pending[0].setdefault('pid_only_terminal_notifications',[]).append(event)
        event['association']='PID_ONLY; never establishes retained-root termination'
        unattributed.append(event)
    elif len(pending)==1:
        row=pending[0];row['job_events'].append(event);row['terminal_event']=kind
        row['terminal_event_evidence']='unique pending PID-event association; root terminal fact separately comes from retained handle'
    else:
        event['association']='UNKNOWN; no creation token in raw Job event'
        unattributed.append(event)


def job_member_pids(kernel,job):
    capacity=32
    while capacity<=8192:
        buffer=C.create_string_buffer(8+C.sizeof(C.c_size_t)*capacity);returned=W.DWORD()
        ok=kernel.QueryInformationJobObject(int(job),3,buffer,len(buffer),C.byref(returned))
        assigned=W.DWORD.from_buffer(buffer,0).value;count=W.DWORD.from_buffer(buffer,4).value
        if ok:
            assert count<=capacity
            return list((C.c_size_t*count).from_buffer(buffer,8))
        if C.get_last_error()!=234:raise C.WinError(C.get_last_error())
        capacity=max(capacity*2,assigned+8)
    raise RuntimeError('Job member PID inventory exceeds bounded buffer; UNKNOWN')


def settle_accounting(query,now,wait,deadline,allow_wait,abort=lambda:False,seconds=2):
    begin=now();end=min(begin+seconds,deadline-3);samples=[]
    while True:
        value=query();observed=now();samples.append({'observed_unix':observed,'accounting':value})
        if value['ActiveProcesses']==0 or not allow_wait or abort() or observed>=end:break
        wait(min(.02,max(end-observed,0)))
    return {'initial':samples[0]['accounting'],'final':samples[-1]['accounting'],'samples':samples,
            'allow_natural_wait':allow_wait,'waited_seconds':now()-begin,'natural_wait_deadline':end,
            'termination_required':samples[-1]['accounting']['ActiveProcesses']!=0}
