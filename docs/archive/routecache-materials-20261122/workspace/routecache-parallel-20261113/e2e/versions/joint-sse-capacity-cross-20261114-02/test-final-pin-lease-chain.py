"""Use exact final request SHA with isolated peer/continuation/LINE, no native."""
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack
import copy,json
from prepare import ROOT,read,save,sha
import controller as c
import runtime_contract as rc
base=ROOT/'audits/final-pin-lease-chain-01';assert not base.exists();base.mkdir(parents=True)
stage=base/'stage';line=base/'LINE';peer=base/'peers/peer.json';registry=base/'registry.json';continuation=base/'continuation.json'
for p in [stage,line,peer.parent]:p.mkdir(parents=True,exist_ok=True)
save(peer,{'state':'RELEASED','simulation_only':True});save(line/'performance-window.json',{'state':'RELEASED','simulation_only':True})
save(registry,{'owner_thread':rc.COORD,'complete_live_registry':True,'peer_windows':[str(peer)],'simulation_only':True})
save(continuation,{'source_thread_id':rc.COORD,'input':'SYNTHETIC_ONLY_NOT_AUTHORITY','simulation_only':True})
grant=copy.deepcopy(read(ROOT/'GRANT.template.json'))
grant.update(state='GRANTED',nonce='SYNTHETIC_FINAL_PIN_CHAIN_ONLY',not_before_unix=999,expires_unix=2000,
 peer_registry_path=str(registry),peer_registry_sha256=sha(registry),continuation_path=str(continuation),continuation_sha256=sha(continuation))
allowed={ROOT/'MACHINE-REQUEST-CROSS.json',ROOT/'controller.py',ROOT/'SUPPORT-SHA256.json'}
ops=[]
def check(path,real_pins=False):
    p=Path(path).resolve();assert p.is_relative_to(base.resolve()) or(real_pins and p in allowed),str(p)
    return p
def local_read(path):p=check(path);ops.append(('read-isolated',str(p)));return read(p)
def local_sha(path):p=check(path);ops.append(('sha-isolated',str(p)));return sha(p)
def pin_read(path):p=check(path,True);ops.append(('read-final-pin-or-isolated',str(p)));return read(p)
def pin_sha(path):p=check(path,True);ops.append(('sha-final-pin-or-isolated',str(p)));return sha(p)
with ExitStack() as stack:
    stack.enter_context(patch.object(rc,'ROOT',stage));stack.enter_context(patch.object(rc,'LINE',line))
    stack.enter_context(patch.object(rc,'read',local_read));stack.enter_context(patch.object(rc,'sha',local_sha))
    stack.enter_context(patch.object(c,'read',pin_read));stack.enter_context(patch.object(c,'sha',pin_sha))
    assert c.validate_grant(grant,1000)
    p=Path(grant['continuation_path']);assert p.is_absolute() and c.sha(p)==grant['continuation_sha256']
    msg=c.read(p);assert msg['source_thread_id']==rc.COORD and msg['input'].strip()
    paths=c.lease_paths(grant);assert paths==[peer]
    values=c.check_leases(paths,True);assert values[str(peer)]['state']=='RELEASED'
save(ROOT/'FINAL-PIN-LEASE-CHAIN-CONTROLS-01.json',{'status':'PASS_EXACT_FINAL_REQUEST_THROUGH_ISOLATED_LEASE_CHAIN','request_sha256':sha(ROOT/'MACHINE-REQUEST-CROSS.json'),
 'controller_sha256':sha(ROOT/'controller.py'),'runtime_contract_sha256':sha(ROOT/'runtime_contract.py'),'support_sha256':sha(ROOT/'SUPPORT-SHA256.json'),
 'composition_sha256':sha(ROOT/'COMPOSITION.json'),'new_run_id':rc.RUN_ID,'all_own_peer_LINE_continuation_registry_paths_isolated':str(base),
 'guarded_operations':ops,'only_actual_input_reads':'the final request/controller/support byte pins; no actual registry or lease reads/writes',
 'real_authority':'NOT_ISSUED_OR_CONSUMED','actual_Go_Job_process_inventory_ports':'NOT_TOUCHED'})
print('PASS: exact final request SHA -> validate_grant -> absolute fake continuation -> lease_paths -> check_leases incl isolated own LINE; no native')
