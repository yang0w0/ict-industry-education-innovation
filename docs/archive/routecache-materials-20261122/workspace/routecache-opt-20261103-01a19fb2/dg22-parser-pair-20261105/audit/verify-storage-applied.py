"""Independent post-apply read-only SHA/FileID/link/baseline verification."""
from pathlib import Path
import hashlib
import importlib.util
import json
import sys

sys.dont_write_bytecode=True
OUT=Path(__file__).resolve().parent
TASK=OUT.parent
BASE=TASK.parent
PREPARE=TASK/'prepare'


def sha(path):
    with Path(path).open('rb')as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))


def main():
    proposal=PREPARE/'storage-proposal.json';auth_path=PREPARE/'storage-user-authorization.json';journal_path=PREPARE/'storage-apply-journal.json'
    plan,auth,journal=read(proposal),read(auth_path),read(journal_path)
    assert sha(proposal)==auth['proposal_sha256']==journal['proposal_sha256']
    assert sha(auth_path)==journal['authorization_sha256']
    assert sha(PREPARE/'apply-approved-storage.py')==auth['script_sha256']
    assert auth['explicit_user_approved'] and auth['approved_exact_target_count']==29
    assert journal['state']=='complete_exact_approved_storage' and len(journal['completed'])==29 and journal['protected_unchanged']
    assert auth['authorized_targets']==[r['target']['path']for g in plan['groups']for r in g['replacements']]
    groups=[];rows=[]
    for g in plan['groups']:
        c=g['canonical'];expected=c['physical_id'];n=1+len(g['replacements'])
        for row in [c,*(v['target']for v in g['replacements'])]:
            p=Path(row['path']);s=p.stat(follow_symlinks=False)
            assert not getattr(s,'st_file_attributes',0)&0x400
            assert [s.st_dev,s.st_ino]==expected and s.st_nlink==n and s.st_size==row['logical_bytes']
            assert sha(p)==row['sha256']==c['sha256']
            rows.append({'path':str(p),'sha256':row['sha256'],'actual_physical_id':[s.st_dev,s.st_ino],'actual_links':s.st_nlink,'bytes':s.st_size})
        groups.append({'canonical':c['path'],'entities':n,'actual_physical_id':expected,'sha256':c['sha256']})
    assert len(rows)==31 and len({tuple(r['actual_physical_id'])for r in rows})==2
    for path,digest in auth['dependencies_sha256'].items():assert sha(path)==digest
    for path,digest in journal['protected_sha256'].items():assert sha(path)==digest
    baseline=read(TASK/'retained-baseline.json')
    for path,value in baseline['files'].items():assert sha(path)==value['sha256']
    assert (baseline['observed_correct_recoveries'],baseline['historical_opportunities'],baseline['unique_recovered_input_ids'])==(318,544,169)
    old=BASE/'dg22-cache-c30-followup-20261105/storage';old_plan=read(old/'hardlink-proposal.json');old_c=old_plan['canonical'];old_rows=[old_c,*(v['target']for v in old_plan['replacements'])]
    assert len(old_rows)==22
    old_checked=[]
    for row in old_rows:
        p=Path(row['path']);s=p.stat(follow_symlinks=False)
        assert sha(p)==row['sha256'] and [s.st_dev,s.st_ino]==old_c['physical_id'] and s.st_nlink==22
        old_checked.append(str(p))
    calculated=journal['inventory_before']['allocated_bytes']-journal['inventory_after']['allocated_bytes']
    assert calculated==journal['allocated_net_saving_bytes']==259932160
    expected=sum(r['target']['allocated_bytes']for g in plan['groups']for r in g['replacements'])
    assert expected==260001792
    spec=importlib.util.spec_from_file_location('_independent_post_apply_inventory',BASE/'storage_inventory.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    roots=[Path(r['root'])for r in read(PREPARE/'initial-resources.json')['inventory']['roots']]
    fresh=module.inventory(roots);assert not fresh['errors']
    gate=max(fresh['logical_bytes'],fresh['allocated_bytes'])
    result={'passed':True,'source_proposal_sha256':sha(proposal),'executor_sha256':auth['script_sha256'],'application_journal_sha256':sha(journal_path),
        'actual_paths_checked':31,'actual_unique_physical_entities':2,'groups':groups,'rows':rows,
        'old_exact21_targets_and_canonical_unchanged':True,'old_paths_checked':old_checked,
        'retained_318_544_169_files_unchanged':True,'application_dependencies_match_exact_authorization':True,
        'bracket_allocated_net_saving_bytes':calculated,'target_allocation_released_opportunity_bytes':expected,
        'bracket_metadata_growth_and_rounding_bytes':expected-calculated,
        'fresh_inventory':fresh,'fresh_gate_bytes':gate,'native_538MiB_forecast_bytes':538*1024**2,
        'fresh_headroom_after_native_only_bytes':24*1024**3-gate-538*1024**2,
        'note':'Fresh stock includes later preparation/audit growth; bracket net saving is independently recomputed from the retained before/after inventory. Build650MiB is a separate nonconcurrent admission, not included in native-only headroom.',
        'historical_file_or_service_mutations_during_review':0,'business_requests':0,
        'fresh_snapshot_taken_before_writing_this_report':True}
    (OUT/'storage-post-apply-review.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k]for k in ['passed','actual_paths_checked','actual_unique_physical_entities','bracket_allocated_net_saving_bytes','bracket_metadata_growth_and_rounding_bytes','fresh_gate_bytes','fresh_headroom_after_native_only_bytes']}))


if __name__=='__main__':main()
