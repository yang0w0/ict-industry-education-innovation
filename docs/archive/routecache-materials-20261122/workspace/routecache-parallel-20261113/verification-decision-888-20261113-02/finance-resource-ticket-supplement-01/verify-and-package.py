"""One source-only supplement. The original finance package is never rewritten."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import json

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
ORIGINAL=BASE/'finance'
EXPECTED={
 'ticket':'e94ffda5b63a6c6aad46c73ff6e562fe08ad7bb91a0727e61f518808930d8152',
 'envelope':'5eda6d226614f8c147c050f6adf307c5dd8c1584eb23c65e675b06cbcd9931f3',
 'return':'e073f4cacbf60b574c6b5bee79213ffae16b1790d0cc8370dfb8bd2d0dab97e4'}

def sha(raw):return hashlib.sha256(raw).hexdigest()
def save_once(path,value):
    raw=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    if path.exists():assert path.read_bytes()==raw,path
    else:path.write_bytes(raw)

def main():
    before={n:sha((ORIGINAL/n).read_bytes()) for n in ['DELIVERY.json','FILES-SHA256.json']}
    assert before=={'DELIVERY.json':'028073609d5ee026cbea0e56f266d23d18610b350b5a4969707d3d8166a0d164','FILES-SHA256.json':'c938cd24dc2bd5eb85e10451d9c3847936691340c8f812b6ba5aba057c4acda4'}
    old=json.loads((ORIGINAL/'DELIVERY.json').read_text(encoding='utf-8'))
    paths={
      'ticket':BASE.parents[1]/'l3-lifecycle-goal-20261113-01/analysis/window-readonly-inventory-888-02.json',
      'envelope':BASE/'coordinator-decisions/resource-review-888-02-20261113-01/DECISION-ENVELOPE.json',
      'return':BASE/'authority-resources-controller/read-window-01/RETURN.json'}
    data={};refs={};(ROOT/'sources').mkdir(exist_ok=True)
    for kind,path in paths.items():
        raw=path.read_bytes();assert sha(raw)==EXPECTED[kind],kind
        dest=ROOT/'sources'/path.name
        if dest.exists():assert dest.read_bytes()==raw
        else:dest.write_bytes(raw)
        data[kind]=json.loads(raw)
        refs[kind]={'path':str(path),'sha256':EXPECTED[kind],'bytes':len(raw),'copy':dest.relative_to(ROOT).as_posix()}
    ticket,envelope,returned=(data[k] for k in ['ticket','envelope','return'])
    assert ticket['status']=='ISSUED_EXCLUSIVE_READ_WINDOW'
    assert ticket['issuer_thread_id']==envelope['source_thread_id']=='01a1d26f-bfb4-7330-a17d-5cbcddcda329'
    assert ticket['recipient_thread_id']==envelope['recipient_thread_id']=='01a1d356-9c11-77a0-9a3b-4a2cebde4bcd'
    assert ticket['ticket_id']==envelope['ticket_id']==returned['ticket_id']=='resource-review-888-02-20261113-01'
    assert ticket['request_sha256']==envelope['request_sha256']
    assert Path(ticket['actual_decision_source']['path']).resolve()==paths['envelope'].resolve()
    assert ticket['actual_decision_source']['sha256']==EXPECTED['envelope']
    assert returned['ticket_sha256']==EXPECTED['ticket']
    assert ticket['max_seconds']==60 and ticket['max_attempts']==1 and ticket['no_service_or_volume_mutation'] is True
    assert returned['actual_financial_charge'] is None
    result={'kind':'SOURCE_COMPLETION_ONLY_NOT_FINANCIAL_AUTHORIZATION','status':'RESOURCE_READ01_ORIGINAL_TICKET_SOURCE_GAP_RESOLVED','original_package':{'directory':str(ORIGINAL),'files':old['files'],'delivery_sha256':before['DELIVERY.json'],'manifest_sha256':before['FILES-SHA256.json'],'work_event_cutoff_asia_shanghai':old['work_event_cutoff_asia_shanghai'],'not_recollected_recalculated_or_resealed':True},'resolved_gap':{'decision_key':'RESOURCE-READ01','item':'原始完整资源票内容的可审阅路径','new_state':'SUPPLIED_SHA_AND_CROSS_REFERENCES_VERIFIED','other_34_decisions_and_26_tests':'UNCHANGED_NOT_RERUN'},'sources':refs,'authority_layers':{'actual_ticket_status':ticket['status'],'purpose':ticket['purpose'],'issuer_thread_id':ticket['issuer_thread_id'],'recipient_thread_id':ticket['recipient_thread_id'],'envelope_source_truncated':envelope['source_truncated'],'envelope_actual_machine_ticket_issued_field':envelope['actual_machine_ticket_issued'],'layer_note':'The source envelope is not itself promoted to an issued ticket. Issued read-only permission is evidenced by the separate actual ticket, precisely bound to that envelope.'},'financial_limits':{'only_readonly_machine_permission':True,'new_financial_or_formal_approval':False,'currency':None,'rate':None,'applicable_financial_authorization':None,'actual_financial_charge':None,'execution_limit_seconds_not_fee':60,'recorded_elapsed_seconds_not_fee':returned['elapsed_seconds'],'original_financial_NO_GO':'UNCHANGED','no_60_or_42_second_charge_or_refund':True},'scope':{'new_work_after_original_cutoff_added':False,'new_machine_window':False,'Go_native_HTTP_services_load_or_scanner_execution':0,'owning_ledger_writes':0,'original_package_writes':0},'next_step':'Merge only this source-gap resolution into the group decision. Reuse the original next-step prompt, skipping the now-supplied original-ticket item; all rate/scope/financial-approval gaps remain.'}
    save_once(ROOT/'SUPPLEMENT.json',result)
    after={n:sha((ORIGINAL/n).read_bytes()) for n in before};assert after==before
    validation={'status':'PASS_SOURCE_ONLY','three_full_file_SHAs':EXPECTED,'ticket_envelope_return_identity_request_links_verified':True,'original_1074_package_index_hashes_unchanged':after,'original_files_rehashed':0,'original_package_resealed':False,'old_work_event_cutoff_preserved':old['work_event_cutoff_asia_shanghai'],'new_financial_authorization':False,'fee_or_refund_created':False,'source_or_ledger_writes':0}
    save_once(ROOT/'VALIDATION.json',validation)
    files={p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in sorted(ROOT.rglob('*')) if p.is_file() and p.name not in ['FILES-SHA256.json','DELIVERY.json'] and '__pycache__' not in p.parts}
    save_once(ROOT/'FILES-SHA256.json',files)
    delivery={'status':result['status'],'supplement':'SUPPLEMENT.json','supplement_sha256':sha((ROOT/'SUPPLEMENT.json').read_bytes()),'manifest':'FILES-SHA256.json','manifest_sha256':sha((ROOT/'FILES-SHA256.json').read_bytes()),'original_delivery_sha256':before['DELIVERY.json'],'original1074_unchanged':True,'financial_NO_GO_unchanged':True}
    save_once(ROOT/'DELIVERY.json',delivery)
    for n,h in files.items():assert sha((ROOT/n).read_bytes())==h,n
    print(json.dumps({'status':'PASS_SOURCE_ONLY','delivery_path':str(ROOT/'DELIVERY.json'),'delivery_sha256':sha((ROOT/'DELIVERY.json').read_bytes()),'original_1074_resealed':False,'financial_charge':None},ensure_ascii=True))

if __name__=='__main__':main()
