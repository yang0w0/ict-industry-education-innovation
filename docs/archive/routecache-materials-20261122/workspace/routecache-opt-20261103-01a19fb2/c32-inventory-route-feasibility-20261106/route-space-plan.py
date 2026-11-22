"""Fresh-stock five-file maximum-saving proposal plus six-file comparison."""
from pathlib import Path
import hashlib, importlib.util, itertools, json, os
import plan_space as core

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
V4=BASE/'c32-inventory-v4-20261106'
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def identity(p):return core.identity(Path(p))
def save(name,value):core.save(HERE/name,value)
def pool_contract():
    path=BASE/'c32-online-epochs-space-plan-20261106/historical/gzip-candidates.json'
    old=read(V4/'space-proposal.json');excluded=set(old['excluded_already_archived_sources'])
    assert len(excluded)==17
    rows=[x for x in read(path)['files'] if x.get('eligible') and x['path'] not in excluded]
    assert len(rows)==10 and len({x['path'] for x in rows})==10
    return path,rows,excluded
def best_fixed(rows,n):
    return min(itertools.combinations(rows,n),key=lambda sub:(-sum(x['net_safe_bytes'] for x in sub),tuple(sorted(x['path'] for x in sub))))
def old_comparison():
    path,rows,excluded=pool_contract();old=read(V4/'space-proposal.json');deficit=old['deficit_bytes']
    five=best_fixed(rows,5);six=best_fixed(rows,6);n5=sum(x['net_safe_bytes'] for x in five);n6=sum(x['net_safe_bytes'] for x in six)
    assert (n5,n6,n5-deficit,n6-deficit)==(501180651,580808114,27228583,106856046)
    value=dict(schema='old_prediction_objective_correction_only',old_proposal=identity(V4/'space-proposal.json'),old_restore_map=identity(V4/'proposed-restore-map.json'),old_planner_reference=identity(HERE/'plan-space-v4-reference.py'),candidate_contract=identity(path),old_deficit_bytes=deficit,corrected_objective='First minimum file count; at a fixed count MAXIMUM net_safe_bytes; ties sorted absolute source paths.',old_selected_safe_bytes=old['selected_net_safe_bytes'],old_selected_margin_bytes=old['terminal_margin_bytes'],five=dict(net_safe_bytes=n5,old_prediction_margin_bytes=n5-deficit,sources=[x['path'] for x in five]),six=dict(net_safe_bytes=n6,old_prediction_margin_bytes=n6-deficit,sources=[x['path'] for x in six]),fresh_actual_stock_status='NOT_YET_SUPPLIED',not_admission=True,no_source_hash_or_scan_performed=True,no_archive_or_compression=True,new_reserved_seconds=0,new_charged_seconds=0)
    save('old-prediction-comparison.json',value)
    return value
