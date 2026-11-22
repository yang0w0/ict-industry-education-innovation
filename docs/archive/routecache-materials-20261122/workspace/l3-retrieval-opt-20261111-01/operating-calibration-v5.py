"""Prepare V5 gateway-only operating calibration; --run explicitly starts three 60s arms."""
import argparse
import copy
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace

OUT=Path(__file__).resolve().parent
EPOCH=OUT/'epoch-v5'
SOURCE=OUT.parent/'routecache-final-engineering-20261106'
BINARY=OUT/'bin/candidate-v5-gateway.exe'
OLD_GATE=EPOCH/'CALIBRATION-GATE.json'
OLD_SELECTION=EPOCH/'selected-profile.json'
OLD_CONFIG=EPOCH/'best-config.json'
SOURCE_FREEZE=EPOCH/'SOURCE-FROZEN.json'
AMENDMENT=EPOCH/'OPERATING-CALIBRATION-AMENDMENT.json'
POSITIVE_POOL=OUT/'final-v4-exec2-positive-queries.jsonl'
SMOKE_ROWS=EPOCH/'v5-cal-pool-queries.jsonl'
COLLECTION='opt_n11000_v4_hnsw32'
GRID=((8,25),(16,50),(32,100))
TARGETS=dict(repeat_correct_l3_hit_rate=.9,repeat_l3_p95_ms=100,repeat_l3_p99_ms=200)
METADATA_ROOTS={'v5-format-audit','v5-output-helper-proof','v5-vector-warm-draft',
    'v5-independent-safety-review','epoch-v5'}
HELPERS=('operating_calibration_v5.py','calibrate_v5.py','harness.py','harness_v5.py',
    'experiment.py','aiperf_compare.py','aiperf_v5.py','console_control_v5.py')
MOCK=OUT.parent/'routecache-audit-opt-20261111-01/build/mock-backend.exe'
AIPERF=OUT.parent/'aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Scripts/aiperf.exe'


def require(condition,message):
    if not condition:raise RuntimeError(message)


def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def jsonlines(path):
    with Path(path).open(encoding='utf-8-sig') as stream:
        for line in stream:
            if line.strip():yield json.loads(line)


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def write(path,value):
    with Path(path).open('x',encoding='utf-8') as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)


def safe_path(out,value,metadata_only=False):
    """Authorize resolved paths before hashing; authenticated old cases may lie outside metadata roots."""
    base=Path(out).resolve();future=(base/'fresh-v5').resolve();path=(base/value).resolve()
    require(path.is_relative_to(base) and path!=base,'evidence path must remain below OUT')
    require(not path.is_relative_to(future),'future reserve cannot be operating evidence')
    parts=path.relative_to(base).parts
    if parts[0].casefold()=='epoch-v5':
        directories=parts[1:-1]+(parts[-1:] if not path.suffix else ())
        require(not any(part.casefold().startswith('reserve') or part.casefold()=='fresh-v5'
            for part in directories),'epoch reserve subtree cannot be operating evidence')
    if metadata_only:
        require(len(parts)>=2 and parts[0].casefold() in METADATA_ROOTS,'unknown nonfuture metadata directory')
    return path


def relative(path):return Path(path).resolve().relative_to(OUT).as_posix()


def finite(value):return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)


def metrics(values):
    values=sorted(value for value in values if finite(value))
    if not values:return dict(n=0,avg=None,p50=None,p95=None,p99=None,max=None)
    return dict(n=len(values),avg=sum(values)/len(values),max=values[-1],
        **{f'p{p}':values[max(0,math.ceil(len(values)*p/100)-1)] for p in (50,95,99)})


