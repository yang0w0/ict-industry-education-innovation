"""Prepare one-flag V6 warmoff qualification; --run is required for live work."""
import argparse
import copy
import datetime as dt
import hashlib
import json
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace

OUT=Path(__file__).resolve().parent
EPOCH=OUT/'epoch-v6'
SOURCE=OUT.parent/'routecache-final-engineering-20261106'
BINARY=OUT/'bin/candidate-v6-gateway.exe'
COLLECTION='opt_n11000_v4_hnsw32'
FIXED={'score.threshold':.7,'score.margin':.06,'vector_store.hnsw_ef':256,
    'max_concurrent_queries':8,'acquire_timeout_ms':25,'query_budget_ms':1000,'sync_budget_ms':1000,
    'execution_core':'staged','overlap_upstream':False,'disable_vector_snapshot_warm':True,'rerank_candidates':2}
OLD_DATA=('corpus-1k/anchors.jsonl','corpus-10k/heldout-queries.jsonl',
    'corpus-10k/adversarial-same-numbers.jsonl','fresh-v4/heldout-queries.jsonl',
    'fresh-v4/adversarial-same-numbers.jsonl','fresh-v4/semantic-proof.json',
    'final-v4-exec2-semantic-proof-resolution.json','final-v4-exec2-settings-frozen.json',
    'opt_n11000_v4_hnsw32-import-audit.json')
EXPOSED_V5=('fresh-v5/heldout-queries.jsonl','fresh-v5/adversarial-same-numbers.jsonl',
    'fresh-v5/semantic-proof.json','fresh-v5/reserve-manifest.json','fresh-v5/audit-manifest.json',
    'fresh-v5/positive-equivalence-proof.json','fresh-v5/new-facts.jsonl')
HELPERS=('calibrate_v6_warmoff.py','calibrate_v6.py','awake_run_v6.py','calibrate_v5.py','operating_calibration_v5.py','harness.py',
    'harness_v6.py','experiment.py','aiperf_compare.py','aiperf_v6.py','console_control_v5.py','dependencies_v6.py')


def require(condition,message):
    if not condition:raise RuntimeError(message)


def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def lines(path):
    with Path(path).open(encoding='utf-8-sig') as stream:return [json.loads(line) for line in stream if line.strip()]


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def write(path,value):
    with Path(path).open('x',encoding='utf-8') as output:
        json.dump(value,output,ensure_ascii=False,indent=2,allow_nan=False)


def relative(path):return Path(path).resolve().relative_to(OUT).as_posix()


def safe_path(out,value):
    base=Path(out).resolve();path=(base/value).resolve();future=(base/'fresh-v6').resolve()
    require(path.is_relative_to(base) and path!=base,'path must remain below OUT')
    require(not path.is_relative_to(future),'future fresh-v6 cannot be qualification evidence')
    parts=path.relative_to(base).parts
    if parts[0].casefold()=='epoch-v6':
        directories=parts[1:-1]+(parts[-1:] if not path.suffix else ())
        require(not any(part.casefold().startswith('reserve') or part.casefold()=='fresh-v6'
            for part in directories),'V6 reserve subtree cannot be qualification evidence')
    return path


def fixed_options(protocol):
    require(protocol['future_reserve_directory']=='fresh-v6','future directory registration changed')
    require(protocol['fixed_runtime_options']==FIXED,'V6 profile is fixed; do not tune on exposed/future outcomes')
    require(protocol['providers']==dict(embedding_threads=4,reranker_threads=4,gpu_layers=0),'CPU4/4 provider contract changed')
    return dict(FIXED)



