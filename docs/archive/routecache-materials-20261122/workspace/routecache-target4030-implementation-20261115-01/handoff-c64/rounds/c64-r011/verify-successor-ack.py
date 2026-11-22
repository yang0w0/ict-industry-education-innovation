"""Read-only verification plus a private parent-review receipt. Never transfers owner."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
LEDGER = HERE.parents[1]
NEXT = LEDGER/'rounds/C64-R012'
sys.path.insert(0, str(LEDGER))
import handoff_control as hc
from ledger_helper import read_history, sha


def blocks(path):
    return [json.loads(value) for value in re.findall(r'```json\s*\n(.*?)```',Path(path).read_text('utf-8'),re.S)]


def main():
    assert len(sys.argv)==2, 'Supply exact ACK SHA from the successor message'
    ack = hc.read(NEXT/'takeover-receipt.json')
    offer = hc.read(NEXT/'handoff-offer.json')
    state = hc.read(LEDGER/'STATE.json')
    checks = {}
    checks['receipt_sha_from_message'] = sha(NEXT/'takeover-receipt.json')==sys.argv[1]
    checks['receipt_schema_and_status'] = ack.get('schema')=='c64-takeover-ack-v1' and ack.get('status')=='READY_READ_ONLY'
    checks['actual_ids_nonce_round'] = (ack.get('parent_thread_id')==offer['parent']['thread_id']==state['owner_chat']['thread_id']=='01a1e0ee-5f5f-7233-9269-e195f3fdb6e8'
        and ack.get('successor_thread_id')==offer['successor']['thread_id']=='01a1e109-f672-7681-b268-45ef980bcc5a'
        and ack.get('nonce')==offer['nonce']=='464a93404750874be5082ce0162499ad3c1200d0bad8d788'
        and ack.get('round_id')==offer['round_id']=='C64-R012')
    checks['authority_identity'] = (ack.get('authorization_message_id')=='01a1df47-7920-7df3-895b-82badbd02ea0'
        and ack.get('authorization_text_sha256')==state['authorization']['authorization_text_sha256']=='3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89')
    required={'human_authorization_verified','later_user_controls_checked','history_chain_verified','source_and_candidate_verified',
        'runtime_free_and_single_owner_verified','baseline_definition_verified','no_branch_worktree_or_model_change','latest_model_control_verified'}
    checks['strict_required_bool_checks'] = required<=set(ack.get('checks',{})) and all(value is True for value in ack.get('checks',{}).values())
    checks['no_early_runtime_or_source_changes'] = ack.get('runtime_started') is False and ack.get('code_changed') is False
    checks['offer_binding'] = ack.get('offer_sha256')==sha(NEXT/'handoff-offer.json')
    checks['offer_seven_files'] = len(offer['files'])==7 and all(sha(LEDGER/name)==value for name,value in offer['files'].items())
    rows=read_history(LEDGER/'HISTORY.jsonl')
    checks['full_history_chain'] = rows[-1]['record_sha256']==state['history_last_sha256']==offer['history_last_sha256']
    checks['all_history_md_json_semantics'] = blocks(LEDGER/'HISTORY.md')==rows
    entry=blocks(NEXT/'entry-handoff.md')
    path_hashes={k:v for obj in entry if isinstance(obj,dict) for k,v in obj.items() if Path(k).is_absolute()}
    checks['entry_immutable_hashes'] = bool(path_hashes) and all(sha(path)==value for path,value in path_hashes.items())
    result=hc.read(HERE/'round-result.json');qualification=hc.read(HERE/'native-source-qualification.json')
    summary=next(obj for obj in entry if obj.get('round_id')=='C64-R011')
    checks['entry_summary_semantics'] = (summary['counts']==result['counts']==qualification['counts'] and summary['correctness']==result['correctness']
        and summary['adoption']==result['adoption'] and summary['comparisons']==result['comparisons'] and summary['functional_requests']==14 and summary['performance_windows']==0)
    charter=blocks(LEDGER/'CHARTER.md')
    checks['charter_semantics'] = charter[0]==state['authorization'] and charter[2]==hc.read(state['target_revision']['path'])
    best=blocks(LEDGER/'BEST.md')
    for d,j in zip(best[:4],[6,8,9,10]):
        rr=hc.read(LEDGER/f'rounds/C64-R{j:03}/round-result.json');perf=hc.read(LEDGER.parent.parent/f'rc4030-perf/c64-r{j:03}/c64-result.json')
        assert d['pooled']==perf['pooled'] and d['gains']==perf['pooled_gain_percent'] and d['paired']==perf['paired'] and d['quality']==rr['correctness']
        assert d['adoption']==(rr['adoption']['status'] if isinstance(rr['adoption'],dict) else rr['adoption'])
    checks['all_best_md_semantics'] = len(best)==5 and best[4]==dict(counts=qualification['counts'],correctness=result['correctness'],adoption=result['adoption'],comparisons=result['comparisons'])
    counts={}
    for name in ['evidence-index.json','evidence-supplement-metadata.json','evidence-supplement-handoff.json']:
        files=hc.read(HERE/name)['files'];counts[name]=len(files)
        checks[name] = all(sha(path)==value['sha256'] and Path(path).stat().st_size==value['bytes'] for path,value in files.items())
    source=hc.read(state['current_workspace_source']['receipt']);repo=Path(source['repo'])
    checks['current_1431_source'] = len(source['files'])==1431 and all(sha(repo/name)==value['sha256'] for name,value in source['files'].items())
    patch=subprocess.check_output(['git','--no-optional-locks','diff','--binary','HEAD'],cwd=repo,stderr=subprocess.DEVNULL)
    checks['current_r007_patch'] = hashlib.sha256(patch).hexdigest()==state['source_state']['working_tree_tracked_patch_sha256']
    checks['branch_and_head'] = (subprocess.check_output(['git','--no-optional-locks','branch','--show-current'],cwd=repo).decode().strip()==state['source_state']['git_branch']
        and subprocess.check_output(['git','--no-optional-locks','rev-parse','HEAD'],cwd=repo).decode().strip()==state['source_state']['git_head'])
    checks['candidate_and_formal_binding'] = (sha(state['source_state']['binary'])==state['source_state']['binary_sha256']
        and sha(state['source_state']['source_receipt'])==state['source_state']['source_receipt_sha256']
        and sha(state['adopted_version']['binary'])==state['adopted_version']['binary_sha256']
        and state['adopted_version']['complete_c64_candidate_id']=='44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a')
    checks['fixed_baseline'] = sha(state['c64_baseline']['binary'])==state['c64_baseline']['sha256'] and sha(state['c64_baseline']['protocol'])==state['c64_baseline']['protocol_sha256']
    creation=hc.read(NEXT/'create-thread-result.json')
    checks['actual_sol_max_create'] = (creation['resolved_thread_id']==offer['successor']['thread_id'] and creation['is_error'] is False
        and creation['model']=='gpt-6.1-sol' and creation['thinking']=='max')
    checks['single_owner_runtime_free'] = state['phase']=='HANDOFF_OFFERED' and state['runtime'] is None and not (LEDGER.parent.parent/'routecache-performance-runtime.lock.json').exists()
    command="@{ services=@(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(gateway.*|baseline|mock.*|llama-server|qdrant|aiperf|go)\\.exe$' } | Select-Object ProcessId,Name); ports=@(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in @(19401,19402,19403,19404,19490,19491,19433,19434,19481,19482) } | Select-Object LocalPort,OwningProcess) } | ConvertTo-Json -Compress"
    resources=json.loads(subprocess.check_output(['pwsh','-NoProfile','-Command',command],text=True,encoding='utf-8'))
    checks['services_and_ports_free'] = not resources['services'] and not resources['ports']
    assert all(value is True for value in checks.values()), checks
    review=dict(schema='c64-r011-parent-ack-review-v1',status='PASS',checked_unix=time.time(),ack_sha256=sha(NEXT/'takeover-receipt.json'),
        offer_sha256=sha(NEXT/'handoff-offer.json'),history_records=len(rows),history_last_sha256=rows[-1]['record_sha256'],
        checks=checks,evidence_counts=counts,source_files=1431,resources=resources,task_complete=False)
    hc.write_new(HERE/'parent-ack-review.json',review)
    print(json.dumps(dict(status='PASS',checks=len(checks),evidence_counts=counts,history_records=len(rows),review_sha256=sha(HERE/'parent-ack-review.json'))))


if __name__=='__main__':main()