def audit_repeat_timing(records,native_rows,declared):
    native={}
    for row in native_rows:
        metadata=row.get('metadata') or {}
        if metadata.get('benchmark_phase','profiling')!='profiling':continue
        identity=metadata.get('x_request_id')
        require(identity is not None and identity not in native,'native trace identity duplicate/missing')
        native[identity]=row
    audits=[]
    for record in records:
        if record['cohort']!='REPEAT':continue
        row=native.get(record['client_request_id'],{})
        headers={str(key).lower():value for key,value in ((row.get('trace_data') or {}).get('response_headers') or {}).items()}
        present='x-semantic-query-ms' in headers
        try:value=float(headers['x-semantic-query-ms']) if present else None
        except (ValueError,TypeError):value=None
        valid=finite(value) and value>=0 and not isinstance(headers.get('x-semantic-query-ms'),bool)
        matches=valid and finite(record.get('l3_ms')) and record['l3_ms']==value
        audits.append(dict(client_request_id=record['client_request_id'],header_present=present,
            finite_nonnegative=valid,record_metric_matches=bool(matches),l3_ms=value if valid else None,
            correct_l3_hit=bool(record['correct_l3_hit'])))
    require(audits,'operating arm has no REPEAT records')
    qualified=all(item['finite_nonnegative'] and item['record_metric_matches'] for item in audits)
    observed=metrics(item['l3_ms'] for item in audits if item['finite_nonnegative'])
    conditional=metrics(item['l3_ms'] for item in audits if item['finite_nonnegative'] and item['correct_l3_hit'])
    group_matches=observed==declared
    return dict(repeat_requests=len(audits),header_valid=sum(item['finite_nonnegative'] for item in audits),
        header_coverage=sum(item['finite_nonnegative'] for item in audits)/len(audits),
        record_metrics_consistent=all(item['record_metric_matches'] for item in audits),
        group_metric_matches=group_matches,qualified=bool(qualified and group_matches),
        repeat_l3_ms=observed,correct_hit_l3_ms=conditional,records=audits,
        basis='all REPEAT raw native response headers, finite nonnegative and equal to audited per-request l3_ms; no missing-to-zero default')


def latency(item,key='p95'):
    timing=item['timing'];value=timing['repeat_l3_ms'][key]
    return value if timing['qualified'] and timing['header_coverage']==1 and finite(value) else math.inf


def operating_target(item):
    return item['all_checks_pass'] and item['repeat_correct_l3_hit_rate']>=TARGETS['repeat_correct_l3_hit_rate'] \
        and latency(item)<=TARGETS['repeat_l3_p95_ms'] and latency(item,'p99')<=TARGETS['repeat_l3_p99_ms']


def select_operating(items):
    valid=[item for item in items if item['all_checks_pass'] and item['timing']['qualified']]
    require(valid,'no operating candidate has complete safe/timing evidence')
    target=[item for item in valid if operating_target(item)]
    if target:
        return max(target,key=lambda item:(item['throughput_rps'],-latency(item),-item['pool'])), 'operating_target_highest_RPS'
    recall=[item for item in valid if item['repeat_correct_l3_hit_rate']>=TARGETS['repeat_correct_l3_hit_rate']]
    if recall:
        return min(recall,key=lambda item:(latency(item),-item['throughput_rps'],item['pool'])), 'recall_target_lowest_P95'
    return max(valid,key=lambda item:(item['repeat_correct_l3_hit_rate'],-latency(item),item['throughput_rps'],-item['pool'])), 'unmet_recall_max_hit_then_P95'


def candidate_options(original,pool,wait):
    require((pool,wait) in GRID,'unregistered operating point')
    result=dict(original,max_concurrent_queries=pool,acquire_timeout_ms=wait)
    changed={key for key in set(original)|set(result) if original.get(key)!=result.get(key)}
    require(changed<= {'max_concurrent_queries','acquire_timeout_ms'},'operating point changed another option')
    require(result['score.threshold']==.7 and result['score.margin']==.06 and result['rerank_candidates']>=2
        and result['vector_store.hnsw_ef']==256,'fixed scoring/competition/search policy changed')
    return result


def demote_old_smoke(cases):
    result=copy.deepcopy(cases)
    for item in result:
        if item['role']=='selected_c1_smoke':item['role']='matrix'
    return result


def source_identity(inventory_path):
    inventory=read(inventory_path)
    for name,item in inventory.items():
        path=(SOURCE/name).resolve()
        require(path.is_relative_to(SOURCE.resolve()),'source inventory path leaves source root')
        require(sha(path)==item['sha256'],'frozen source changed: '+name)
    return dict(files=len(inventory),inventory_sha256=sha(inventory_path))


