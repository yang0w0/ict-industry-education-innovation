"""Record-only readiness checks. No build, job, process, target, resource or network API."""
from pathlib import Path
import argparse
import json
import math
import ntpath
import uuid

ROOT=Path(__file__).resolve().parent
ARTIFACTS=['source_zip','source_map','gateway','mock','default_CFG','handler_CFG','full_G_CFG',
           'switch_diff','fixture','workload','workload_labels','workload_contract']


def valid_ref(value):
    return (isinstance(value,dict) and isinstance(value.get('path'),str) and ntpath.isabs(value['path']) and
        '792' not in value['path'].replace('\\','/').lower() and isinstance(value.get('sha256'),str) and
        len(value['sha256'])==64 and all(char in '0123456789abcdef' for char in value['sha256']) and
        type(value.get('bytes')) is int and value['bytes']>=0)


def evaluate(packet):
    errors=[]
    def gate(condition,key):
        if not condition:errors.append(key)
    def present(value):return value is not None and value!='UNKNOWN' and value!=''
    gate(packet.get('schema')=='JOINT_RESOURCE_READINESS_PACKET_V1','schema')
    provenance=packet.get('provenance');gate(provenance in {'AUTHOR_DELIVERY','SYNTHETIC'},'provenance')
    author=packet.get('author') or {};candidate=packet.get('candidate') or {};artifacts=candidate.get('artifacts') or {}
    try:uuid.UUID(author.get('thread_id',''));full_author=True
    except (ValueError,TypeError,AttributeError):full_author=False
    gate(full_author and author.get('final_frozen') is True and valid_ref(author.get('index_ref')),'final_author_index_and_identity')
    gate(present(candidate.get('version')),'final_source_version')
    for name in ARTIFACTS:gate(valid_ref(artifacts.get(name)),'artifact:'+name)
    source=(artifacts.get('source_zip') or {}).get('sha256')
    gate(present(source) and candidate.get('source_sha256')==source,'source_identity')
    config=packet.get('normalized_G') or {};topology=packet.get('topology') or {}
    full_G=(artifacts.get('full_G_CFG') or {}).get('sha256')
    gate(present(full_G) and config.get('cfg_sha256')==full_G,'full_G_CFG_identity')
    gate(all(config.get(name) is True for name in ['L1_enabled','L2_enabled','L3_enabled']) and
         present(config.get('L2_driver')) and config.get('L3_mode')=='enforce','complete_G_not_L3_disabled_public_E2E')
    gate(valid_ref(config.get('native_typed_CFG_receipt')),'native_typed_CFG_receipt')
    switches=packet.get('switch_contract') or {}
    gate(switches.get('default_capacity_observer_enabled') is False and switches.get('default_QueryMemo_enabled') is False and
         switches.get('default_strategy_unchanged_from_functional_base') is True and
         switches.get('default_CFG_sha256')==(artifacts.get('default_CFG') or {}).get('sha256') and
         present(switches.get('default_CFG_sha256')),'joint_default_C07_QueryMemo_R0_contract')
    gate(switches.get('default_CFG_family')=='89104_PUBLIC_FUNCTIONAL' and
         switches.get('default_isomorphic_to_657f_engineering_R0') is False,
         'joint_default_CFG_family_not_engineering_R0_isomorphism')
    direct=topology.get('D_urls');upstreams=config.get('upstream_urls')
    gate(isinstance(direct,list) and direct and len(direct)==len(set(direct)) and
         isinstance(upstreams,list) and len(upstreams)==len(set(upstreams)) and sorted(direct)==sorted(upstreams),
         'D_G_same_exact_upstream_set')
    gate(present(config.get('gateway_url')) and config.get('gateway_url') not in (direct or []),'D_direct_G_gateway')
    gate(present(topology.get('D_model')) and topology.get('D_model')==topology.get('G_model')==config.get('backend_model'),
         'same_actual_backend_model')
    gate(present(config.get('model_id')) and present(topology.get('backend_kind')) and
         topology.get('same_backend_build') is True and topology.get('same_curves_seeds_and_flags') is True,
         'same_backend_build_curves_seeds_flags')
    formal=packet.get('formal') or {}
    gate(formal.get('order')==list('DGGDDG') and formal.get('concurrency')==32 and
         formal.get('issue_seconds_each')==600,'C32_DG_GD_DG_600')
    gate(formal.get('TTFT_P99_reduction_each_pair')==.40 and formal.get('all_request_mean_TPOT_reduction_each_pair')==.30 and
         formal.get('stretch_TTFT')==.50 and formal.get('stretch_TPOT')==.40,'pairwise_targets')
    gate(formal.get('C64_separate_protected_seconds')==1030 and formal.get('C64_not_C32_pairs') is True,'separate_C64_obligation')
    gate(all(type(formal.get(key)) is int and formal[key]>0 for key in ['workers','request_processors','request_cap','grace_seconds']) and
         type(formal.get('prime_count')) is int and formal['prime_count']>=0 and
         formal.get('prime_not_in_native_denominator') is True and valid_ref(formal.get('profile_source_ref')),
         'actual_route_profile_prime_and_cleanup_contract')
    gate(formal.get('workload_same_all_arms') is True and formal.get('labels_same_all_arms') is True,'same_workload_fixture_labels')
    gate(formal.get('workload_binding_scope')=='JOINT_FORMAL_DG_PREREGISTERED' and
         formal.get('request_cap_basis')=='AUTHOR_FROZEN_NATIVE_PROFILE' and
         valid_ref(formal.get('bank_seed_TTL_heat_policy_ref')),'actual_route_workload_cap_bank_policy_not_engineering_G0')
    dependencies=packet.get('dependencies') or [];required=config.get('required_dependency_roles')
    gate(isinstance(required,list) and required and len(required)==len(set(required)),'final_CFG_declared_dependency_roles')
    role_names=[row.get('role') for row in dependencies if isinstance(row,dict)]
    gate(len(role_names)==len(dependencies)==len(set(role_names)) and set(role_names)==set(required or []),'dependency_role_coverage')
    endpoint_fields={'embedding':'embedding_endpoint','reranker':'reranker_endpoint','qdrant':'vector_store_endpoint'}
    for row in dependencies:
        if not isinstance(row,dict):gate(False,'invalid_dependency_record');continue
        role=row.get('role','UNKNOWN')
        gate(row.get('mode') in {'LOCAL_PROCESS','EXTERNAL_ENDPOINT'} and present(row.get('version_or_build_id')),
             'dependency_identity:'+role)
        gate(row.get('process_policy') in {'FRESH_PER_ARM','SHARED_ONE_DECLARED_PARENT'} and valid_ref(row.get('ownership_plan_ref')),
             'dependency_parent_ownership:'+role)
        if row.get('mode')=='LOCAL_PROCESS':gate(valid_ref(row.get('binary_ref')) and isinstance(row.get('argv'),list) and row['argv'],
                                                 'dependency_binary_argv:'+role)
        else:gate(valid_ref(row.get('endpoint_identity_ref')),'dependency_endpoint_identity:'+role)
        if role in {'embedding','reranker'}:gate(valid_ref(row.get('model_asset_or_provider_ref')) and present(row.get('model_id')),
                                                'dependency_model:'+role)
        gate(present(row.get('endpoint')) and (role not in endpoint_fields or row['endpoint']==config.get(endpoint_fields[role])),
             'dependency_endpoint_CFG_match:'+role)
    banks=packet.get('initial_banks') or []
    gate(len(banks)==3 and {row.get('arm') for row in banks}=={'c32-p1-g','c32-p2-g','c32-p3-g'},'G_arm_initial_bank_plan')
    gate(len({row.get('bank_id') for row in banks})==3 and len({row.get('data_root') for row in banks})==3 and
         all(present(row.get('bank_id')) and present(row.get('data_root')) and valid_ref(row.get('initial_policy_ref')) and
             row.get('fresh_per_arm') is True and row.get('no_future_answer_prefill') is True for row in banks),
         'fresh_independent_bank_policy_not_online_Reset')
    qual=packet.get('qualification') or {}
    for key,artifact in [('source_sha256','source_zip'),('binary_sha256','gateway'),('CFG_sha256','full_G_CFG'),
                         ('fixture_sha256','fixture'),('workload_sha256','workload')]:
        wanted=(artifacts.get(artifact) or {}).get('sha256')
        gate(present(wanted) and qual.get(key)==wanted,'qualification_identity:'+key)
    gate(valid_ref(qual.get('public_engineering_receipt')) and valid_ref(qual.get('full_L3_qualification_receipt')),
         'joint_engineering_and_actual_complete_L3_receipts')
    consistent=not errors
    return dict(status=('SYNTHETIC_RECORDS_PASS' if consistent else 'SYNTHETIC_RECORDS_FAIL') if provenance=='SYNTHETIC' else
        ('AUTHOR_RECORDS_CONSISTENT_PENDING_BYTE_AND_RUNTIME_PROOF' if consistent else 'WAITING_AUTHOR_BINDINGS'),
        binding_records_consistent=consistent,errors=errors,provenance=provenance,
        candidate_bytes_verified=False,current_dependency_process_or_port_or_asset_qualification=None,
        measurement_request_ready=False,formal_admission='NO_GO',execution_supported=False,
        missing_live_layer=['Final delivered bytes/index independently bound',
            'Actual reviewed adapter with new exact objects/permissions/code/output/time/cleanup and new ticket',
            'M1-M4 current resource/authority/runtime evidence; initial-bank actual qualification'],
        target_or_RAM_or_disk_or_volume_or_process_probes=0,HTTP_Go_build_gofmt_Job_or_native_service_runs=0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packet',type=Path,default=ROOT/'JOINT-BINDING.template.json')
    parser.add_argument('--execute',action='store_true');parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    if args.execute:
        print(json.dumps(dict(status='REJECTED_PREPARATION_ONLY_NO_NEW_TICKET_OR_LIVE_ADAPTER',side_effects=0)));return 2
    packet_path=args.packet.resolve()
    if not packet_path.is_relative_to(ROOT):raise ValueError('Only explicit preparation records in this directory are read')
    value=evaluate(json.loads(packet_path.read_text('utf-8-sig')))
    if args.out:
        path=args.out.resolve()
        if not path.is_relative_to(ROOT):raise ValueError('Output must stay in isolated preparation directory')
        with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print(json.dumps(dict(status=value['status'],binding_records_consistent=value['binding_records_consistent'],
        unresolved=len(value['errors']),measurement_request_ready=False,formal_admission='NO_GO')))
    return 0


if __name__=='__main__':raise SystemExit(main())