def verify_sources(rows):
    path=BASE/'c32-online-epochs-execution-20261106/archive-tool/archive_exact.py'
    assert core.sha(path)=='0de96e9ab3696aca2417be93d6f0188e3db6c861bdab1cad1dd05932f603d13b'
    spec=importlib.util.spec_from_file_location('_route_readonly_handles',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    verified={}
    for row in rows:
        with m.Locked(row['path'],'archive') as f:
            before=f.info();digest,n=m.digest(f.stream);after=f.info()
            assert before==after and before['hardlink_count']==1 and not before['delete_pending'] and not before['directory']
            assert (digest,n)==(row['source_sha256'],row['size'])
            assert all(before[k]==row[k] for k in ('volume_serial','file_index','hardlink_count','mtime_ns','allocated_bytes'))
        verified[row['path']]=dict(original_identity=before,source_bytes=n,source_sha256=digest)
    return verified
def main(stock_path,route_status,route_evidence=None):
    assert route_status in ('STOP','OFFLINE_PASS','NOT_RUN')
    stock_path=Path(stock_path);stock=read(stock_path)
    assert stock.get('complete',True) and not stock['errors'] and stock['gate_bytes']==max(stock['logical_bytes'],stock['allocated_bytes'])
    assert len(stock['roots'])==16 and len({x['root'] for x in stock['roots']})==14
    frozen=read(BASE/'c32-online-epochs-shortpath-20261106/runner/plan.json')
    assert {x['root'] for x in stock['roots']}==set(frozen['roots'])
    contract,rows,excluded=pool_contract();five=best_fixed(rows,5);six=best_fixed(rows,6)
    assert {x['path'] for x in five}.issubset({x['path'] for x in six})
    projected=core.ABBA+sum(core.ADDITIONAL.values());assert projected==3249489646
    deficit=stock['gate_bytes']+projected-core.LIMIT
    minimum=core.choose(rows,deficit)
    # Hash the union once: all five shared members are reused in the comparison.
    verified=verify_sources(six)
    union_order,_=core.order(six,stock['logical_bytes'],stock['allocated_bytes'],18*core.MIB)
    entries={}
    for rank,row in enumerate(union_order,18):
        v=verified[row['path']];family='openloop' if 'openloop' in row['path'] else 'baseline'
        target=BASE/'evidence-archives/online-epochs-space-v4-route'/f'{rank:02d}-{family}-{v["source_sha256"][:12]}-{Path(row["path"]).name}.gz'
        assert not os.path.lexists(target)
        entries[row['path']]=dict(rank=rank,source=row['path'],source_bytes=v['source_bytes'],source_sha256=v['source_sha256'],original_mtime_ns=v['original_identity']['mtime_ns'],original_identity=v['original_identity'],proposed_archive=str(target),archive_bytes=row['compressed_bytes'],archive_sha256=row['compressed_sha256'],archive_expected_allocated_bytes=row['compressed_allocated_upper_bytes'],held_open_allocation_cap_bytes=64*core.MIB,net_logical_bytes=row['size']-row['compressed_bytes'],net_allocated_bytes=row['allocated_bytes']-row['compressed_allocated_upper_bytes'],net_safe_bytes=row['net_safe_bytes'],restore_exact_original_path=row['path'],restore_no_overwrite=True,read_original_path_requires_restore=True,source_verification='One read-only same-handle SHA and unchanged before/after metadata per member of the six-file union; no exclusive occupation admission claimed.')
    variants={}
    for label,selected in [('five_optimal',five),('six_comparison',six)]:
        sequence,_=core.order(selected,stock['logical_bytes'],stock['allocated_bytes'],18*core.MIB)
        phase=core.archive_phase(sequence,stock['logical_bytes'],stock['allocated_bytes'],18*core.MIB)
        savings=sum(x['net_safe_bytes'] for x in selected);guard=stock['gate_bytes']-savings+projected
        variants[label]=dict(file_count=len(selected),objective='MAX net_safe at this fixed file count; deterministic sorted absolute path ties',net_safe_bytes=savings,terminal_forecast_guard_bytes=guard,conditional_margin_bytes=core.LIMIT-guard,conditional_storage_arithmetic_passes=guard<core.LIMIT,historical_archive_phase=dict(**phase,per_target_cap_bytes=64*core.MIB,cap_is_enforced_stop_gate_not_NTFS_natural_bound=True,tool_and_map_growth_bytes=18*core.MIB,margin_bytes=core.LIMIT-phase['maximum_projected_guard_bytes'],previous_targets_keep_caps_until_batch_close=True,closed_safe_credit_only_after_batch_close=True,future_archiver_must_check_each_chunk=True,cap_violation='Keep original/all evidence and stop; no cap increase or retry'),entries=[entries[x['path']] for x in sequence],actual_application_condition=False,not_authorized=True)
    old=read(HERE/'old-prediction-comparison.json');budget_rows=[json.loads(x) for x in (BASE/'load-ledger.jsonl').read_text().splitlines() if x.strip()]
    charged=sum(x.get('inherited_charged_seconds',0)+x.get('charged_seconds',0) for x in budget_rows);assert charged==64662
    runtime=read(BASE/'c32-online-epochs-space-plan-20261106/filesystem-and-runtime.json')
    value=dict(schema='route_feasibility_space_maximum_saving_proposals_v1',authorization='PROPOSAL_ONLY_NOT_AUTHORIZED',actual_application_condition=False,current_route_status=route_status,minimum_experiment_evidence=identity(route_evidence) if route_evidence else None,route_rule='If minimum enumeration experiment fails, current route STOP. Storage arithmetic never substitutes for implementation feasibility or authorizes a real diagnostic.',new_real_diagnostic='NOT_RUN',new_ABBA='NOT_RUN',actual_archive_actions=0,actual_source_removals=0,actual_compression_actions=0,stock=identity(stock_path),stock_is_admission=False,stock_scan_is_atomic=False,existing_logical_bytes=stock['logical_bytes'],existing_allocated_bytes=stock['allocated_bytes'],existing_gate_bytes=stock['gate_bytes'],limit_bytes=core.LIMIT,strict_boundary=True,candidate_contract=identity(contract),old_comparison=identity(HERE/'old-prediction-comparison.json'),old_v4_unchanged=dict(proposal=identity(V4/'space-proposal.json'),map=identity(V4/'proposed-restore-map.json'),planner=identity(V4/'plan_space.py')),excluded_prior17=sorted(excluded),ABBA_bytes=core.ABBA,ABBA_included_once=dict(report_bytes=192*core.MIB,unknown_bytes=64*core.MIB,temporary_archive_copy_bytes=49167026),additional_future_bounds=core.ADDITIONAL,additional_future_bytes=sum(core.ADDITIONAL.values()),total_future_bytes=projected,forecast_before_archives_bytes=stock['gate_bytes']+projected,deficit_bytes=deficit,minimum_count_for_conditional_storage=len(minimum),minimum_count_choice_sources=[x['path'] for x in minimum],maximum_saving_with_one_fewer_file_bytes=sum(sorted((x['net_safe_bytes'] for x in rows),reverse=True)[:max(0,len(minimum)-1)]),variants=variants,recipe=dict(python='3.14.4',zlib='1.3.1.zlib-ng',gzip_level=6,mtime=0,filename='',chunk_bytes=1048576),compression_runtime=runtime['compression_runtime'],python_runtime_dll=runtime['python_runtime_dll'],source_hashes_read_once=6,budget=dict(current_cumulative_seconds=64662,total_seconds=86400,protected_seconds=14640,C64_reserved_seconds=1000,current_unreserved_seconds=6098,new_reserved_seconds=0,new_charged_seconds=0,conditional_future_diagnostic_seconds=250,conditional_future_ABBA_seconds=5200,conditional_balance_after_both_seconds=648),assumptions=['All current tools/evidence counted by fresh stock; only specified bounded future growth is additional.','Next diagnostic retained256MiB/report32MiB/stream-seal4MiB(no raw disk copy)/future tools16MiB/maps2MiB total325058560.','Any extra raw/compressed copy or growth beyond these bounds requires recalculation.','Archive held-open64MiB per target is a future enforced cap, not NTFS natural behavior; all prior caps persist until whole Batch close.','Exclusive source occupation, exact identities, gzip SHA/length, streamed roundtrip, durable mapping and postarchive full stock must all be redone before any separately authorized action.'])
    mapping=dict(schema='route_space_proposed_restore_maps_only',not_authorized=True,never_overwrite_existing_original=True,variants={k:dict(file_count=v['file_count'],entries=v['entries']) for k,v in variants.items()},no_archival_action=True)
    save('space-proposal.json',value);save('proposed-restore-map.json',mapping)
    print(json.dumps(dict(current_route_status=route_status,actual_application_condition=False,existing_gate=stock['gate_bytes'],deficit=deficit,five_net=variants['five_optimal']['net_safe_bytes'],five_margin=variants['five_optimal']['conditional_margin_bytes'],six_net=variants['six_comparison']['net_safe_bytes'],six_margin=variants['six_comparison']['conditional_margin_bytes'],minimum_count=len(minimum))))
if __name__=='__main__':raise SystemExit('Use plan_space.py with explicit fresh stock and route status')
