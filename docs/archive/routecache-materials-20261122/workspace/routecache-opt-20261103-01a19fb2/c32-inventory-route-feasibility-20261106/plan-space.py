"""Read-only exact-subset proposal; never compress, archive, delete or charge."""
from pathlib import Path
import argparse, hashlib, importlib.util, itertools, json, math, os

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
MIB=1024**2
LIMIT=24*1024**3
ABBA=2924431086
HELD_OPEN_ARCHIVE_ALLOCATION_CAP=64*MIB
ADDITIONAL=dict(next_diagnostic_retained_data_bytes=256*MIB,next_diagnostic_report_bytes=32*MIB,streaming_SHA_seal_and_receipt_peak_bytes=4*MIB,remaining_v4_tools_and_evidence_bytes=16*MIB,new_restore_maps_and_receipts_bytes=2*MIB)
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def identity(p):return dict(path=str(p),bytes=Path(p).stat().st_size,sha256=sha(p))
def save(p,v):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
def choose(rows,required_strictly_greater):
    for n in range(len(rows)+1):
        feasible=[sub for sub in itertools.combinations(rows,n) if sum(x['net_safe_bytes'] for x in sub)>required_strictly_greater]
        if feasible:
            # Minimum file count; among equal counts maximize safe net saving.
            return min(feasible,key=lambda sub:(-sum(x['net_safe_bytes'] for x in sub),tuple(sorted(x['path'] for x in sub))))
    raise RuntimeError('Known eligible pool cannot cover the complete frozen forecast')
def archive_phase(sequence,stock_logical,stock_allocated,metadata_and_tools):
    removed_logical=removed_allocated=held_logical=0;stages=[]
    peak=max(stock_logical,stock_allocated)+metadata_and_tools
    for index,row in enumerate(sequence,1):
        held_logical+=row['compressed_bytes']
        # Previous targets remain held open until the whole Batch closes.
        # Their closed ceil4KiB allocation is never used in this phase.
        logical=stock_logical-removed_logical+held_logical+metadata_and_tools
        allocated=stock_allocated-removed_allocated+index*HELD_OPEN_ARCHIVE_ALLOCATION_CAP+metadata_and_tools
        gate=max(logical,allocated);peak=max(peak,gate)
        stages.append(dict(source=row['path'],stage='target_verified_before_original_removal',protected_open_targets=index,logical_bytes=logical,allocated_bytes=allocated,gate_bytes=gate))
        removed_logical+=row['size'];removed_allocated+=row['allocated_bytes']
    return dict(maximum_projected_guard_bytes=peak,stages=stages,all_targets_held_until_batch_close=True)
def order(rows,stock_logical,stock_allocated,metadata_and_tools):
    def peak(sequence):return archive_phase(sequence,stock_logical,stock_allocated,metadata_and_tools)['maximum_projected_guard_bytes']
    return min(itertools.permutations(rows),key=lambda seq:(peak(seq),tuple(x['path'] for x in seq))),peak
