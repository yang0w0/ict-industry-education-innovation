"""Exact two own closed DB trees: read-only full-byte preparation/code review."""
from pathlib import Path
from contextlib import ExitStack
import ast,datetime as dt,hashlib,json,os,sys

BASE=Path(__file__).resolve().parents[2]
ROOT=BASE/'dual-track-20261104-01a1a60b/resume-storage-recovery-v1'
WORK=ROOT/'copies'
sys.path.insert(0,str(BASE))
read=lambda p:json.loads(Path(p).read_text('utf-8'))
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
reused=read(ROOT/'REUSED-CODE.json')
assert all(sha(BASE/n)==h for n,h in reused['helpers'].items())
assert all(sha(Path(reused[k]['path']))==reused[k]['sha256'] for k in ('prepare_parent','apply_parent'))
from archive_replace import LockedFile,original_process_state,reject_reparse,stat_identity,stream_sha,verify_locked_archive
from storage_inventory import allocated_file_bytes,resource_observation
from admission import LIMITS

ledger=sha(BASE/'load-ledger.jsonl')
proposal=read(WORK/'PROPOSAL.json');auth=read(WORK/'AUTHORIZATION.json')
selected=read(ROOT/'SELECTED.json');restore=read(ROOT/'RESTORE-MAP.json')
allowed=[BASE/f't-01a1a60b/{attempt}/c064/nt/dependencies/qdrant-storage' for attempt in ('b1','a1')]
checks={'only_two_exact_goal_owned_nt_roots':auth['source_roots']==[str(p) for p in allowed]==[x['root'] for x in selected['closed_DB_archive_candidates']],
    'no_prior_original_removal':proposal['originals_removed']==0 and proposal['originals_modified'] is False,
    'delegation_exact_and_independent_review_required':auth['status']=='goal_owner_delegated_exact_scope' and auth['delegation_authorized'] is True and auth['lossless_review_required'] is True and auth['no_other_scope_authorized'] is True,
    'proposal_restore_auth_same_hash':auth['proposal_sha256']==restore['proposal_sha256']==sha(WORK/'PROPOSAL.json'),
    'reused_prepare_apply_and_five_helpers_exact':True,
    'new_scripts_match_declared_hash':sha(ROOT/'prepare_resume_storage.py')==reused['new_prepare_sha256'] and sha(ROOT/'apply_resume_storage.py')==reused['new_apply_sha256'],
    'protected_controls_and_ledger_unchanged':all(sha(p)==h for p,h in proposal['protected_sha256'].items()) and ledger==proposal['ledger_sha256_unchanged']}
old_apply=Path(reused['apply_parent']['path']).read_text('utf-8')
new_apply=(ROOT/'apply_resume_storage.py').read_text('utf-8')
def function_ast(source,name):return ast.dump(next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name==name),include_attributes=False)
checks['actual_disposition_run_logic_unchanged_except_count451_to164']=function_ast(old_apply.replace("'selected_files':451","'selected_files':164"),'run')==function_ast(new_apply,'run')
checks['fresh_code_review_auth_SHA_binding_and_control_locks']=all(text in new_apply for text in ["code.get('authorization_sha256')!=sha(WORK/'AUTHORIZATION.json')","auth.get('lossless_review_required') is not True","controls.append(WORK/'APPLY-CODE-REVIEW.json')","LockedFile(path,delete=False)","handle.mark_delete()","os.fsync(journal.fileno())"])
manifests=[];entries=[];processes=[];restores={x['original_path']:x for x in restore['files']}
for group,choice,scope in zip(proposal['groups'],selected['closed_DB_archive_candidates'],allowed,strict=True):
    manifest_path=WORK/f"db-{group['index']:02d}/manifest.json"
    manifest=read(manifest_path);manifests.append(manifest)
    assert auth['manifest_sha256'][str(manifest_path)]==restore['manifest_sha256'][str(manifest_path)]==sha(manifest_path)
    assert Path(manifest['source_root'])==Path(manifest['restore_root'])==scope.resolve(strict=True)
    assert sha(manifest['closure_source'])==manifest['closure_sha256']==choice['closure_source_sha256']
    closure=read(manifest['closure_source']);assert closure['closed'] is True and not closure['surviving_owned_pids'] and closure['error'] is None
    assert all(sha(choice[name]['path'])==choice[name]['sha256'] for name in ('config','lifecycle'))
    from ruamel.yaml import YAML
    actual=YAML(typ='safe').load(Path(choice['config']['path']).read_text('utf-8'))
    assert Path(actual['storage']['storage_path']).resolve(strict=True)==scope.resolve(strict=True)
    stops=[json.loads(x) for x in Path(choice['lifecycle']['path']).read_text('utf-8').splitlines() if x.strip()]
    assert any(x.get('event')=='PROCESS_STOPPED' and x.get('name')=='qdrant' and x.get('pid')==choice['qdrant_stop']['pid'] and x.get('create_time')==choice['qdrant_stop']['create_time'] for x in stops)
    for p in manifest['original_producers']:
        state=original_process_state(p['pid'],p['create_time'])
        assert state['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited')
        processes.append({'scope':str(scope),'pid':p['pid'],'create_time':p['create_time'],'current':state})
    assert {str(p) for p in scope.rglob('*') if p.is_file()}=={x['source'] for x in manifest['entries']}
    for x in manifest['entries']:
        source,archive=Path(x['source']),Path(x['archive']);reject_reparse(source);reject_reparse(archive)
        assert source.resolve(strict=True)==source and source.is_relative_to(scope) and str(source)==x['restore']
        assert archive==manifest_path.parent/'files'/(source.relative_to(scope).as_posix()+'.gz') and archive.resolve(strict=True)==archive
        assert stat_identity(source)==x['source_identity'] and source.stat().st_nlink==archive.stat().st_nlink==1
        back=restores[str(source)]
        assert back['archive_path']==str(archive) and back['restore_path']==str(source) and back['source_sha256']==x['source_sha256'] and back['source_bytes']==x['source_bytes'] and back['original_mtime_ns']==x['source_identity']['mtime_ns'] and back['archive_sha256']==x['archive_sha256']
        entries.append(x)
