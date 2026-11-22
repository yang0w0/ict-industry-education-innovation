"""Existing W2 runner admission only. This module never grants or consumes a ticket."""
from pathlib import Path
import ctypes,hashlib,json,math,os,time,sys
from ctypes import wintypes

ROOT=Path(__file__).resolve().parent
SIGNER='01a1d26f-bfb4-7330-a17d-5cbcddcda329'
RUNNER='01a1d356-9a61-7e83-856d-6fbbf3f7fe90'
SOURCE='724d72ab934febe7a2ec2c73d1b0faf4f4082e240cfc1c156cd663454f997985'
SOURCE_MAP='6014f354ad1a205d908a41f817be00ae1a0de1d3ba81452dbb19284dd09baa1f'
def require(x,msg):
    if not x:raise ValueError(msg)
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def checked(ref):
    require(sha(ref['path'])==ref['sha256'],'artifact drift '+str(ref['path']));return Path(ref['path'])

def handle_identity(handle):
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.GetProcessId.argtypes=[wintypes.HANDLE];k.GetProcessId.restype=wintypes.DWORD
    k.GetProcessTimes.argtypes=[wintypes.HANDLE]+[ctypes.POINTER(wintypes.FILETIME)]*4
    k.GetProcessTimes.restype=wintypes.BOOL
    values=[wintypes.FILETIME() for _ in range(4)]
    require(k.GetProcessTimes(int(handle),*(ctypes.byref(v) for v in values)),'GetProcessTimes failed')
    ticks=[(x.dwHighDateTime<<32)|x.dwLowDateTime for x in values]
    return {'pid':int(k.GetProcessId(int(handle))),'creation_filetime_100ns':ticks[0],
        'kernel_cpu_100ns':ticks[2],'user_cpu_100ns':ticks[3]}

def actual_parent_and_job(binding):
    require(os.name=='nt','native fixture requires the existing Windows Job runner')
    parent=os.getppid();require(parent==binding['driver_parent_pid'],'actual parent PID differs')
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];k.OpenProcess.restype=wintypes.HANDLE
    k.CloseHandle.argtypes=[wintypes.HANDLE];k.CloseHandle.restype=wintypes.BOOL
    handle=k.OpenProcess(0x1000,False,parent);require(handle,'cannot retain parent query HANDLE')
    try:identity=handle_identity(handle)
    finally:k.CloseHandle(handle)
    require(identity['creation_filetime_100ns']==binding['driver_parent_creation_filetime_100ns'],'actual parent creation identity differs')
    k.GetCurrentProcess.restype=wintypes.HANDLE
    k.IsProcessInJob.argtypes=[wintypes.HANDLE,wintypes.HANDLE,ctypes.POINTER(wintypes.BOOL)]
    k.IsProcessInJob.restype=wintypes.BOOL;in_job=wintypes.BOOL()
    require(k.IsProcessInJob(k.GetCurrentProcess(),None,ctypes.byref(in_job)) and in_job.value,'driver is outside a Job')
    return {'parent':identity,'driver_in_Job':True,'exact_owned_Job_identity':'Outer E2E runner retained HANDLE/accounting must prove ownership; any-Job check alone is not that proof.'}