def legacy_v4_main_reference_only(stock_path):
    stock_path=Path(stock_path);stock=read(stock_path)
    assert not stock['errors'] and all(type(stock[k]) is int for k in ('logical_bytes','allocated_bytes','gate_bytes'))
    assert stock['gate_bytes']==max(stock['logical_bytes'],stock['allocated_bytes'])
    assert len(stock['roots'])==16 and len({x['root'] for x in stock['roots']})==14
    frozen=read(BASE/'c32-online-epochs-shortpath-20261106/runner/plan.json')
    assert {x['root'] for x in stock['roots']}==set(frozen['roots'])
    candidates_path=BASE/'c32-online-epochs-space-plan-20261106/historical/gzip-candidates.json'
    pool=read(candidates_path);old_plan=read(BASE/'c32-online-epochs-space-plan-20261106/file-plan.json')
    used={e['source'] for e in old_plan['files']};used.add(read(BASE/'c32-online-epochs-resume17-20261106/archive17/plan.json')['entry']['source']);assert len(used)==17
    rows=[x for x in pool['files'] if x.get('eligible') and x['path'] not in used and Path(x['path']).is_file()]
    assert len({x['path'] for x in rows})==len(rows)
    projected=ABBA+sum(ADDITIONAL.values());deficit=stock['gate_bytes']+projected-LIMIT
    selected=choose(rows,deficit)
    sequence,peak=order(selected,stock['logical_bytes'],stock['allocated_bytes'],ADDITIONAL['remaining_v4_tools_and_evidence_bytes']+ADDITIONAL['new_restore_maps_and_receipts_bytes'])
    source_tool=BASE/'c32-online-epochs-execution-20261106/archive-tool/archive_exact.py'
    assert sha(source_tool)=='0de96e9ab3696aca2417be93d6f0188e3db6c861bdab1cad1dd05932f603d13b'
    spec=importlib.util.spec_from_file_location('_readonly_space_plan_handles',source_tool);tool=importlib.util.module_from_spec(spec);spec.loader.exec_module(tool)
    entries=[]
    for rank,row in enumerate(sequence,18):
        with tool.Locked(row['path'],'archive') as locked:
            before=locked.info();digest,n=tool.digest(locked.stream);after=locked.info()
            assert before==after and before['hardlink_count']==1 and not before['delete_pending'] and not before['directory']
            assert (digest,n)==(row['source_sha256'],row['size'])
            assert all(before[k]==row[k] for k in ('volume_serial','file_index','hardlink_count','mtime_ns','allocated_bytes'))
        family='openloop' if 'openloop' in row['path'] else 'baseline'
        target=BASE/'evidence-archives/online-epochs-space-v3'/f'{rank:02d}-{family}-{digest[:12]}-{Path(row["path"]).name}.gz'
        assert not os.path.lexists(target)
        archive_alloc=row['compressed_allocated_upper_bytes']
        assert archive_alloc==math.ceil(row['compressed_bytes']/4096)*4096
        actual_safe=min(n-row['compressed_bytes'],before['allocated_bytes']-archive_alloc)
        assert actual_safe==row['net_safe_bytes']
        entries.append(dict(rank=rank,source=row['path'],source_bytes=n,source_sha256=digest,original_mtime_ns=before['mtime_ns'],original_identity=before,proposed_archive=str(target),archive_bytes=row['compressed_bytes'],archive_sha256=row['compressed_sha256'],archive_expected_allocated_bytes=archive_alloc,net_logical_bytes=n-row['compressed_bytes'],net_allocated_bytes=before['allocated_bytes']-archive_alloc,net_safe_bytes=actual_safe,restore_exact_original_path=row['path'],restore_no_overwrite=True,read_original_path_requires_restore=True,source_read_verification='Read-only same handle; SHA plus full metadata before/after identical. No exclusive occupation admission is claimed; actual archive must redo exclusive source checks.',candidate_reference=dict(path=str(candidates_path),selected_by_unique_absolute_source=True,sha256=sha(candidates_path)),historical_manifest_reference=row.get('existing_manifest_identity')))
    count=len(selected);savings=sum(x['net_safe_bytes'] for x in entries);smaller_best=sum(sorted((x['net_safe_bytes'] for x in rows),reverse=True)[:max(0,count-1)])
    final_guard=stock['gate_bytes']-savings+projected;assert final_guard<LIMIT
    runtime=read(BASE/'c32-online-epochs-space-plan-20261106/filesystem-and-runtime.json')
    budget_rows=[json.loads(x) for x in (BASE/'load-ledger.jsonl').read_text().splitlines() if x.strip()]
    charged=sum(x.get('inherited_charged_seconds',0)+x.get('charged_seconds',0) for x in budget_rows);assert charged==64662
    proposal=dict(schema='exact_minimum_additional_historical_archive_proposal_v4',authorization='PROPOSAL_ONLY_NOT_AUTHORIZED',no_mutation=True,stock=identity(stock_path),stock_scan_is_atomic=False,existing_gate_bytes=stock['gate_bytes'],limit_bytes=LIMIT,gate_is_strict=True,ABBA_forecast_bytes=ABBA,ABBA_internal_reserves_already_included=dict(report_bytes=192*MIB,unknown_bytes=64*MIB,archive_temporary_copy_bytes=49167026),additional_future_bounds=ADDITIONAL,additional_future_total_bytes=sum(ADDITIONAL.values()),total_future_projected_bytes=projected,forecast_before_any_archive_bytes=stock['gate_bytes']+projected,deficit_bytes=deficit,excluded_already_archived_sources=sorted(used),remaining_eligible_count=len(rows),selected_file_count=count,selection_objective='Minimum file count, then minimum total affected original bytes, then minimum safe net saving among ties',fewer_files_best_possible_savings_bytes=smaller_best,fewer_files_cannot_pass=smaller_best<=deficit,selected_net_safe_bytes=savings,terminal_forecast_guard_bytes=final_guard,terminal_margin_bytes=LIMIT-final_guard,historical_archive_creation_phase=dict(gross_target_allocation_counted_before_original_removal=True,tool_and_metadata_growth_bytes=18*MIB,optimized_execution_order=[x['source'] for x in entries],maximum_projected_guard_bytes=peak(sequence),margin_to_24GiB_bytes=LIMIT-peak(sequence),passed_under_expected_allocation=peak(sequence)<LIMIT,note='Each expected target allocation is counted while its original still exists. Closed allocated geometry and live host/storage guards must be redone by the authorized archive tool; no compression or deletion was performed.'),recipe=dict(python='3.14.4',zlib='1.3.1.zlib-ng',gzip_level=6,mtime=0,filename='',chunk_bytes=1048576),compression_runtime=runtime['compression_runtime'],python_runtime_dll=runtime['python_runtime_dll'],entries=entries,budget=dict(current_cumulative_seconds=64662,total_seconds=86400,protected_seconds=14640,C64_reserved_seconds=1000,current_unreserved_seconds=6098,new_reserved_seconds=0,new_charged_seconds=0,conditional_future_diagnostic_charge_seconds=250,conditional_future_ABBA_charge_seconds=5200,conditional_unreserved_after_both_seconds=648),assumptions=['All existing v4 files are in the fresh complete stock; only the specified bounded future growth is additional.','Next diagnostic retained data bound includes its raw HTTP/log/database evidence. Its additional report and streaming-SHA seal bounds are counted separately.','Streaming SHA sealing creates no raw disk copy. Any future compressed/raw copy or larger report requires recalculating this plan before authorization.','No credit for future diagnostic/ABBA compression or deletion.','This proposal neither grants archival scope nor authorizes any future diagnostic or load. Actual archived source locks/identity/SHA/target absence and all post-archive admission gates must be rechecked.'])
    phase=archive_phase(sequence,stock['logical_bytes'],stock['allocated_bytes'],18*MIB)
    proposal['historical_archive_creation_phase']=dict(**phase,per_target_held_open_allocation_cap_bytes=HELD_OPEN_ARCHIVE_ALLOCATION_CAP,cap_is_preregistered_enforced_limit_not_intrinsic_NTFS_bound=True,all_previous_targets_keep_full_cap_until_batch_closes=True,tool_and_metadata_growth_bytes=18*MIB,optimized_execution_order=[x['source'] for x in entries],margin_to_24GiB_bytes=LIMIT-phase['maximum_projected_guard_bytes'],passed_under_enforced_caps=phase['maximum_projected_guard_bytes']<LIMIT,future_archiver_requires_per_chunk_same_handle_allocation_checks=True,on_cap_violation='Keep current original and all evidence; stop. No additional source removal, automatic retry or cap increase.',no_closed_net_safe_credit_before_batch_close=True,after_batch_close='Verify actual closed archive geometry and rerun full post-archive inventory; candidate expected safe saving applies only to this conditional terminal forecast.',note='This is a separate future historical-archive phase. The ABBA-included49167026 temporary copy is counted once in ABBA, not duplicated here. No archival action was performed.')
    proposal['actual_application_condition']=False
    proposal['independent_blocker']='NONINTERFERENCE_BLOCKED: witnessed UUID-directory rename Windows error5; conditional storage arithmetic cannot waive this gate.'
    proposal['archive_phase_review_original']=identity(HERE/'plan-space-review-01.py')
    for entry in entries:entry['held_open_allocation_cap_bytes']=HELD_OPEN_ARCHIVE_ALLOCATION_CAP
    mapping=dict(schema='proposed_exact_restore_map_not_authorization_v1',entries=entries,restore_requires_archive_full_SHA_and_roundtrip_verification=True,never_overwrite_existing_original_path=True,no_archive_or_source_removed_by_this_plan=True)
    save(HERE/'space-proposal.json',proposal);save(HERE/'proposed-restore-map.json',mapping)
    print(json.dumps({k:proposal[k] for k in ('selected_file_count','existing_gate_bytes','total_future_projected_bytes','deficit_bytes','selected_net_safe_bytes','terminal_forecast_guard_bytes','terminal_margin_bytes','fewer_files_best_possible_savings_bytes','fewer_files_cannot_pass')}))
def main(stock_path,route_status,route_evidence=None):
    from route_space_plan import main as route_main
    return route_main(stock_path,route_status,route_evidence)
if __name__=='__main__':
    from route_space_plan import main as route_main
    ap=argparse.ArgumentParser();ap.add_argument('--stock',required=True);ap.add_argument('--route-status',choices=['STOP','OFFLINE_PASS','NOT_RUN'],required=True);ap.add_argument('--route-evidence');args=ap.parse_args()
    main(args.stock,args.route_status,args.route_evidence)