checks['exact164_files_unique_and_full_restore_map']=len(entries)==len(restores)==164 and len({x['source'] for x in entries})==164
checks['source_list_authorization_exact']=hashlib.sha256('\n'.join(sorted(x['source'] for x in entries)).encode()).hexdigest()==auth['source_list_sha256']

def guard():
    live=resource_observation(BASE)
    if live['available_memory_bytes']<LIMITS['memory_floor_bytes'] or live['disk_free_bytes']<LIMITS['disk_floor_bytes']:raise RuntimeError('Inherited archive read guard denied')

verified=[]
with ExitStack() as stack:
    for x in entries:
        source=stack.enter_context(LockedFile(x['source'],delete=False))
        digest,count=stream_sha(source.stream,guard)
        assert (digest,count)==(x['source_sha256'],x['source_bytes'])
        archive=stack.enter_context(LockedFile(x['archive'],delete=False))
        verify_locked_archive(x,archive,guard)
        assert stat_identity(Path(x['source']))==x['source_identity']
        verified.append({'source':x['source'],'archive':x['archive'],'source_sha256':digest,'source_bytes':count,'archive_sha256':x['archive_sha256'],'original_mtime_ns':x['source_identity']['mtime_ns'],'full_locked_roundtrip_verified':True})
checks['every_source_and_gzip_fully_read_with_no_delete_handles']=len(verified)==164
checks['all_declared_totals_match']=sum(x['source_bytes'] for x in entries)==proposal['original_logical_bytes']==178810183 and sum(x['archive_bytes'] for x in entries)==proposal['archive_bytes']==4156026
checks['all_originals_still_present_and_unchanged']=all(stat_identity(Path(x['source']))==x['source_identity'] for x in entries)
checks['ledger_and_protected_controls_still_exact']=ledger==sha(BASE/'load-ledger.jsonl') and all(sha(p)==h for p,h in proposal['protected_sha256'].items())
common={'schema':'exact_two_goal_owned_db_lossless_and_code_independent_review_v1','at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'accepted':all(checks.values()),'checks':checks,'scope_roots':[str(p) for p in allowed],'files':164,'original_logical_bytes':178810183,'archive_bytes':4156026,'source_list_sha256':auth['source_list_sha256'],'proposal':{'path':str(WORK/'PROPOSAL.json'),'sha256':sha(WORK/'PROPOSAL.json')},'authorization_sha256':sha(WORK/'AUTHORIZATION.json'),'restore_map_sha256':sha(ROOT/'RESTORE-MAP.json'),'script_sha256':sha(ROOT/'apply_resume_storage.py'),'helper_sha256':{n:sha(BASE/n) for n in reused['helpers']},'current_producer_states':processes,'independently_verified_files':verified,'originals_removed_by_reviewer':0,'services_or_load_started':False,'ledger_mutation':False,'Minecraft_closed_paused_or_trimmed':False,'new_load_admitted':False,'limitations':['This accepts exact lossless preparation/code only. Apply must recheck host/inventory and lock all controls/source/archive records before any native file disposition.','Only the two exact nt roots/164 paths are delegated; nc, prior history, source, canonical binaries and raw logs are excluded.','No DB semantic correctness or new performance result is inferred from byte preservation.','Goal tool status is not changed or asserted active.']}
assert common['accepted'] is True,[k for k,v in checks.items() if not v]
lossless={**common,'accepted_lossless_preparation':True}
for p,value in [(WORK/'INDEPENDENT-REVIEW.json',lossless),(WORK/'APPLY-CODE-REVIEW.json',common),(Path(__file__).resolve().parent/'owned-db-archive-review-v1.json',common)]:
    with p.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=True,indent=2)
print(json.dumps({'accepted':True,'files':len(verified),'original_bytes':178810183,'archive_bytes':4156026,'lossless_review':str(WORK/'INDEPENDENT-REVIEW.json'),'code_review':str(WORK/'APPLY-CODE-REVIEW.json'),'ledger_unchanged':True}))
