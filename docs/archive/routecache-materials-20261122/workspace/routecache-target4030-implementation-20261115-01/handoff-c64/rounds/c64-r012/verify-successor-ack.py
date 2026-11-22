"""Read-only independent parent review; only writes this parent's review receipt."""
import json
import os
import re
import subprocess
import sys
import time

sys.dont_write_bytecode=True
from campaign_common import HERE, LEDGER, OWNER, hc


def main():
    n=LEDGER/'rounds/C64-R013'
    if not (n/'takeover-receipt.json').exists():
        print('ACK_PENDING');return
    ack=hc.read(n/'takeover-receipt.json');offer=hc.read(n/'handoff-offer.json');s=hc.read(LEDGER/'STATE.json')
    checks={}
    checks['ack_schema_status']=ack.get('schema')=='c64-takeover-ack-v1' and ack.get('status')=='READY_READ_ONLY'
    checks['nonce']=ack.get('nonce')==offer['nonce']=='2ec0d4d5518bea045910ed108db957df674c7598ea320442'
    checks['parent_successor_round']=ack.get('parent_thread_id')==OWNER==offer['parent']['thread_id'] and ack.get('successor_thread_id')==offer['successor']['thread_id']=='01a1e1d7-49ee-78c1-9784-7b6bbf88d4c7' and ack.get('round_id')=='C64-R013'
    required={'human_authorization_verified','later_user_controls_checked','history_chain_verified','source_and_candidate_verified','runtime_free_and_single_owner_verified','baseline_definition_verified','no_branch_worktree_or_model_change','latest_model_control_verified'}
    checks['strict_boolean_checks']=required<=ack.get('checks',{}).keys() and all(type(v) is bool and v is True for v in ack['checks'].values())
    checks['no_child_runtime_or_code_change']=ack.get('runtime_started') is ack.get('code_changed') is False
    checks['authorization_message_sha']=ack.get('authorization_message_id')=='01a1df47-7920-7df3-895b-82badbd02ea0' and ack.get('authorization_text_sha256')==hc.sha(LEDGER/'authorization-full-instruction.txt')=='3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89'
    checks['offer_sha']=ack.get('offer_sha256')==hc.sha(n/'handoff-offer.json')=='2a9d407133822c0ed778d25a4054bd98780a0e26580863d16603097cba019fea'
    checks['all_offer_files']=all(hc.sha(LEDGER/f)==d for f,d in offer['files'].items())
    checks['parent_sole_owner']=s['owner_chat']==offer['parent'] and s['phase']=='HANDOFF_OFFERED' and s['current_round']=='C64-R012' and s['runtime'] is None and s['task_complete'] is False
    rows=hc.read_history(LEDGER/'HISTORY.jsonl')
    blocks=[json.loads(x) for x in re.findall(r'```json\s*\n(.*?)\n```',(LEDGER/'HISTORY.md').read_text('utf-8'),re.S)]
    checks['whole_history_and_md']=rows==blocks and rows[-1]['record_sha256']==s['history_last_sha256']==offer['history_last_sha256']
    proof=hc.read(n/'create-thread-result.json')
    checks['actual_unique_create_sol_max']=proof['resolved_thread_id']==offer['successor']['thread_id'] and proof['resolved_host_id']=='local' and proof['is_error'] is False and proof['model']=='gpt-6.1-sol' and proof['thinking']=='max'
    key_hashes={}
    for block in re.findall(r'```json\s*\n(.*?)\n```',(n/'entry-handoff.md').read_text('utf-8'),re.S):
        v=json.loads(block)
        if isinstance(v,dict):key_hashes.update({p:d for p,d in v.items() if re.match(r'^[A-Za-z]:\\',p)})
    checks['entry59_key_hashes']=len(key_hashes)==59 and all(hc.sha(p)==d for p,d in key_hashes.items())
    index_counts={}
    for name in ['evidence-index.json','evidence-supplement-metadata.json','evidence-supplement-handoff.json']:
        files=hc.read(HERE/name)['files'];index_counts[name]=len(files)
        checks[name]=all(hc.sha(p)==(v if isinstance(v,str) else v['sha256']) for p,v in files.items())
    checks['expected_index_counts']=list(index_counts.values())==[611,4,10]
    r7=hc.read(LEDGER.parent/'source-seal-r007-m16/receipt.json');r5=hc.read(LEDGER.parent/'source-seal-r005/receipt.json');repo=r7['repo']
    checks['current1431_source']=len(r7['files'])==1431 and all(hc.sha(os.path.join(repo,p))==v['sha256'] for p,v in r7['files'].items())
    checks['r005_production_binding']=r7['production_source_receipt_sha256']==hc.sha(LEDGER.parent/'source-seal-r005/receipt.json') and r7['binary_sha256']==r5['binary_sha256']==hc.sha(r5['binary'])
    env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
    def git(*a):return subprocess.check_output(['git','-C',repo,*a],env=env,stderr=subprocess.PIPE)
    import hashlib
    checks['branch_head_patch']=git('rev-parse','HEAD').decode().strip()=='85b2e336eadc37357fab9badd4b4b2b4d658287c' and git('branch','--show-current').decode().strip()=='publish/current-results-20261114' and hashlib.sha256(git('diff','--binary','HEAD')).hexdigest()==r7['tracked_patch_sha256']=='a2f36d9c8b29eb6a94c6c31757c5878d08de7876eb22904dd260952eff3bc86c'
    checks['formal_binary_and_identity']=hc.sha(LEDGER.parent/'bin/gateway.exe')=='3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad' and s['adopted_version']['complete_c64_candidate_id']=='44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a'
    checks['fixed_direct_rr_baseline']=hc.sha(LEDGER.parent.parent/'routecache-full-vs-baseline-20261115-01/bin/baseline.exe')=='c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00'
    ps="$ports=@(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object {$_.LocalPort -in @(19401,19402,19403,19404,19490,19491,19433,19434,19481,19482)} | Select-Object LocalPort,OwningProcess); $services=@(Get-CimInstance Win32_Process | Where-Object {$_.Name -match '^(gateway.*|baseline|mock.*|llama-server|qdrant|aiperf|go)\\.exe$'} | Select-Object ProcessId,Name); @{ports=$ports;services=$services}|ConvertTo-Json -Compress"
    resources=json.loads(subprocess.check_output(['pwsh','-NoProfile','-Command',ps],text=True,encoding='utf-8'))
    checks['global_resources_free']=not resources['ports'] and not resources['services'] and not (LEDGER.parent.parent/'routecache-performance-runtime.lock.json').exists()
    passed=all(type(v) is bool and v for v in checks.values())
    review=dict(schema='c64-r012-parent-ack-review-v1',status='PASS_ALL' if passed else 'FAILED',checked_unix=time.time(),checks=checks,history_records=len(rows),all_md_json_objects=len(blocks),index_counts=index_counts,source_files=1431,ack_sha256=hc.sha(n/'takeover-receipt.json'),offer_sha256=hc.sha(n/'handoff-offer.json'),resources=resources,whole_machine_cpu_exclusive='NOT_CLAIMED',task_complete=False)
    name='parent-ack-review.json' if passed else 'parent-ack-review-failed-'+str(len(list(HERE.glob('parent-ack-review-failed-*.json')))+1).zfill(2)+'.json'
    hc.write_new(HERE/name,review)
    print(json.dumps(dict(status=review['status'],checks=len(checks),failed=[k for k,v in checks.items() if not v],path=str(HERE/name),sha256=hc.sha(HERE/name)),ensure_ascii=False))


if __name__=='__main__':
    main()
