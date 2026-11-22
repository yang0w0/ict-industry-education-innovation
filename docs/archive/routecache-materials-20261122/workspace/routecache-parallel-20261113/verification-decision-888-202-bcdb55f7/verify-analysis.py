"""Verify existing source bytes and derived tables; no live object or collector calls."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parent


def read(path):return json.loads(Path(path).read_text('utf-8-sig'))


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def need(value,message):
    if not value:raise ValueError(message)


def main():
    index=read(ROOT/'SOURCE-INDEX.json')
    for source in index['sources']:
        path=Path(source['path'])
        need(sha(path)==source['sha256'] and path.stat().st_size==source['bytes'],'Original source drift: '+str(path))
    window=read(ROOT.parent/'read-window-01/inventory.json')
    result=read(ROOT.parent/'read-window-01/RETURN.json')
    mapping=read(ROOT/'MOUNT-MAPPING-18.json')
    rows=mapping['rows']
    need(len(rows)==18 and len({(row['phase_id'],row['kind']) for row in rows})==18,'18 unique phase/kind rows required')
    need(mapping['all_original_error_indices']==list(range(18)),'Original error coverage differs')
    manifest=read(ROOT/'sources/R12-provision-manifest.original.json')
    for row in rows:
        original=window['inventory']['errors'][row['original_window_namespace']['error_index']]
        old=manifest['volumes'][row['historical']['manifest_volume_index']]
        need(row['mount_path']==original['path']==old['mount_path'],'Mount/source association differs')
        need(row['backing_path']==old['backing_path'],'Backing association differs')
        need(row['original_window_namespace']['old_witness']==original['old_witness'] and
             row['original_window_namespace']['new_witness']==original['new_witness'],'Original object witness differs')
        need(row['historical']['EOF_bytes']==old['file']['eof_bytes'] and
             row['historical']['fixed_footer']==old['file']['fixed_footer'],'Historical metadata differs')
        need(row['frozen_pre_window_backing_point']['current_allocation_bytes'] is None,'Historical allocation became current')
        need(row['original_window_namespace']['actual_target_GUID'] is None and
             row['permission_evidence']['actual_target_DACL'] is None,'Missing current proof was invented')
        need(not row['automatic_whitelist_allowed'] and not row['old_allocation_or_mock_substitution_allowed'],'Unsafe substitution')
        need(not row['original_window_namespace']['followed_or_subtree_enumerated'],'Unobserved subtree claimed')
    absence=read(ROOT/'ABSENCE-DIFF-11.json')
    need(len(absence['rows'])==11 and absence['changed_rows']==2 and absence['unchanged_rows']==9,'Absence denominator differs')
    changes=[]
    for row in absence['rows']:
        before=window['absent_before'][row['before_index']]
        after=window['absent_after'][row['after_index']]
        need(row['target']==before['path']==after['path'],'Absent target differs')
        need(row['complete_before_parent_witness']==before['parent'] and
             row['complete_after_parent_witness']==after['parent'],'Parent witness differs')
        diff={key:dict(before=before['parent'].get(key),after=after['parent'].get(key))
              for key in sorted(set(before['parent'])|set(after['parent'])) if before['parent'].get(key)!=after['parent'].get(key)}
        need(row['changed_fields']==diff,'Exact absence diff differs')
        need(row['actual_writer_identity'] is None and row['continuous_absence_or_zero_growth']=='UNKNOWN','Actor/interval invented')
        if diff:changes.append(row)
    need(len(changes)==2 and all(set(row['changed_fields'])=={'directory_stamp'} for row in changes),'Change field differs')
    need(result['status']==mapping['original_overall_status']=='READ_WINDOW_FAIL_RETAINED' and
         absence['original_absence_stable'] is False,'Original FAIL was changed')
    contract=read(ROOT/'COLLECTOR-CONTRACT.proposed.json')
    decision=read(ROOT/'NEXT-DECISION.json')
    need(contract['status']=='PROPOSED_NOT_ADOPTED_NOT_IMPLEMENTED_NOT_EXECUTED','Design scope changed')
    need(len(contract['scope']['known_mount_candidates'])==18 and
         all(not row['current_target_allowlisted'] for row in contract['scope']['known_mount_candidates']),'Candidate became whitelist')
    need(contract['runtime']['implementation'] is None and contract['runtime']['command'] is None and
         contract['runtime']['new_ticket'] is None,'Runtime action invented')
    need(not contract['accounting']['outer_plus_inner_added_together'] and
         not contract['accounting']['skip_known_mount_subtree_allowed'],'Counting contract unsafe')
    need(decision['status']=='NO_NEW_MACHINE_REQUEST' and not decision['new_measurement_requested_now'],'Unexpected machine request')
    need(decision['concrete_proposed_contract']['sha256']==sha(ROOT/'COLLECTOR-CONTRACT.proposed.json'),'Decision names another contract')
    if (ROOT/'DELIVERY-SHA256.json').exists():
        for name,expected in read(ROOT/'DELIVERY-SHA256.json')['files'].items():
            path=(ROOT/name).resolve()
            need(path.is_relative_to(ROOT),'Analysis path escape')
            need(path.stat().st_size==expected['bytes'] and sha(path)==expected['sha256'],'Analysis byte drift: '+name)
    print(json.dumps(dict(status='PASS_OFFLINE_DERIVATION_ONLY',mount_rows=18,absence_rows=11,changed_rows=2,
        unchanged_rows=9,original_overall='READ_WINDOW_FAIL_RETAINED',new_measurement_requested=False,
        current_target_queries=0,collector_calls=0)))


if __name__=='__main__':main()
