"""Record an actual future reply; default dry and never changes the ledger."""
from pathlib import Path
import argparse
import copy
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'executor'))
from core import read,require,sha,reject_reparse
from restart_entry import load_index,NONCE

def ref(path):return {'path':str(path),'sha256':sha(path)}
def load(reference):
    require(isinstance(reference,dict) and set(reference)=={'path','sha256'},'Exact approval source reference required')
    reject_reparse(reference['path'])
    require(sha(reference['path'])==reference['sha256'],'Approval source changed')
    return read(reference['path'])

def check_reply(raw,decision_sha):
    value=json.loads(raw)
    require(value.get('source')=='actual_user_message' and value.get('answer')=='批准本项','An actual explicit incremental approval is required')
    require(value.get('session_nonce')==NONCE and value.get('decision_sha256')==decision_sha,'Actual reply names another concrete decision/session')
    return value

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--decision',type=Path,required=True);p.add_argument('--approved-decision-sha256',required=True)
    p.add_argument('--reply',type=Path);p.add_argument('--approved-reply-sha256')
    p.add_argument('--record-actual-reply',action='store_true');a=p.parse_args()
    decision_ref={'path':str(a.decision.resolve()),'sha256':a.approved_decision_sha256};decision=load(decision_ref)
    require(decision.get('schema')=='routecache-one-increment-decision-v1' and decision.get('session_nonce')==NONCE,'Unknown concrete incremental decision')
    require(decision['recording_script']==ref(Path(__file__).resolve()),'Approval recording implementation changed')
    pending=decision['pending_index'];index,packet,_=load_index(pending['path'],pending['sha256'])
    require(index['seal_ref']==decision['new_seal'],'Decision names another sealed package')
    require(sha(ROOT.parent/'load-ledger.jsonl')==decision['base_ledger']['sha256'],'Actual budget drifted; old proposal cannot authorize new charges')
    require(decision['increment']=={'protected_transfer_seconds':230,'one_new_provision_attempt':True},'Incremental scope changed')
    if not a.record_actual_reply:
        print(json.dumps(dict(status='DRY_ONLY_NO_APPROVAL_CREATED',session_nonce=NONCE,ledger_writes=0,RunAs_calls=0)));return
    require(a.reply and a.approved_reply_sha256,'Actual reply file and out-of-band reply SHA are required')
    reply_ref={'path':str(a.reply.resolve()),'sha256':a.approved_reply_sha256}
    load(reply_ref);raw=a.reply.read_bytes();check_reply(raw,a.approved_decision_sha256)
    target=ROOT/'runs'/('actual-increment-'+NONCE)
    reject_reparse(target);require(not target.exists(),'Actual incremental record already exists; never overwrite user history')
    template=load(packet['approval']['financial_authorization'])
    require(template.get('is_template') is True,'Expected the preserved pending template')
    grant=copy.deepcopy(template)
    grant.update(origin='explicit_user_message',is_template=False,test_only=False,user_reply=raw.decode('utf8'),
                 actual_user_reply_file=reply_ref,decision_document=decision_ref)
    grant.pop('warning',None)
    # Validate exactly these prospective bytes before publishing any APPROVED input.
    encoded=(json.dumps(grant,ensure_ascii=False,indent=2)+'\n').encode('utf8')
    grant_sha=hashlib.sha256(encoded).hexdigest()
    from financial_provider import validate_grant,FinancialProvider
    validate_grant(grant,expected_sha=grant_sha,raw=encoded,nonce=NONCE,
        seal_sha=index['seal_ref']['sha256'],base_sha=decision['base_ledger']['sha256'],
        budget_sha=sha(ROOT/'plans/budget.json'),provider_sha=sha(ROOT/'executor/financial_provider.py'))
    target.mkdir(exist_ok=False)
    def save(name,value):
        path=target/name
        with path.open('x',encoding='utf8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')
        return ref(path)
    with (target/'actual-user-decision-record.json').open('xb') as stream:stream.write(encoded)
    grant_ref=ref(target/'actual-user-decision-record.json')
    approval=dict(package_sha256=index['seal_ref']['sha256'],measurement_contract=True,admin_operations=True,
        budget_transfer_seconds=230,required_transfer_seconds=230,source_default_change=False,
        financial_authorization=grant_ref,inherited_authorization=grant['inherited_authorization'],
        meaning='Only incremental230 and one new provision are newly approved; technical flags are inherited from the original actual grant.')
    approval_ref=save('approval.json',approval)
    packet=copy.deepcopy(packet);packet.update(approval=approval,approved_user_decision_sha256=grant_sha)
    pure=dict(packet,_finance_action='inspect');provider=FinancialProvider.from_packet(pure)
    require(not provider.started and provider.dispatch_handle is None,'Recording approval must remain read-only for finance')
    packet_ref=save('finance-packet.json',packet)
    actual_index=copy.deepcopy(index);actual_index['finance_packet']=packet_ref
    index_ref=save('entry-index.json',actual_index)
    receipt=save('APPROVAL-RECEIPT.json',dict(status='ACTUAL_INCREMENT_RECORDED_NOT_EXECUTED',decision=decision_ref,
        actual_reply=reply_ref,grant=grant_ref,approval=approval_ref,index=index_ref,
        ledger_sha256=sha(ROOT.parent/'load-ledger.jsonl'),ledger_writes=0,RunAs_calls=0))
    print(json.dumps(dict(receipt=receipt,index=index_ref,approved_user_decision_sha256=grant_sha,ledger_writes=0)))

if __name__=='__main__':main()