def verify_warmoff_lineage():
    base_path=safe_path(OUT,EPOCH/'PROTOCOL.json')
    child_path=safe_path(OUT,EPOCH/'PROTOCOL-WARMOFF.json')
    freeze_path=safe_path(OUT,EPOCH/'SOURCE-FROZEN.json')
    amendment_path=safe_path(OUT,EPOCH/'AMENDMENT-WARMOFF.json')
    base,child,frozen,amendment=read(base_path),read(child_path),read(freeze_path),read(amendment_path)
    require(sha(base_path)==frozen['protocol_sha256']==amendment['base_protocol_sha256'],'base protocol differs from frozen Go lineage')
    require(sha(child_path)==amendment['child_protocol_sha256'] and sha(freeze_path)==amendment['source_freeze_sha256'],'child/source amendment hash mismatch')
    expected=copy.deepcopy(base)
    require(expected['fixed_runtime_options']['disable_vector_snapshot_warm'] is False,'parent warm setting changed')
    expected['fixed_runtime_options']['disable_vector_snapshot_warm']=True
    require(child==expected,'child protocol may change only disable_vector_snapshot_warm')
    require(amendment['binary_sha256']==frozen['binary_sha256'] and amendment['source_inventory_sha256']==frozen['source_inventory_sha256'],'source/binary candidate changed')
    base_script=safe_path(OUT,amendment['base_qualification_file'])
    require(sha(base_script)==amendment['base_qualification_sha256'],'frozen parent qualification changed')
    for name,expected_sha in amendment['parent_failure_evidence_sha256'].items():
        require(name!='epoch-v6/awake-run.json','mutable active awake receipt cannot be frozen')
        require(sha(safe_path(OUT,name))==expected_sha,'parent failed evidence changed: '+name)
    awake=amendment['awake_strategy']
    require(sha(safe_path(OUT,awake['helper_file']))==awake['helper_sha256'],'isolated awake helper changed')
    require(not any((EPOCH/name).exists() for name in ('CALIBRATION-GATE.json','selected-profile.json','best-config.json')),'failed parent must not be promoted to a gate')
    return amendment


def verify_source(inventory_path):
    inventory=read(inventory_path)
    for name,item in inventory.items():
        path=(SOURCE/name).resolve()
        require(path.is_relative_to(SOURCE.resolve()),'source inventory path leaves source root')
        require(sha(path)==item['sha256'],'frozen source changed: '+name)
    return dict(files=len(inventory),inventory_sha256=sha(inventory_path))


def verify_hashes(values):
    for name,expected in values.items():
        require(sha(safe_path(OUT,name))==expected,'qualification input changed: '+name)


def fresh_v5_rows(heldout,adversarial,proof):
    require(len(heldout)==3000 and len(adversarial)==1000,'exposed fresh-v5 partition/count changed')
    positives=[row for row in heldout if row.get('expected_l3_hit')]
    require(len(positives)==2000 and all(not row.get('expected_l3_hit') for row in adversarial),'exposed V5 labels changed')
    require(proof.get('schema_version')==1 and len(proof['records'])==1000,'V5 semantic proof schema/count changed')
    by_id={row['record_id']:row for row in adversarial}
    require(len(by_id)==1000 and {item['record_id'] for item in proof['records']}==set(by_id),'V5 adversary proof identity mismatch')
    for item in proof['records']:
        require(item['proof_status']=='not_equivalent','V5 adversaries authorize no reuse exception')
        row=by_id[item['record_id']]
        require(item['query_sha256']==hashlib.sha256(row['prompt'].encode()).hexdigest(),'V5 adversary query changed')
        require(item['expected_answer_sha256']==hashlib.sha256(row['expected_answer'].encode()).hexdigest(),'V5 adversary truth changed')
    return heldout+adversarial,positives


def full_rows(old_rows,new_rows):
    require(len(old_rows)==20400 and len(new_rows)==4000,'fixed regression count changed')
    rows=old_rows+new_rows
    require(len({row['record_id'] for row in rows})==24400,'regression request IDs collide')
    require(sum(bool(row.get('expected_l3_hit')) for row in rows)==7600,'expected 7600 true semantic positives')
    return rows


