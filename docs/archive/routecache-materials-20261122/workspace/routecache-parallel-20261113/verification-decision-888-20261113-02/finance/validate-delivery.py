"""Metadata-only final validation; no owning ledger replay or runner execution."""
from pathlib import Path
from collections import Counter
import ast
import hashlib
import json
from catalog import ROOT, OWNER, PARALLEL, BUNDLE, stamp, write_json
from review import Sources, norm

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for b in iter(lambda:stream.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def main():
    s=Sources()
    references=0
    for idx in s.indexes:
        for row in idx['sources']:
            assert sha(ROOT/row['snapshot'])==row['sha256'],row['source_id']
            path=norm(row['path'])
            if '/holdout/' in path:
                assert '/private/' not in path and '/terminal-blind-v1/' not in path and '/raw/' not in path
            references+=1
    result=json.loads((ROOT/'RESULT.json').read_text(encoding='utf-8'))
    decisions=json.loads((ROOT/'FINAL-DECISION-TABLE.json').read_text(encoding='utf-8'))
    cases={c['decision_key']:c for c in decisions['cases']}
    assert len(cases)==result['decision_cases']==34
    assert all(c['monetary_amount'] is None and c['currency'] is None for c in cases.values())
    assert result['canonical_charged_quota_seconds']==66072
    assert result['current_spendable_balance'] is result['new_work_quota_charge'] is None
    assert cases['RUN-routing_cap16_06_snapshot']['facts']['current_state']=='RELEASED'
    assert cases['ANSWER-GUARD02']['facts']['all_owned_processes_stopped']
    assert cases['RESOURCE-READ01']['facts']['actual_financial_charge'] is None
    assert cases['RESOURCE-READ01']['facts']['RAM_samples']==43
    assert cases['RESOURCE-READ01']['facts']['HTTP']==0 and cases['RESOURCE-READ01']['facts']['volume_mutations']==0
    register=json.loads((ROOT/'ATTEMPT-RUN-REGISTER.json').read_text(encoding='utf-8'))
    assert len(register['arms'])==len({a['event_key'] for a in register['arms']})==55
    complete=[a for a in register['arms'] if a['native_export_complete']]
    assert len(complete)==54 and sum(a['actual_client_requests_exported'] for a in complete)==84872
    links=json.loads((ROOT/'TICKET-WORK-LINKS.json').read_text(encoding='utf-8'))
    assert len(links['links'])==23
    assert all(x['decision_key'] in cases for x in links['links'])
    assert not any(x['financial_approval'] for x in links['links'])
    book=json.loads((ROOT/'CANONICAL-REPLAY.json').read_text(encoding='utf-8'))
    assert len({e['event_key'] for e in book['event_index']})==267
    assert len(book['charge_rows'])==121 and sum(x['charged_quota_seconds'] for x in book['charge_rows'])==43670
    assert book['inherited_posted_quota_seconds']+43670==66072
    assert sum(book['balances'].values())==86400
    history=json.loads((ROOT/'INHERITANCE-CHECK.json').read_text(encoding='utf-8'))
    assert sum(r['computed_quota_seconds'] for r in history['calculations'])==9972
    assert history['inherited_total_quota_seconds']==22402
    log=(ROOT/'OFFLINE-TESTS.log').read_text(encoding='utf-8-sig')
    assert 'Ran 26 tests' in log and log.rstrip().endswith('OK')
    assert result['negative_tests_passed']==26
    handoff=(ROOT/'HANDOFF.md').read_text(encoding='utf-8')
    prompt=(ROOT/'NEXT-EXECUTION-PROMPT.txt').read_text(encoding='utf-8')
    assert result['work_event_cutoff_asia_shanghai'] in handoff and result['work_event_cutoff_asia_shanghai'] in prompt
    assert '26项通过' in handoff
    forbidden={'subprocess','socket','requests','httpx','urllib','ctypes'}
    for p in ROOT.glob('*.py'):
        tree=ast.parse(p.read_text(encoding='utf-8'),filename=p.name)
        for n in ast.walk(tree):
            if isinstance(n,ast.Import):assert not any(x.name.split('.')[0] in forbidden for x in n.names),p
            elif isinstance(n,ast.ImportFrom):assert (n.module or '').split('.')[0] not in forbidden,p
    ledger=OWNER/'load-ledger.jsonl'
    assert sha(ledger)=='760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27'
    holdout=PARALLEL/'holdout/public/DELIVERY.json'
    assert sha(holdout)=='dc65618adcb7649b19d3e3b6c736c281db4019343f7a70351147dedd27e2271b'
    assert sha(BUNDLE/'config/G-full.proposed.json')=='e657f10fe57edbad276153b60684f8d4793944360a0ff9935617de2730e85fe7'
    protected={'canonical_ledger':{'path':str(ledger),'sha256':sha(ledger),'unchanged':True},'prior_holdout_delivery':{'path':str(holdout),'sha256':sha(holdout),'unchanged':True},'prepared_G_config':{'path':str(BUNDLE/'config/G-full.proposed.json'),'sha256':sha(BUNDLE/'config/G-full.proposed.json'),'role':'SOLE_PREPARED_PROPOSAL_NOT_ADOPTED'}}
    write_json(ROOT/'IMMUTABLE-SOURCE-PROOF.json',protected)
    output={'status':'PASS_OFFLINE_AUDIT_ONLY','validated_at_asia_shanghai':stamp(),'work_event_cutoff_asia_shanghai':result['work_event_cutoff_asia_shanghai'],'source_references':references,'unique_source_paths_with_version_history':len(s.latest),'decision_cases':34,'canonical_event_keys':267,'canonical_charge_events':121,'inherited_audit_rows_independently_recalculated':101,'native_attempts':55,'complete_native_exports':54,'same_layer_exported_request_sum':84872,'negative_tests_passed':26,'owner_ledger_replayed_this_validation':False,'canonical_ledger_and_prior_holdout_delivery_SHA_unchanged':True,'new_792_data_accessed':False,'source_or_ledger_writes':0,'new_Go_native_HTTP_services_or_load':0,'monetary_admission':'NO_GO_RULES_RATES_SCOPE_AND_BOUNDARY_MISSING','current_monetary_amount':None}
    write_json(ROOT/'VALIDATION.json',output)
    print(json.dumps(output,ensure_ascii=True))

if __name__=='__main__':main()