def verify_hashes(values):
    for name,expected in values.items():
        require(sha(safe_path(OUT,name))==expected,'input/evidence changed: '+name)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--prefix',default='v5-operating')
    args=parser.parse_args()
    require(args.prefix and all(char.isascii() and (char.isalnum() or char in '-_') for char in args.prefix),'invalid owned prefix')
    if not args.run:
        plan=dict(state='PREPARED_ONLY',gateway_only=True,baseline_executed=False,grid=[list(pair) for pair in GRID],
            dispatch_seconds_each=60,concurrency=64,future_query_contents_parsed=0,HTTP_requests=0,Go_commands=0,
            source_or_helpers_modified=False,old_gate_ready=OLD_GATE.exists(),old_selection_ready=OLD_SELECTION.exists(),
            positive_pool=str(POSITIVE_POOL),required_positive_rows=2000,script_sha256=sha(Path(__file__)),
            explicit_run_required=True,amendment=relative(AMENDMENT),amendment_sha256=sha(safe_path(OUT,AMENDMENT,metadata_only=True)))
        destination=EPOCH/(args.prefix+'-PLAN.json');write(destination,plan)
        print(json.dumps(dict(**plan,plan=relative(destination))))
        return 0
    require(not any((EPOCH/name).exists() for name in ('selected-profile-operating.json','CALIBRATION-GATE-OPERATING.json','best-config-operating.json')),
        'never overwrite an existing operating selection/gate/config')
    frozen,old_gate,original=[read(safe_path(OUT,path,metadata_only=True)) for path in (SOURCE_FREEZE,OLD_GATE,OLD_SELECTION)]
    amendment=read(safe_path(OUT,AMENDMENT,metadata_only=True))
    require(amendment['source_binary_sha256']==frozen['binary_sha256'],'operating amendment binary differs')
    require(frozen['source_frozen'] is True and sha(BINARY)==frozen['binary_sha256'],'V5 binary identity changed')
    require(old_gate['safety_qualified'] is True and old_gate['target_reached'] is False,'original strict gate must remain qualified with target false')
    require(old_gate['binary_sha256']==original['candidate_binary_sha256']==frozen['binary_sha256'],'original calibration binary changed')
    require(original['collection']==COLLECTION and original['calibration_gate']==relative(OLD_GATE),'original selection/gate mismatch')
    inventory_path=safe_path(OUT,frozen['source_inventory'])
    require(sha(inventory_path)==frozen['source_inventory_sha256'],'source inventory file differs from freeze')
    identity=source_identity(inventory_path)
    require(identity['inventory_sha256']==frozen['source_inventory_sha256'],'source inventory identity changed')
    protected={relative(path):sha(safe_path(OUT,path,metadata_only=True)) for path in (OLD_GATE,OLD_SELECTION,OLD_CONFIG)}
    inputs=dict(protected)
    for item in old_gate['evidence_files']:
        path=safe_path(OUT,item['file']);actual=sha(path)
        require(actual==item['sha256'],'old gate evidence changed: '+item['file'])
        inputs[relative(path)]=actual
    for name,key in (('quality_file','quality_sha256'),('matrix_file','matrix_sha256')):
        path=safe_path(OUT,old_gate[name]);require(sha(path)==old_gate[key],'old quality/matrix changed')
        inputs[relative(path)]=sha(path)
    fixed=[SOURCE_FREEZE,inventory_path,BINARY,AMENDMENT,POSITIVE_POOL,SMOKE_ROWS,MOCK,AIPERF]+[OUT/name for name in HELPERS]
    for path in fixed:
        resolved=safe_path(OUT,path) if Path(path).resolve().is_relative_to(OUT) else Path(path).resolve()
        require(resolved in (MOCK.resolve(),AIPERF.resolve()) or resolved.is_relative_to(OUT),'unregistered outside asset')
        # Only these two already-audited executables live outside OUT; never accept arbitrary paths.
        if resolved.is_relative_to(OUT):inputs[relative(resolved)]=sha(resolved)
    assets={str(MOCK.resolve()):sha(MOCK),str(AIPERF.resolve()):sha(AIPERF)}
    profiles=[]
    for pool,wait in GRID:
        profile_path=EPOCH/f'{args.prefix}-pool{pool}-profile.json'
        profile=dict(original,options=candidate_options(original['options'],pool,wait),operating_calibration_candidate=True,
            parent_selection_sha256=protected[relative(OLD_SELECTION)],scope='Exposed whole2000 pool gateway-only operating calibration; not final independent evidence')
        write(profile_path,profile);inputs[relative(profile_path)]=sha(profile_path)
        profiles.append((pool,wait,profile_path,profile))
    protocol_path=EPOCH/(args.prefix+'-PROTOCOL.json')
    write(protocol_path,dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),gateway_only=True,baseline_executed=False,
        dispatch_seconds_each=60,concurrency=64,strict_5050=True,whole_positive_pool=relative(POSITIVE_POOL),positive_rows=2000,
        input_sha256=inputs,external_executable_sha256=assets,source_identity=identity,grid=[list(pair) for pair in GRID],
        targets=TARGETS,original_strict_target_reached=False,future_query_contents_parsed=0,
        input_hashing='listed input and old-evidence bytes read for SHA before any load; no future-reserve path permitted',
        dependencies='same continuous CPU4 embedding/reranker/Qdrant; this script only owns per-arm gateway and four Mock nodes',
        selection='target-qualified highestRPS; else recall>=.9 lowestP95 thenRPS; else highesthit thenP95; every candidate needs complete REPEAT timing'))
    positives=list(jsonlines(safe_path(OUT,POSITIVE_POOL)));require(len(positives)==2000 and all(row.get('expected_l3_hit') is True for row in positives),'whole exposed pool changed')
    import aiperf_v5 as wrapper
    a=wrapper.a
    import calibrate_v5 as calibration
    from experiment import run
    require(Path(a.GATEWAY).resolve()==BINARY.resolve() and sha(a.GATEWAY)==frozen['binary_sha256'],'V5 wrapper chose another gateway')
    require(sha(a.MOCK)==assets[str(MOCK.resolve())] and sha(a.AIPERF)==assets[str(AIPERF.resolve())],'load tool assets changed')
    results=[];evidence=set(inputs)|{relative(protocol_path)};execution=dict(state='running',gateway_only=True,baseline_executed=False)
    try:
        for pool,wait,profile_path,profile in profiles:
            verify_hashes(inputs)
            require(all(sha(Path(name))==value for name,value in assets.items()),'load-tool executable identity changed')
            output=safe_path(OUT,f'{args.prefix}-pool{pool}')
            require(not output.exists(),'never overwrite a previous operating arm')
            prepare_args=SimpleNamespace(output=str(output),selection=str(profile_path),positive_queries=str(POSITIVE_POOL),collection=COLLECTION)
            root,manifest=wrapper.prepare(prepare_args)
            require(manifest['positive_queries']==2000 and manifest['positive_queries_sha256']==inputs[relative(POSITIVE_POOL)],'positive pool was filtered or replaced')
            require(manifest['concurrency']==64 and manifest['dispatch_seconds']==60,'operating workload changed')
            arm_lock=output/'OPERATING-ARM-LOCK.json'
            write(arm_lock,dict(protocol_sha256=sha(protocol_path),gateway_only=True,baseline_executed=False,
                selection_sha256=sha(profile_path),files_sha256={relative(root/name):sha(root/name)
                    for name in ('manifest.json','inputs.jsonl','labels.jsonl','planned-configs.json')}))
            a.free_ports([28090,*a.PORTS]);a.run_arm(root,manifest,'gateway')
            labels={row['session_id']:row for row in a.rows(root/'labels.jsonl')}
            analysis=a.analyze_arm(root,'gateway',labels)
            require(analysis['all_checks_pass'],'AIPerf operating arm failed count/GT/NEW/readonly/concurrency checks')
            records=read(root/'gateway/requests-audited.json')
            native_rows=jsonlines(root/'gateway/aiperf/profile_export.jsonl')
            timing=audit_repeat_timing(records,native_rows,analysis['groups']['REPEAT']['l3_ms'])
            write(root/'gateway/REPEAT-L3-TIMING-AUDIT.json',timing)
            require(timing['qualified'] and timing['header_coverage']==1,'operating REPEAT timing is incomplete or inconsistent')
            instance=root/'gateway/instance'
            started,closed,config=read(instance/'started.json'),read(instance/'closed.json'),read(instance/'config.json')
            require(started['executable_sha256']==frozen['binary_sha256'] and not closed['forced'],'gateway identity/close failed')
            require(config['cache']['read_only'] is True and all(calibration.option_at(config,key)==value for key,value in profile['options'].items()),'actual operating config differs')
            for index in range(4):require(not read(root/f'gateway/mock-{index+1}-closed.json')['forced'],'Mock required forced close')
            rps=analysis['native']['request_throughput']['avg'];require(finite(rps) and rps>0,'request throughput unavailable')
            item=dict(pool=pool,wait_ms=wait,options=profile['options'],arm_folder=relative(root),all_checks_pass=True,
                repeat_correct_l3_hit_rate=analysis['positive_correct_l3_hit_rate'],throughput_rps=rps,
                timing={key:value for key,value in timing.items() if key!='records'},
                analysis_file=relative(root/'gateway/analysis.json'),timing_audit_file=relative(root/'gateway/REPEAT-L3-TIMING-AUDIT.json'),
                initial_warm=read(instance/'vector-warm-settled.json'),repeat_requests=analysis['groups']['REPEAT']['dispatched'],
                correct_l3_hits=analysis['groups']['REPEAT']['correct_l3_hits'])
            results.append(item)
            for path in root.rglob('*'):
                if path.is_file():evidence.add(relative(path))
            verify_hashes(inputs)
        selected,reason=select_operating(results)
        smoke_rows=list(jsonlines(safe_path(OUT,SMOKE_ROWS)));require(len(smoke_rows)==400,'old exposed C1 probe count changed')
        smoke_folder=args.prefix+'-selected-c1-smoke'
        safe_path(OUT,smoke_folder)
        smoke=run(smoke_folder,COLLECTION,smoke_rows,concurrency=1,expected=33000,executable=BINARY,**selected['options'])
        calibration.quality_checks(smoke,smoke_rows,set(),serial=True)
        smoke_path=OUT/smoke_folder
        require(not read(smoke_path/'closed.json')['forced'],'selected smoke required forced close')
        smoke_config=read(smoke_path/'config.json')
        require(all(calibration.option_at(smoke_config,key)==value for key,value in selected['options'].items()),'selected smoke options differ')
        require(read(smoke_path/'started.json')['executable_sha256']==frozen['binary_sha256'],'smoke binary changed')
        for name in ('config.json','result.json','started.json','closed.json','index-ready.json','vector-warm-settled.json'):
            require((smoke_path/name).exists(),'selected smoke evidence missing: '+name);evidence.add(relative(smoke_path/name))
        matrix_path=EPOCH/(args.prefix+'-MATRIX.json')
        write(matrix_path,dict(gateway_only=True,baseline_executed=False,candidates=results,selection_reason=reason,
            selected_pool=selected['pool'],operating_target_reached=operating_target(selected),targets=TARGETS,
            original_strict_target_reached=old_gate['target_reached'],source_or_quality_gate_changes=False,
            future_query_contents_parsed=0,boundaries='operating calibration does not make the original instantaneous-stress goal pass'))
        evidence.add(relative(matrix_path))
        verify_hashes(inputs);require(source_identity(inventory_path)==identity,'source drift during operating calibration')
        cases=demote_old_smoke(old_gate['runtime_cases'])
        cases.append(dict(folder=smoke_folder,role='selected_c1_smoke',concurrency=1,requests=400,options=selected['options'],
            gateway_folder=smoke_folder,result_file=smoke_folder+'/result.json'))
        gate=dict(safety_qualified=True,target_reached=old_gate['target_reached'],operating_target_reached=operating_target(selected),
            quality_file=old_gate['quality_file'],quality_sha256=old_gate['quality_sha256'],matrix_file=relative(matrix_path),matrix_sha256=sha(matrix_path),
            binary_sha256=frozen['binary_sha256'],runtime_cases=cases,evidence_files=[dict(file=name,sha256=sha(safe_path(OUT,name))) for name in sorted(evidence)],
            prior_gate_file=relative(OLD_GATE),prior_gate_sha256=protected[relative(OLD_GATE)],prior_selected_options=original['options'],
            operating_calibration_protocol=relative(protocol_path),scope='Continuous C64/60s/50:50 known whole2000 operating calibration; strict instantaneous target remains separate')
        new_profile=dict(original,options=selected['options'],calibration_gate='epoch-v5/CALIBRATION-GATE-OPERATING.json',
            calibration_target_reached=old_gate['target_reached'],operating_target_reached=operating_target(selected),
            operating_calibration=dict(matrix_file=relative(matrix_path),selected_pool=selected['pool'],selection_reason=reason),
            scope=gate['scope'])
        require(all(sha(safe_path(OUT,name))==value for name,value in protected.items()),'original gate/selection changed')
        write(EPOCH/'CALIBRATION-GATE-OPERATING.json',gate)
        write(EPOCH/'selected-profile-operating.json',new_profile)
        write(EPOCH/'best-config-operating.json',read(OUT/selected['arm_folder']/'gateway/instance/config.json'))
        execution.update(state='COMPLETE',strict_target_reached=old_gate['target_reached'],
            operating_target_reached=operating_target(selected),selected_pool=selected['pool'])
        print(json.dumps(execution))
    except BaseException as error:
        execution.update(state='FAIL',error=str(error),traceback=traceback.format_exc());raise
    finally:
        write(EPOCH/(args.prefix+'-EXECUTION.json'),execution)
    return 0


if __name__=='__main__':sys.exit(main())