def source_role_contracts(runtime):
    quality=dict(runtime,execution_core='legacy',overlap_upstream=False)
    require({key for key in quality if quality[key]!=runtime[key]} <= {'execution_core'},'qualification changed runtime resource/scoring policy')
    return quality


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--skip-gateway-minute',action='store_true')
    parser.add_argument('--prefix',default='v6-cal-warmoff')
    args=parser.parse_args()
    require(args.prefix and all(char.isascii() and (char.isalnum() or char in '-_') for char in args.prefix),'invalid owned prefix')
    protocol_path=EPOCH/'PROTOCOL-WARMOFF.json';protocol=read(safe_path(OUT,protocol_path));runtime=fixed_options(protocol)
    amendment=verify_warmoff_lineage()
    if not args.run:
        plan=dict(state='PREPARED_ONLY',HTTP_requests=0,Go_commands=0,future_query_contents_parsed=0,
            fixed_profile=runtime,regression_requests=24400,regression_positives=7600,selected_smoke_requests=400,
            gateway_minute_planned=not args.skip_gateway_minute,gateway_minute_is_diagnostic_only=True,
            binary_ready=BINARY.exists(),source_freeze_ready=(EPOCH/'SOURCE-FROZEN.json').exists(),
            future_reserve_directory='fresh-v6',script_sha256=sha(Path(__file__)),protocol_sha256=sha(protocol_path),
            source_or_V5_mutated=False,explicit_run_required=True)
        destination=EPOCH/(args.prefix+'-PLAN.json');write(destination,plan)
        print(json.dumps(dict(**plan,plan=relative(destination))))
        return 0
    final_paths=[EPOCH/name for name in ('CALIBRATION-GATE-WARMOFF.json','selected-profile-warmoff.json','best-config-warmoff.json')]
    require(not any(path.exists() for path in final_paths),'do not overwrite a V6 gate/profile/config')
    freeze_path=safe_path(OUT,EPOCH/'SOURCE-FROZEN.json');frozen=read(freeze_path)
    require(frozen['source_frozen'] is True and sha(BINARY)==frozen['binary_sha256'],'V6 binary/source is not frozen')
    inventory_path=safe_path(OUT,frozen.get('source_inventory',str(EPOCH/'source-after.json')))
    require(sha(inventory_path)==frozen['source_inventory_sha256'],'V6 inventory differs from freeze')
    identity=verify_source(inventory_path)
    providers=read(safe_path(OUT,EPOCH/'dependencies-current.json'))
    require(providers['embedding_threads']==providers['rerank_threads']==4 and providers['all_gpu_layers']==0,'actual V6 providers must remain CPU4/4 GPU0')
    delivery_path=safe_path(OUT,'delivery-sha256-v5.json')
    require(sha(delivery_path)==protocol['prior_v5_delivery_sha256'],'sealed V5 delivery manifest changed')
    delivery=read(delivery_path)['files']
    sealed={Path(name).resolve():item['sha256'] for name,item in delivery.items()}
    input_paths=[OUT/name for name in OLD_DATA+EXPOSED_V5+HELPERS]
    input_paths += [protocol_path,freeze_path,inventory_path,BINARY,delivery_path,EPOCH/'dependencies-current.json',
        EPOCH.parent/'epoch-v5/CALIBRATION-GATE.json',EPOCH.parent/'epoch-v5/v5-cal-pool-queries.jsonl']
    input_paths += [EPOCH/'PROTOCOL.json',EPOCH/'AMENDMENT-WARMOFF.json']
    input_paths += [OUT/name for name in amendment['parent_failure_evidence_sha256']]
    hashes={}
    for name in input_paths:
        path=safe_path(OUT,name);actual=sha(path)
        if path in sealed:require(actual==sealed[path],'sealed V5 evidence/data changed: '+relative(path))
        hashes[relative(path)]=actual
    qualification_path=EPOCH/(args.prefix+'-PROTOCOL.json')
    write(qualification_path,dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),input_sha256=hashes,
        source_identity=identity,binary_sha256=frozen['binary_sha256'],runtime_options=runtime,
        quality_options=source_role_contracts(runtime),regression_requests=24400,regression_positives=7600,
        selected_smoke_requests=400,gateway_minute_planned=not args.skip_gateway_minute,
        gateway_minute_profile_tuning=False,gateway_minute_positive_pool='all2000 labelled exposed fresh-v5 positives, never HIT-filtered',
        future_reserve_directory='fresh-v6',future_query_contents_parsed=0,
        input_hashing='listed exposed and metadata inputs are read bytewise for SHA before query parsing or live work',
        strict_instant_C64_target='NOT_MEASURED_IN_THIS_QUALIFICATION; target_reached remains false',
        safety='NEW/non-equivalent reuse0, only audited V4 ten semantic exceptions; C1 wrong/HTTP/failure/timeout/shedding/stores0'))
    import calibrate_v5 as old
    old_rows,_,_,proven=old.datasets()
    new_rows,positives=fresh_v5_rows(lines(safe_path(OUT,EXPOSED_V5[0])),lines(safe_path(OUT,EXPOSED_V5[1])),read(safe_path(OUT,EXPOSED_V5[2])))
    rows=full_rows(old_rows,new_rows)
    require(not (proven & {row['record_id'] for row in new_rows}),'V4 proof exception leaked into V5 negatives')
    for row in rows:old.validate_row_hashes(row)
    positive_path=EPOCH/(args.prefix+'-exposed-v5-positives.jsonl')
    with positive_path.open('x',encoding='utf-8') as output:
        for row in positives:output.write(json.dumps(row,ensure_ascii=False)+'\n')
    smoke_rows=lines(safe_path(OUT,'epoch-v5/v5-cal-pool-queries.jsonl'));require(len(smoke_rows)==400,'selected smoke count changed')
    data_path=EPOCH/(args.prefix+'-DATA.json')
    write(data_path,dict(protocol_sha256=sha(qualification_path),requests=len(rows),positives=7600,
        old_audited_V4_exception_ids=sorted(proven),fresh_v5_exceptions=0,exposed_positive_pool_sha256=sha(positive_path),
        exposed_positive_pool_count=len(positives),smoke_rows=400,future_query_contents_parsed=0))
    import harness as h
    import harness_v6 as v6
    v6.install()
    from experiment import run
    require(Path(v6.BINARY).resolve()==BINARY.resolve(),'harness selected another epoch binary')
    require(h.count(COLLECTION)==33000,'native bank count changed')
    evidence=set(hashes)|{relative(qualification_path),relative(data_path),relative(positive_path)};cases=[]
    def execute_case(suffix,values,options,role):
        verify_hashes(hashes)
        folder=relative(safe_path(OUT,EPOCH/(args.prefix+'-'+suffix)))
        value=run(folder,COLLECTION,values,concurrency=1,expected=33000,executable=BINARY,**options)
        old.quality_checks(value,values,proven,serial=True)
        path=OUT/folder;actual=read(path/'config.json')
        require(actual['cache']['read_only'] is True and all(old.option_at(actual,key)==val for key,val in options.items()),'actual C1 options differ')
        closed=read(path/'closed.json')
        require(read(path/'started.json')['executable_sha256']==frozen['binary_sha256'] and closed['exit_code']==0 and not closed['forced'],'C1 identity/close failed')
        for name in ('config.json','result.json','started.json','closed.json','index-ready.json','vector-warm-settled.json'):
            require((path/name).is_file(),'C1 evidence missing: '+name);evidence.add(relative(path/name))
        cases.append(dict(folder=folder,role=role,concurrency=1,requests=len(values),options=options,gateway_folder=folder,result_file=folder+'/result.json'))
        return value
    quality=execute_case('quality',rows,source_role_contracts(runtime),'quality')
    quality_path=EPOCH/(args.prefix+'-quality.json')
    write(quality_path,dict(options=source_role_contracts(runtime),full=quality['groups']['ALL'],cache=quality['cache_after'],
        binary_sha256=frozen['binary_sha256'],regression_requests=24400,scope='legacy/no-overlap unmasked quality; resource/scoring/warm options fixed'))
    evidence.add(relative(quality_path))
    smoke=execute_case('selected-c1-smoke',smoke_rows,runtime,'selected_c1_smoke')
    minute=dict(state='NOT_RUN_BY_EXPLICIT_FLAG',operating_target_reached=None)
    if not args.skip_gateway_minute:
        verify_hashes(hashes)
        import aiperf_v6 as wrapper
        from operating_calibration_v5 import audit_repeat_timing
        a=wrapper.a
        require(Path(a.GATEWAY).resolve()==BINARY.resolve() and sha(a.GATEWAY)==frozen['binary_sha256'],'minute wrapper binary mismatch')
        arm_path=safe_path(OUT,EPOCH/(args.prefix+'-gateway-minute'))
        require(not arm_path.exists(),'never overwrite an existing minute arm')
        candidate_path=EPOCH/(args.prefix+'-fixed-minute-profile.json')
        write(candidate_path,dict(collection=COLLECTION,options=runtime,candidate_binary_sha256=frozen['binary_sha256'],
            fixed_profile=True,tuning_performed=False,scope='known exposed V5 pool diagnostic, not future V6 acceptance'))
        evidence.add(relative(candidate_path))
        root,manifest=wrapper.prepare(SimpleNamespace(output=str(arm_path),selection=str(candidate_path),positive_queries=str(positive_path),collection=COLLECTION))
        require(manifest['positive_queries']==2000 and manifest['positive_queries_sha256']==sha(positive_path),'minute input pool was filtered/replaced')
        lock_path=arm_path/'V6-ARM-LOCK.json'
        write(lock_path,dict(protocol_sha256=sha(qualification_path),runtime_options=runtime,gateway_only=True,
            baseline_executed=False,files_sha256={relative(root/name):sha(root/name) for name in ('manifest.json','inputs.jsonl','labels.jsonl','planned-configs.json')}))
        a.free_ports([28090,*a.PORTS]);a.run_arm(root,manifest,'gateway')
        labels={row['session_id']:row for row in a.rows(root/'labels.jsonl')};analysis=a.analyze_arm(root,'gateway',labels)
        require(analysis['all_checks_pass'],'fixed-profile minute failed native/GT/NEW/readonly/concurrency checks')
        timing=audit_repeat_timing(read(root/'gateway/requests-audited.json'),a.rows(root/'gateway/aiperf/profile_export.jsonl'),analysis['groups']['REPEAT']['l3_ms'])
        write(root/'gateway/REPEAT-L3-TIMING-AUDIT.json',timing)
        require(timing['qualified'] and timing['header_coverage']==1,'minute REPEAT header timing incomplete/inconsistent')
        instance=root/'gateway/instance';actual=read(instance/'config.json')
        require(actual['cache']['read_only'] is True and all(old.option_at(actual,key)==val for key,val in runtime.items()),'minute changed fixed profile')
        closed=read(instance/'closed.json')
        require(read(instance/'started.json')['executable_sha256']==frozen['binary_sha256'] and closed['exit_code']==0 and not closed['forced'],'minute identity/close failed')
        for index in range(4):require(not read(root/f'gateway/mock-{index+1}-closed.json')['forced'],'Mock forced close')
        require(h.count(COLLECTION)==33000,'minute changed bank count')
        goal=analysis['positive_correct_l3_hit_rate']>=protocol['validation_targets']['c64_positive_hit_rate'] \
            and timing['repeat_l3_ms']['p95']<=protocol['validation_targets']['c64_positive_l3_p95_ms'] \
            and timing['repeat_l3_ms']['p99']<=protocol['validation_targets']['c64_positive_l3_p99_ms']
        minute=dict(state='COMPLETE',gateway_only=True,baseline_executed=False,tuning_performed=False,
            fixed_profile=runtime,all_checks_pass=True,operating_target_reached=bool(goal),
            repeat_correct_l3_hit_rate=analysis['positive_correct_l3_hit_rate'],throughput_rps=analysis['native']['request_throughput']['avg'],
            timing={key:value for key,value in timing.items() if key!='records'},arm_folder=relative(root),
            analysis_file=relative(root/'gateway/analysis.json'))
        for path in root.rglob('*'):
            if path.is_file():evidence.add(relative(path))
    verify_hashes(hashes);require(verify_source(inventory_path)==identity,'source changed during qualification')
    matrix_path=EPOCH/(args.prefix+'-MATRIX.json')
    write(matrix_path,dict(fixed_profile=runtime,tuning_performed=False,quality=quality['groups']['ALL'],
        selected_c1_smoke=smoke['groups']['ALL'],gateway_minute=minute,strict_instant_C64='NOT_MEASURED',
        target_reached=False,future_query_contents_parsed=0))
    evidence.add(relative(matrix_path))
    c1_goal=quality['groups']['ALL']['positive_hit_rate']>=protocol['validation_targets']['c1_positive_hit_rate']
    gate=dict(safety_qualified=True,target_reached=False,c1_target_reached=bool(c1_goal),
        operating_target_reached=minute['operating_target_reached'],strict_instant_C64_measured=False,
        quality_file=relative(quality_path),quality_sha256=sha(quality_path),matrix_file=relative(matrix_path),matrix_sha256=sha(matrix_path),
        binary_sha256=frozen['binary_sha256'],runtime_cases=cases,
        evidence_files=[dict(file=name,sha256=sha(safe_path(OUT,name))) for name in sorted(evidence)],
        scope='V6 new binary qualification, fixed profile; old V5 data are exposed provenance, not prior-binary qualification')
    selected=dict(collection=COLLECTION,options=runtime,candidate_binary_sha256=frozen['binary_sha256'],
        calibration_gate='epoch-v6/CALIBRATION-GATE-WARMOFF.json',calibration_target_reached=False,c1_target_reached=bool(c1_goal),
        operating_target_reached=minute['operating_target_reached'],fixed_profile=True,tuning_performed=False,
        future_generation_policy='Generate fresh-v6 only after this new gate and profile are frozen; never retune on future outcomes')
    require(not any(path.exists() for path in final_paths),'final V6 artifacts appeared during qualification')
    write(final_paths[0],gate);write(final_paths[1],selected);write(final_paths[2],h.configuration(COLLECTION,readonly=True,**runtime))
    print(json.dumps(dict(state='COMPLETE',safety_qualified=True,strict_target_reached=False,c1_target_reached=bool(c1_goal),
        operating_target_reached=minute['operating_target_reached'],profile=relative(final_paths[1]))))
    return 0


if __name__=='__main__':sys.exit(main())
