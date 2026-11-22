"""Prepare only from published configuration/file records. No runtime/dependency probes."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parent
PARALLEL=ROOT.parents[1]
OLD=PARALLEL/'verification-decision-888-20261113-02'
AUTH=OLD/'authority-resources-controller'
REV=OLD/'resource-collector-v2-revision-01'


def read(path):return json.loads(Path(path).read_text('utf-8-sig'))


def ref(path):
    path=Path(path)
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return dict(path=str(path),bytes=path.stat().st_size,sha256=digest)


def save(name,value):
    with (ROOT/name).open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')


def main():
    sources=[AUTH/'controller-review/config/G-full.proposed.json',AUTH/'controller-review/bindings/c32-p1-g.json',
        AUTH/'controller-review/bindings/c32-p1-d.json',AUTH/'controller-review/REVIEW-INPUT-SEAL.json',
        AUTH/'CONTROLLER-IDENTITY-BINDING.json',AUTH/'DESIGNATED-INTERPRETER-BINDING.json',
        AUTH/'AUTHORIZATION-SOURCE-GRAPH.json',AUTH/'CONSUMPTION-REGISTER-READ.json',AUTH/'ROOT-SET.proposed.json',
        AUTH/'read-window-01/RETURN.json',AUTH/'read-window-01/inventory.json',
        AUTH/'read-window-01-analysis/COLLECTOR-CONTRACT.proposed.json',
        REV/'collector.py',REV/'provider.py',REV/'FINAL-RECEIPT.json',REV/'DELIVERY-SHA256.json',
        OLD/'proposed-settlement-01/FUTURE-MEASUREMENT-PLAN.json',
        OLD/'proposed-settlement-01/SHARED-ALLOCATION.json',
        OLD/'finance/SHARED-PROCESS-OWNERSHIP.json',OLD/'finance/FINANCIAL-DECISION.json']
    # Existing financial package file names may differ; no discovery or reconstruction of its ledger.
    sources=[path for path in sources if path.is_file()]
    save('SOURCE-INDEX.json',dict(scope='EXISTING_PUBLISHED_CONFIGURATION_AND_FROZEN_RECORD_FILES_ONLY',
        sources=[ref(path) for path in sources],new_dependency_binary_or_model_asset_read=False,
        target_process_port_bank_or_RAM_probes=0))
    binding=read(AUTH/'controller-review/bindings/c32-p1-g.json')
    config=read(AUTH/'controller-review/config/G-full.proposed.json')
    roles=[]
    for name,spec in binding['roles'].items():
        roles.append(dict(role=name,source=ref(AUTH/'controller-review/bindings/c32-p1-g.json'),
            legacy_argv=spec['argv'],legacy_expected_executable_sha256=spec.get('executable_sha256'),
            legacy_listen=spec.get('listen'),legacy_model_asset_expected=spec.get('model_asset'),
            legacy_log_caps=spec.get('log_caps_bytes'),
            semantic_dependency_version=None,version_status='NOT_EXPORTED_BY_THIS_SOURCE_RECORD',
            current_joint_executable=None,current_joint_version=None,current_joint_listen=None,
            current_joint_endpoint=None,current_process_identity=None,current_port_availability=None,
            current_model_asset_qualification=None,current_joint_initial_bank=None,
            meaning='Historical reference only; no dependency executable/model target was checked or run'))
    save('DEPENDENCY-REFERENCE.json',dict(status='HISTORICAL888_REFERENCE_NOT_JOINT_CONFIGURATION',roles=roles,
        legacy_CFG=ref(AUTH/'controller-review/config/G-full.proposed.json'),
        legacy_endpoints=dict(gateway=config['server']['listen'],models=config['models'],
            embedding=config['cache']['l3']['embedding'],reranker=config['cache']['l3']['reranker'],
            vector_store=config['cache']['l3']['vector_store']),
        D_reference_roles=list(read(AUTH/'controller-review/bindings/c32-p1-d.json')['roles']),
        joint_D_roles=None,joint_G_roles=None,joint_model_alias=None,joint_initial_banks=None,
        no_old_config_or_binary_qualification_inherited=True))
    artifact_names=['source_zip','source_map','gateway','mock','default_CFG','handler_CFG','full_G_CFG',
                    'switch_diff','fixture','workload','workload_labels','workload_contract']
    packet=dict(schema='JOINT_RESOURCE_READINESS_PACKET_V1',provenance='AUTHOR_DELIVERY',
        author=dict(thread_id=None,index_ref=None,final_frozen=False,writer_hint='90d7'),
        candidate=dict(version=None,source_sha256=None,artifacts={name:None for name in artifact_names}),
        normalized_G=dict(cfg_sha256=None,L1_enabled=None,L2_enabled=None,L2_driver=None,L3_enabled=None,L3_mode=None,
            model_id=None,backend_model=None,upstream_urls=None,gateway_url=None,
            embedding_endpoint=None,reranker_endpoint=None,vector_store_endpoint=None,
            native_typed_CFG_receipt=None),
        topology=dict(D_urls=None,D_model=None,G_model=None,backend_kind=None,same_backend_build=None,
            same_curves_seeds_and_flags=None,dependency_process_policy=None),
        dependencies=[],initial_banks=[],
        formal=dict(order=['D','G','G','D','D','G'],concurrency=32,issue_seconds_each=600,
            TTFT_P99_reduction_each_pair=.40,all_request_mean_TPOT_reduction_each_pair=.30,
            stretch_TTFT=.50,stretch_TPOT=.40,workers=None,request_processors=None,request_cap=None,
            grace_seconds=None,prime_count=None,prime_not_in_native_denominator=None,
            profile_source_ref=None,workload_same_all_arms=None,labels_same_all_arms=None,
            C64_separate_protected_seconds=1030,C64_not_C32_pairs=True),
        qualification=dict(source_sha256=None,binary_sha256=None,CFG_sha256=None,fixture_sha256=None,
            workload_sha256=None,public_engineering_receipt=None,full_L3_qualification_receipt=None),
        measurement_plan=None,runtime_proofs=None,
        note='UNKNOWN fields intentionally null. This is not a request, ticket, new grant or current formal admission.')
    save('JOINT-BINDING.template.json',packet)
    save('CANDIDATE-INTAKE.json',dict(status='AWAIT_FINAL_AUTHOR_INDEX_AND_ROUTING_INPUTS',
        expected_joint_path=str(PARALLEL/'answer/joint-candidate-891-893-892-c07-01'),
        reported_lineage=['891','893 L3','897 capacity C07 real formatted graph','892 SSE'],
        actual_final_source_version=None,reported_expected_version='900_NOT_A_FROZEN_IDENTITY',
        writer_hint='90d7_NOT_COMPLETE_AUTHORITY_ID',full_author_thread_id=None,
        final_source_binary_default_handler_fullG_CFG_switches_fixture_workload=None,
        actual_index=None,product_writes=0))
    identity=read(AUTH/'CONTROLLER-IDENTITY-BINDING.json')
    save('CONTROLLER-AUTHORITY-READINESS.json',dict(status='HISTORICAL_IDENTITY_BOUND_NEW_JOINT_GROUP_UNISSUED',
        legacy_controller_source=ref(AUTH/'CONTROLLER-IDENTITY-BINDING.json'),
        legacy_host_module=next(row for row in identity['modules'] if row['module']=='host_controller'),
        legacy_worker_module=next(row for row in identity['modules'] if row['module']=='phase_worker'),
        legacy_closed_adapter=identity['wrapper'],legacy_designated_interpreter=ref(AUTH/'DESIGNATED-INTERPRETER-BINDING.json'),
        authority_chain=ref(AUTH/'AUTHORIZATION-SOURCE-GRAPH.json'),consumption_scope=ref(AUTH/'CONSUMPTION-REGISTER-READ.json'),
        new_joint_controller_source=None,new_joint_controller_PID_creation_SID=None,new_nonce=None,new_grant=None,
        execution_root=None,backing_root=None,mount_authority_root=None,probe_root=None,
        rule='Old R13 actual owner/grants/roots and R14 template are references, not joint group/nonce/volume authority'))
    save('RESOURCE-GAP-MAP.json',dict(status='NO_CURRENT_RESOURCE_ADMISSION',
        original33_root_identity=ref(AUTH/'ROOT-SET.proposed.json'),
        lexical_existing_E_parallel_root_covers_this_artifact_directory=True,
        new_joint_C_authority_mount_probe_or_runtime_roots=None,actual_scope_diff_and_permission_needed=True,
        typed_mount_contract=ref(AUTH/'read-window-01-analysis/COLLECTOR-CONTRACT.proposed.json'),
        corrected_record_engine=dict(collector=ref(REV/'collector.py'),provider=ref(REV/'provider.py'),
                                    receipt=ref(REV/'FINAL-RECEIPT.json'),real_provider='DISABLED_NOT_IMPLEMENTED'),
        original_window_FAIL=ref(AUTH/'read-window-01/RETURN.json'),e94_consumed_not_reusable=True,
        gaps=[dict(id='M1',missing='Fresh raw tag/target GUID/serial/volume-backing/rights and actual owning source for declared objects'),
            dict(id='M2',missing='Actual per-path exact child-name query/anchor-chain evidence; synthetic points do not replace it'),
            dict(id='M3',missing='Actual complete current namespace+physical accounting units/33-root coverage and final dependency qualification'),
            dict(id='M4',missing='Frozen growth/continuous coverage/current quota mechanism distinct from non-atomic inventory')],
        live_adapter=None,current_RAM=None,current_disk_headroom=None,current_target_permissions=None,
        complete_inventory=None,continuous_bound=None,frozen_growth=None,actual_new_quota=None,
        initial_bank_identifiers_and_physical_paths=None))
    save('MEASUREMENT-OWNERSHIP-INTERFACE.json',dict(status='CONSULTED_FROZEN_FINANCE_SOURCES_PENDING_NEW_JOINT_OWNER_REVIEW',
        finance_owner_thread='01a1d356-92d1-73a1-8ba1-1f6913b38eda',routing='via validation leader',
        source_refs=[ref(path) for path in sources if 'proposed-settlement-01' in str(path) or '/finance/' in path.as_posix()],
        units=dict(host_backing_and_namespace='bytes_separate_not_double_added',RAM='available_bytes_and_point_clocks',
            wall='elapsed_seconds_not_fee',issue='scheduled_dispatch_seconds_not_fee',
            quota='only_actual_owning_controller_rule_and_user_financial_decision',currency='supplier_contract/invoice_only_if_real_spend'),
        process_identity_required=['PID','creation_FILETIME_or_equivalent_domain','image_path_SHA','role','parent_window_key','start_clock_domain','actual_terminal_clock'],
        parent_shared_policy='One physical process identity and actual interval belongs to one declared parent; arms are references. Never sum child uptime or signal wall into already-included parent without actual rule.',
        proposed_record=dict(parent_window_key=None,process_instance_key=None,scope_refs=[],same_physical_interval_owner=None,
            actual_started=None,actual_terminal=None,clock_domain=None,prime_health_cleanup_inclusion=None,
            quota_applicability_source=None,quota_charge_seconds=None,currency_amount=None),
        compile_or_settle_finance_here=False,new_financial_authorization=False,C64_protected1030_independent=True))
    save('MEASUREMENT-REQUEST.preparation.json',dict(status='NOT_ISSUABLE_MISSING_FINAL_PINS_AND_REAL_ADAPTER',
        is_ticket=False,actual_issuer=None,recipient='01a1d356-9c11-77a0-9a3b-4a2cebde4bcd',
        purpose='One new exact resource fact window only if existing originals cannot supply required facts',
        required_before_seal=['Final author source/binary/default+handler+fullG CFG/switch/fixture/workload pins',
            'Reviewed actual adapter source with bounded read-only operations, no default measurement path',
            'Exact existing33 roots plus explicit final runtime/authority/probe scope diff and objects/permissions',
            'Adopted bytes accounting with namespace and backing separate/aliases deduplicated; no old counts',
            'Exact source/helper/interpreter/provider/command/output/time/cleanup SHA and actual recipient',
            'Actual owning route confirms other performance parents normally returned and grants one window'],
        actual_adapter_code=None,actual_objects=None,exact_live_command=None,
        candidate_time_envelope=dict(shared_total_seconds=60,scanner_seconds=45,own_child_cutoff_seconds=55,cleanup_reserve_seconds=5,
            RAM_seconds=30,RAM_min_samples=31,RAM_min_available_bytes=14495514624,max_gap_seconds=2,max_last_age_seconds=2,
            status='OLD_REVIEW_PARAMETERS_ONLY_NEW_ADAPTER_FIT_NOT_MEASURED'),
        candidate_output_envelope=dict(inventory_bytes=67108864,error_bytes=262144,stderr_bytes=262144,
            RETURN_bytes=1048576,run_claim_bytes=16384,private_claim_bytes=16384,total_bytes=68714496,
            status='MUST_BE_REVALIDATED_FOR_NEW_ACTUAL_ADAPTER'),
        fail_stop=['No execution unless new exact ticket/source/code/scope/time and recipient match',
            'First error retains FAIL; no retry, alternate scope or synthetic/old total replacement',
            'Unknown reparse/permissions/identity/raw tag/target/short-read/missing subtree remains FAIL',
            'Only own child may be cut off; actual child exit and reader no-inflight required; forced/timeout is FAIL',
            'No attach/mount/ACL/token changes or other application cleanup as fallback'],
        scope_unit_output_time_cleanup_review_complete=False,new_ticket_requested_now=False))
    print(json.dumps(dict(status='OFFLINE_PREPARATION_CREATED',legacy_dependency_roles=len(roles),joint_final_fields='UNKNOWN',
                         runtime_or_disk_or_RAM_or_target_probes=0)))


if __name__=='__main__':main()
