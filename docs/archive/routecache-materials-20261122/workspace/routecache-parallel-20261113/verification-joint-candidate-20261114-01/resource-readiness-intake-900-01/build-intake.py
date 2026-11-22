"""Intake final metadata/complete CFGs/declared diffs only. Never read product ZIP/tree or banks."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parent
PARENT=ROOT.parent
PRODUCT=PARENT.parent/'answer/joint-candidate-891-893-892-c07-01'
BASE=PARENT/'resource-readiness'
PINS={'FINAL-CANDIDATE-RECEIPT.json':'f48521fd6919a4b114cfa923ddb7b8056114214aee8960cf146a9a55ff938297',
      'FILES-SHA256.json':'e7fc9de7ff20487a0d275c7dd2e436b41b015851d62c0a61c1b0d2d60816cc59',
      'delivery/FILES-SHA256.json':'a7795759ad72a2b90750b8b5b1cd10c8e89ed493acee33585b19bfe5ced57e64'}
CFG_NAMES=['DEFAULT-CFG.json','HANDLER-CFG.json','CAPACITY-FUNCTIONAL-OFF.json','CAPACITY-FUNCTIONAL-ON.json']
sources=[]


def need(value,message):
    if not value:raise ValueError(message)


def digest(raw):return hashlib.sha256(raw).hexdigest()


def load(path,expected=None):
    path=Path(path);raw=path.read_bytes();actual=digest(raw)
    need(expected is None or actual==expected,'Metadata/CFG pin differs: '+str(path))
    sources.append(dict(path=str(path),bytes=len(raw),sha256=actual,scope='METADATA_OR_COMPLETE_CFG_ONLY'))
    return json.loads(raw.decode('utf-8-sig'))


def save(name,value):
    with (ROOT/name).open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')


def main():
    index=load(PRODUCT/'FILES-SHA256.json',PINS['FILES-SHA256.json'])
    source_map=load(PRODUCT/'delivery/FILES-SHA256.json',PINS['delivery/FILES-SHA256.json'])
    receipt=load(PRODUCT/'FINAL-CANDIDATE-RECEIPT.json',PINS['FINAL-CANDIDATE-RECEIPT.json'])
    group_path=PARENT/'PRODUCT-INTAKE-INDEPENDENT-REVIEW-01.json'
    group=load(group_path,'d3902114c9b9c8aa561722fbad6558d6c4fb5cf16b4ca3fde688d27548b4abbb')
    config_binding=load(PRODUCT/'CONFIG-BINDINGS.json',index['CONFIG-BINDINGS.json'])
    dependencies=load(PRODUCT/'DEPENDENCY-INPUT-WORKLOAD-BINDINGS.json',index['DEPENDENCY-INPUT-WORKLOAD-BINDINGS.json'])
    diffs=load(PRODUCT/'configs/FIELD-DIFFS.json',index['configs/FIELD-DIFFS.json'])
    lineage=load(PRODUCT/'configs/LINEAGE-CORRECTION.json',index['configs/LINEAGE-CORRECTION.json'])
    pairing=load(PRODUCT/'configs/PAIRING-CONTRACT.json',index['configs/PAIRING-CONTRACT.json'])
    base_manifest=load(BASE/'DELIVERY-SHA256.json','bec463118a131e0498e8da4142f1666ca4affb4c779f79364ead9be95e75d86d')
    need(len(index)==970 and len(source_map)==900,'Final index counts differ')
    go_module_count=sum(name.endswith('.go') or name in {'go.mod','go.sum'} for name in source_map)
    need(go_module_count==516,'Go/module metadata count differs')
    zip_sha='3e875e4084101fbd877124882425898c8a2f115b3935e27da1796cc9bf96de4f'
    need(receipt['source_zip']['sha256']==index['delivery/source.zip']==group['source_zip']['sha256']==zip_sha,
         'ZIP metadata agreement differs')
    need(receipt['source_map']['sha256']==group['source_map']['sha256']==PINS['delivery/FILES-SHA256.json'],
         'Source map agreement differs')
    need(group['package_index_sha256']==PINS['FILES-SHA256.json'] and group['package_payloads_verified']==970 and
         group['product_zip_tree_map_files_verified']==900,'Independent review does not bind this intake')
    need(receipt['config_bindings_sha256']==index['CONFIG-BINDINGS.json'] and
         receipt['config_lineage_correction_sha256']==index['configs/LINEAGE-CORRECTION.json'],'CFG metadata binding differs')
    need(receipt['joint_binary']['state']=='NOT_BUILT' and receipt['joint_binary']['sha256'] is None and
         config_binding['normal_CFG_loader_run'] is False,'Author qualification state differs')
    need(source_map['go.mod']==dependencies['source_go_mod_sha256'] and
         source_map['go.sum']==dependencies['source_go_sum_sha256'],'Module metadata differs')
    configs=[]
    for name in CFG_NAMES:
        wanted=config_binding['complete_CFGs'][name]
        need(index['configs/'+name]==wanted,'Full CFG index drift')
        cfg=load(PRODUCT/'configs'/name,wanted)
        routing=cfg.get('routing',{});weights=routing.get('weights',{});cache=cfg.get('cache',{});l3=cache.get('l3',{})
        endpoints=[dict(model=model.get('name'),backend_model=model.get('backend_model'),endpoint=endpoint)
                   for model in cfg.get('models',[]) for endpoint in model.get('endpoints',[])]
        configs.append(dict(name=name,path=str(PRODUCT/'configs'/name),sha256=wanted,
            family='89104_PUBLIC_FUNCTIONAL_DERIVED_NOT_657f_ENGINEERING_R0',
            server_listen_declared=cfg.get('server',{}).get('listen'),strategy_declared=routing.get('strategy'),
            queue_weight_declared=weights.get('queue'),weight_key_count=len(weights),weights_declared=weights,
            configured_endpoint_count=len(endpoints),configured_endpoints=endpoints,
            current_physical_process_count=None,decode_guard_explicit='decode_guard' in routing,
            decode_guard_raw=routing.get('decode_guard'),effective_decode_guard=None,
            L3_enabled_declared=l3.get('enabled'),QueryMemo_enabled_declared=l3.get('query_memo',{}).get('enabled'),
            capacity_observer_enabled_declared=routing.get('capacity_observer',{}).get('enabled'),
            latency_phases_enabled_declared=cfg.get('metrics',{}).get('latency_phases',{}).get('enabled'),
            embedding_declared=l3.get('embedding'),reranker_declared=l3.get('reranker'),vector_store_declared=l3.get('vector_store'),
            normal_loader_executed=False,actual_runtime_CFG_or_argv=None,formal_complete_G_qualification=False))
    by_name={row['name']:row for row in configs}
    need([by_name[name]['configured_endpoint_count'] for name in CFG_NAMES]==[3,1,3,3],
         'Actual full CFG endpoint counts differ from inspected metadata')
    need(all(row['queue_weight_declared']==.10 and row['weight_key_count']==10 and
             row['decode_guard_explicit'] is False for row in configs),'Functional CFG family differs')
    need(by_name['DEFAULT-CFG.json']['sha256']==receipt['functional_default_CFG_sha256'] and
         by_name['HANDLER-CFG.json']['sha256']==receipt['functional_handler_CFG_sha256'],'Receipt CFG hashes differ')
    diff_counts={key:len(diffs[key]) for key in ['default_vs_891','handler_vs_default','capacity_OFF_vs_default','capacity_ON_vs_OFF']}
    need(list(diff_counts.values())==[4,55,1,1],'Declared atomic diff counts differ')
    save('CFG-SUMMARY.json',dict(status='FULL_DECLARED_CFG_METADATA_RECEIVED_NOT_NATIVE_QUALIFIED',configs=configs,
        declared_atomic_diff_counts=diff_counts,declared_pair_contract=pairing,
        lineage_correction=lineage,
        refinement_of_previous_preparation='DEFAULT/CAPACITY functional profiles have3 configured endpoints; actual HANDLER public fixture override has1. This supersedes the coarse handler3 expectation only; original28 remains unchanged.',
        no_endpoint_count_to_physical_process_inference=True,no_cross_CFG_resource_or_performance_subtraction=True))
    save('INTAKE.json',dict(status='EXACT_FINAL_AUTHOR_METADATA_AND_FUNCTIONAL_CFG_RECEIVED',
        author_identity=dict(sole_writer_label_exact=receipt['sole_product_writer'],writer_route_hint='90d7',
            full_author_thread_uuid=None,full_uuid_source_status='NOT_EXPORTED_IN_FINAL_METADATA_NOT_INFERRED_FROM_E2E_UUID',
            author_receipt=dict(path=str(PRODUCT/'FINAL-CANDIDATE-RECEIPT.json'),sha256=PINS['FINAL-CANDIDATE-RECEIPT.json'])),
        product_source=dict(source_files=900,Go_and_root_module_files=516,source_zip=receipt['source_zip'],
            source_map=receipt['source_map'],package_index=dict(path=str(PRODUCT/'FILES-SHA256.json'),
                sha256=PINS['FILES-SHA256.json'],entries=970),semantic_version=None),
        group_independent_identity_review=dict(path=str(group_path),sha256='d3902114c9b9c8aa561722fbad6558d6c4fb5cf16b4ca3fde688d27548b4abbb',
            state=group['state'],component_maps_verified=group['exact_component_map_pins_verified'],
            selected_original_bytes_verified=group['selected_input_exact_bytes_verified']),
        this_supplement_scope='Verified final metadata/complete CFG/diff file bytes and metadata cross-references; source ZIP/tree/component payload validation reused from exact independent group review, not repeated',
        source_ZIP_or_source_tree_read_here=False,dependency_or_fixture_or_bank_or_792_body_read_here=False,
        joint_binary=receipt['joint_binary'],normal_CFG_loader_run=False,
        qualification_as_of_pinned_author_receipt='BUILD_AND_NATIVE_NOT_RUN',
        dependency_source_metadata=dependencies,controller_owner_as_declared_for_E2E=receipt['controller_owner'],
        new_formal_controller_or_nonce_authority=None))
    save('READINESS-DELTA.json',dict(status='SMALL_INTAKE_SUPPLEMENT_ONLY_ORIGINAL28_UNCHANGED',
        base_preparation=dict(path=str(BASE),manifest_sha256='bec463118a131e0498e8da4142f1666ca4affb4c779f79364ead9be95e75d86d',files=28),
        resolved=['Author sealed receipt and exact joint source ZIP/map/970-index identity received',
            '900-file source and516 Go/module counts linked to exact group independent review',
            'Four complete functional CFGs, declared atomic diffs and lineage received',
            'Actual HANDLER configured endpoint count refined from coarse3 expectation to1, without physical-process inference'],
        remains=dict(joint_binary='NOT_BUILT',binary_sha256=None,native_qualification='NOT_RUN',
            normal_CFG_loader_run=False,formal_G0_CFG=None,formal_DG_workload=None,formal_bank_seed_reset_TTL_heat=None,
            formal_actual_N=None,formal_hardcap=None,formal_backend_modelalias=None,
            actual_adapter='DISABLED_NOT_IMPLEMENTED',current_M1_M4_resource_evidence=None,
            continuous_growth_or_current_quota=None,new_ticket=None,new_official_nonce_or_volume_authority=None),
        measurement_request_ready=False,formal_admission='NO_GO',W1_blocked_by_this_supplement=False,
        old_qualifications_or_receipts_transferred=False,actual_source_version_label_is_not_binary_qualification=True))
    proof=[]
    for before in sources:
        path=Path(before['path']);raw=path.read_bytes()
        after=dict(path=str(path),bytes=len(raw),sha256=digest(raw),scope=before['scope'])
        need(after==before,'Metadata source changed during intake')
        proof.append(dict(before=before,after=after,unchanged=True))
    save('SOURCE-READONLY-PROOF.json',dict(sources=proof,all_unchanged=True,original_preparation_modified=False,
        source_ZIP_tree_bank_input_label_792_reads=0,Go_build_native_scan_HTTP_or_fee_operations=0))
    print(json.dumps(dict(status='EXACT_METADATA_INTAKE_COMPLETE',source_files=900,Go_module_files=516,
        metadata_index=970,CFG_endpoint_counts=[3,1,3,3],binary='NOT_BUILT',native='NOT_RUN')))


if __name__=='__main__':main()
