"""Independent parent review before any owner transfer; metadata only."""
import json
from pathlib import Path
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True
from round_runtime import HERE, LEDGER, OWNER, hc, ps_json


def main():
    f=LEDGER/'rounds/C64-R008'
    offer=hc.read(f/'handoff-offer.json')
    ack=hc.read(f/'takeover-receipt.json')
    state=hc.read(LEDGER/'STATE.json')
    required={'human_authorization_verified','later_user_controls_checked','history_chain_verified','source_and_candidate_verified',
        'runtime_free_and_single_owner_verified','baseline_definition_verified','no_branch_worktree_or_model_change','latest_model_control_verified'}
    checks=dict(sole_parent_owner=state['owner_chat']['thread_id']==OWNER and state['phase']=='HANDOFF_OFFERED',
        successor=ack.get('successor_thread_id')==offer['successor']['thread_id']=='01a1e08b-37f8-7b51-ae2b-c644c9869707',
        parent=ack.get('parent_thread_id')==OWNER,round=ack.get('round_id')=='C64-R008',status=ack.get('status')=='READY_READ_ONLY',
        nonce=ack.get('nonce')==offer['nonce']=='73d854e7675b114abdf6558216b39ba1b1a751f1cf08aac0',
        offered_hash=ack.get('offer_sha256')==hc.sha(f/'handoff-offer.json'),
        original_authority=ack.get('authorization_message_id')=='01a1df47-7920-7df3-895b-82badbd02ea0' and ack.get('authorization_text_sha256')=='3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89',
        no_runtime_or_code_change=ack.get('runtime_started') is False and ack.get('code_changed') is False,
        required_checks=required.issubset(ack.get('checks',{})),strict_bool_checks=bool(ack.get('checks')) and all(type(v) is bool and v is True for v in ack.get('checks',{}).values()),
        offer_files=all(hc.sha(LEDGER/p)==v for p,v in offer['files'].items()),
        global_lock_absent=not (LEDGER.parent.parent/'routecache-performance-runtime.lock.json').exists(),runtime_absent=state['runtime'] is None)
    rows=hc.read_history(LEDGER/'HISTORY.jsonl')
    blocks=[json.loads(b) for b in re.findall(r'```json\s*\n(.*?)\n```',(LEDGER/'HISTORY.md').read_text('utf-8'),re.S)]
    checks['history_chain_and_all_md_blocks']=blocks==rows and rows[-1]['record_sha256']==state['history_last_sha256']==offer['history_last_sha256']
    receipt=hc.read(LEDGER.parent/'source-seal-r007-m16/receipt.json');repo=Path(receipt['repo'])
    drift=[p for p,v in receipt['files'].items() if not (repo/p).is_file() or hc.sha(repo/p)!=v['sha256']]
    checks['current_1431_source_files']=len(receipt['files'])==1431 and not drift
    checks['git_branch_head_and_current_patch']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()==receipt['git_head'] and subprocess.check_output(['git','branch','--show-current'],cwd=repo,text=True).strip()==receipt['git_branch'] and __import__('hashlib').sha256(subprocess.check_output(['git','diff','--binary','HEAD'],cwd=repo,stderr=subprocess.DEVNULL)).hexdigest()==receipt['tracked_patch_sha256']
    checks['source_seal_and_patch']=hc.sha(LEDGER.parent/'source-seal-r007-m16/receipt.json')==state['current_workspace_source']['sha256'] and hc.sha(LEDGER.parent/'source-seal-r007-m16/tracked-wip.patch')==receipt['tracked_patch_sha256']
    checks['binary_r005_binding']=hc.sha(LEDGER.parent/'bin/gateway-c64-r005.exe')==hc.read(LEDGER.parent/'source-seal-r005/receipt.json')['binary_sha256']==receipt['binary_sha256']
    checks['retained_anchor']=hc.sha(LEDGER.parent/'bin/gateway.exe')==state['adopted_version']['binary_sha256']=='3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad'
    base=state['c64_baseline'];checks['baseline']=hc.sha(base['binary'])==base['sha256'] and hc.sha(base['source'])==base['source_sha256'] and hc.sha(base['protocol'])==base['protocol_sha256']
    entry_hashes=json.loads(re.findall(r'```json\s*\n(.*?)\n```',(f/'entry-handoff.md').read_text('utf-8'),re.S)[0])
    checks['entry_all_evidence_hashes']=all(hc.sha(p)==v for p,v in entry_hashes.items())
    index=hc.read(HERE/'evidence-index.json')['files'];checks['sealed_round_evidence']=all(hc.sha(p)==v for p,v in index.items())
    model=hc.read(HERE/'model-control.json');checks['model_control']=model['model']=='gpt-6.1-sol' and model['thinking']=='max' and model['source_message_id']=='01a1dfd1-0740-70c1-8be6-b268e61d8476' and model['exact_human_text']=='后面的模型不要用Astra，全用6.1solmax\n'
    resources=ps_json("$ports=@(9001,9002,9003,61502,19401,19402,19403,19404,19490,19491,19433,19434,19481,19482); @{services=@(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(gateway.*|baseline|mock.*|llama-server|qdrant|aiperf|go)\\.exe$' } | Select-Object ProcessId,Name);listeners=@(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in $ports } | Select-Object LocalPort,OwningProcess)} | ConvertTo-Json -Compress -Depth 4")
    checks['resources_free']=not resources['services'] and not resources['listeners']
    proof=dict(schema='c64-r007-parent-ack-review-v1',status='PASS' if all(checks.values()) else 'FAIL',checked_unix=time.time(),
        checks=checks,ack_sha256=hc.sha(f/'takeover-receipt.json'),source_drift=drift,source_files=1431,history_records=len(rows),
        sealed_evidence_files=len(index),entry_evidence_hashes=len(entry_hashes),resources=resources,task_complete=False)
    hc.write_new(HERE/'parent-ack-review.json',proof)
    assert all(checks.values()), json.dumps(checks)
    print(json.dumps(dict(status=proof['status'],checks=len(checks),ack_sha256=proof['ack_sha256'],history_records=len(rows),evidence_files=len(index))))


if __name__=='__main__':
    main()
