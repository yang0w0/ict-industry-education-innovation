"""Fail-closed future-child binding gate. Imports do not start processes or sockets.

An external qualified launcher must supply and verify the owned Job/process claim.
This module is not a replacement for its resource monitor or return audit.
"""
from pathlib import Path
import hashlib
import json
import os
import time

ROOT=Path(__file__).resolve().parent
_verified=False

def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def require(ok,why):
    if not ok:raise RuntimeError(why)

def inspect():
    pins=read(ROOT/'RUNTIME-PINS.json')
    for n,want in pins['files'].items():require(sha(ROOT/n)==want,'runtime package drift: '+n)
    require(sha(pins['gateway']['path'])==pins['gateway']['sha256'],'gateway drift')
    require(sha(pins['component_return']['path'])==pins['component_return']['sha256'],'component receipt drift')
    require(sha(pins['exporter']['path'])==pins['exporter']['sha256'],'reviewed converter drift')
    require(sha(pins['python']['path'])==pins['python']['sha256'],'Python executable drift')
    require(sha(ROOT/'RUNTIME-PINS.json')==read(ROOT/'EXECUTION-REQUEST.json')['runtime_pins_sha256'],'runtime pin manifest drift')
    return {'state':'OFFLINE_INSPECT_ONLY_NOT_AUTHORIZED','runtime_files_checked':len(pins['files']),
        'gateway_sha256':pins['gateway']['sha256'],'component_scope':'18roots63leaves/component+build only',
        'ports_not_checked_or_reserved':pins['ports'],'launch_blockers':read(ROOT/'GAPS.json')['minimal_gaps'],
        'sockets_processes_HTTP_native_started':0}

def check(grant_path,grant_sha,claim_path,role,arm=None):
    global _verified
    if not _verified:inspect();_verified=True
    request=read(ROOT/'EXECUTION-REQUEST.json');grant_path=Path(grant_path).resolve()
    require(len(grant_sha)==64 and sha(grant_path)==grant_sha,'external grant SHA mismatch')
    grant=read(grant_path)
    require(grant.get('state')=='GRANTED','no actual GRANTED ticket')
    require(grant.get('request_sha256')==sha(ROOT/'EXECUTION-REQUEST.json'),'ticket request binding mismatch')
    for key in ('run_id','owner','required_signer','runtime_pins_sha256','source_zip_sha256','gateway_sha256','limits','ports','arm_order'):
        require(grant.get(key)==request[key],'ticket immutable field mismatch: '+key)
    require(grant.get('granted_by_thread')==request['required_signer'] and grant.get('nonce') and grant.get('ticket_id'),'issuer/nonce/ticket missing')
    require(grant.get('launcher_binding_reviewed') is True and len(grant.get('launcher_binding_review_receipt_sha256',''))==64,'external launcher binding still unreviewed')
    require(grant['not_before_unix']<=time.time()<grant['expires_unix'],'outside ticket validity')
    reg_path=Path(request['registration_path']).resolve();reg=read(reg_path)
    require(reg.get('state')=='GRANTED' and reg.get('owner')==request['owner'] and reg.get('run_id')==request['run_id'],'foreign/inactive registration')
    require(grant.get('owner_thread') and reg.get('owner_thread')==grant['owner_thread'],'actor owner_thread mismatch')
    require(Path(reg.get('grant','')).resolve()==grant_path and reg.get('grant_sha256')==grant_sha,'registration grant mismatch')
    require(all(reg.get(k)==grant.get(k) for k in ('ticket_id','nonce','granted_by_thread')),'registration identity mismatch')
    claim=read(claim_path)
    require(claim.get('role')==role and claim.get('arm')==arm,'wrong actor/arm claim')
    require(claim.get('ticket_sha256')==grant_sha and claim.get('registration_sha256')==sha(reg_path),'claim binding mismatch')
    require(claim.get('parent_pid')==os.getppid(),'not launched by declared parent')
    runroot=(ROOT/'runs'/request['run_id']).resolve()
    require(Path(claim['run_root']).resolve()==runroot,'foreign output root')
    require(claim.get('job_owned_and_limits_verified') is True and claim.get('parent_creation_filetime_100ns'),'owned Job/parent proof missing')
    # The parent must observe its retained handles, Job and limits. IsProcessInJob
    # here only excludes a plainly uncontained child; it is not Job identity proof.
    require(os.name=='nt','prepared launcher contract is Windows-only')
    import ctypes
    from ctypes import wintypes
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.GetCurrentProcess.restype=wintypes.HANDLE
    k.IsProcessInJob.argtypes=[wintypes.HANDLE,wintypes.HANDLE,ctypes.POINTER(wintypes.BOOL)]
    member=wintypes.BOOL()
    require(k.IsProcessInJob(k.GetCurrentProcess(),None,ctypes.byref(member)) and member.value,'actor outside a Job')
    require(claim['work_deadline_unix']<=grant['expires_unix']-request['limits']['return_reserve_seconds'],'no cleanup reserve')
    require(time.time()<claim['work_deadline_unix'],'dispatch deadline reached')
    require(claim['work_deadline_monotonic']<=claim['entry_monotonic']+request['limits']['wall_seconds']-request['limits']['return_reserve_seconds'],'monotonic reserve missing')
    require(time.monotonic()<claim['work_deadline_monotonic'],'monotonic dispatch deadline reached')
    if arm:
        require(claim.get('gateway_diagnostic_env')==('1' if arm.endswith('ON') else '0'),'gateway environment claim mismatch')
    return grant,claim

def add_grant_arguments(parser):
    parser.add_argument('--grant',required=True,type=Path)
    parser.add_argument('--grant-sha256',required=True)
    parser.add_argument('--claim',required=True,type=Path)
