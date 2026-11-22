"""Freeze source ZIP/maps/provenance and independent fixture bindings offline."""
from pathlib import Path
import ast
import datetime
import json
import zipfile
from prepare_joint import ROOT,WORK,PAR,specs,save,load,sha

def rawcopy(source,target):
    b=source.read_bytes();p=ROOT/target;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    assert source.read_bytes()==b
    return {'path':str(source),'copied_path':target,'sha256':sha(b),'bytes':len(b)}

def main():
    binding=load(ROOT/'INPUT-BINDINGS.json');pre=load(ROOT/'PRELIMINARY-SOURCE-MAP.json')
    maps={}
    for label in specs:
        doc=load(ROOT/'inputs'/label/'SOURCE-MAP.original.json')
        maps[label]={x['path']:x['sha256'] for x in doc['files']} if label=='892' else doc
    actual={p.relative_to(ROOT/'source').as_posix():p.read_bytes() for p in (ROOT/'source').rglob('*') if p.is_file()}
    assert len(actual)==900 and len({n.casefold() for n in actual})==900
    assert set(actual)==set().union(*(set(m) for m in maps.values()))
    attribution=[]
    for row in pre['files']:
        n=row['path'];body=actual[n];h=sha(body)
        if row['state']=='EXACT_INPUT_BYTES':
            assert h==row['joint_sha256']==maps[row['origin']][n]
            source=specs[row['origin']][0]/n;assert sha(source.read_bytes())==h
            attribution.append({'path':n,'bytes':len(body),'sha256':h,'origin':row['origin'],'mode':'EXACT_INPUT_BYTES',
                'baseline891_sha256':maps['891'].get(n),'parent_sha256':maps[row['origin']][n]})
        else:
            assert n in ('internal/api/server.go','docs/interfaces/api.md')
            attribution.append({'path':n,'bytes':len(body),'sha256':h,'origin':'THREE_WAY_891_892_C07;893_EQUALS_BASE',
                'mode':'SEMANTIC_MERGE','baseline891_sha256':maps['891'][n],
                'input_sha256':{k:v[n] for k,v in maps.items()},'operations':'MERGE-OPERATIONS.json',
                'extra_author_change':'Explicit joint-contract documentation note only' if n.endswith('.md') else None})
    source_map={n:sha(b) for n,b in sorted(actual.items())}
    assert source_map['internal/api/server.go']=='b8bdc21f6f3ee2acbdde779e9f69c92f0dca2d57cb50fefc2fdfa5ea6c202372'
    assert actual['go.mod']==(specs['891'][0]/'go.mod').read_bytes()
    assert actual['go.sum']==(specs['891'][0]/'go.sum').read_bytes()
    added=sorted(set(source_map)-set(maps['891']));modified=sorted(n for n in maps['891'] if source_map[n]!=maps['891'][n])
    assert len(added)==9 and len(modified)==20
    save('delivery/FILES-SHA256.json',source_map)
    archive=ROOT/'delivery/source.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=4) as z:
        for n,b in sorted(actual.items()):
            info=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
            z.writestr(info,b)
    archive_sha=sha(archive.read_bytes());map_sha=sha((ROOT/'delivery/FILES-SHA256.json').read_bytes())
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist())==set(source_map)
        for n,want in source_map.items():assert sha(z.read(n))==want
    save('SOURCE-MAP.json',{'state':'FROZEN_REAL_JOINT_SOURCE_NOT_BUILT','files':900,
        'source_zip_sha256':archive_sha,'source_map_sha256':map_sha,
        'baseline891_unchanged':871,'modified':20,'added':9,'deleted':0,
        'overlap_files':['internal/api/server.go','docs/interfaces/api.md'],'file_provenance':attribution,
        'P06_overlay_count_in_product':0,'joint_gateway_sha256':None,'binary_state':'NOT_BUILT'})
    save('SOURCE-DELTA.json',{'baseline_map_sha256':binding['inputs'][0]['map_sha256'],
        'input_difference_counts':binding['difference_counts'],'unique_changed_paths':29,'modified':modified,'added':added,'deleted':[],
        'one_side_exact_files':898,'merged_files':2,'additional_Go_modifications':[],
        'additional_document_change':'Joint-contract note in merged docs/interfaces/api.md, recorded explicitly',
        'source_count_is_actual_not_expected_only':900})
    p06root=PAR/'speculation/cancellation-observability-01/ordinary-lifecycle-fixtures-01'
    p06=load(p06root/'BINDING.json');old_binding=rawcopy(p06root/'BINDING.json','fixtures/P06/BINDING.original-892.json')
    plan=PAR/'speculation/cancellation-observability-01/ordinary-lifecycle-joint-binding-01/BINDING-PLAN-01.json'
    assert sha(plan.read_bytes())=='13690e2113ba0ed6d5a881913a971d03300d036becce97c354378718532812c9'
    joint_plan=rawcopy(plan,'fixtures/P06/BINDING-PLAN.original.json');pdata=load(plan);overlays=[]
    for target,relative in p06['overlays'].items():
        record=rawcopy(p06root/relative,'fixtures/P06/'+relative);record['target_relative_path']=target;overlays.append(record)
        assert target not in source_map,'P06 must not count as product900'
    assert len(overlays)==2
    save('fixtures/P06/OVERLAY-MANIFEST.json',{'scope':'Two independent fixture overlays, not product source',
        'original_binding':old_binding,'joint_binding_plan':joint_plan,'files':overlays,'product_files':900})
    save('fixtures/P06/JOINT-SOURCE-BINDING.json',{'state':'BOUND_FOR_ORIGINAL98_READ_ONLY_COMPATIBILITY_REVIEW_NOT_RUN',
        'joint_product_source_map':{'path':str(ROOT/'delivery/FILES-SHA256.json'),'sha256':map_sha,'files':900},
        'joint_source_zip':{'path':str(archive),'sha256':archive_sha},
        'independent_overlay_manifest_sha256':sha((ROOT/'fixtures/P06/OVERLAY-MANIFEST.json').read_bytes()),
        'overlays':overlays,'RC_ORD_environment_contract_from_original_plan':pdata.get('joint_controller_required_environment'),
        'old_run_once_retargeted_or_reused':False,'old_P06_qualification_transfer':False,
        'compatibility_owner':'01a1d356-98b8-7c51-b720-c7a844826d25 via routing lead',
        'new_controller_owner':'01a1d356-9a61-7e83-856d-6fbbf3f7fe90',
        'capacity_ctx_trace_token_coverage':'Capacity fixture family only, not inferred from P06'})
    deps=[];e2e=PAR/'e2e/versions/final-replay-guard-v12-891-04'
    for n in ('DEPENDENCIES-SHA256.json','SDK-FILES-SHA256.json','SUPPORT-SHA256.json','SOURCE-IDENTITY.json'):
        deps.append(rawcopy(e2e/n,'inputs/dependencies/'+n))
    public_root=PAR/'answer/l3-handler-offon-public-plan-01'
    baseline_cfg=rawcopy(e2e/'CONFIG-PREPARED.json','inputs/configs/891-PUBLIC-REFERENCE.json')
    save('DEPENDENCY-INPUT-WORKLOAD-BINDINGS.json',{'state':'OFFLINE_PINNED_INPUTS_NO_RUNTIME_QUALIFICATION',
        'source_go_mod_sha256':source_map['go.mod'],'source_go_sum_sha256':source_map['go.sum'],
        'Go_module_dependencies_changed':False,'inherited_dependency_manifests':deps,
        'actual_SDK_modcache_or_Python_tree_revalidated_here':False,'normal_future_private_dependency_copy_hash_check_required':True,
        'public_case':{'preserved_plan_root':str(public_root),'seal_sha256':sha((public_root/'PLAN-SEAL.json').read_bytes()),
            'case_id':'public-rectangle-area-14x9-126-v1','business_cases':1,'arms':['OFF','ON','ON','OFF'],
            'normal_requests_per_arm':2,'normal_requests_total':8,'copied_fixture_hashes':load(ROOT/'configs/PAIRING-CONTRACT.json')['public_case_files'],
            'initial_store':'Each arm new L1/L2/private one-point Qdrant-protocol Mock facade empty; only normal seed writes',
            'dependency_scope':'Controlled origin/embed/rerank/facade; not real Qdrant/ANN/model'},
        'default_functional_CFG_reference':baseline_cfg,
        'engineering_G0_reference':load(ROOT/'configs/LINEAGE-CORRECTION.json')['engineering_reference'],
        'engineering_CFG_owner':'Original L3 engineering line, via cache lead; not generated or retuned here',
        'private792_GT_or_large_bank_read_or_imported':False,'whole_bank_eligible_or_generalization_claims':'UNKNOWN_NOT_ESTABLISHED',
        'old_binaries_891_893_892_C07':'REFERENCE_ONLY; no executable qualifies this joint source',
        'joint_binary':{'state':'NOT_BUILT','sha256':None,'must_bind_to':archive_sha}})
    refs=[]
    for n in ('internal/api/server.go','internal/api/ordinary_stream.go','internal/api/scalar_observation.go','internal/backend/adapter.go'):
        b=actual[n];lines=b.decode('utf-8-sig').split('\n')
        patterns={'internal/api/server.go':['lease_transfer_enter','dispatch_registered','prepareAttempt(sendCtx, capacityChoice)','recordAttempt(attemptDispatchAt)','return s.adapter.Do(',
            'newOrdinarySSEPump(','ordinary.close(true)','ordinary.close(false)','ordinary.next()','.capacityChoice(dec.Capacity)'],
            'internal/api/ordinary_stream.go':['BeforeRead','BeforePumpExit','CloseInBackground(p.reader)','<-p.resp.CleanupDone()','<-p.done','<-p.watcherDone','backend.ReleaseSSEReader(p.reader)'],
            'internal/api/scalar_observation.go':['PrepareDoEntry()','entry.StartDo()','duplicate_entry_notification','WroteRequest:'],
            'internal/backend/adapter.go':['type StreamCleanupNotifier','func (r *Response) CleanupDone','func (r *Response) Abort']}[n]
        for needle in patterns:
            found=[i for i,s in enumerate(lines,1) if needle in s];assert found,(n,needle)
            refs.append({'path':n,'sha256':sha(b),'needle':needle,'LF_lines':found})
    save('SEMANTIC-SOURCE-POINTS.json',refs)
    # Bind the exact prior-input bytes after assembly. No sources or old controls are rewritten.
    input_recheck=[]
    for record in binding['inputs']:
        got=sha(Path(record['map_path']).read_bytes());assert got==record['map_sha256']
        input_recheck.append({'input':record['input'],'map_sha256':got,'stable':True})
    for name in ('prepare_joint.py','merge_and_config.py','seal_joint.py'):
        ast.parse((ROOT/name).read_text(encoding='utf-8'),filename=name)
    capoff=load(ROOT/'configs/CAPACITY-FUNCTIONAL-OFF.json');capon=load(ROOT/'configs/CAPACITY-FUNCTIONAL-ON.json')
    assert capoff['metrics']['latency_phases']['enabled'] is capon['metrics']['latency_phases']['enabled'] is True
    assert capoff['routing']['log_decisions']==capon['routing']['log_decisions']
    for name in ('DEFAULT-CFG.json','HANDLER-CFG.json','CAPACITY-FUNCTIONAL-OFF.json','CAPACITY-FUNCTIONAL-ON.json'):
        assert load(ROOT/'configs'/name)['cache']['l3']['query_memo']['enabled'] is False
    save('ARTIFACT-VALIDATION.json',{'state':'OFFLINE_ARTIFACT_CHECKS_PASS_NOT_GO_PASS','source_files':900,'zip_entries':900,
        'full_source_map_zip_content_hashes_match':True,'single_input_exact':898,'semantic_merged':2,
        'baseline_unchanged':871,'modified':20,'added':9,'deleted':0,'input_map_recheck':input_recheck,
        'P06_fixture_files':2,'P06_in_product_source':False,'Python_AST_files':3,
        'normal_CFG_loader_run':False,'Go_build_test_gofmt_race_HTTP_native_services':0,
        'actual_joint_handler_results':'NOT_RUN','joint_binary':'NOT_BUILT','engineering_R0_performance_cost_claims':False})
    save('FINAL-CANDIDATE-RECEIPT.json',{'state':'FROZEN_REAL_JOINT_PRODUCT_AND_FUNCTIONAL_CONFIGS_NOT_BUILT_NOT_RUN',
        'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source_files':900,
        'source_zip':{'path':str(archive),'sha256':archive_sha},'source_map':{'path':str(ROOT/'delivery/FILES-SHA256.json'),'sha256':map_sha},
        'rich_provenance_map_sha256':sha((ROOT/'SOURCE-MAP.json').read_bytes()),
        'shared_server_sha256':source_map['internal/api/server.go'],'shared_api_doc_sha256':source_map['docs/interfaces/api.md'],
        'input_bindings_sha256':sha((ROOT/'INPUT-BINDINGS.json').read_bytes()),
        'merge_operations_sha256':sha((ROOT/'MERGE-OPERATIONS.json').read_bytes()),'semantic_merge_record_sha256':sha((ROOT/'SEMANTIC-MERGE.md').read_bytes()),
        'config_bindings_sha256':sha((ROOT/'CONFIG-BINDINGS.json').read_bytes()),
        'functional_default_CFG_sha256':sha((ROOT/'configs/DEFAULT-CFG.json').read_bytes()),
        'functional_handler_CFG_sha256':sha((ROOT/'configs/HANDLER-CFG.json').read_bytes()),
        'config_lineage_correction_sha256':sha((ROOT/'configs/LINEAGE-CORRECTION.json').read_bytes()),
        'P06_independent_binding_sha256':sha((ROOT/'fixtures/P06/JOINT-SOURCE-BINDING.json').read_bytes()),
        'joint_binary':{'state':'NOT_BUILT','sha256':None},'Go_build_gofmt_HTTP_native_services':0,
        'prior_component_or_P06_gate_transfer':False,'QueryMemo':'DEFAULT_OFF_ALL_PROFILES',
        'functional_configs_are_engineering_R0':False,'engineering_configs':'Original L3 line from frozenG0; outside this functional bundle',
        'sole_product_writer':'Original891 integrator/SSE892 author90d','original_inputs_or_prior_receipts_modified':False,
        'controller_owner':'01a1d356-9a61-7e83-856d-6fbbf3f7fe90 only','reviewers':'L3/routing authors read-only, P06 author98b read-only compatibility',
        'recipients':['01a1d4a5-9e7a-7651-a8ba-7e789db65f89','01a1d4a5-a285-7a91-ba62-c3b0d6c07853','01a1d356-9a61-7e83-856d-6fbbf3f7fe90']})
    for p in ROOT.rglob('*.json'):
        if not p.is_relative_to(ROOT/'source'):load(p)
    for n,want in source_map.items():assert sha((ROOT/'source'/n).read_bytes())==want
    index={p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in sorted(ROOT.rglob('*'))
        if p.is_file() and not (p.parent==ROOT and p.name in ('FILES-SHA256.json','CANDIDATE-SEAL.json'))}
    for p in ROOT.rglob('FILES-SHA256.json'):
        if p.parent!=ROOT:index[p.relative_to(ROOT).as_posix()]=sha(p.read_bytes())
    save('FILES-SHA256.json',dict(sorted(index.items())))
    assert all('source/'+n in index for n in source_map)
    save('CANDIDATE-SEAL.json',{'kind':'JOINT_SOURCE_AND_ARTIFACT_SEAL_NOT_QUALIFICATION',
        'receipt_sha256':sha((ROOT/'FINAL-CANDIDATE-RECEIPT.json').read_bytes()),'index_sha256':sha((ROOT/'FILES-SHA256.json').read_bytes()),
        'source_zip_sha256':archive_sha,'source_map_sha256':map_sha,'indexed_files':len(index)})
    for n,want in index.items():assert sha((ROOT/n).read_bytes())==want
    print(json.dumps({'source_files':900,'source_zip_sha256':archive_sha,'source_map_sha256':map_sha,
        'server_sha256':source_map['internal/api/server.go'],'api_doc_sha256':source_map['docs/interfaces/api.md'],
        'receipt_sha256':sha((ROOT/'FINAL-CANDIDATE-RECEIPT.json').read_bytes()),'index_sha256':sha((ROOT/'FILES-SHA256.json').read_bytes()),
        'seal_sha256':sha((ROOT/'CANDIDATE-SEAL.json').read_bytes()),'indexed_files':len(index),'joint_binary':'NOT_BUILT'}))

if __name__=='__main__':main()
