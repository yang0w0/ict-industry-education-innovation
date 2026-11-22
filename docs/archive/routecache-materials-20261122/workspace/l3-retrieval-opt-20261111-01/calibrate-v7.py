"""One fixed-profile V7 runtime qualification on exposed regression only."""
import argparse
import datetime as dt
import json
from pathlib import Path
import sys
import traceback
import harness as h
import calibrate_v5 as old
import calibrate_v6 as prior

EPOCH=h.OUT/'epoch-v7'
BINARY=h.OUT/'bin/candidate-v7-gateway.exe'
COLLECTION='opt_n11000_v4_hnsw32'

def require(value,message):
    if not value:raise RuntimeError(message)

def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def write(path,value):
    with Path(path).open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False)
def relative(path):return Path(path).resolve().relative_to(h.OUT).as_posix()
def source_identity(filename):
    values=read(filename)
    for name,item in values.items():require(h.sha(h.ROOT/name)==item['sha256'],'frozen source changed: '+name)
    return dict(files=len(values),inventory_sha256=h.sha(filename))

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',action='store_true');args=parser.parse_args()
    if not args.run:
        print(json.dumps(dict(state='PREPARED_ONLY',future_query_contents_parsed=0,HTTP_requests_started=0,
            exposed_regression_requests=28400,exposed_positive_requests=9600,profile_tuning=False)));return
    protocol=read(EPOCH/'PROTOCOL.json');runtime=protocol['fixed_runtime_options']
    require(protocol['future_reserve_directory']=='fresh-v7','future reserve identity changed')
    require(runtime==dict(prior.FIXED,disable_vector_snapshot_warm=True),'fixed profile changed')
    outputs=[EPOCH/name for name in ('CALIBRATION-GATE.json','selected-profile.json','best-config.json','calibration-protocol.json','calibration-result.json')]
    require(not any(p.exists() for p in outputs),'qualification is single-attempt; retained artifacts must not be overwritten')
    freeze=read(EPOCH/'SOURCE-FROZEN.json');inventory=Path(freeze['source_inventory'])
    require(freeze['source_frozen'] is True and h.sha(BINARY)==freeze['binary_sha256'],'V7 reader freeze mismatch')
    require(h.sha(inventory)==freeze['source_inventory_sha256'],'V7 source inventory changed')
    identity=source_identity(inventory)
    deps=read(EPOCH/'dependencies-current.json');folder=Path(deps['folder'])
    require(deps['status']=='READY' and deps['embedding_threads']==deps['rerank_threads']==4 and deps['all_gpu_layers']==0,'CPU4/4 GPU0 providers required')
    require(folder.resolve().is_relative_to(EPOCH.resolve()) and not (folder/'stop.json').exists(),'providers not active/owned')
    require(h.sha(folder/'commands.json')==deps['commands_sha256'],'provider command identity changed')
    inputs=set(prior.OLD_DATA+prior.EXPOSED_V5)
    inputs.update('fresh-v6/'+name for name in ('heldout-queries.jsonl','adversarial-same-numbers.jsonl','semantic-proof.json','reserve-manifest.json','audit-manifest.json'))
    inputs.update(('calibrate_v7.py','calibrate_v5.py','calibrate_v6.py','harness.py','harness_v7.py','experiment.py','console_control_v5.py','integrity_reader_v5.py',
        'epoch-v7/PROTOCOL.json','epoch-v7/SOURCE-FROZEN.json','epoch-v7/source-after.json','epoch-v7/dependencies-current.json',
        'epoch-v6/data-errata/receipt.json','epoch-v5/v5-cal-pool-queries.jsonl','delivery-sha256-v6-diagnostic.json',
        'bin/candidate-v7-gateway.exe','opt_n11000_v4_hnsw32-points.json'))
    inputs.update(relative(folder/name) for name in ('commands.json','started.json','ready.json'))
    require(all(not name.startswith('fresh-v7/') for name in inputs),'future inputs forbidden in regression')
    hashes={name:h.sha(h.OUT/name) for name in sorted(inputs)}
    require(hashes['delivery-sha256-v6-diagnostic.json']==protocol['prior_v6_delivery_sha256'],'sealed V6 delivery manifest changed')
    def verify():
        for name,digest in hashes.items():require(h.sha(h.OUT/name)==digest,'frozen calibration input changed: '+name)
        require(source_identity(inventory)==identity,'source identity changed')
    write(EPOCH/'calibration-protocol.json',dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),input_sha256=hashes,
        binary_sha256=freeze['binary_sha256'],source_identity=identity,runtime_options=runtime,
        quality_options=prior.source_role_contracts(runtime),regression_requests=28400,regression_positives=9600,
        selected_c1_smoke_requests=400,profile_tuning=False,future_query_contents_parsed=0,
        historical_limits='V5/V6 blind failures and original timeout failures remain sealed; this is a new reader qualification, not retrospective acceptance.'))
    rows,_,_,proven=old.datasets()
    for version in (5,6):
        values,positives=prior.fresh_v5_rows(prior.lines(h.OUT/f'fresh-v{version}/heldout-queries.jsonl'),
            prior.lines(h.OUT/f'fresh-v{version}/adversarial-same-numbers.jsonl'),read(h.OUT/f'fresh-v{version}/semantic-proof.json'))
        require(not (proven & {row['record_id'] for row in values}),'old proof exceptions leaked into new regressions')
        rows+=values
    require(len(rows)==28400 and len({r['record_id'] for r in rows})==28400,'regression counts/IDs changed')
    require(sum(bool(r.get('expected_l3_hit')) for r in rows)==9600,'regression labels changed')
    for row in rows:old.validate_row_hashes(row)
    smoke=prior.lines(h.OUT/'epoch-v5/v5-cal-pool-queries.jsonl');require(len(smoke)==400,'smoke size changed')
    import harness_v7 as helper
    helper.install()
    require(Path(helper.BINARY).resolve()==BINARY.resolve(),'wrong runtime helper reader')
    from experiment import run
    import integrity_reader_v5 as native
    from validate_v5_exec2 import fingerprint
    before=fingerprint(native.scroll(COLLECTION,with_vector=True,base_url=h.Q,expected_count=33000))
    expected=fingerprint(read(h.OUT/'opt_n11000_v4_hnsw32-points.json'))
    require(before==expected,'native bank differs from frozen export')
    write(EPOCH/'calibration-bank-before.json',before)
    evidence=set(hashes)|{'epoch-v7/calibration-protocol.json','epoch-v7/calibration-bank-before.json'};cases=[];results={}
    try:
        for suffix,values,options,role in (('quality',rows,prior.source_role_contracts(runtime),'quality'),('selected-c1-smoke',smoke,runtime,'selected_c1_smoke')):
            verify();name='epoch-v7/calibration-'+suffix;destination=h.OUT/name
            require(not destination.exists(),'retained calibration case must not be rerun')
            value=run(name,COLLECTION,values,concurrency=1,expected=33000,executable=BINARY,**options)
            results[role]=value['groups']['ALL']
            for filename in ('config.json','result.json','started.json','closed.json','index-ready.json','vector-warm-settled.json'):
                require((destination/filename).is_file(),'missing runtime evidence '+filename);evidence.add(relative(destination/filename))
            started=read(destination/'started.json');closed=read(destination/'closed.json');actual=read(destination/'config.json')
            require(started['executable_sha256']==freeze['binary_sha256'] and closed['exit_code']==0 and not closed['forced'],'wrong reader or unclean close')
            require(actual['cache']['read_only'] is True and all(old.option_at(actual,key)==val for key,val in options.items()),'runtime options differ')
            if role=='quality':
                write(EPOCH/'calibration-quality.json',dict(binary_sha256=freeze['binary_sha256'],options=options,full=value['groups']['ALL'],cache=value['cache_after']))
                evidence.add('epoch-v7/calibration-quality.json')
            old.quality_checks(value,values,proven,serial=True)
            cases.append(dict(folder=name,role=role,concurrency=1,requests=len(values),options=options,gateway_folder=name,result_file=name+'/result.json'))
        verify()
        after=fingerprint(native.scroll(COLLECTION,with_vector=True,base_url=h.Q,expected_count=33000))
        write(EPOCH/'calibration-bank-after.json',after);require(after==before,'native bank mutated')
        evidence.add('epoch-v7/calibration-bank-after.json')
        matrix=EPOCH/'calibration-matrix.json';write(matrix,dict(fixed_profile=runtime,tuning_performed=False,results=results,independent_C64='NOT_MEASURED',target_reached=False,future_query_contents_parsed=0))
        evidence.add(relative(matrix));quality=EPOCH/'calibration-quality.json'
        gate=dict(safety_qualified=True,target_reached=False,c1_target_reached=results['quality']['positive_hit_rate']>=.9,
            binary_sha256=freeze['binary_sha256'],quality_file=relative(quality),quality_sha256=h.sha(quality),matrix_file=relative(matrix),matrix_sha256=h.sha(matrix),
            runtime_cases=cases,evidence_files=[dict(file=name,sha256=h.sha(h.OUT/name)) for name in sorted(evidence)],
            scope='V7 fixed-profile reader qualification; all V3-V6 questions exposed regression, never independent generalization evidence.')
        write(outputs[0],gate)
        write(outputs[1],dict(collection=COLLECTION,options=runtime,candidate_binary_sha256=freeze['binary_sha256'],calibration_gate=relative(outputs[0]),
            fixed_profile=True,tuning_performed=False,calibration_target_reached=False,c1_target_reached=gate['c1_target_reached'],future_generation_policy='Only after new source/binary/all parameters frozen; no future-outcome tuning.'))
        write(outputs[2],h.configuration(COLLECTION,readonly=True,**runtime))
        result=dict(state='COMPLETE',safety_qualified=True,target_reached=False,c1_target_reached=gate['c1_target_reached'],results=results,bank_unchanged=True)
        write(outputs[4],result);print(json.dumps(result))
    except Exception:
        write(EPOCH/'calibration-FAILED.json',dict(state='FAILED',safety_qualified=False,accepted_gate=None,results_completed=results,traceback=traceback.format_exc(),future_query_contents_parsed=0))
        raise

if __name__=='__main__':main()