def admit(path,want,entry_wall,entry_mono):
    require(sha(path)==want and os.environ.get('RC_SYNC400_BINDING_SHA256')==want,'outer binding/command environment mismatch')
    for name,digest in read(ROOT/'FIXTURE-FILES-SHA256.json').items():
        p=(ROOT/name).resolve();require(p.is_relative_to(ROOT.resolve()) and sha(p)==digest,'fixture payload drift '+name)
    binding=read(path);request=read(ROOT/'REQUEST.json');static=read(ROOT/'BINDINGS.json')
    require(sys.flags.isolated==1 and Path(sys.executable).resolve()==checked(static['python']).resolve(),
        'isolated pinned Python runtime required')
    require(binding.get('state')=='BOUND_BY_EXISTING_W2_RUNNER','not an E2E bound request')
    require(binding['fixture_manifest_sha256']==sha(ROOT/'FIXTURE-FILES-SHA256.json')
        and binding['fixture_request_sha256']==sha(ROOT/'REQUEST.json'),'fixture/controller composition mismatch')
    checked(binding['runner_manifest']);runner_request=read(checked(binding['runner_request']))
    grant=read(checked(binding['grant']));registry=read(checked(binding['registration']))
    require(grant.get('state')=='GRANTED' and grant.get('owner_thread')==RUNNER
        and grant.get('granted_by_thread')==SIGNER and grant.get('single_use') is True
        and grant.get('no_concurrent_heavy_jobs') is True,'new W2 grant is missing/wrong owner')
    require(grant.get('fixture_requests',{}).get(request['request_id'])==sha(ROOT/'REQUEST.json'),
        'signed W2 grant does not include this exact fixture request')
    require(grant.get('request_sha256')==binding['runner_request']['sha256']
        and runner_request.get('fixture_requests',{}).get(request['request_id'])==sha(ROOT/'REQUEST.json'),
        'runner request/fixture chain differs')
    require(grant.get('support_manifest_sha256')==binding['runner_manifest']['sha256']
        and grant.get('fixture_limits')==request['limits'],'runner support manifest/fixture limits not signed')
    require(grant.get('source_zip_sha256')==SOURCE and grant.get('source_map_sha256')==SOURCE_MAP
        and grant.get('binaries',{}).get('gateway.exe')==static['gateway']['sha256'],'new W2 source/build differs')
    require(registry.get('state')=='GRANTED' and registry.get('ticket_sha256')==binding['grant']['sha256'],
        'coordinator immutable GRANTED register differs')
    require(Path(binding['registration']['path']).resolve()==Path(static['coordinator_registration_path']).resolve(),
        'global registry path changed')
    for key in ('not_before_unix','expires_unix'):
        require(type(grant.get(key)) in (int,float) and math.isfinite(grant[key]),'finite grant validity required')
    require(isinstance(grant.get('nonce'),str) and grant['nonce'] and grant.get('not_before_unix',float('inf'))<=entry_wall
        and grant.get('expires_unix',0)>=entry_wall+420,'new ticket does not contain fixture/return budget')
    require(binding['grant']['sha256']!=static['W1R2_ticket_sha256'],'consumed W1R2 ticket cannot be reused')
    claim=read(checked(binding['outer_claim']))
    require(claim.get('ticket_sha256')==binding['grant']['sha256'] and claim.get('nonce')==grant['nonce'],
        'outer actual nonce claim missing/mismatched')
    output=(Path(claim['output'])/'sync400-wire').resolve()
    require(Path(binding['output']).resolve()==output and not output.exists(),'fresh owned fixture output required')
    passed=read(checked(static['W1R2_coordinator_return']))
    require(passed['actual_result']=='PASS' and passed['state']=='RELEASED' and passed['job_active']==0
        and passed['original_runner_exited'] is True and passed['external_finalizer_exited'] is True
        and passed['forced'] is False and passed['source_zip_sha256']==SOURCE,'new90002 public/return not qualified')
    for ref in (static['gateway'],static['BUILD'],static['W1R2_result'],static['W1R2_external_return']):checked(ref)
    for key in ('phase_expires_unix','phase_expires_monotonic'):
        require(type(binding[key]) in (int,float) and math.isfinite(binding[key]),'finite outer phase cutoff missing')
    require(binding['phase_expires_unix']<=grant['expires_unix'],'outer phase extends grant')
    identity=actual_parent_and_job(binding)
    work_wall=min(entry_wall+360,binding['phase_expires_unix']-60)
    work_mono=min(entry_mono+360,binding['phase_expires_monotonic']-60)
    require(min(work_wall-time.time(),work_mono-time.monotonic())>=340,'full fixture budget not available')
    return binding,static,output,work_wall,work_mono,identity
