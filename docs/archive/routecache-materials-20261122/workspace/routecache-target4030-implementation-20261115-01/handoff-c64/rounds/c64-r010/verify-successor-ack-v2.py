"""Independent read-only parent audit; writes only its own review receipt."""
import json
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode=True
from round_runtime import HERE, LEDGER, OWNER, LOCK, hc, ps_json
from ledger_helper import read_history


def main():
    f=LEDGER/'rounds/C64-R011'
    offer=hc.read(f/'handoff-offer.json');ack=hc.read(f/'takeover-receipt.json');state=hc.read(LEDGER/'STATE.json')
    required=['human_authorization_verified','later_user_controls_checked','history_chain_verified','source_and_candidate_verified','runtime_free_and_single_owner_verified','baseline_definition_verified','no_branch_worktree_or_model_change','latest_model_control_verified']
    checks=dict(schema=ack.get('schema')=='c64-takeover-ack-v1',status=ack.get('status')=='READY_READ_ONLY',
        nonce=ack.get('nonce')==offer['nonce']==state['handoff']['nonce'],
        parent=ack.get('parent_thread_id')==OWNER==offer['parent']['thread_id'],
        successor=ack.get('successor_thread_id')==hc.read(f/'create-thread-result.json')['resolved_thread_id']==offer['successor']['thread_id'],
        round=ack.get('round_id')=='C64-R011',offer_sha=ack.get('offer_sha256')==hc.sha(f/'handoff-offer.json'),
        authorization=ack.get('authorization_message_id')=='01a1df47-7920-7df3-895b-82badbd02ea0' and ack.get('authorization_text_sha256')=='3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89',
        strict_checks=all(ack.get('checks',{}).get(k) is True for k in required) and all(v is True for v in ack.get('checks',{}).values()),
        read_only=ack.get('runtime_started') is False and ack.get('code_changed') is False,
        owner=state['owner_chat']['thread_id']==OWNER and state['phase']=='HANDOFF_OFFERED' and state['runtime'] is None,
        offered_files=all(hc.sha(LEDGER/p)==h for p,h in offer['files'].items()))
    history=read_history(LEDGER/'HISTORY.jsonl')
    checks['history_chain']=history[-1]['record_sha256']==state['history_last_sha256']==offer['history_last_sha256']
    checks['complete_md']=history==[json.loads(x) for x in re.findall(r'```json\s*\n(.*?)\n```',(LEDGER/'HISTORY.md').read_text('utf-8'),re.S)]
    seal=hc.read(LEDGER.parent/'source-seal-r007-m16/receipt.json');repo=Path(seal['repo'])
    checks['current_source']=all(hc.sha(repo/p)==v['sha256'] for p,v in seal['files'].items())
    checks['current_patch']=__import__('hashlib').sha256(subprocess.check_output(['git','diff','--binary','HEAD'],cwd=repo,stderr=subprocess.DEVNULL)).hexdigest()==seal['tracked_patch_sha256']
    checks['head_branch']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()=='85b2e336eadc37357fab9badd4b4b2b4d658287c' and subprocess.check_output(['git','branch','--show-current'],cwd=repo,text=True).strip()=='publish/current-results-20261114'
    critical=next(d for d in [json.loads(x) for x in re.findall(r'```json\s*\n(.*?)\n```',(f/'entry-handoff.md').read_text('utf-8'),re.S)] if isinstance(d,dict) and d and all(re.match(r'^[A-Z]:',k) and isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) for k,v in d.items()))
    checks['critical_hashes']=all(hc.sha(p)==v for p,v in critical.items())
    index=hc.read(HERE/'evidence-index.json');checks['immutable_evidence']=all(hc.sha(p)==v['sha256'] for p,v in index['files'].items())
    supplement=hc.read(HERE/'evidence-supplement-metadata.json');checks['metadata_supplement']=all(hc.sha(p)==v['sha256'] for p,v in supplement['files'].items())
    checks['production_binary_binding']=hc.sha(LEDGER.parent/'bin/gateway-c64-r005.exe')==hc.read(LEDGER.parent/'source-seal-r005/receipt.json')['binary_sha256']
    checks['current_workspace_seal']=state['current_workspace_source']['sha256']==hc.sha(LEDGER.parent/'source-seal-r007-m16/receipt.json')
    model=hc.read(HERE/'model-control.json');checks['model']=model['model']=='gpt-6.1-sol' and model['thinking']=='max' and model['no_later_human_controls'] is True
    create=hc.read(f/'create-thread-result.json');checks['create_model']=create['model']=='gpt-6.1-sol' and create['thinking']=='max' and create['is_error'] is False
    resources=ps_json("$ports=@(9001,9002,9003,61502,19401,19402,19403,19404,19490,19491,19433,19434,19481,19482); @{services=@(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(gateway.*|baseline|mock.*|llama-server|qdrant|aiperf|go)\\.exe$' } | Select-Object ProcessId,Name,ExecutablePath);listeners=@(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in $ports } | Select-Object LocalPort,OwningProcess)} | ConvertTo-Json -Compress -Depth 4")
    checks['runtime_free']=not LOCK.exists() and not resources['services'] and not resources['listeners']
    hc.write_new(HERE/'parent-ack-review.json',dict(schema='c64-r010-parent-ack-review-v1',status='PASS' if all(checks.values()) else 'FAIL',checks=checks,
        ack_sha256=hc.sha(f/'takeover-receipt.json'),critical_hash_count=len(critical),immutable_evidence_count=len(index['files']),source_files=len(seal['files']),resources=resources,task_complete=False))
    assert all(checks.values()),str(checks)
    print(json.dumps(dict(status='PASS',checks=len(checks),ack_sha256=hc.sha(f/'takeover-receipt.json'),review_sha256=hc.sha(HERE/'parent-ack-review.json'))))


if __name__=='__main__':main()
